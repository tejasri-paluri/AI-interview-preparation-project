# app.py
from flask import Flask, request, render_template, jsonify, session, redirect, url_for
import os, uuid, json
from nlp_engine import extract_text_from_pdf, extract_text_from_docx, simple_skill_extraction, generate_questions, evaluate_answer, choose_followup

from werkzeug.utils import secure_filename

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.secret_key = "replace_this_with_something_secure"
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# In-memory sessions (replace with DB for production)
SESSIONS = {}

@app.route("/")
def index():
    return render_template("index.html")  # we'll supply the template next

@app.route("/start_session", methods=["POST"])
def start_session():
    # Expected form fields: difficulty (beg/mid/adv/any), per_q_time (seconds), session_time (seconds)
    difficulty = request.form.get("difficulty", "mid")
    per_q_time = int(request.form.get("per_q_time", 90))
    session_time = int(request.form.get("session_time", 1800))  # 30 min default
    role = request.form.get("role", "Software Engineer")

    # handle resume file
    resume_text = ""
    f = request.files.get("resume")
    if f:
        filename = secure_filename(f.filename)
        path = os.path.join(app.config['UPLOAD_FOLDER'], str(uuid.uuid4()) + "_" + filename)
        f.save(path)
        if filename.lower().endswith(".pdf"):
            resume_text = extract_text_from_pdf(path)
        elif filename.lower().endswith(".docx") or filename.lower().endswith(".doc"):
            resume_text = extract_text_from_docx(path)
        else:
            resume_text = f.read().decode(errors="ignore")

    # skill extraction
    skills = simple_skill_extraction(resume_text)
    # generate questions based on skills
    questions = generate_questions(skills, total=20, difficulty=difficulty)  # 20 question bank for session
    sess_id = str(uuid.uuid4())
    SESSIONS[sess_id] = {
        "id": sess_id,
        "skills": skills,
        "questions": questions,
        "current": 0,
        "answers": [],
        "per_q_time": per_q_time,
        "session_time": session_time
    }
    return jsonify({"session_id": sess_id, "skills": skills, "questions_count": len(questions)})

@app.route("/next_question/<session_id>", methods=["GET"])
def next_question(session_id):
    s = SESSIONS.get(session_id)
    if not s:
        return jsonify({"error":"invalid session"}), 404
    idx = s["current"]
    if idx >= len(s["questions"]):
        return jsonify({"done": True})
    q = s["questions"][idx]
    return jsonify({"question_index": idx, "question": q["q"], "skill": q.get("skill"), "keywords": q.get("keywords")})

@app.route("/submit_answer/<session_id>", methods=["POST"])
def submit_answer(session_id):
    s = SESSIONS.get(session_id)
    if not s:
        return jsonify({"error":"session not found"}), 404
    data = request.json
    idx = s["current"]
    qobj = s["questions"][idx]
    answer_text = data.get("answer", "")
    evalr = evaluate_answer(answer_text, qobj)
    follow = choose_followup(answer_text)
    # store
    s["answers"].append({
        "index": idx,
        "question": qobj["q"],
        "answer": answer_text,
        "eval": evalr,
        "followup": follow
    })
    s["current"] += 1
    # if follow-up exists, return it (app should display and allow answer)
    return jsonify({"eval": evalr, "followup": follow, "next_index": s["current"], "done": s["current"] >= len(s["questions"])})

@app.route("/final_report/<session_id>", methods=["GET"])
def final_report(session_id):
    s = SESSIONS.get(session_id)
    if not s:
        return jsonify({"error":"session not found"}), 404
    # aggregate simple stats
    total = len(s["answers"])
    avg = 0
    if total>0:
        avg = sum(a["eval"]["overall_score"] for a in s["answers"]) // total
    return jsonify({
        "skills": s["skills"],
        "total_questions": len(s["questions"]),
        "answered": total,
        "average_score": avg,
        "answers": s["answers"]
    })

if __name__ == "__main__":
    app.run(debug=True)
