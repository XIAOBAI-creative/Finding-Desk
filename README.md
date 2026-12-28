# Finding Desk

A small browser-based tool for managing simulated vulnerability findings. I built this project to demonstrate how report deduplication, out-of-order imports, manual resolution, reopening, and finding history can be handled in a vulnerability management workflow.

The project uses 6 fictional applications and 8 predefined rules. It doesn't scan anything, crawl websites, or execute uploaded content.

![Local overview](docs/evidence/overview.png)

## Quick Start (Windows)

Make sure you have **Python 3.13 x64** and Python Launcher installed.

1. Extract the entire project.
2. Double-click **Start_Local.cmd**.
3. Wait for the server to start, then open http://127.0.0.1:8765.
4. Import `demo/A.json`.
5. Start working on the Access review finding under Checkout and mark it as resolved.
6. Keep the server running, double-click **Generate_Followup.cmd**, and follow the prompt.
7. Import `demo/B.json` to see the finding reopen.

Press `Ctrl+C` in the server window when you're done.

The startup script uses the dependencies included in `offline/windows-x64/`, creates a local `.venv`, runs the tests, and starts the server.

The offline setup is intended for standard Windows x64 CPython 3.13. Wheel compatibility has been checked, but the script hasn't been tested on a native Windows machine yet.

You can also set everything up manually using the commands below.

## Windows PowerShell

Extract the project somewhere you have write access and open PowerShell in the folder containing `pyproject.toml`.

You'll need Python 3.13 (64-bit) and an internet connection for the initial dependency installation. There's no need to activate the virtual environment manually. Use a local file system that supports hard links, such as NTFS.

```powershell
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-dev.lock
& $py -m pip install -e . --no-deps --no-build-isolation
& $py -m pytest -q
& $py -m finding_desk.cli demo --phase start
& $py -m finding_desk.cli serve --mode local
```

Open http://127.0.0.1:8765 and try the following:

- Click **Import report** and upload `demo/A.json`. You should see 4 findings.
- Upload the same file again. It should say **Already processed**.
- Open the Access review finding under Checkout.
- Click **Start work**, then **Mark resolved** and confirm.
- Make sure the Resolved count changes to 1.

With the server still running, open another terminal in the same folder and run:

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m finding_desk.cli demo --phase followup
```

Import `demo/B.json`. The finding you just resolved should reopen.

There are also a few other sample reports you can try:

- `old.json`: An older report that should increase the Ignored count to 1.
- `bad.json`: An invalid report that should show an error on line 2.
- `tie.json`: A report that should be rejected during asynchronous processing.

Use the generated demo files for the reopening demo rather than the fixed-date files in `tests/fixtures/`.

## macOS / Linux

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.lock
.venv/bin/python -m pip install -e . --no-deps --no-build-isolation
.venv/bin/python -m pytest -q
.venv/bin/python -m finding_desk.cli demo --phase start
.venv/bin/python -m finding_desk.cli serve --mode local
```

Open http://127.0.0.1:8765 and follow the same demo steps as above.

After resolving the first finding, open a second terminal in the project folder and run:

```sh
.venv/bin/python -m finding_desk.cli demo --phase followup
```

Then import `demo/B.json`.

## Local Data

The local server only listens on `127.0.0.1:8765`. Use `Ctrl+C` to stop it. To start it again, just run the `serve` command and refresh your browser to get a new token.

By default, the project stores data in:

- `.local/records.sqlite3` — SQLite database
- `.local/incoming/` — Original uploaded files
- `demo/` — Generated demo reports

Local data is shared by anyone using the same installation.

You can set `FD_DATA_DIR` before starting the server if you want to use a different empty data directory. Make sure any maintenance commands use the same directory. Avoid using network drives. The tests use their own temporary directories.

If you want to start the demo from scratch, stop the server and move the existing data directory and `demo/` folder somewhere outside the project. Then run the `start` and `serve` commands again.

The demo generator doesn't overwrite existing sample files. Run it from the project root since it uses `tests/fixtures/` as templates.

Please only use synthetic data. Don't upload real vulnerability reports, URLs, hostnames, accounts, tokens, or company information. Local data, Terraform plans, state files, and credentials should not be committed to Git.

## Testing and Current Status

So far, **50 tests have passed** across the local and mocked cloud environments.

With only `requirements-dev.lock` installed, pytest runs 39 tests and skips the cloud mock tests. Install `requirements-mock.lock` and run pytest again for the full test suite.

The P1 cloud implementation has been completed and checked through mock tests and static checks, but it hasn't been deployed to AWS yet.

Terraform validation for the root configuration was limited by provider socket permissions in the current test environment.

More details are available in the testing report below.

## Project Docs

| Topic | Files |
|---|---|
| Test results and known limitations | [Testing](docs/testing.md), [Acceptance Checklist](docs/acceptance.csv) |
| Demo walkthrough | [Demo Guide](docs/demo.md), [Reopened Finding](docs/evidence/reopened.png), [Duplicate Import](docs/evidence/duplicate.png) |
| System design | [Architecture](docs/architecture.md), [Architecture Diagram](docs/architecture.svg) |
| API and report format | [API](docs/api.md), [OpenAPI](docs/openapi.json), [Examples](docs/examples.json) |
| Setup, permissions, troubleshooting, and costs | [Runbook](docs/runbook.md), [Cost Estimates](docs/costs.md) |

The AWS infrastructure code is in `infra/`. The Lambda packages are available in `dist/api.zip` and `dist/import.zip`, and the build script is in `scripts/build.py`.

## Dependencies and Build Files

Dependencies are pinned using lock files. The offline Windows wheels include their original package metadata and licenses. The Lambda packages in `dist/` include the dependencies needed to run them.

The Inter font license is included with the web assets.

Build outputs, offline dependency caches, personal configuration, and local data are excluded from Git. The full project archive includes the verified build files for easier setup and testing.

Please review the contents before sharing or publishing the project.
