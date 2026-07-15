#!/usr/bin/env python3
"""
Defect CSV reformatter (web UI).

Run with:
    python app.py
Then open http://127.0.0.1:5000 in your browser.
"""

import uuid
from pathlib import Path

from flask import Flask, request, jsonify, send_file, render_template

import core

app = Flask(__name__)

# In-memory store for prepared downloads (single-user local tool, so this is fine).
# token -> zip bytes
RESULTS = {}


@app.route("/")
def index():
    rules = core.load_rules()
    return render_template("index.html", rules=rules)


@app.route("/api/process", methods=["POST"])
def process():
    csv_file = request.files.get("csv_file")
    zip_file = request.files.get("zip_file")
    section_code = request.form.get("section_code", "").strip()
    start_number = request.form.get("start_number", "1").strip()
    rules_json = request.form.get("rules_json", "{}")
    type_rules = core.load_type_rules()

    if not csv_file:
        return jsonify({"error": "No CSV file was uploaded."}), 400

    try:
        start_number = int(start_number) if start_number else 1
    except ValueError:
        return jsonify({"error": "Starting number must be a whole number."}), 400

    import json
    try:
        rules = json.loads(rules_json)
    except json.JSONDecodeError:
        return jsonify({"error": "Category rules were not valid JSON."}), 400

    csv_text = csv_file.read().decode("utf-8-sig")
    rows = core.parse_csv_text(csv_text)

    try:
        output_rows, photo_map, type_warnings = core.reformat_rows(rows, section_code, start_number, rules, type_rules)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    csv_out_text = core.rows_to_csv_string(output_rows)

    renamed_images = {}
    matched = 0
    missing = []
    unused = []

    fuzzy_matched = []
    if zip_file:
        zip_bytes = zip_file.read()
        try:
            renamed_images, matched, missing, unused, fuzzy_matched = core.rename_images_from_zip_bytes(zip_bytes, photo_map)
        except Exception as e:
            return jsonify({"error": f"Could not read the zip file: {e}"}), 400

    output_zip_bytes = core.build_output_zip(csv_out_text, renamed_images)

    token = str(uuid.uuid4())
    RESULTS[token] = output_zip_bytes

    header = core.RESULT_HEADER
    preview = [dict(zip(header, row)) for row in output_rows[:5]]

    return jsonify({
        "token": token,
        "row_count": len(output_rows),
        "preview": preview,
        "header": header,
        "images_matched": matched,
        "images_missing": missing,
        "images_unused": unused,
        "images_fuzzy_matched": [{"original": o, "matched_to": m} for o, m in fuzzy_matched],
        "had_zip": bool(zip_file),
        "type_warnings": type_warnings,
    })


@app.route("/api/download/<token>")
def download(token):
    data = RESULTS.get(token)
    if data is None:
        return "That download has expired. Please process the file again.", 404
    from io import BytesIO
    return send_file(
        BytesIO(data),
        mimetype="application/zip",
        as_attachment=True,
        download_name="reformatted_output.zip",
    )


@app.route("/api/save-rules", methods=["POST"])
def save_rules():
    import json
    try:
        rules = json.loads(request.form.get("rules_json", "{}"))
    except json.JSONDecodeError:
        return jsonify({"error": "Rules were not valid JSON."}), 400
    core.save_rules(rules)
    return jsonify({"ok": True})


if __name__ == "__main__":
    Path(__file__).parent.joinpath("templates").mkdir(exist_ok=True)
    app.run(debug=True, port=5000)
