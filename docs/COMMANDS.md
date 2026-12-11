# Phase 1 command ledger

Working directory for every shell command: `C:\Users\Dominic\Desktop\AWF (adaptive weather forcasting)`.

The following are the exact PowerShell command strings executed, in order within each dependent sequence. Independent environment and dry-run checks ran concurrently. Web and browser calls are recorded by URL and outcome in ACCESS_ATTEMPTS.md; file edits used the apply_patch tool, with the resulting files preserved in Git. This ledger is a record, not a script to run as one block.

## Initial workspace and environment

```powershell
Get-Location; Get-ChildItem -Force | Select-Object Name,Mode,Length; rg --files -g AGENTS.md -g '!node_modules' -g '!.venv' .; git status --short; Get-Command python,py,nvidia-smi -ErrorAction SilentlyContinue | Select-Object Name,Source; Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,TotalVisibleMemorySize,FreePhysicalMemory; Get-PSDrive -PSProvider FileSystem | Select-Object Name,Root,Used,Free
```

Result: workspace empty, no project AGENTS.md or Git repository; CIM access denied; Python and NVIDIA tools found. Overall command exit 0 did not imply each subcommand succeeded.

```powershell
py -0p; python --version; python -m pip list; nvidia-smi; Get-Command nvcc -ErrorAction SilentlyContinue | Select-Object Name,Source; Get-Item C:\AGENTS.md,C:\Users\AGENTS.md,C:\Users\Dominic\AGENTS.md,C:\Users\Dominic\Desktop\AGENTS.md -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName; Get-Content -LiteralPath $_.FullName }; git --version
```

Result: Python 3.14.5, existing global packages inspected read-only, no parent AGENTS.md printed, nvcc not found, Git 2.53.0.windows.1. User-supplied no-em-dash instructions applied.

```powershell
python -m venv .venv; nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader; git init; Get-ChildItem -Force | Select-Object Name,Mode
```

Result: environment/repository created; full GPU identity confirmed.

## Denied local data request

```powershell
.\.venv\Scripts\python.exe -c "import urllib.request; u='https://api.weather.gc.ca/collections?f=json'; r=urllib.request.urlopen(u,timeout=30); print(r.status); print(r.read(500).decode())"
```

Result: exit 1, WinError 10013 inside URLError. No response body downloaded.

Node tool environment observations used `node:os` total/free memory, release and CPU plus `node:fs/promises` statfs. Node's one fetch to the station endpoint failed. No files were changed through Node.

## Isolation and audit checks

```powershell
.\.venv\Scripts\python.exe -m pip list; Get-Content .venv\pyvenv.cfg; git config user.name; git config user.email
```

Result: only pip 26.1.1 in the isolated environment; system site packages false; existing Git author configured. No Git identity changes made.

```powershell
.\.venv\Scripts\python.exe scripts\environment_audit.py
```

Result: exit 0; evidence/environment.json written. The script records exact NVIDIA and project pip subcommands and their outputs in that file.

```powershell
.\.venv\Scripts\python.exe scripts\probe_sources.py --dry-run; .\.venv\Scripts\python.exe -m compileall -q scripts
```

Result: exit 0; nine planned requests printed, no requests sent, compilation successful.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Result: exit 0; 7 tests passed, 0 failed. No weather or network requests in these tests.

```powershell
Get-Content evidence\environment.json -TotalCount 30; git status --short; git diff --check
```

Result: inspected captured environment and untracked deliverables; no whitespace errors. Later staging/check and commit commands are recorded below in the checkpoint section.

## Checkpoint

```powershell
git add .gitignore AGENTS.md STATUS.md requirements-phase1.txt config docs evidence scripts tests
git diff --cached --check
git diff --cached --stat
```

Each of the above three commands was issued separately. `git add` failed, exit 1: unable to create `.git/index.lock`, Permission denied. The two cached diff commands returned exit 0 but inspected an empty index. No files were staged and no commit command was run. The session grants read-only access to `.git`; no bypass or sandbox escalation was attempted.

Intended commit message when Git metadata is writable: `Phase 1: document source audit and blocked data access`. There is no checkpoint hash yet.

## Final file validation

```powershell
.\.venv\Scripts\python.exe -c "import json,pathlib; roots=['config','docs','evidence','scripts','tests']; files=[p for r in roots for p in pathlib.Path(r).rglob('*') if p.is_file() and '__pycache__' not in p.parts]+[pathlib.Path('AGENTS.md'),pathlib.Path('STATUS.md'),pathlib.Path('requirements-phase1.txt'),pathlib.Path('.gitignore')]; bad=[str(p) for p in files if chr(8212) in p.read_text(encoding='utf-8')]; parsed=[json.loads(p.read_text(encoding='utf-8')) for p in files if p.suffix=='.json']; print('JSON files parsed:',len(parsed)); print('Em dash violations:',bad); assert not bad"
```

Result: exit 0; 4 JSON files parsed; no em dash violations. This is file validation, not an additional weather test.


## Approved network Phase 1 continuation, 2026-12-01

Commands used only the project `.venv`. Five network batches were approved after declaring hostnames and URL patterns. The manifest records every URL and outcome.

```powershell
.\.venv\Scripts\python.exe scripts\phase1_fetch.py evidence\batch1_urls.json
.\.venv\Scripts\python.exe scripts\phase1_batch2.py
.\.venv\Scripts\python.exe -m pip install --no-index --find-links=data/raw/wheels --only-binary=:all: --disable-pip-version-check -r requirements-phase1.txt --report evidence/dependency_install.json
.\.venv\Scripts\python.exe scripts\phase1_fetch.py evidence\batch3_urls.json
.\.venv\Scripts\python.exe scripts\phase1_fetch.py evidence\batch4_urls.json
.\.venv\Scripts\python.exe scripts\phase1_fetch.py evidence\batch5_urls.json
.\.venv\Scripts\python.exe scripts\audit_station_coverage.py
.\.venv\Scripts\python.exe scripts\decode_cansips_samples.py
.\.venv\Scripts\python.exe scripts\summarize_phase1.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall -q scripts
git diff --check
```

Final hash/length verification covered all 162 successful raw responses. Offline audit assertions checked all 41 station histories and decoded 321 GRIB messages (eight 40-member files plus one probability message). Raw-data retrieval is distinct from station homogeneity, model-version matching and forecast-skill validation. No Phase 2 work ran.

## Phase 2 operational verification, 2026-12-05

The user requested resumed development. The first bounded refresh encountered sandbox socket restrictions (WinError 10013), then succeeded with approved network access. No dependencies were installed.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
.\.venv\Scripts\python.exe -m awf.pipeline --as-of 2026-12-05T00:00:00+00:00
.\.venv\Scripts\python.exe -m awf.pipeline --as-of 2026-12-05T00:00:00+00:00
.\.venv\Scripts\python.exe scripts/verify_pipeline.py 2026-12-05T00:00:00+00:00
git diff --check
```

The final two live refreshes returned the identical run ID `e56c07fc9e4949d6e294`, with health `ok` and no source errors. Checks began at 16:32:19 and 16:33:10 UTC. Eleven current points each reported three usable temperature and precipitation days through December 3. Both CanSIPS monthly products contain 40 members initialized December 1, valid through January 1, 2027 (exclusive).

Earlier live refreshes revealed changing GeoJSON `timeStamp` fields with otherwise identical pages. The fix archives every response and reuses original provenance only for semantically identical pages after excluding that one response-clock field. Actual weather/flag/schema/link changes remain substantive. Identical binary downloads retain their first retrieval provenance, with refresh-check timestamps logged separately.

The offline verifier runs two identical cached updates, same-target and changed-target outages, then restores cached health. It compares CSV/JSON hashes and checks exported metadata. Results are in `evidence/phase2_pipeline_verification.json`. Offline and live execution modes deliberately have different run IDs. These are software and retrieval checks, not scientific forecast validation. Station histories, historical publication availability, probability interval metadata and exact model-version matching remain unresolved.

## Phase 3 verification session, 2026-12-07

User-approved network scope: CanSIPS directory listings for all initialization months, plus lead-0 temperature and precipitation files for operational initializations 2024-07 to 2026-11. No hindcast GRIB and no live station-history bootstrap were fetched.

```powershell
.\.venv\Scripts\python.exe scripts/analyze_reference_feasibility.py
.\.venv\Scripts\python.exe -m awf.pipeline --offline --as-of 2026-12-05T00:00:00+00:00
.\.venv\Scripts\python.exe scripts/expand_cansips_inventory.py
.\.venv\Scripts\python.exe -m awf.verify
.\.venv\Scripts\python.exe scripts/power_analysis.py
.\.venv\Scripts\python.exe scripts/verify_pipeline.py 2026-12-05T00:00:00+00:00
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
git diff --check
```

The refactored pipeline reproduced run `e4c6fadb744ac1e5f760` byte for byte before any behaviour change. The inventory script listed 413 month directories with no failures and downloaded 58 operational files. Verification and power outputs were byte-identical across repeated runs.

## Accuracy scoreboard

```powershell
.\.venv\Scripts\python.exe -m awf.scoreboard   # rebuild outputs/daily/scoreboard from archived forecasts
```

The daily update runs this automatically. See docs/SCOREBOARD.md.
