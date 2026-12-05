
import os, json, uuid, re
from datetime import datetime
from pathlib import Path
import requests
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from werkzeug.utils import secure_filename
from rag import extract_text, build_chunks, retrieve_context
from agents import generate_learning_pack

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
UPLOADS = BASE / "uploads"
DATA.mkdir(exist_ok=True)
UPLOADS.mkdir(exist_ok=True)
DB_FILE = DATA / "approved_outputs.json"
ALLOWED = {"pdf", "txt", "docx"}

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-this-secret-key")

def load_records():
    if DB_FILE.exists():
        try:
            return json.loads(DB_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []

def save_records(records):
    DB_FILE.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")

def create_pack(text, filename="pasted material"):
    chunks = build_chunks(text)
    context = retrieve_context("Create study notes and quiz questions from the uploaded material", chunks, top_k=8)
    pack = generate_learning_pack(text, context)
    pack["source_file"] = filename
    pack["created_at"] = datetime.now().isoformat(timespec="seconds")
    pack["id"] = str(uuid.uuid4())[:8]
    pack["status"] = "PENDING_TEACHER_APPROVAL"
    return pack

@app.route("/")
def index():
    records = load_records()
    return render_template("index.html", records=records)

@app.route("/generate", methods=["POST"])
def generate():
    uploaded = request.files.get("material")
    pasted = request.form.get("material_text", "").strip()
    filename = "pasted material"
    content = ""
    if uploaded and uploaded.filename:
        ext = uploaded.filename.rsplit(".", 1)[-1].lower()
        if ext not in ALLOWED:
            flash("Please upload a PDF, DOCX or TXT file.")
            return redirect(url_for("index"))
        filename = secure_filename(uploaded.filename)
        path = UPLOADS / f"{uuid.uuid4().hex}_{filename}"
        uploaded.save(path)
        try:
            content = extract_text(path)
        except Exception as exc:
            flash(f"Could not read the file: {exc}")
            return redirect(url_for("index"))
    elif pasted:
        content = pasted
    else:
        flash("Upload a course file or paste study material first.")
        return redirect(url_for("index"))

    if len(content.strip()) < 80:
        flash("The material is too short. Please provide at least a few paragraphs.")
        return redirect(url_for("index"))

    try:
        pack = create_pack(content, filename)
        # Notify n8n that a pack is ready for teacher review (optional).
        hook = os.getenv("N8N_GENERATED_WEBHOOK", "").strip()
        if hook:
            try:
                requests.post(hook, json={"event": "pack_generated", "pack": pack}, timeout=8)
            except requests.RequestException:
                pass
        return render_template("result.html", pack=pack)
    except Exception as exc:
        flash(f"Generation failed: {exc}")
        return redirect(url_for("index"))

@app.route("/api/generate", methods=["POST"])
def api_generate():
    body = request.get_json(force=True, silent=True) or {}
    content = body.get("material", "")
    if len(content.strip()) < 80:
        return jsonify({"error": "Material must contain at least 80 characters."}), 400
    pack = create_pack(content, body.get("filename", "n8n submitted material"))
    return jsonify(pack)

@app.route("/api/approve", methods=["POST"])
def api_approve():
    body = request.get_json(force=True, silent=True) or {}
    pack = body.get("pack")
    decision = body.get("decision", "").lower()
    if not isinstance(pack, dict) or decision not in {"approve", "reject"}:
        return jsonify({"error": "Provide pack and decision=approve/reject."}), 400
    records = load_records()
    pack["status"] = "APPROVED" if decision == "approve" else "REJECTED"
    pack["teacher_comment"] = body.get("comment", "")
    pack["reviewed_at"] = datetime.now().isoformat(timespec="seconds")
    records.append(pack)
    save_records(records)
    return jsonify({"message": f"Pack {pack['status'].lower()} and stored.", "status": pack["status"]})

@app.route("/review/<pack_id>/<decision>", methods=["POST"])
def review(pack_id, decision):
    pack = request.get_json(silent=True) or {}
    if decision not in {"approve", "reject"}:
        return jsonify({"error": "Invalid decision"}), 400
    records = load_records()
    pack["id"] = pack_id
    pack["status"] = "APPROVED" if decision == "approve" else "REJECTED"
    pack["teacher_comment"] = request.form.get("comment", "")
    pack["reviewed_at"] = datetime.now().isoformat(timespec="seconds")
    records.append(pack)
    save_records(records)
    return redirect(url_for("index"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=True)
