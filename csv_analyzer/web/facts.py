"""What an analysis's pages need that doesn't depend on the visitor's choices, computed once.

The summary, the quality checks, the statistics and the correlations only change when the
data does (a column type changes). Each click used to compute them again: about two of the
three seconds a focus or palette change took on the server. They are kept here per analysis
and per set of column types, in this process's memory, for the few analyses in use.

Finished cards are kept too, by everything they are drawn from (the choices they read, the
palette, the language): a focus change no longer redraws the column card it doesn't touch,
and going back to an earlier choice or palette is immediate. Drawing a chart with Altair is
most of what a click still costs.
"""
import logging
import threading
from collections import OrderedDict

import pandas as pd

from csv_analyzer.i18n import language
from csv_analyzer.utils.analysis import get_summary
from csv_analyzer.utils.quality import quality_report

log = logging.getLogger(__name__)

MAX_ANALYSES = 3     # a few people at once on a small server; each holds its data (tens of MB)
WARM_UP = True       # work out every pair of columns in the background after the first page
MAX_CARDS = 48       # finished cards per analysis (a few KB each; the map up to a few hundred)


def version_of(types: dict) -> tuple:
    """Changes when (and only when) a column type changes."""
    return tuple((column, kind.value) for column, kind in types.items())


class _LRU:
    """The most recently used items, at most `size`."""

    def __init__(self, size: int):
        self.size, self.items, self.lock = size, OrderedDict(), threading.Lock()

    def get(self, key):
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key]
            return None

    def put(self, key, value):
        with self.lock:
            self.items[key] = value
            self.items.move_to_end(key)
            while len(self.items) > self.size:
                self.items.popitem(last=False)
        return value


def _key(a: str, b: str) -> tuple:
    return (a, b) if a <= b else (b, a)


class Facts:
    """Computed on first use, then kept."""

    def __init__(self, df: pd.DataFrame, types: dict, previous: "Facts | None" = None,
                 ambiguous: dict | None = None):
        self.df, self.types, self.ambiguous = df, types, ambiguous or {}
        # Spearman of pairs of columns; after a type change, the pairs of unchanged columns
        # are taken from the same analysis before it (their values didn't change).
        self._pairs = {}
        self._warming = False
        if previous is not None:
            same = {c for c in types if previous.types.get(c) is types[c]}
            with previous._lock:
                self._pairs = {k: r for k, r in previous._pairs.items() if k[0] in same and k[1] in same}
        self._lock = threading.Lock()
        self._summary = self._ranks = None
        self._quality = {}  # per language: the checks are sentences
        self._cards = _LRU(MAX_CARDS)

    @property
    def summary(self):
        with self._lock:
            if self._summary is None:
                self._summary = get_summary(self.df)
            return self._summary

    @property
    def quality(self):
        """The quality checks, worded in the current language (csv_analyzer.i18n)."""
        lang = language()
        with self._lock:
            if lang not in self._quality:
                self._quality[lang] = quality_report(self.df, self.types, self.ambiguous)
            return self._quality[lang]

    def numeric(self) -> list[str]:
        # The same columns the charts pick with select_dtypes(include="number")
        return list(self.df.select_dtypes(include="number").columns)

    def spearman_with(self, target: str) -> pd.Series:
        """Same as chart_helpers.spearman_with on the numeric columns; ranks computed once."""
        with self._lock:
            if self._ranks is None:
                self._ranks = self.df[self.numeric()].astype(float).rank()
            ranks = self._ranks
        if target not in ranks.columns:  # never expected; stay correct anyway
            from csv_analyzer.utils.chart_helpers import spearman_with
            return spearman_with(self.df.select_dtypes(include="number"), target)
        return ranks.drop(columns=[target]).corrwith(ranks[target]).dropna()

    def spearman_matrix(self, columns) -> pd.DataFrame:
        """Same as df[columns].corr(method="spearman"), from pairs of columns kept between clicks.

        With missing values pandas ranks every pair of columns again (a few ms a pair here,
        several times that on the server), so the cost is the number of pairs worked out. The
        heatmap shows at most 15 columns, chosen by the focus: only the pairs not seen before
        are worked out, and after a type change the pairs of unchanged columns are kept.
        """
        names = list(self.df[list(columns)].select_dtypes(include="number").columns)
        frame = self.df[names].astype(float)
        with self._lock:
            missing = {_key(a, b) for i, a in enumerate(names) for b in names[i:]} - self._pairs.keys()
            if len(missing) * 3 > len(names) * (len(names) + 1) // 2:
                # Most pairs are new (the first page): one call for all of them is quickest.
                matrix = frame.corr(method="spearman")
                for a, b in missing:
                    self._pairs[a, b] = float(matrix.at[a, b])
            else:
                for a, b in missing:  # a few new columns: only their pairs
                    self._pairs[a, b] = float(frame[[a, b] if a != b else [a]].corr(method="spearman").iat[0, -1])
            values = [[self._pairs[_key(a, b)] for b in names] for a in names]
            start_warm_up = WARM_UP and not self._warming
            self._warming = True
        if start_warm_up:
            threading.Thread(target=self._warm_up, name="facts-warm-up", daemon=True).start()
        return pd.DataFrame(values, index=names, columns=names, dtype=float)

    def _warm_up(self):
        """Every other pair, in the background, so that later focus changes find them ready.

        pandas releases the GIL while it works out correlations, so on two cores this doesn't
        slow down the visitor's other requests.
        """
        try:
            names = self.numeric()
            with self._lock:
                todo = {_key(a, b) for i, a in enumerate(names) for b in names[i:]} - self._pairs.keys()
            if not todo:
                return
            matrix = self.df[names].astype(float).corr(method="spearman")  # outside the lock
            with self._lock:
                for a, b in todo:
                    self._pairs.setdefault((a, b), float(matrix.at[a, b]))
        except Exception:  # a page works it out itself if this fails
            log.exception("working out correlations in the background failed")

    def card(self, key: tuple, build):
        """A finished card, built once per key; the key holds everything the card is drawn from."""
        found = self._cards.get(key)
        if found is None:
            found = self._cards.put(key, build())
        return found


_facts = _LRU(MAX_ANALYSES)


def facts_for(analysis) -> Facts:
    key = (analysis.id, version_of(analysis.types))
    found = _facts.get(key)
    if found is not None:
        return found
    with _facts.lock:
        previous = next((f for (id_, _), f in reversed(_facts.items.items()) if id_ == analysis.id), None)
    return _facts.put(key, Facts(analysis.df, analysis.types, previous, getattr(analysis, "ambiguous", None)))
