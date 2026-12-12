# LoreKeeper

An AI assistant for a **game design document (GDD)**. Ask questions about your game's story, mechanics,
levels, UI or audio and get answers grounded in the GDD, with a citation to the exact section.

The included example is the GDD for **Bloody Good Curry**, a top-down 2D wave-clear action game
(GAM200, team SofaSpuds).

## Status

| Step | What | Status |
|------|------|--------|
| 1 | Gradio chat UI, local (Ollama) or cloud (Groq) LLM | Done |
| 2 | RAG over `docs/` with section citations, question log | Done |
| 3 | Upload tab (.pdf, .md, .txt, .docx), searchable immediately; Clear uploads button | Done |
| 4 | Idea workshop: lore check, design review (accept/revise/reject), safe GDD edits | Done |
| 5 | Save answers + JSON / Markdown / Word export of the question log (buttons under the chat) | Done |
| 6 | New GDD: pitch → GDD skeleton (TBD where unknown), save as Markdown or Word | Done |
| 7 | GDD audit agent and LoreKeeper tools (idea check, new GDD) exposed via MCP | Planned |
| 8 | Evaluations (known-answer questions, planted contradictions), demo script | Planned |

## Run it

LoreKeeper can use a **local model with Ollama** (free, offline, the GDD never leaves your machine)
or a **cloud model on Groq** (faster, needs a free API key). Both use the same OpenAI-compatible API,
so switching is a single setting.

### 1. Install

```bash
python -m venv venv
# Windows: venv\Scripts\activate    macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
```

### 2. Pick a provider

**Option A: Ollama (local, default)**

1. Install Ollama from https://ollama.com and start it.
2. Download a model: `ollama pull qwen2.5:3b` (or `qwen2.5:7b` for better answers if your laptop can handle it).

**Option B: Groq (cloud)**

1. Get a free API key at https://console.groq.com/keys.

### 3. Create a `.env` file in the project folder

```
PROVIDER=ollama              # or: groq
GROQ_API_KEY=your-key-here   # only needed when PROVIDER=groq
# MODEL=qwen2.5:7b           # optional: override the default model
# RETRIEVER=bm25             # optional: bm25 (default) or embeddings
```

`.env` is git-ignored, so your key is never committed.

| Setting | Ollama default | Groq default |
|---|---|---|
| Endpoint | `http://localhost:11434/v1` | `https://api.groq.com/openai/v1` |
| Model | `qwen2.5:3b` | `qwen/qwen3.8-27b` |
| Needs a key | No | Yes (`GROQ_API_KEY`) |

### 4. Start it

```bash
python app.py                    # provider from .env (default: ollama)
python app.py --provider groq    # or --provider ollama, overrides .env
```

The first line printed shows which provider and model are in use, e.g.
`Using ollama (qwen2.5:3b). Loaded 39 chunks from docs/ using bm25 retrieval`.
Then open the local URL Gradio prints (usually http://127.0.0.1:7860).

### Troubleshooting

| Problem | Fix |
|---|---|
| Chat shows "Connection error" with Ollama | Ollama isn't running. Open the Ollama app or run `ollama serve`. |
| "model not found" with Ollama | Run `ollama pull qwen2.5:3b` (or the model you set in `MODEL`). |
| `GROQ_API_KEY not found` | Add the key to `.env`, or switch to `PROVIDER=ollama`. |
| `Unknown PROVIDER` | `PROVIDER` must be `ollama` or `groq`. |
| Answers don't cite sources | Small local models follow instructions less reliably. Try `qwen2.5:7b` or Groq. |
| An applied GDD edit was wrong | `git checkout docs/<file>` restores it, then restart the app. |

### Run the tests

```bash
python -m pytest
```

The tests use a fake model, so they run in about a second with no Ollama or Groq needed.

## How it works

```
question ──► retriever (BM25 over docs/) ──► top 8 excerpts, numbered [1]..[8]
                                                  │
                              system prompt + recent chat + excerpts
                                                  ▼
                                          LLM (Ollama or Groq) answers, citing [n]
                                                  ▼
                   app lists the cited GDD sections and saves the question to question_log.db
```

- `lorekeeper/ingest.py` splits Markdown by heading, so citations read like
  `Levels > Level 04 Master Bedroom > Nancie`. PDFs are split per page.
- `lorekeeper/retriever.py` uses BM25 keyword search by default (offline, no model download). Set
  `RETRIEVER=embeddings` in `.env` to use sentence-transformers semantic search instead.
- If the excerpts don't contain the answer, the model must say *"I couldn't find this in the design
  document."* and stop: no general knowledge or guesses, so it never passes off invented design as canon.
- `lorekeeper/question_log.py` keeps a SQLite log of questions and answers, shown in the
  **Question log** tab. Buttons under the chat export it as JSON, Markdown or Word, or clear it.
- On Groq's free tier, answers are capped at `MAX_TOKENS` (default 900) (the tier allows 1000 output tokens
  per minute). If you hit a 429 error, wait a minute or run with `--provider ollama`.
- `lorekeeper/ideas.py` powers the **Idea workshop**; `lorekeeper/edits.py` is the only code that
  writes to the GDD, and refuses any edit that isn't exact and unambiguous.
- `lorekeeper/skeleton.py` powers the **New GDD** tab: a pitch becomes a GDD with the standard
  sections (anything the pitch doesn't cover is marked TBD), saved into the knowledge base.

See [ARCHITECTURE.md](ARCHITECTURE.md) for a file-by-file guide.

## Use your own GDD

Put `.md`, `.txt`, `.pdf` or `.docx` files in `docs/` and restart, or upload them in the **Documents** tab. Markdown with `#` headings gives the best citations.

## Responsible AI notes

- API keys live in `.env`, which is git-ignored.
- With Ollama, the GDD and every question stay on your own machine. Useful for unreleased game designs.
- The example GDD had its cover page (team member names) removed before being added here.
  Art pages are images, so their content isn't searchable.
- The assistant is told to say when something isn't in the GDD rather than guess.
