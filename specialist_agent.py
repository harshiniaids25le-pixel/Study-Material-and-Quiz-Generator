
"""A small A2A-style specialist service for evidence checking."""
from fastapi import FastAPI
from pydantic import BaseModel
import re

app = FastAPI(title="Course Evidence Specialist Agent", version="1.0.0")

class VerifyRequest(BaseModel):
    quiz: list[dict]
    context: str

@app.get("/health")
def health():
    return {"agent": "Course Evidence Specialist", "status": "ready"}

@app.post("/verify")
def verify(payload: VerifyRequest):
    context_words = set(re.findall(r"[a-zA-Z0-9]+", payload.context.lower()))
    unsupported = []
    checked = []
    for index, question in enumerate(payload.quiz):
        text = " ".join([
            str(question.get("question", "")),
            str(question.get("answer", "")),
            str(question.get("explanation", "")),
            str(question.get("evidence", ""))
        ])
        terms = [w for w in re.findall(r"[a-zA-Z0-9]{4,}", text.lower())]
        overlap = sum(1 for w in terms if w in context_words)
        ratio = overlap / max(len(terms), 1)
        # Conservative lexical evidence check. Final human review remains mandatory.
        supported = ratio >= 0.18 and bool(payload.context.strip())
        if not supported:
            unsupported.append(index)
        checked.append({"index": index, "supported": supported, "term_overlap": round(ratio, 2)})
    return {"agent": "Course Evidence Specialist", "status": "completed",
            "unsupported_indexes": unsupported, "checks": checked,
            "note": "Automated lexical screening; teacher approval is still required."}
