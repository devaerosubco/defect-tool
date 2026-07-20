"""
Shared transformation logic for the defect CSV reformatter.
Used by both reformat.py (CLI) and app.py (web UI).
"""

import csv
import io
import json
import re
import zipfile
from pathlib import Path

ANNOTATION_ID_RE = re.compile(r"(ann-\d+-[a-zA-Z0-9]+)")


def extract_annotation_id(filename: str):
    """Pulls the stable 'ann-<epoch>-<slug>' portion out of an annotation
    screenshot filename, ignoring the trailing timestamp suffix which can
    differ between CSV export and zip export for the same screenshot."""
    match = ANNOTATION_ID_RE.search(filename or "")
    return match.group(1) if match else None

DEFAULT_RULES_FILE = Path(__file__).parent / "category_rules.json"

DEFAULT_RULES = {
    "Structural & Access": "Structural",
    "Piping & Valves": "Piping & Process",
    "Electrical & Instrumentation": "Electrical",
    "Safety & Fire Protection": "Fire & Safety",
    "Mechanical Equipment": "Mechanical",
    "Lifting Equipment": "Lifting",
}

DEFAULT_TYPE_RULES_FILE = Path(__file__).parent / "type_rules.json"

DEFAULT_TYPE_RULES = {
    "Structural": {
        "Corrosion/ Rust": "Corrosion",
        "Connection Issue": "Missing Bolt",
        "Deformation/ Deflection": "Deformation",
        "Mechanical Damage": "Deformation"
    },
    "Piping & Process": {
        "Corrosion": "Rusting",
        "Damaged insulation/cladding": "Damaged Insulation",
        "Leaks/ Stains": "Stains",
        "Connection Issues": "Misaligned Supports"
    },
    "Electrical": {
        "Rust or damaged enclosures/fixtures": "Corroded Panels",
        "Faded or missing labels/warnings": "Faded Labels",
        "Loose or missing panel covers": "Loose Covers",
        "Cracked or exposed cable insulation": "Damaged Cable Installation"
    },
    "Fire & Safety": {
        "Faded or missing safety signage": "Missing Safety Signage",
        "Obstructions": "Blocked Escape Routes",
        "Broken or missing non-slip surfaces": "Broken Anti-Slip Surfaces",
        "Damaged fire extinguishers/cabinets": "Damaged Fire Extinguishers",
        "Falling Object": "Blocked Escape Routes"
    },
    "Mechanical": {
        "Corrosion/ Rust": "Corrosion on Housing",
        "Leaks": "Oil Leaks"
    },
    "Lifting": {
        "Rust/ Corrosion": "Corroded Pad Eyes"
    }
}

CANONICAL_TAXONOMY = {
    "Structural": ["Missing Bolt", "Fireproofing Cracks", "Damaged Handrails", "Deformation", "Corrosion"],
    "Piping & Process": ["Rusting", "Stains", "Damaged Insulation", "Vapour Leaks", "Misaligned Supports"],
    "Mechanical": ["Loose Bolts", "Missing Component", "Damaged Guards", "Abrasion", "Misaligned Couplings", "Corrosion on Housing", "Oil Leaks"],
    "Electrical": ["Loose Covers", "Damaged Cable Installation", "Faded Labels", "Moisture Inside Enclosures", "Corroded Panels"],
    "Fire & Safety": ["Damaged Fire Extinguishers", "Broken Anti-Slip Surfaces", "Blocked Escape Routes", "Missing Safety Signage", "Blocked Fire Nozzles"],
    "Lifting": ["Damaged Shackle Hooks", "Missing SWL Identification", "Loose Beam Bolts", "Corroded Pad Eyes"],
    "Coating": ["Blistering", "Paint Failure"],
}

CATEGORY_OVERRIDES = {
    "Coating failure": {"category": "Coating", "type": "Paint Failure"}
}

RESULT_HEADER = [
    "Section_Code", "Timestamp", "Scene_Filename", "Defect_Type",
    "Defect_Category", "Severity", "Risk_Factor", "Yaw", "Pitch",
    "Defect_Photo", "Remarks",
]

SEVERITY_MAP = {
    "#00ff00": "Low",
    "#ffff00": "Medium",
    "#ffa500": "High",
}

RISK_MAP = {
    "1": "Low",
    "5": "Medium",
    "9": "High",
}


def load_rules(rules_path: Path = DEFAULT_RULES_FILE) -> dict:
    if rules_path.exists():
        with open(rules_path, "r", encoding="utf-8") as f:
            return json.load(f)
    with open(rules_path, "w", encoding="utf-8") as f:
        json.dump(DEFAULT_RULES, f, indent=2)
    return dict(DEFAULT_RULES)


def save_rules(rules: dict, rules_path: Path = DEFAULT_RULES_FILE):
    with open(rules_path, "w", encoding="utf-8") as f:
        json.dump(rules, f, indent=2)


def load_type_rules(rules_path: Path = DEFAULT_TYPE_RULES_FILE) -> dict:
    if rules_path.exists():
        with open(rules_path, "r", encoding="utf-8") as f:
            return json.load(f)
    with open(rules_path, "w", encoding="utf-8") as f:
        json.dump(DEFAULT_TYPE_RULES, f, indent=2)
    return dict(DEFAULT_TYPE_RULES)


def save_type_rules(rules: dict, rules_path: Path = DEFAULT_TYPE_RULES_FILE):
    with open(rules_path, "w", encoding="utf-8") as f:
        json.dump(rules, f, indent=2)


def map_category(primary: str, rules: dict) -> str:
    trimmed = (primary or "").strip()
    for source, target in rules.items():
        if source.strip().lower() == trimmed.lower() and target.strip():
            return target.strip()
    return primary


def map_type(secondary: str, category: str, type_rules: dict) -> str:
    trimmed = (secondary or "").strip()
    category_rules = type_rules.get(category, {})
    for source, target in category_rules.items():
        if source.strip().lower() == trimmed.lower() and target.strip():
            return target.strip()
    return secondary


def map_severity(colour: str) -> str:
    c = (colour or "").strip().lower()
    return SEVERITY_MAP.get(c, colour)


def map_risk(risk_index: str) -> str:
    v = (risk_index or "").strip()
    return RISK_MAP.get(v, v)


def fix_timestamp(ts: str) -> str:
    ts = (ts or "").strip()
    parts = ts.split(":")
    if len(parts) != 2:
        return ts
    try:
        mins = int(parts[0])
    except ValueError:
        return ts
    return f"{mins}:{parts[1]}"


def pad(num: int, width: int) -> str:
    return str(num).zfill(width)


def timestamp_to_scene_filename(fixed_ts: str) -> str:
    """Builds Scene_Filename from an already fix_timestamp()'d value, e.g.
    '0:06' -> '0-6.jpg'. Leading zeros are stripped from both the minutes
    and seconds parts; malformed timestamps fall back to a literal
    ':' -> '-' swap."""
    parts = fixed_ts.split(":")
    if len(parts) == 2:
        try:
            mins, secs = int(parts[0]), int(parts[1])
            return f"{mins}-{secs}.jpg"
        except ValueError:
            pass
    return f"{fixed_ts.replace(':', '-')}.jpg"


def parse_csv_text(csv_text: str) -> list:
    return list(csv.DictReader(io.StringIO(csv_text)))


def reformat_rows(rows: list, section_code: str, start_number: int, rules: dict, type_rules: dict = None):
    """Returns (output_rows, photo_map, type_warnings) where photo_map maps
    original Screenshot Name -> new Defect_Photo filename, and type_warnings
    is a list of {"row": i, "category": ..., "type": ...} dicts for rows
    whose final Defect_Type isn't in CANONICAL_TAXONOMY for their category."""
    if not rows:
        raise ValueError("Source CSV has no data rows.")

    if type_rules is None:
        type_rules = {}

    pad_width = max(3, len(str(start_number + len(rows) - 1)))
    output_rows = []
    photo_map = {}
    type_warnings = []

    for i, row in enumerate(rows):
        seq = pad(start_number + i, pad_width)
        defect_photo = f"Defect-{seq}.PNG"

        timestamp = fix_timestamp(row.get("Time Stamp"))
        scene_filename = timestamp_to_scene_filename(timestamp)

        original_screenshot = (row.get("Screenshot Name") or "").strip()
        if original_screenshot:
            photo_map[original_screenshot] = defect_photo

        secondary = row.get("Secondary Description") or ""
        secondary_trimmed = secondary.strip().lower()
        override = next(
            (v for k, v in CATEGORY_OVERRIDES.items() if k.strip().lower() == secondary_trimmed),
            None,
        )
        if override:
            defect_category = override["category"]
            defect_type = override["type"]
        else:
            defect_category = map_category(row.get("Primary Description") or "", rules)
            defect_type = map_type(secondary, defect_category, type_rules)

        if defect_type not in CANONICAL_TAXONOMY.get(defect_category, []):
            type_warnings.append({
                "row": i + 1,
                "category": defect_category,
                "type": defect_type,
            })

        output_rows.append([
            section_code,
            timestamp,
            scene_filename,
            defect_type,
            defect_category,
            map_severity(row.get("Colour")),
            map_risk(row.get("Risk Index")),
            "",
            "",
            defect_photo,
            row.get("Notes") or "",
        ])

    return output_rows, photo_map, type_warnings


def rows_to_csv_string(output_rows: list) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(RESULT_HEADER)
    writer.writerows(output_rows)
    return buf.getvalue()


def rename_images_from_zip_bytes(zip_bytes: bytes, photo_map: dict):
    """Returns (renamed: dict[new_name -> bytes], matched, missing, unused, fuzzy_matched).

    Matching happens in two passes:
    1. Exact filename match (case-insensitive).
    2. For anything still unmatched, match on the stable 'ann-<epoch>-<slug>'
       portion of the filename, ignoring the trailing timestamp suffix which
       can differ between the CSV export and the zip export for the same
       screenshot. Only used when it resolves to exactly one candidate.
    """
    renamed = {}
    missing = []
    unused = []
    fuzzy_matched = []

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        names_in_zip = {}
        for entry in zf.namelist():
            base = Path(entry).name
            if not base or entry.endswith("/"):
                continue
            names_in_zip[base.lower()] = entry

        used_entries = set()
        unmatched_after_exact = []

        for original_name, new_name in photo_map.items():
            key = original_name.lower()
            if key in names_in_zip:
                entry = names_in_zip[key]
                renamed[new_name] = zf.read(entry)
                used_entries.add(entry)
            else:
                unmatched_after_exact.append((original_name, new_name))

        if unmatched_after_exact:
            id_to_entries = {}
            for entry in names_in_zip.values():
                if entry in used_entries:
                    continue
                ann_id = extract_annotation_id(Path(entry).name)
                if ann_id:
                    id_to_entries.setdefault(ann_id, []).append(entry)

            for original_name, new_name in unmatched_after_exact:
                ann_id = extract_annotation_id(original_name)
                candidates = id_to_entries.get(ann_id, []) if ann_id else []
                candidates = [c for c in candidates if c not in used_entries]
                if ann_id and len(candidates) == 1:
                    entry = candidates[0]
                    renamed[new_name] = zf.read(entry)
                    used_entries.add(entry)
                    fuzzy_matched.append((original_name, Path(entry).name))
                else:
                    missing.append(original_name)

        for entry in names_in_zip.values():
            if entry not in used_entries:
                unused.append(entry)

    return renamed, len(renamed), missing, unused, fuzzy_matched


def build_output_zip(csv_text: str, renamed_images: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("reformatted.csv", csv_text)
        for name, data in renamed_images.items():
            zf.writestr(f"images/{name}", data)
    return buf.getvalue()
