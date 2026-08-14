from __future__ import annotations

import io
import logging
import tempfile
from pathlib import Path

from flask import Flask, jsonify, request, send_file

from src.redactor import redact_docx

# Configure basic logging
logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
MAX_MB = 20


@app.get("/")
def health():
    return jsonify({"service": "PII Redaction Tool", "status": "ok"})


@app.post("/redact")
def redact():
    upload = request.files.get("file")
    if not upload or not upload.filename.lower().endswith(".docx"):
        return jsonify({"error": "Upload a .docx file using the 'file' field."}), 400

    data = upload.read()
    if len(data) > MAX_MB * 1024 * 1024:
        return jsonify({"error": f"File too large. Maximum is {MAX_MB} MB."}), 413

    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = tmp / "input.docx"
            out = tmp / "redacted.docx"
            report = tmp / "report.json"
            src.write_bytes(data)
            entities = Path("data/known_entities.json")
            if not entities.exists():
                entities = Path("data/known_entities.example.json")
            redact_docx(src, out, entities, report)
            out_bytes = out.read_bytes()

        return send_file(
            io.BytesIO(out_bytes),
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name="redacted_output.docx"
        )
    except Exception as e:
        app.logger.exception("Error processing redact request")
        return jsonify({"error": "An internal error occurred during redaction."}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)

