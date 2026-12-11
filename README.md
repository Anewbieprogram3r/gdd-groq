# LoreKeeper

> Every studio has a GDD nobody reads. LoreKeeper reads it for you, and tells you when the team drifts from it.

An AI design partner for a **game design document (GDD)**. Ask questions about your game's story, mechanics,
levels, UI or audio and get answers grounded in the GDD, with a citation to the exact section.

The included example is the GDD for **Bloody Good Curry**, a top-down 2D wave-clear action game
(GAM200, team SofaSpuds).

## Status

| Step | What | Status |
|------|------|--------|
| 1 | Gradio chat UI + Groq LLM | Done |
| 2 | RAG over `docs/` with section citations, question log | Done |
| 3a | **Check an idea**: flags contradictions with the GDD, with citations | Done |
| 3b | Quest/item drafter, whole-GDD audit agent, MCP server | Planned |
| 4 | Evaluations (known-answer questions, planted contradictions), demo script | Planned |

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
                   app lists the cited GDD sections and saves the question to study_log.db
```

- `lorekeeper/ingest.py` splits Markdown by heading, so citations read like
  `Levels > Level 04 Master Bedroom > Nancie`. PDFs are split per page.
- `lorekeeper/retriever.py` uses BM25 keyword search by default (offline, no model download). Set
  `RETRIEVER=embeddings` in `.env` to use sentence-transformers semantic search instead.
- If the excerpts don't contain the answer, the model must say *"I couldn't find this in the design
  document."* and label anything else as a suggestion, so it never passes off invented design as canon.
- `lorekeeper/checker.py` powers the **Check an idea** tab. It retrieves the related GDD sections, asks the
  model for a JSON verdict (`consistent` / `conflicts` / `unclear`), and drops any conflict that doesn't
  cite a real excerpt, so the model can't invent a contradiction without evidence. Things the GDD simply
  doesn't mention are listed separately as *new elements*, not conflicts.
- `lorekeeper/memory.py` keeps a SQLite log of questions, shown in the **Question log** tab.

## Use your own GDD

Put `.md`, `.txt` or `.pdf` files in `docs/` and restart. Markdown with `#` headings gives the best citations.

## Responsible AI notes

- API keys live in `.env`, which is git-ignored.
- The example GDD had its cover page (team member names) removed before being added here.
  Art pages are images, so their content isn't searchable.
- The assistant is told to say when something isn't in the GDD rather than guess.
