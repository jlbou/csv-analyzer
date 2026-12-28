"""Analyses kept between clicks.

Each page of the new analyzer is a separate request, so the uploaded data must wait
somewhere between them. It waits here, in a folder that is a memory-only mount (tmpfs)
on the server, and is deleted IDLE_TTL after the last time it was used.

An upload is stored as it arrives and processed afterwards, step by step, so the page can
show what is ready (column names, then types, then the rest) instead of a long wait:

    queued -> reading -> types -> converting -> done          (or -> error)

    <root>/<id>/upload.bin      the file as sent, kept as long as the analysis so it can be
                                read again with other choices (separator, encoding,
                                header row, decimal separator): see reread()
    <root>/<id>/raw.parquet     the file as read: every value still text
    <root>/<id>/typed.parquet   the same data converted to the chosen column types
    <root>/<id>/sheets/<n>.parquet  spreadsheets: every sheet with data, as read, so
                                switching sheets doesn't read the whole file again
    <root>/<id>/meta.json       status, file name, encoding, separator (or sheet and the
                                row its header is on), types, failures
"""
import json
import re
import secrets
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from csv_analyzer.utils.loader import MAX_FILE_BYTES, CSVLoadError, ReadOptions, load_csv
from csv_analyzer.utils.types import ColumnType, ambiguous_thousands, apply_types, infer_column_types, with_value

IDLE_TTL = 30 * 60  # seconds after the last click
_ID = re.compile(r"^[A-Za-z0-9_-]{22}$")  # secrets.token_urlsafe(16)
STEPS = ("queued", "reading", "types", "converting", "done")
UNEXPECTED = ("Something went wrong on our side while reading this file. It has been noted; "
              "please try again, or try another file.")


@dataclass
class Analysis:
    id: str
    name: str
    encoding: str | None
    separator: str | None
    types: dict[str, ColumnType]
    failed: dict[str, int]
    df: pd.DataFrame = field(repr=False)
    sheet: str | None = None         # spreadsheets: the sheet analyzed...
    sheets: list[str] = field(default_factory=list)  # ...and every sheet with data
    header_row: int | None = None    # the row the table's header is on (1 = first row)
    ambiguous: dict[str, str] = field(default_factory=dict)  # utils.types.ambiguous_thousands
    options: dict = field(default_factory=dict)      # what the visitor chose instead of guesses (ReadOptions)
    can_reread: bool = False                         # the file is kept: it can be read again
    repeated_headers: int = 0                        # lines left out: they only repeated the header
    merged_filled: int = 0                           # cells given the value of their merged cell

    @classmethod
    def from_meta(cls, analysis_id: str, meta: dict, types, failed, df) -> "Analysis":
        return cls(analysis_id, meta["name"], meta.get("encoding"), meta.get("separator"), types, failed, df,
                   meta.get("sheet"), meta.get("sheets", []), meta.get("header_row"), meta.get("ambiguous", {}),
                   meta.get("options", {}), meta.get("source_kept", False),
                   meta.get("repeated_headers", 0), meta.get("merged_filled", 0))


@dataclass
class TypeChange:
    """What happened to one column whose type the visitor changed."""
    column: str
    before: ColumnType
    after: ColumnType
    applied: bool       # False: no value could be read as the new type, so nothing changed
    failed: int         # values that could not be converted (left empty); "-" and "?" aren't values
    filled: int         # values in the column
    examples: list[str] = field(default_factory=list)  # a few of the values that failed


MAX_EXAMPLES = 3


@dataclass
class Progress:
    """What is known about an analysis that isn't finished yet."""
    id: str
    status: str
    name: str
    rows: int | None = None
    columns: list[str] | None = None
    types: dict[str, ColumnType] | None = None
    error: str | None = None
    previous: str | None = None  # read again from this analysis, with other choices


class AnalysisStore:
    def __init__(self, root: str | Path, ttl: float = IDLE_TTL, clock=time.time,
                 max_file_bytes: int = MAX_FILE_BYTES):
        self.root = Path(root)
        self.max_file_bytes = max_file_bytes  # once decompressed (utils.loader)
        self.ttl = ttl
        self.clock = clock
        self._lock = threading.Lock()
        self.root.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ create
    def add_upload(self, content: bytes, name: str) -> str:
        """Keep an uploaded file until process() reads it. Returns the analysis id."""
        analysis_id = secrets.token_urlsafe(16)
        folder = self.root / analysis_id
        folder.mkdir()
        try:
            (folder / "upload.bin").write_bytes(content)
            self._write_meta(folder, {"status": "queued", "name": name})
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return analysis_id

    def process(self, analysis_id: str, timings: list | None = None) -> None:
        """Read, type and convert an upload, saving each step as it is done.

        Errors in the file end as status "error" with a message for the visitor.
        timings, if given, receives (step, seconds) pairs.
        """
        timings = timings if timings is not None else []
        folder = self.root / analysis_id
        meta = self._read_meta(folder)
        clock = time.perf_counter
        try:
            self._set(folder, meta, status="reading")
            start = clock()
            options = ReadOptions.from_dict(meta.get("options"))
            loaded = load_csv((folder / "upload.bin").read_bytes(), self.max_file_bytes,
                              sheet=meta.get("sheet"), options=options)
            timings.append(("read_csv", clock() - start))
            raw = loaded.df
            raw.to_parquet(folder / "raw.parquet", index=False)
            source = {"encoding": loaded.encoding, "separator": loaded.separator, "header_row": loaded.header_row,
                      "repeated_headers": loaded.repeated_headers}
            if loaded.is_spreadsheet:
                self._save_sheets(folder, loaded.sheets)
                source = {"sheet": loaded.sheet, "sheets": list(loaded.sheets), "header_row": loaded.header_row,
                          "header_rows": {name: s.header_row for name, s in loaded.sheets.items()},
                          "repeated_headers": loaded.repeated_headers, "merged_filled": loaded.merged_filled,
                          "sheets_merged": {name: s.merged_filled for name, s in loaded.sheets.items()},
                          "sheets_repeated": {name: s.repeated_headers for name, s in loaded.sheets.items()}}
            self._set(folder, meta, status="types", rows=len(raw), columns=[str(c) for c in raw.columns],
                      source_kept=True, **source)
            self._type(folder, meta, raw, timings)
        except CSVLoadError as e:
            (folder / "upload.bin").unlink(missing_ok=True)
            self._set(folder, meta, status="error", error=str(e))
        except FileNotFoundError:
            pass  # purged or deleted while it waited
        except Exception:
            # A bug, not a bad file. Without this the page would wait forever: the error
            # happens in a background thread that nobody watches. The caller logs it.
            (folder / "upload.bin").unlink(missing_ok=True)
            self._set(folder, meta, status="error", error=UNEXPECTED)
            raise

    def finish(self, analysis_id: str, timings: list | None = None) -> None:
        """Type and convert an analysis whose table is already read (another sheet)."""
        timings = timings if timings is not None else []
        folder = self.root / analysis_id
        try:
            meta = self._read_meta(folder)
            self._type(folder, meta, pd.read_parquet(folder / "raw.parquet"), timings)
        except FileNotFoundError:
            pass
        except Exception:
            self._set(folder, self._read_meta(folder), status="error", error=UNEXPECTED)
            raise

    def _type(self, folder: Path, meta: dict, raw: pd.DataFrame, timings: list) -> None:
        clock = time.perf_counter
        decimal = meta.get("options", {}).get("decimal")
        start = clock()
        types = infer_column_types(raw, decimal)
        timings.append(("infer_types", clock() - start))
        self._set(folder, meta, status="converting", types={c: t.value for c, t in types.items()})

        start = clock()
        df, failed = apply_types(raw, types, decimal)
        timings.append(("apply_types", clock() - start))
        df.to_parquet(folder / "typed.parquet", index=False)
        # once the visitor has said which decimal separator the file uses, nothing is ambiguous
        ambiguous = {} if decimal else ambiguous_thousands(raw, types)
        self._set(folder, meta, status="done", failed=failed, ambiguous=ambiguous)

    def switch_sheet(self, analysis_id: str, sheet: str) -> str | None:
        """A new analysis of another sheet of the same spreadsheet, ready for finish().

        A new id, so the page of each sheet keeps its own address, types and choices. The
        sheets travel with it, so the visitor can keep switching. None if the analysis is
        unknown or expired, or has no such sheet.
        """
        folder = self._live_folder(analysis_id)
        if folder is None:
            return None
        meta = self._read_meta(folder)
        sheets = meta.get("sheets") or []
        if sheet not in sheets:
            return None
        new_id = secrets.token_urlsafe(16)
        new = self.root / new_id
        try:
            shutil.copytree(folder / "sheets", new / "sheets")
            kept = (folder / "upload.bin").exists()
            if kept:
                shutil.copyfile(folder / "upload.bin", new / "upload.bin")
            raw = pd.read_parquet(new / "sheets" / f"{sheets.index(sheet)}.parquet")
            raw.to_parquet(new / "raw.parquet", index=False)
            # A header row chosen for one sheet means nothing on another; the decimal separator stays.
            options = {k: v for k, v in meta.get("options", {}).items() if k != "header_row"}
            self._write_meta(new, {"status": "types", "name": meta["name"], "sheet": sheet, "sheets": sheets,
                                   "header_rows": meta.get("header_rows", {}),
                                   "header_row": meta.get("header_rows", {}).get(sheet),
                                   "sheets_repeated": meta.get("sheets_repeated", {}),
                                   "sheets_merged": meta.get("sheets_merged", {}),
                                   "merged_filled": meta.get("sheets_merged", {}).get(sheet, 0),
                                   "repeated_headers": meta.get("sheets_repeated", {}).get(sheet, 0),
                                   "rows": len(raw), "columns": [str(c) for c in raw.columns],
                                   "options": options, "source_kept": kept})
        except BaseException:
            shutil.rmtree(new, ignore_errors=True)
            raise
        return new_id

    def reread(self, analysis_id: str, options: ReadOptions) -> str | None:
        """A new analysis of the same file, read with the visitor's choices, ready for process().

        A new id, as for another sheet: the page that was wrong stays as it was, so going back
        works. None if the analysis is unknown or expired, or its file wasn't kept (analyses
        made before files were kept).
        """
        folder = self._live_folder(analysis_id)
        if folder is None or not (folder / "upload.bin").exists():
            return None
        meta = self._read_meta(folder)
        new_id = secrets.token_urlsafe(16)
        new = self.root / new_id
        new.mkdir()
        try:
            shutil.copyfile(folder / "upload.bin", new / "upload.bin")
            fresh = {"status": "queued", "name": meta["name"], "options": options.to_dict(), "previous": analysis_id}
            if meta.get("sheet"):
                fresh["sheet"] = meta["sheet"]
            self._write_meta(new, fresh)
        except BaseException:
            shutil.rmtree(new, ignore_errors=True)
            raise
        return new_id

    @staticmethod
    def _save_sheets(folder: Path, sheets: dict) -> None:
        (folder / "sheets").mkdir()
        for n, table in enumerate(sheets.values()):
            table.df.to_parquet(folder / "sheets" / f"{n}.parquet", index=False)

    def create(self, raw: pd.DataFrame, name: str, encoding: str, separator: str) -> Analysis:
        """Store an already-read file in one go (tests, and callers that don't need progress)."""
        analysis_id = secrets.token_urlsafe(16)
        folder = self.root / analysis_id
        folder.mkdir()
        types = infer_column_types(raw)
        raw.to_parquet(folder / "raw.parquet", index=False)
        df, failed = apply_types(raw, types)
        df.to_parquet(folder / "typed.parquet", index=False)
        ambiguous = ambiguous_thousands(raw, types)
        self._write_meta(folder, {"status": "done", "name": name, "encoding": encoding, "separator": separator,
                                  "rows": len(raw), "columns": [str(c) for c in raw.columns],
                                  "types": {c: t.value for c, t in types.items()}, "failed": failed,
                                  "ambiguous": ambiguous})
        return Analysis(analysis_id, name, encoding, separator, types, failed, df, ambiguous=ambiguous)

    # ------------------------------------------------------------------ read
    def progress(self, analysis_id: str) -> Progress | None:
        """Where an analysis is. None if the id is unknown or it expired. Counts as a click."""
        folder = self._live_folder(analysis_id)
        if folder is None:
            return None
        meta = self._read_meta(folder)
        types = meta.get("types")
        return Progress(analysis_id, meta["status"], meta["name"], meta.get("rows"), meta.get("columns"),
                        {c: ColumnType(t) for c, t in types.items()} if types else None, meta.get("error"),
                        meta.get("previous"))

    def get(self, analysis_id: str) -> Analysis | None:
        """A finished analysis, or None if it is unknown, expired or not finished."""
        folder = self._live_folder(analysis_id)
        if folder is None:
            return None
        meta = self._read_meta(folder)
        if meta["status"] != "done":
            return None
        df = pd.read_parquet(folder / "typed.parquet")
        types = {c: ColumnType(t) for c, t in meta["types"].items()}
        return Analysis.from_meta(analysis_id, meta, types, meta["failed"], df)

    def raw(self, analysis_id: str) -> pd.DataFrame | None:
        """The table as read from the file, every value as text (for the clean download)."""
        folder = self._live_folder(analysis_id)
        if folder is None or not (folder / "raw.parquet").exists():
            return None
        return pd.read_parquet(folder / "raw.parquet")

    def set_types(self, analysis_id: str, types: dict[str, ColumnType]) -> tuple[Analysis, list[TypeChange]] | None:
        """Convert the original text again for the columns whose type the visitor changed.

        Only those columns are read and converted: on a slow server, redoing all of them
        would take seconds for a change to one. A change that would empty a column (not a
        single value can be read as the new type) is not applied. Changes are applied one
        at a time. Returns the analysis and what happened to each changed column.
        """
        with self._lock:
            folder = self._live_folder(analysis_id)
            if folder is None:
                return None
            meta = self._read_meta(folder)
            if meta["status"] != "done":
                return None
            current = {c: ColumnType(t) for c, t in meta["types"].items()}
            changed = {c: t for c, t in types.items() if c in current and current[c] is not t}
            df = pd.read_parquet(folder / "typed.parquet")
            failed = dict(meta["failed"])
            ambiguous = dict(meta.get("ambiguous", {}))
            decimal = meta.get("options", {}).get("decimal")
            report = []
            if changed:
                raw = pd.read_parquet(folder / "raw.parquet", columns=list(changed))
                converted, newly_failed = apply_types(raw, changed, decimal)
                for column, new_type in changed.items():
                    text = raw[column].astype("string").str.strip()
                    filled_mask = text.index.isin(with_value(text).index)
                    if not filled_mask.any():  # only "-" or "?": they are all the column has to lose
                        filled_mask = (text.notna() & (text != "")).to_numpy(dtype=bool)
                    lost_mask = filled_mask & converted[column].isna()
                    change = TypeChange(column, current[column], new_type, applied=True,
                                        failed=int(lost_mask.sum()), filled=int(filled_mask.sum()),
                                        examples=[str(v) for v in text[lost_mask].unique()[:MAX_EXAMPLES]])
                    if change.failed and change.failed == change.filled:
                        change.applied = False  # it would only empty the column
                    else:
                        df[column] = converted[column]
                        for about in ("total_labels", "mixed_numbers"):
                            known = df.attrs.setdefault(about, {})
                            known.pop(column, None)
                            known |= {c: v for c, v in converted.attrs[about].items() if c == column}
                        failed.pop(column, None)
                        ambiguous.pop(column, None)
                        if not decimal:
                            ambiguous.update(ambiguous_thousands(raw[[column]], {column: new_type}))
                        if column in newly_failed:
                            failed[column] = newly_failed[column]
                        current[column] = new_type
                    report.append(change)
                if any(change.applied for change in report):
                    df.to_parquet(folder / "typed.parquet", index=False)
                    self._set(folder, meta, types={c: t.value for c, t in current.items()}, failed=failed,
                              ambiguous=ambiguous)
            return Analysis.from_meta(analysis_id, meta, current, failed, df), report

    # ------------------------------------------------------------------ clean-up
    def purge(self) -> int:
        """Delete analyses idle for longer than the TTL. Returns how many were removed."""
        removed = 0
        now = self.clock()
        for folder in self.root.iterdir():
            meta = folder / "meta.json"
            try:
                idle = now - meta.stat().st_mtime
            except FileNotFoundError:  # half-created, or being deleted
                idle = now - folder.stat().st_mtime if folder.exists() else 0
            if idle > self.ttl:
                shutil.rmtree(folder, ignore_errors=True)
                removed += 1
        return removed

    def used_bytes(self) -> int:
        return sum(p.stat().st_size for p in self.root.rglob("*") if p.is_file())

    # ------------------------------------------------------------------ helpers
    def _live_folder(self, analysis_id: str) -> Path | None:
        """The folder of a known, unexpired analysis; reading it restarts the idle time."""
        if not _ID.fullmatch(analysis_id or ""):
            return None
        folder = self.root / analysis_id
        meta = folder / "meta.json"
        try:
            idle = self.clock() - meta.stat().st_mtime
        except FileNotFoundError:
            return None
        if idle > self.ttl:
            shutil.rmtree(folder, ignore_errors=True)
            return None
        _retry(meta.touch)
        return folder

    @staticmethod
    def _read_meta(folder: Path) -> dict:
        return _retry(lambda: json.loads((folder / "meta.json").read_text(encoding="utf-8")))

    def _set(self, folder: Path, meta: dict, **changes) -> None:
        meta.update(changes)
        self._write_meta(folder, meta)

    @staticmethod
    def _write_meta(folder: Path, meta: dict) -> None:
        partial = folder / "meta.json.part"
        partial.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        _retry(lambda: partial.replace(folder / "meta.json"))


def _retry(action, attempts: int = 20, wait: float = 0.025):
    """On Windows a file can't be replaced while another thread has it open (the page asking
    for progress reads meta.json every second): "Access denied" for a moment. Linux, where
    the server runs, never does this; trying again for up to half a second covers Windows."""
    for attempt in range(attempts):
        try:
            return action()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(wait)
