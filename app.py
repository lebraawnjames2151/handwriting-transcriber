"""Local web app: paste, drag, or pick images/PDFs of handwritten notes and save transcriptions."""

from __future__ import annotations

import mimetypes
import webbrowser

from flask import Flask, abort, jsonify, render_template, request, send_from_directory

import engines
import transcriber

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 30 * 1024 * 1024


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/engines")
def list_engines():
    return jsonify(engines=engines.engine_status(), default=engines.default_engine())


@app.post("/transcribe")
def transcribe():
    files = []
    for u in request.files.getlist("files"):
        data = u.read()
        if not data:
            continue
        media_type = u.mimetype or mimetypes.guess_type(u.filename or "")[0] or "application/octet-stream"
        files.append(engines.InputFile(filename=u.filename or "pasted-image.png", data=data, media_type=media_type))
    if not files:
        return jsonify(error="No files received."), 400
    try:
        result = transcriber.transcribe(files, title=request.form.get("title", "").strip(),
                                        engine=request.form.get("engine") or None)
    except Exception as e:  # unreadable image, engine not installed, API error
        app.logger.exception("Transcription failed")
        return jsonify(error=f"{type(e).__name__}: {e}"), 400
    return jsonify(text=result.text, filename=result.path.name, engine=result.engine)


@app.get("/transcripts")
def list_transcripts():
    d = transcriber.OUTPUT_DIR
    return jsonify(files=sorted((p.name for p in d.glob("*.md")), reverse=True) if d.exists() else [])


@app.get("/transcripts/<name>")
def get_transcript(name: str):
    if not name.endswith(".md"):
        abort(404)
    return send_from_directory(transcriber.OUTPUT_DIR, name, mimetype="text/plain; charset=utf-8",
                               as_attachment=request.args.get("download") == "1")


@app.post("/transcripts/<name>")
def save_edits(name: str):
    try:
        transcriber.update_body(name, request.get_json(force=True).get("text", ""))
    except FileNotFoundError:
        abort(404)
    return jsonify(ok=True)


@app.get("/search")
def search():
    return jsonify(results=transcriber.search(request.args.get("q", "")))


@app.errorhandler(413)
def too_large(_):
    return jsonify(error="Upload too large (30 MB max per batch). Split it into smaller batches."), 413


if __name__ == "__main__":
    url = "http://127.0.0.1:5000"
    print(f"Open {url} in your browser. Press Ctrl+C to stop.")
    webbrowser.open(url)
    app.run(host="127.0.0.1", port=5000, debug=False)
