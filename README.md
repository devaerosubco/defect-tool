# Defect CSV reformatter

Converts a raw annotation-export CSV into the standardized inspection schema, and optionally renames the matching screenshot images from a zip to the new `Defect-XXX.PNG` sequence.

Comes in two forms that share the same logic (`core.py`):
- `app.py` — a local web UI (recommended, no command line needed after setup)
- `reformat.py` — a CLI, useful for scripting or batch runs

## Web UI

### Setup (one time)

```bash
pip install -r requirements.txt
```

### Run

```bash
python app.py
```

Then open **http://127.0.0.1:5000** in your browser. Leave the terminal window open while you use it — closing it stops the server. To stop it, press `Ctrl+C` in that terminal.

In the page:
1. Enter a section code and starting number.
2. Adjust category rename rules if needed, and hit "Save rules" to persist them to `category_rules.json` for next time.
3. Drop in the source CSV (required) and the screenshots zip (optional).
4. Click "Process" — you'll get a preview, a count of matched/missing images, and a "Download result zip" button.

The downloaded zip contains `reformatted.csv` and, if you provided a zip, an `images/` folder with the renamed screenshots.

## CLI

### Requirements

Python 3.8+. No extra packages needed for the CLI — uses only the standard library.

### Basic usage (CSV only)

```bash
python reformat.py --csv source.csv --section-code HBA
```

Writes `output/reformatted.csv`.

## With image renaming

```bash
python reformat.py --csv source.csv --section-code HBA --zip screenshots.zip
```

Writes `output/reformatted.csv` and extracts renamed images into `output/images/` (e.g. `Defect-001.PNG`, `Defect-002.PNG`, ...). Matching is done by the original `Screenshot Name` value in the source CSV, not by file order, so the zip can contain files in any order.

At the end it prints:
- any `Screenshot Name` from the CSV that had no matching file in the zip
- any file in the zip that wasn't referenced by any CSV row

Neither of these stops the run — check them manually afterward.

## All options

| Flag | Required | Default | Description |
|---|---|---|---|
| `--csv` | yes | — | Path to the source (unformatted) CSV |
| `--section-code` | yes | — | Value to fill into every row's `Section_Code` column |
| `--start-number` | no | `1` | Starting sequence number for filenames |
| `--zip` | no | — | Path to a zip of screenshots to rename |
| `--output` | no | `output` | Output directory |
| `--rules` | no | `category_rules.json` next to the script | Path to the category rename rules file |
| `--type-rules` | no | `type_rules.json` next to the script | Path to the per-category Defect_Type rename rules file |

## Editing the category rename rules

The first run creates `category_rules.json` next to the script:

```json
{
  "Structural & Access": "Structural",
  "Piping & Valves": "Piping & Process",
  "Electrical & Instrumentation": "Electrical",
  "Safety & Fire Protection": "Fire & Safety",
  "Mechanical Equipment": "Mechanical"
}
```

Add, remove, or edit entries any time — no code changes needed. Any `Primary Description` value not in this file passes through to `Defect_Category` unchanged, so you can spot unmapped categories in the output and add a rule for them.

## Canonical taxonomy and Defect_Type validation

The inspection platform only accepts `Defect_Type` values from a fixed list per `Defect_Category`. That list is the canonical taxonomy, hardcoded in `core.py` as `CANONICAL_TAXONOMY`:

| Defect_Category | Approved Defect_Type values |
|---|---|
| Structural | Missing Bolt, Fireproofing Cracks, Damaged Handrails, Deformation, Corrosion |
| Piping & Process | Rusting, Stains, Damaged Insulation, Vapour Leaks, Misaligned Supports |
| Mechanical | Loose Bolts, Missing Component, Damaged Guards, Abrasion, Misaligned Couplings, Corrosion on Housing, Oil Leaks |
| Electrical | Loose Covers, Damaged Cable Installation, Faded Labels, Moisture Inside Enclosures, Corroded Panels |
| Fire & Safety | Damaged Fire Extinguishers, Broken Anti-Slip Surfaces, Blocked Escape Routes, Missing Safety Signage, Blocked Fire Nozzles |
| Lifting | Damaged Shackle Hooks, Missing SWL Identification, Loose Beam Bolts, Corroded Pad Eyes |
| Coating | Blistering, Paint Failure |

### type_rules.json

`Defect_Type` is normally a straight copy of the source's `Secondary Description`. `type_rules.json` (created next to `category_rules.json` on first run, with defaults) lets you rename raw `Secondary Description` values into canonical `Defect_Type` values, per `Defect_Category` — the same raw text can mean something different in one category than another, so lookups are scoped by category, not global.

```json
{
  "Structural": {
    "Corrosion/ Rust": "Corrosion",
    "Connection Issue": "Missing Bolt"
  },
  "Piping & Process": {
    "Corrosion": "Rusting",
    "Damaged insulation/cladding": "Damaged Insulation"
  }
}
```

Matching is case-insensitive on the raw value, same as `category_rules.json`. If a row's `Secondary Description` isn't found under its (already-renamed) category, `Defect_Type` falls through to the raw `Secondary Description` unchanged, same as before.

### Coating failure category override

One raw value is special-cased ahead of the normal lookups: if a row's `Secondary Description` is `Coating failure` (case-insensitive), both `Defect_Category` and `Defect_Type` are set directly to `Coating` / `Paint Failure`, overriding whatever `category_rules.json` would have produced from `Primary Description`. This is hardcoded as `CATEGORY_OVERRIDES` in `core.py`, since "Coating failure" structurally belongs to a different category than its `Primary Description` implies.

### Defect_Type warnings

After `Defect_Category` and `Defect_Type` are finalized for a row (via the override or the normal rename + type lookup), the tool checks whether the final `Defect_Type` is in `CANONICAL_TAXONOMY` for that row's `Defect_Category`. If not, the row is still written to the output unchanged — nothing is blocked — but it's flagged as a warning:

- **CLI**: printed after the row count, e.g.:
  ```
  Warning: 3 row(s) have a Defect_Type not in the canonical taxonomy for their category:
    - Row 5: category 'Structural', type 'Some New Value'
  ```
- **Web UI**: a warning box in the results area, alongside the missing/unused image warnings, listing each flagged row's number, category, and type.

Use these warnings to spot raw `Secondary Description` values that need a new `type_rules.json` entry.

## Mapping reference

| Target column | Source | Rule |
|---|---|---|
| `Section_Code` | — | `--section-code` value, same for every row |
| `Timestamp` | `Time Stamp` | Leading zero stripped from minutes (`00:06` → `0:06`) |
| `Scene_Filename` | `Timestamp` (fixed) | Minutes and seconds joined with `-` (leading zeros stripped from both), plus `.jpg` (e.g. `0:06` → `0-6.jpg`) |
| `Defect_Photo` | — | Sequential `Defect-XXX.PNG` |
| `Defect_Category` | `Primary Description` | Renamed via `category_rules.json`, else passed through (overridden entirely for `Coating failure`, see below) |
| `Defect_Type` | `Secondary Description` | Renamed via `type_rules.json` (scoped per `Defect_Category`), else passed through; validated against `CANONICAL_TAXONOMY` afterward (see below) |
| `Severity` | `Colour` | green `#00ff00` = Low, yellow `#ffff00` = Medium, orange `#ffa500` = High, anything else passed through |
| `Risk_Factor` | `Risk Index` | `1` = Low, `5` = Medium, `9` = High, anything else passed through as-is |
| `Yaw` / `Pitch` | — | Always blank |
| `Remarks` | `Notes` | Direct copy |
| `Defect Number`, `DROPS` | — | Dropped |
