# StudyGen AI — Offline Quiz Generator

StudyGen AI turns uploaded PDF, DOCX, or TXT lecture material (or pasted text) into study notes and multiple-choice practice questions. The offline generator does not require Ollama, an OpenAI API key, API credits, or internet access for generation.

## Features
- Extracts text from PDF, DOCX, and TXT files
- Builds text chunks and retrieves relevant excerpts using TF-IDF (RAG-style retrieval)
- Produces an outline and source-based cloze MCQs using terms and statements from the supplied material
- Includes evidence text and an accuracy-screening specialist service
- Keeps teacher approval before a pack is finalized
- Optional OpenAI-compatible API support remains available if configured, but is not required

## Windows setup
Open PowerShell in this folder and run:

```powershell
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run the project
Open two terminals in this folder.

Terminal 1 — specialist service:
```powershell
.\venv\Scripts\python.exe -m uvicorn specialist_agent:app --host 127.0.0.1 --port 8001
```

Terminal 2 — Flask website:
```powershell
.\venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:5000 in your browser. Upload a PDF/DOCX/TXT file or paste lecture text, then click **Generate study notes & quiz**.

## Offline question-generation note
Without an API, the program creates practice MCQs by hiding a key term in a sentence from the source material. Distractors are selected from other terms in that same material. This is a lightweight extractive method, not a generative language model; question quality depends on the uploaded notes. It may produce fewer than eight questions if the material is short or does not contain enough distinct terms. Always check the answers and explanations.

## n8n (optional)
Import `n8n/studygen_workflow.json` into n8n if you want to demonstrate workflow triggering and teacher approval storage. The Flask app works without n8n.
