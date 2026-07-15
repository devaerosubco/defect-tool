#!/usr/bin/env python3
"""
Defect CSV reformatter (CLI).

Converts a raw annotation-export CSV into the standardized inspection
schema, and optionally renames matching screenshots from a zip.

Usage:
    python reformat.py --csv source.csv --section-code HBA
    python reformat.py --csv source.csv --section-code HBA --zip screenshots.zip --output out/
"""

import argparse
import sys
from pathlib import Path

import core


def main():
    parser = argparse.ArgumentParser(description="Reformat a raw annotation CSV into the standardized inspection schema.")
    parser.add_argument("--csv", required=True, help="Path to the source (unformatted) CSV")
    parser.add_argument("--section-code", required=True, help="Section code to apply to every row (e.g. HBA)")
    parser.add_argument("--start-number", type=int, default=1, help="Starting sequence number (default 1)")
    parser.add_argument("--zip", help="Path to a zip of screenshots referenced by the source CSV's Screenshot Name column")
    parser.add_argument("--output", default="output", help="Output directory (default ./output)")
    parser.add_argument("--rules", default=str(core.DEFAULT_RULES_FILE), help="Path to the category rename rules JSON file")
    parser.add_argument("--type-rules", default=str(core.DEFAULT_TYPE_RULES_FILE), help="Path to the per-category Defect_Type rename rules JSON file")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"Error: CSV not found at {csv_path}", file=sys.stderr)
        sys.exit(1)

    rules_path = Path(args.rules)
    rules_existed = rules_path.exists()
    rules = core.load_rules(rules_path)
    if not rules_existed:
        print(f"Created default category rules at {rules_path}")

    type_rules_path = Path(args.type_rules)
    type_rules_existed = type_rules_path.exists()
    type_rules = core.load_type_rules(type_rules_path)
    if not type_rules_existed:
        print(f"Created default type rules at {type_rules_path}")

    with open(csv_path, "r", encoding="utf-8-sig") as f:
        csv_text = f.read()
    rows = core.parse_csv_text(csv_text)

    try:
        output_rows, photo_map, type_warnings = core.reformat_rows(rows, args.section_code, args.start_number, rules, type_rules)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    out_csv_path = output_dir / "reformatted.csv"
    with open(out_csv_path, "w", encoding="utf-8", newline="") as f:
        f.write(core.rows_to_csv_string(output_rows))
    print(f"Wrote {len(output_rows)} rows to {out_csv_path}")

    if type_warnings:
        print(f"\nWarning: {len(type_warnings)} row(s) have a Defect_Type not in the canonical taxonomy for their category:")
        for w in type_warnings:
            print(f"  - Row {w['row']}: category '{w['category']}', type '{w['type']}'")

    if args.zip:
        zip_path = Path(args.zip)
        if not zip_path.exists():
            print(f"Error: zip not found at {zip_path}", file=sys.stderr)
            sys.exit(1)
        with open(zip_path, "rb") as f:
            zip_bytes = f.read()
        renamed, matched, missing, unused, fuzzy_matched = core.rename_images_from_zip_bytes(zip_bytes, photo_map)

        images_out_dir = output_dir / "images"
        images_out_dir.mkdir(parents=True, exist_ok=True)
        for name, data in renamed.items():
            with open(images_out_dir / name, "wb") as out_f:
                out_f.write(data)

        print(f"Renamed {matched} images into {images_out_dir}")
        if fuzzy_matched:
            print(f"\n{len(fuzzy_matched)} image(s) matched by annotation ID (trailing timestamp differed from the CSV):")
            for original, matched_to in fuzzy_matched:
                print(f"  - {original} -> matched zip file {matched_to}")
        if missing:
            print(f"\nWarning: {len(missing)} Screenshot Name value(s) from the CSV were not found in the zip:")
            for name in missing:
                print(f"  - {name}")
        if unused:
            print(f"\nWarning: {len(unused)} image(s) in the zip were not referenced by any CSV row:")
            for name in unused:
                print(f"  - {name}")

    print("\nDone.")


if __name__ == "__main__":
    main()
