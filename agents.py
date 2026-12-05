import os, json, re, requests
from collections import Counter
from rag import retrieve_context

SYSTEM = """You are an educational content generation team. Use ONLY the supplied course material/context.
Do not invent facts, definitions, formulas, dates, or answers. If evidence is missing, mark it UNSUPPORTED.
Return valid JSON only with keys: title, summary, notes (array of objects with heading and points array),
quiz (array of objects with question, options array of 4 strings, answer, explanation, evidence, supported boolean),
unsupported_items (array of strings), reviewer_summary.
Create 5-8 useful MCQs. Each answer and explanation must be grounded in the provided material.
Keep language clear and student-friendly."""

STOPWORDS = set('about above after again against all also am an and any are as at be because been before being below between both but by can could did do does doing down during each few for from further had has have having he her here hers herself him himself his how i if in into is it its itself just me more most my myself no nor not of off on once only or other our ours ourselves out over own same she should so some such than that the their theirs them themselves then there these they this those through to too under until up very was we were what when where which while who whom why will with would you your yours'.split())

def call_llm(prompt):
    """Optional OpenAI-compatible API path. The project works without it."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    response = requests.post(url, headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": model, "temperature": 0.2, "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}, timeout=90)
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip())
    return json.loads(content)

def _sentences(material):
    return [re.sub(r'\s+', ' ', s).strip(' -\t') for s in re.split(r'(?<=[.!?])\s+|\n+', material) if len(s.split()) >= 7]

def _keywords(sentence):
    words = re.findall(r"[A-Za-z][A-Za-z0-9-]{4,}", sentence)
    return [w for w in words if w.lower() not in STOPWORDS and not w.isupper()]

def offline_quiz(material, limit=8):
    """Create source-based cloze MCQs without a model or network connection.
    Distractors are terms found elsewhere in the same uploaded material.
    These are practice questions and must still be checked by the teacher.
    """
    sentences = _sentences(material)
    term_counts = Counter(w.lower() for s in sentences for w in _keywords(s))
    all_terms = []
    seen = set()
    for s in sentences:
        for w in _keywords(s):
            if w.lower() not in seen:
                seen.add(w.lower()); all_terms.append(w)
    quiz = []
    used_answers = set()
    for sentence in sentences:
        candidates = [w for w in _keywords(sentence) if w.lower() not in used_answers]
        if not candidates:
            continue
        # Prefer a distinctive term, while preserving the exact source wording.
        answer = max(candidates, key=lambda w: (term_counts[w.lower()] == 1, len(w)))
        distractors = []
        for term in sorted(all_terms, key=lambda w: (term_counts[w.lower()] == 1, len(w)), reverse=True):
            if term.lower() != answer.lower() and term.lower() not in sentence.lower() and term.lower() not in [d.lower() for d in distractors]:
                distractors.append(term)
            if len(distractors) == 3: break
        if len(distractors) < 3:
            for term in all_terms:
                if term.lower() != answer.lower() and term.lower() not in [d.lower() for d in distractors]:
                    distractors.append(term)
                if len(distractors) == 3: break
        if len(distractors) < 3:
            continue
        question_text = re.sub(re.escape(answer), '________', sentence, count=1, flags=re.IGNORECASE)
        quiz.append({
            "question": f"Complete the statement: {question_text}",
            "options": [answer] + distractors[:3],
            "answer": answer,
            "explanation": f"The uploaded material states: {sentence}",
            "evidence": sentence,
            "supported": True
        })
        used_answers.add(answer.lower())
        if len(quiz) >= limit: break
    # If the source is short or repetitive, don't invent questions to reach the target.
    return quiz

def fallback_pack(material):
    sentences = _sentences(material)
    points = sentences[:10] or [material[:500]]
    quiz = offline_quiz(material)
    return {
        "title": "Study Pack",
        "summary": "Study notes and practice questions generated offline from the uploaded material. No API key or internet-based AI service is required.",
        "notes": [{"heading": "Key points extracted from the material", "points": points}],
        "quiz": quiz,
        "unsupported_items": [] if quiz else ["The source did not contain enough distinct statements and terms to build reliable multiple-choice questions. Try a longer or more detailed lecture note."],
        "reviewer_summary": "Offline source-based question generation. Distractor options are selected from terms in the same material. Teacher review is required before approval."
    }

def generate_learning_pack(material, retrieved_chunks):
    context = "\n\n--- Retrieved course excerpts ---\n".join(retrieved_chunks)
    prompt = f"""Create study notes and a multiple-choice quiz.
FULL SOURCE MATERIAL:\n{material[:18000]}\n\nRETRIEVED RAG CONTEXT:\n{context[:10000]}\n
For every quiz item, include a short evidence quote or section clue from the source.
If you cannot support a question or answer from the source, set supported=false and include it in unsupported_items."""
    pack = call_llm(prompt)
    if pack is None:
        pack = fallback_pack(material)

    # Independent specialist verification via A2A HTTP service.
    specialist_url = os.getenv("SPECIALIST_URL", "http://127.0.0.1:8001/verify")
    try:
        response = requests.post(specialist_url, json={"quiz": pack.get("quiz", []), "context": context}, timeout=12)
        if response.ok:
            verdict = response.json()
            pack["specialist_review"] = verdict
            bad_ids = set(verdict.get("unsupported_indexes", []))
            for idx, item in enumerate(pack.get("quiz", [])):
                if idx in bad_ids:
                    item["supported"] = False
                    item["review_flag"] = "A2A specialist could not find supporting evidence"
                    pack.setdefault("unsupported_items", []).append(item.get("question", f"Question {idx+1}"))
    except requests.RequestException:
        pack["specialist_review"] = {"status": "unavailable", "message": "Specialist A2A service was not reachable; teacher review is still required."}

    original = pack.get("quiz", [])
    pack["quiz"] = [q for q in original if q.get("supported", True) is True]
    pack["removed_unsupported_count"] = len(original) - len(pack["quiz"])
    pack["reviewer_summary"] = pack.get("reviewer_summary", "") + f" Accuracy review removed {pack['removed_unsupported_count']} unsupported question(s)."
    return pack
