# Course Copilot

A study assistant for the **AI Applications Development** bootcamp (DigiPen Singapore, Dec 2026).
Ask questions about the course and get answers grounded in the course slides and lab notes.

## Status

| Step | What | Status |
|------|------|--------|
| 1 | Gradio chat UI + Groq LLM | Done |
| 2 | RAG over `docs/` with source citations, study log | Done |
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

## How it works

```
question ──► retriever (BM25 over docs/) ──► top 5 excerpts, numbered [1]..[5]
                                                  │
                              system prompt + recent chat + excerpts
                                                  ▼
                                          Groq LLM answers, citing [n]
                                                  ▼
                       app lists the cited sources and saves the question to study_log.db
```

- `copilot/ingest.py` splits PDFs into one chunk per page and Markdown into heading sections, so every
  answer can point to e.g. `Day5_Integrated_AI_Local_AI.pdf (p.15)`.
- `copilot/retriever.py` uses BM25 keyword search by default (offline, no model download). Set
  `RETRIEVER=embeddings` in `.env` to use sentence-transformers semantic search instead.
- If the excerpts don't contain the answer, the model must say *"I couldn't find this in the course
  material."* and label anything else as general knowledge.
- `copilot/memory.py` keeps a SQLite study log, shown in the **Study history** tab.

## Knowledge base

`docs/` holds the course material the app will search in step 2: the syllabus, the Day 1 and Day 5 slides,
and the Day 1, 3 and 4 lab notebooks converted to Markdown. Drop more slide PDFs in there as they are released.

## Responsible AI notes

- API keys live in `.env`, which is git-ignored.
- Only course material is used as the knowledge base; no personal data.
- The assistant is told to say when it is unsure rather than guess.
