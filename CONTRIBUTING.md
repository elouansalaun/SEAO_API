# Contributing

Thanks for your interest. Issues and pull requests are welcome.

## Development setup

```bash
git clone https://github.com/elouansalaun/SEAO_API.git
cd SEAO_API
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Checks

```bash
ruff check src tests     # lint
pytest                   # offline tests (no network)
```

The default test suite never calls SEAO: HTTP calls are replaced by stubs. A
few live tests exist in `tests/test_network.py`. Run them only when you need
to, because each run sends real requests to a public service:

```bash
SEAO_NETWORK_TESTS=1 pytest tests/test_network.py
```

## Guidelines

- **Be polite to SEAO.** Do not raise the default rate limit, remove the
  retry backoff, or add parallelism without a shared `RateLimiter`. Read
  [docs/legal.md](docs/legal.md).
- **Keep the `User-Agent` honest.** Do not make the client imitate a browser.
- **Fetching and saving stay separate.** `fetch_*` functions return data and
  write nothing. `save_*` functions write files, and only inside the
  configured folders (see `seao_api.config`).
- **No `print` in library code.** Use `logging.getLogger(__name__)`. Only
  `cli.py` writes to stdout.
- **The API is undocumented.** When you change how a field is read, say in the
  pull request how you checked it (date, endpoint, example UUID).
- Add a test for every bug fix and new function, and an entry in
  [CHANGELOG.md](CHANGELOG.md) under *Unreleased*.

## Releasing (maintainers)

1. Update `src/seao_api/_version.py` and move the *Unreleased* entries of
   `CHANGELOG.md` under the new version.
2. Commit, then tag: `git tag v0.1.1 && git push --tags`.
3. Publish a GitHub release for the tag. The `publish` workflow builds the
   package and uploads it to PyPI through
   [trusted publishing](https://docs.pypi.org/trusted-publishers/). Configure
   the PyPI project once, with this repository and the `publish.yml` workflow.
