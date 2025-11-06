# nlp_engine.py
import re
import json
from collections import Counter

# A skill-to-questions mapping. You can expand this.
SKILL_QS = {
    "python": [
        {"q":"Explain Python decorators and give an example.","d":"mid","keywords":["decorator","function","wraps","closure"]},
        {"q":"What is the GIL and how does it affect multithreading?","d":"adv","keywords":["GIL","global interpreter lock","multithreading","concurrency"]}
    ],
    "django": [
        {"q":"Explain Django ORM and model migrations.","d":"mid","keywords":["ORM","migration","model","queryset"]},
        {"q":"How does Django handle requests? Describe middleware.","d":"adv","keywords":["middleware","request","response","wsgi"]}
    ],
    "sql": [
        {"q":"Difference between LEFT JOIN and INNER JOIN.","d":"beg","keywords":["left join","inner join","rows","null"]},
        {"q":"How would you optimize a slow query?","d":"mid","keywords":["index","explain","query plan","optimize"]}
    ],
    "system design": [
        {"q":"Design a URL shortener service at high level.","d":"adv","keywords":["hash","database","scalability","CDN","cache"]},
        {"q":"What is load balancing and when to use it?","d":"mid","keywords":["load balancer","round robin","health check"]}
    ],
    "default": [
        {"q":"Tell me about a challenging project you worked on and your role.","d":"beg","keywords":["project","challenge","role","impact","result"]},
        {"q":"What are your strengths and weaknesses?","d":"beg","keywords":["strength","weakness","improve","learn"]}
    ]
}

# filler words for simple detection
FILLERS = ["um", "uh", "uhm", "like", "you know", "so", "actually", "basically"]

def extract_text_from_pdf(path):
    try:
        from PyPDF2 import PdfReader
    except Exception:
        return ""
    text = ""
    try:
        reader = PdfReader(path)
        for p in reader.pages:
            text += p.extract_text() or ""
    except Exception:
        return ""
    return text

def extract_text_from_docx(path):
    try:
        import docx
    except Exception:
        return ""
    try:
        d = docx.Document(path)
        return "\n".join([p.text for p in d.paragraphs])
    except Exception:
        return ""

def simple_skill_extraction(text, top_n=5):
    """
    Very simple keyword-based skill extraction:
    - normalize text, search for skill tokens present in SKILL_QS keys
    - return list of matched skills; fall back to 'default' if none
    """
    if not text:
        return ["default"]
    txt = text.lower()
    found = []
    for skill in SKILL_QS.keys():
        if skill == "default":
            continue
        if re.search(r'\b' + re.escape(skill) + r'\b', txt):
            found.append(skill)
    # also search for common terms (python, sql, django etc.)
    if not found:
        # fallback: look for tokens in SKILL_QS keywords / common words
        for skill in SKILL_QS.keys():
            if skill == "default": continue
            for q in SKILL_QS[skill]:
                for kw in q["keywords"]:
                    if re.search(r'\b' + re.escape(kw) + r'\b', txt):
                        found.append(skill)
                        break
                if skill in found: break
            if len(found) >= top_n: break
    if not found:
        return ["default"]
    # reduce duplicates
    found = list(dict.fromkeys(found))
    return found[:top_n]

import random
def generate_questions(skills, total=12, difficulty="mid"):
    """
    Given skills (list), build a randomized question set.
    - tries to mix difficulties, but filters by requested difficulty level
    difficulty param: "beg", "mid", "adv" or "any"
    """
    pool = []
    for s in skills:
        qs = SKILL_QS.get(s, []) + SKILL_QS.get("default", [])
        for q in qs:
            pool.append({**q, "skill": s})
    # optionally filter difficulty
    if difficulty != "any":
        pool = [q for q in pool if q.get("d") == difficulty or q.get("d") == "mid" or q.get("d") == "beg"]
    random.shuffle(pool)
    # ensure at least something
    if not pool:
        pool = SKILL_QS["default"]
    return pool[:total]

def evaluate_answer(answer_text, question_obj):
    """
    Simple evaluator returns:
    - keyword_matches: list
    - keyword_score: 0-100
    - filler_count
    - length_score
    - suggestions list
    """
    a = (answer_text or "").lower()
    keywords = question_obj.get("keywords", [])
    matches = []
    for k in keywords:
        if re.search(r'\b' + re.escape(k.lower()) + r'\b', a):
            matches.append(k)
    keyword_score = int( (len(matches) / max(1, len(keywords))) * 100 )
    # filler count
    filler_count = 0
    for f in FILLERS:
        filler_count += len(re.findall(r'\b' + re.escape(f) + r'\b', a))
    # length score (too short -> low)
    words = len(re.findall(r'\w+', a))
    if words < 15:
        length_score = 30
    elif words < 40:
        length_score = 60
    else:
        length_score = 90
    # aggregate naive
    overall = int(0.45*keyword_score + 0.25*length_score + 0.30*(100 - min(100, filler_count*10)))
    suggestions = []
    if keyword_score < 50:
        suggestions.append("Include more topic keywords: " + ", ".join(keywords))
    if filler_count > 3:
        suggestions.append("Reduce filler words like 'um', 'like', 'you know'.")
    if words < 15:
        suggestions.append("Answer is short; expand with example or steps.")
    return {
        "keyword_matches": matches,
        "keyword_score": keyword_score,
        "filler_count": filler_count,
        "word_count": words,
        "length_score": length_score,
        "overall_score": overall,
        "suggestions": suggestions
    }

def choose_followup(answer_text):
    """
    Simple heuristic: if the answer mentions a keyword that maps to a followup, return one.
    """
    a = (answer_text or "").lower()
    followups = {
        "design": "Can you expand on trade-offs you considered in that design?",
        "thread": "How would you handle synchronization and race conditions?",
        "index": "What types of indexes would you use and why?",
        "decorator": "Could you show a short code example or explain use-cases?"
    }
    for k, q in followups.items():
        if re.search(r'\b' + re.escape(k) + r'\b', a):
            return q
    return None
