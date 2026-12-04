# PAH_Shared — Installation Guide

**PREPARED & AUTHORED BY BRYAN PORTILLO**  
**Edition:** December 2026 · PAH_Shared 0.4.0

## Requirements

- Python 3.10 or newer.
- An independent virtual environment is recommended for every consuming application.
- Build tools satisfying `setuptools>=68` for source builds; local `pip` support for wheel installation.
- Node.js is required only for the JavaScript test suite, not for using the Python table API.
- A local HTTP-serving application or static hosting route for browser components; PAH_Shared does not run its own server.

The installed core has no required runtime Python dependencies beyond the standard library. The source-build environment must still have its build backend available. For environments with no network access, obtain build dependencies and wheels locally before installation.

## Install into an independent Python environment

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-build-isolation -e .
python -c 'import pah_shared; print(pah_shared.__version__)'
```

`--no-build-isolation` uses the build tools already installed in this Python environment. It does not guarantee offline installation of missing tools.

## Build a local wheel for consumers

```bash
python -m pip wheel --no-index --no-deps --no-build-isolation -w dist .
```

Install the resulting `pah_shared-0.4.0-*.whl` into each consuming application's virtual environment with `python -m pip install --no-index --no-deps /path/to/pah_shared-0.4.0-*.whl` (substitute the actual wheel file).

The wheel packages the `.mjs` and `.css` assets under `pah_shared/static/`. Use `importlib.resources` or the supported `pah_shared.static_asset(...)` interface to retrieve the embedded resources. Serve those assets on the consumer's **local** static path.

## Using PAH_Shared with PAH and its modules

PAH Core does not need to contain the PAH_Shared source repository. Each host or module that requires shared presentation components should install a compatible PAH_Shared package in its own Python environment. Installation does not create module instances or transfer ownership of scientific projects to PAH.

The `tools/update_consumers.py` helper offers a **developer convenience** for a known set of sibling repositories (PAH, pyPIQUE, HSQA_DBN, ML_Lab, Code Analyzer). This helper is not needed by ordinary standalone consumers.

To inspect its options:

```bash
python3 tools/update_consumers.py --help
```

With matching consumer virtual environments under the expected root, `status` displays their installed state, `link` sets a development-only `.pth` source link, `unlink` removes that managed link, `build` produces an offline wheel, and `wheel` installs a wheel into discovered environments. Use `--repos-root`, `--venv-name`, and `--consumer` for other local layouts. The `link` action is not a versioned release deployment.

## Validate locally

```bash
PYTHONPATH=src python -m pytest -q tests/test_table_view.py
node tests/test_table_view.mjs
python tools/check_parity.py
```

If `pytest` or Node.js is unavailable, those tests cannot run in that environment. The pure-Python import check remains a minimal installation smoke test.

A local browser example requires no external CDN:

```bash
python -m http.server 8765 --bind 127.0.0.1
```

Open `http://127.0.0.1:8765/examples/table.html`.

## Uninstall and upgrade

Upgrade the wheel independently for each consumer after checking the view-model contract and module integration tests. To remove an installed wheel, run `python -m pip uninstall pah-shared` in that environment. If a development `.pth` link was created with `update_consumers.py link`, run the tool's `unlink` action before assuming the wheel will be the imported version.

## Common installation issues

| Symptom | Resolution |
| --- | --- |
| Build-system requirement missing | Install a compatible local `setuptools` in the build environment |
| Module still imports an older source version | Check managed `.pth` links and active virtual environment |
| Browser components are unavailable | Confirm the consumer actually serves packaged static files |
| No consumer environment found by updater | Supply the correct root/path options or install the wheel manually |

For component behavior and data contract details, see [USER_MANUAL.md](USER_MANUAL.md).

*PAH_Shared documentation | Installation Guide*
