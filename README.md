# Course Copilot

A study assistant for the **AI Applications Development** bootcamp (DigiPen Singapore, Dec 2026).
Ask questions about the course and get answers grounded in the course slides and lab notes.

## Status

| Step | What | Status |
|------|------|--------|
| 1 | Gradio chat UI + Groq LLM | Done |
| 2 | RAG over `docs/` with slide citations, study memory | Planned |
| 3 | Quiz and "weak topics" tools, exposed via MCP | Planned |
| 4 | Evaluations, demo script | Planned |

## Run it

```bash
python -m venv venv
# Windows: venv\Scripts\activate    macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env    # macOS/Linux: cp .env.example .env
# put your Groq key in .env
python app.py
```

Then open the local URL Gradio prints (usually http://127.0.0.1:7860).

## Knowledge base

`docs/` holds the course material the app will search in step 2: the syllabus, the Day 1 and Day 5 slides,
and the Day 1, 3 and 4 lab notebooks converted to Markdown. Drop more slide PDFs in there as they are released.

## Responsible AI notes

- API keys live in `.env`, which is git-ignored.
- Only course material is used as the knowledge base; no personal data.
- The assistant is told to say when it is unsure rather than guess.
