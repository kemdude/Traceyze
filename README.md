# Traceyze

Traceyze is a CLI-first DFIR tool for analyzing raw disk images with Sleuth Kit CLI tools only. It accepts a disk image, finds browser and registry artifacts with `mmls`, `fls`, and `icat`, parses browser SQLite databases, and returns reconstructed network activity as structured JSON, terminal reports, and an interactive timeline viewer.

## Features

- Synchronous CLI analysis workflow with per-case storage
- Interactive timeline viewer with keyboard navigation
- Raw/DD image validation and streamed upload handling
- Partition discovery with `mmls` and automatic partition scoring
- Browser artifact discovery for Chrome, Edge, Firefox, and Brave-style Chromium history on Windows
- SQLite parsing for:
  - Chrome/Edge/Brave `History`
  - Firefox `places.sqlite`
- Registry hive parsing for NTUSER Wi-Fi profile discovery with `regipy`
- Structured JSON output with:
  - visited domains
  - URLs
  - timestamps
  - downloaded files
  - possible IPs
  - Wi-Fi network names
- Suspicious-domain heuristics for:
  - non-HTTPS traffic
  - uncommon TLDs
- Per-case logging and filesystem persistence
- Plain-text forensic reports and an interactive timeline viewer for terminal use
- Neon-style startup banner for terminal sessions
- Optional FastAPI layer if you still want HTTP access later

## Project Structure

```text
app/
|-- cli.py
|-- main.py
|-- routes/
|   |-- analyze.py
|   `-- results.py
|-- services/
|   |-- analysis_service.py
|   |-- artifact_finder.py
|   |-- extractor.py
|   |-- parser.py
|   |-- reconstruction.py
|   `-- sleuthkit_runner.py
|-- models/
|   `-- schemas.py
`-- utils/
    |-- config.py
    |-- helpers.py
    |-- logging.py
    |-- report_formatter.py
    |-- storage.py
    `-- validators.py
tools/
|-- generate_sample_image.py
`-- view_timeline.py
tests/
|-- test_analysis_service.py
|-- test_api.py
|-- test_artifact_finder.py
|-- test_cli.py
|-- test_parser_helpers.py
|-- test_reconstruction.py
|-- test_report_formatter.py
`-- test_sleuthkit_runner.py
storage/
`-- cases/
```

## Requirements

- Python 3.10+
- Sleuth Kit installed and available on `PATH`
  - required commands: `mmls`, `fls`, `icat`

## Setup

```bash
git clone <your-repo-url>
cd NetworkForensicsAPI
python -m venv .venv
. .venv/Scripts/activate
pip install -r requirements.txt
pip install -e .
```

Run the CLI:

```bash
tez --help
```

## CLI Usage

### Analyze a disk image

Analyze a raw disk image and save the case locally.

```bash
tez analyze sample_data/network_forensics_sample.img --output report
```

By default, human-facing commands show the terminal banner and colored output. Raw JSON-oriented commands intentionally skip the banner so they remain script-friendly.

### Show a saved case as JSON

```bash
tez results <case_id> --pretty
```

### Render a plain-text report

```bash
tez report <case_id> --timeline-limit 15
```

Timeline filter examples:

```bash
tez report <case_id> --event-type download --since 2026-04-13
tez report <case_id> --domain mozilla --source firefox
```

### Open the interactive timeline viewer

```bash
tez timeline <case_id> --page-size 5
```

You can use the same timeline filters here too:

```bash
tez timeline <case_id> --event-type visit --since 2026-04-13 --domain example.com
```

Controls:

- `n` for next page
- `p` for previous page
- `q` to quit

### List recent cases

```bash
tez cases --limit 10
```

## Interactive Timeline Viewer

Open a saved case timeline in a keyboard-driven terminal UI:

```bash
python tools/view_timeline.py f8a7b87a846141d7a6fcf0d50d356d1b --page-size 5
```

Controls:

- `n` for next page
- `p` for previous page
- `q` to quit

The viewer shows timeline entries from latest to oldest and displays the current page, total pages, and visible entry range.

### Disable the banner when needed

```bash
tez --no-banner report <case_id>
```

## Optional API

If you still want the old web/API layer for testing or demos:

```bash
uvicorn app.main:app --reload
```

## Notes

- v1 officially supports raw/DD images only.
- Browser parsing is Windows-first for Chrome, Edge, Firefox, and Chromium-style Brave history layouts.
- Registry parsing currently focuses on NTUSER Wi-Fi profile discovery for forensic enrichment.
- If Sleuth Kit is missing from `PATH`, the case is marked as `failed` with a clear dependency error instead of crashing the app.
