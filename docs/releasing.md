# Releasing a version

Versions go to [PyPI](https://pypi.org/project/csv-checkup/) from GitHub, by
[`.github/workflows/publish.yml`](../.github/workflows/publish.yml). Nobody uploads by hand and no
password or token is kept anywhere: PyPI trusts that workflow, in this repository and the `pypi`
environment ("trusted publishing").

1. Make sure the tests are green on `main` (the `tests` workflow).
2. Set the version in `pyproject.toml` ([semantic versioning](https://semver.org): 0.1.1 for fixes,
   0.2.0 for new features) and move the changes in `CHANGELOG.md` under a heading with that
   version and today's date. Commit and push.
3. On GitHub: **Releases → Draft a new release**, tag `v<version>` (for example `v0.2.0`) on `main`,
   title `v<version>`, the changelog entry as the text, **Publish release**.
4. The `publish` workflow checks that the tag matches `pyproject.toml`, runs the tests, builds the
   package and uploads it. A few minutes later `pipx install csv-checkup` gets the new version.

A version can't be replaced once uploaded, not even after deleting it: a mistake is fixed by
publishing the next version.

## Setting it up (done once)

- On pypi.org, under **Your projects → Publishing**, a trusted publisher for the project
  `csv-checkup`: owner `jlbou`, repository `csv-checkup`, workflow `publish.yml`, environment `pypi`.
- On GitHub, **Settings → Environments → pypi**, with the owner as required reviewer: the upload
  waits until it is approved.
