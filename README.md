# LoreKeeper

**A linter for your game design document (GDD): it finds contradictions before they become bugs.**

LoreKeeper audits a GDD for places where it disagrees with itself or leaves a gap, cites both
sections, and proposes an exact fix that plain code applies (undo with git). It also checks new
ideas against the GDD, answers questions with citations, and drafts new GDDs from a pitch.

The repo ships with two small, made-up example GDDs in `docs/`: **Lantern Tide** (a cozy lighthouse
puzzle game) and **Neon Noodle Rush** (an arcade noodle-delivery racer). The author's team GDD for
*Bloody Good Curry* (GAM200), which the project was developed and demoed on, is a team document and is
not included.

## The problem and who it's for

On a student game team, the GDD is the single source of truth, and nobody reads it end to end.
It is long (dozens of sections across story, combat, levels, UI and audio), it changes every week,
and different people write different parts. In practice this means:

- **The same questions get asked again and again.** "How many keys open the Locked Room?" "Which
  attack is Type B weak to?" The product manager or designer answers them by hand, from memory.
- **New ideas clash with what's already decided.** Someone pitches a mechanic that breaks an
  existing rule, and nobody notices until it is built.
- **The document drifts out of sync with itself.** In the *Bloody Good Curry* GDD, the design section describes
  Type A/B ghosts while the audio section lists Fire/Water ghosts. Nobody caught it during the project.

**Who uses LoreKeeper:** designers, programmers, artists and audio people on a small game team,
plus the producer or PM who owns the GDD. The project grew out of the author's experience as PM on
*Bloody Good Curry*, where these problems came up throughout development.

**What it does for them:**

| Need | Feature |
|---|---|
| "Is our GDD consistent?" | **Review → Audit the GDD** lists contradictions and gaps between sections, citing both, then previews a fix for the side you say is wrong and applies it safely |
| "What does the GDD say about X?" | **Chat** answers only from the GDD, cites the exact section, and says so when the answer isn't there |
| "Does my idea fit?" | **Review → Check a new idea** checks it against the lore, reviews it as a lead designer (accept / revise / reject) and can apply a safe fix to the GDD |
| "We're starting a new game" | **New GDD** turns a one-paragraph pitch into a GDD with standard sections, marking unknowns as TBD |
| "Our docs are in Word / PDF" | **Documents** loads .md, .txt, .pdf and .docx, searchable right away |
| "Share what the team asked" | Every Q&A is saved and exports to JSON, Markdown or Word |

## Status

| Step | What | Status |
|------|------|--------|
| 1 | Gradio chat UI, local (Ollama) or cloud (Groq) LLM | Done |
| 2 | RAG over `docs/` with section citations, question log | Done |
| 3 | Upload tab (.pdf, .md, .txt, .docx), searchable immediately; Clear uploads button | Done |
| 4 | Review tab, check a new idea: lore check, design review (accept/revise/reject), safe GDD edits | Done |
| 5 | Save answers + JSON / Markdown / Word export of the question log (buttons under the chat) | Done |
| 6 | New GDD: pitch → GDD skeleton (TBD where unknown), save as Markdown or Word | Done |
| 7 | Review tab, audit the GDD: contradictions and gaps, cited, with suggested fixes | Done |
| 8 | LoreKeeper tools (audit, idea check, new GDD) exposed via MCP for an agent | Planned |
| 9 | Evaluations (known-answer questions, planted contradictions), demo script | Planned |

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
# MAX_TOKENS=900             # optional: longest reply (Groq free tier allows 1000/min)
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
`Using ollama (qwen2.5:3b). Loaded 40 chunks from docs/ using bm25 retrieval`.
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
- On Groq's free tier, answers are capped at `MAX_TOKENS` (default 900), because the tier allows 1000 output
  tokens per minute. If you hit a 429 error, wait a minute or run with `--provider ollama`.
- The **Review** tab works in three steps, like a linter:
  1. **Find** (`audit.audit_gdd`, or `ideas.check_idea` for a new idea): one model call reads the
     GDD and returns numbered, cited findings. Nothing is changed.
  2. **Suggest fix** (`audit.fix_for_finding` → `ideas.propose_fix`): for ONE finding, the user says
     which side is right, and the model writes an exact before → after for the other side. Preview only.
  3. **Apply** (`edits.apply_edit`): plain code, no AI. It is the only code that writes to the GDD,
     and refuses any edit that isn't exact and unambiguous.
- `lorekeeper/skeleton.py` powers the **New GDD** tab: a pitch becomes a GDD with the standard
  sections (anything the pitch doesn't cover is marked TBD), saved into the knowledge base.

See [ARCHITECTURE.md](ARCHITECTURE.md) for a file-by-file guide.

## Why these choices

### Why an AI chatbot at all?
A search box finds words; it can't answer "which ghost is weak to ranged attacks?" when the answer is
spread over two sections. A chatbot lets teammates ask in plain language and get a short answer that
combines the relevant sections. The risk with chatbots is that they invent things, so the whole design
is built around **grounding**: the model only sees GDD excerpts, must cite them, and must say "I
couldn't find this in the design document" otherwise. Code (not the model) enforces that reply, so
a missing answer is never padded with general knowledge. For a design document, a confident wrong
answer is worse than no answer.

### Why RAG instead of fine-tuning or pasting the whole GDD?
- **The GDD changes weekly.** Retrieval picks up an edit the moment the file is saved; a fine-tuned
  model would need retraining.
- **Citations.** Because each answer is built from numbered excerpts, it can point to the exact
  section, so the team can check it.
- **Cost and context limits.** Sending 8 relevant excerpts is far cheaper and fits small local
  models, where the whole document would not.

### Why BM25 keyword search (and not embeddings by default)?
Game documents are full of exact names: "Type B", "Nancie", "Key #2". Keyword search matches those
reliably, runs instantly, works offline and needs no model download. Semantic search
(sentence-transformers, as used in the course labs) is still available with `RETRIEVER=embeddings`.

### Why both Ollama and Groq?
- **Ollama (local)** keeps an unreleased game design on the team's own machine and costs nothing.
- **Groq (cloud)** is much faster and its larger model follows instructions better, e.g. it catches
  lore conflicts that the 3B local model misses.
- Both speak the OpenAI API format, so **one client** serves both and switching is a single flag
  (`--provider groq`). Groq's free tier caps output at 1000 tokens per minute, which is another
  reason to keep a local option.

### Why Gradio?
It is the UI framework from the course labs, it builds a chat interface, file uploads, tables and
download buttons in plain Python, and it runs locally with one command. A team member can use it
in the browser without installing anything else. A separate web front end would add a second
language and a build step for no gain at this size.

### Why Markdown as the main format, with Word and PDF supported?
- **Markdown headings become citations** ("Levels > Level 04 Master Bedroom > Nancie"), so answers
  point to a precise place.
- It is plain text, so **git tracks every change** and any AI edit can be undone with
  `git checkout`.
- Many teams write GDDs in Word or export them to PDF, so those are read too, and new GDDs and
  Q&A logs can be downloaded as Word for people who live in Office.

### Why the model never edits the GDD directly
The Review tab's fixes are proposed by the model but **written by plain code** (`apply_edit`),
which only accepts an exact, unique quote from a `.md`/`.txt` file inside `docs/`, and otherwise
changes nothing. The model also can't decide which side of a contradiction is right: the user
picks it before any fix is written. Rejected ideas can't trigger edits at all. The model suggests; the team decides.

### Why SQLite for the question log, with exports on demand?
SQLite is built into Python, survives restarts and handles a size cap (500 entries) safely.
JSON (for tools), Markdown (for reading) and Word (for sharing) are generated only when someone
clicks Download, so there is one source of truth.

### Why tests with a fake model?
All the logic lives in `lorekeeper/` as plain Python, and the model is passed in as a function.
The 151 tests replace it with a fake that returns fixed replies, so they run in about a second,
need no API key, and catch edge cases (broken files, odd encodings, bad JSON from the model,
unsafe edits) that would be hard to trigger with a real model.

## What testing showed

- **The audit finds real problems, but not all of them.** On the *Bloody Good Curry* GDD it found that
  the tutorial teaches melee and ranged attacks but never the slow (charm) attack, a gap the team
  missed. It also raised one false alarm and missed the Type A/B vs Fire/Water mismatch, because the
  Fire/Water names only appear in audio file names. Planted contradictions in the evals measure this properly.

- **Model size matters for judgement, not for lookup.** Both models answered factual questions
  correctly, but the 3B local model often said "unclear" on obvious lore conflicts that Groq caught.
- **Prompts need examples.** The first design reviewer rejected small rule tweaks as "too
  harsh"; adding a few worked examples (revise by default, reject only with a cited reason) fixed it.
- **Grounding holds with several GDDs loaded.** With three different games in the knowledge base,
  answers kept each game's facts separate without extra rules.
- **New GDDs stay honest.** A cozy cat cafe pitch produced a GDD with Story, Enemies, UI, Audio and
  Scope left as TBD instead of invented.

## Use your own GDD

Put `.md`, `.txt`, `.pdf` or `.docx` files in `docs/` and restart, or upload them in the **Documents** tab. Markdown with `#` headings gives the best citations.

To keep a GDD out of git (for example a team project you can't publish), put it in `docs/private/`.
That folder is git-ignored but still loaded, audited and editable like the rest of `docs/`.

The two example GDDs deliberately reuse words such as keys, Type A/Type B, kitchen and curry with
different facts, so loading several GDDs at once shows whether answers mix up games (they don't).

## Responsible AI notes

- API keys live in `.env`, which is git-ignored.
- With Ollama, the GDD and every question stay on your own machine. Useful for unreleased game designs.
- No team or personal data is in the repo: the real team GDD lives in the git-ignored `docs/private/`.
- Art pages in PDFs are images, so their content isn't searchable.
- The assistant is told to say when something isn't in the GDD rather than guess.
