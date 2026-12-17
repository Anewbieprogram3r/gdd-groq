# LoreKeeper

**A linter for your game design document (GDD): it finds contradictions before they become bugs.**

LoreKeeper audits a GDD for places where it disagrees with itself or leaves a gap, cites both
sections, and proposes an exact fix that plain code applies (undo with git). It also checks new
ideas against the GDD, answers questions with citations, and drafts new GDDs from a pitch.

**Who it's for:** designers, programmers, artists and audio people on a small game team, and the
producer or PM who owns the GDD.

The repo ships with two small, made-up example GDDs in `docs/`: **Lantern Tide** (a cozy lighthouse
puzzle game) and **Neon Noodle Rush** (an arcade noodle-delivery racer). The author's team GDD for
*Bloody Good Curry* (GAM200), which the project was developed and demoed on, is a team document and is
not included.

## Problem statement

A game team's GDD is long, changes every week and is written by several people, so it quietly
contradicts itself, and those contradictions turn into bugs and rework once they are built.
LoreKeeper catches them early: it reads the whole document, points to the two sections that
disagree, and only changes the GDD after a person picks the correct side. AI fits this job because
the problems are in meaning ("Type A ghost" in one section vs "Fire ghost" in another), not exact
text that a search or spell-check could catch.

### In more detail

On a student game team, the GDD is the single source of truth, and nobody reads it end to end.
It is long (dozens of sections across story, combat, levels, UI and audio), it changes every week,
and different people write different parts. In practice this means:

- **The same questions get asked again and again.** "How many keys open the Locked Room?" "Which
  attack is Type B weak to?" The product manager or designer answers them by hand, from memory.
- **New ideas clash with what's already decided.** Someone pitches a mechanic that breaks an
  existing rule, and nobody notices until it is built.
- **The document drifts out of sync with itself.** In the *Bloody Good Curry* GDD, the design section describes
  Type A/B ghosts while the audio section lists Fire/Water ghosts. Nobody caught it during the project.

The project grew out of the author's experience as PM on
*Bloody Good Curry*, where these problems came up throughout development.

**What it does for them:**

| Need | Feature |
|---|---|
| "Is our GDD consistent?" | **Review → Audit the GDD** lists contradictions and gaps between sections, citing both, then previews a fix for the side you say is wrong and applies it safely |
| "What changed, and can we go back?" | **Review → Versions** saves v1, v2, ... every time a fix is applied, shows what changed (red/green), and restores any version |
| "What does the GDD say about X?" | **Chat** answers only from the GDD, cites the exact section, and says so when the answer isn't there |
| "Does my idea fit?" | **Review → Check a new idea** checks it against the lore, reviews it as a lead designer (accept / revise / reject) and can apply a safe fix to the GDD |
| "We're starting a new game" | **New GDD** turns a one-paragraph pitch into a GDD with standard sections, marking unknowns as TBD |
| "Our docs are in Word / PDF" | **Documents** loads .md, .txt, .pdf and .docx, searchable right away |
| "Share what the team asked" | Every Q&A is saved and exports to JSON, Markdown or Word |
| "Teammates want to fix things too" | **Suggestions**: anyone with the share link sends a fix; the owner approves (new version) or rejects |
| "Let an AI agent review our GDD" | **MCP server** (`mcp_server.py`) gives AI agents (tested with MCP Inspector and `agent.py`) the audit, idea check and search as tools; agents can only *suggest* |
| "Can a cheaper or local model do that too?" | **`agent.py`** lets any tool-calling model (Groq, Ollama, any OpenAI-compatible API) drive the same tools in a bounded loop: audit → fix → suggestion, with a step budget and a trace |

## Technology stack

| Part | Used |
|---|---|
| Language | Python 3.10+ (developed on 3.12) |
| AI model | **Ollama** (local, default `qwen2.5:3b`) or **Groq** API (cloud, default `qwen/qwen3.8-27b`), both through the `openai` Python SDK |
| UI | Gradio 6 |
| Search (RAG) | `rank_bm25` keyword search; optional `sentence-transformers` embeddings |
| Files | `pypdf` (PDF), `python-docx` (Word read and write) |
| Agent tools | `mcp` (FastMCP, stdio transport), tested with MCP Inspector; `agent.py` is an MCP client with a bounded tool-calling loop |
| Storage | SQLite (built into Python) for the question log and the suggestion inbox |
| Config | `python-dotenv` (`.env`, see `.env.example`) |
| Tests | `pytest`, with a fake model so no API key is needed |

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
| 8 | GDD versions: snapshot on every applied fix, compare, restore (restores are undoable too) | Done |
| 9 | Team suggestion inbox: teammates send fixes, the GDD owner approves (new version) or rejects | Done |
| 10 | MCP server: audit, idea check, search, versions and suggestions as tools for an AI agent | Done |
| 11 | Agent loop (`agent.py`): any model drives the MCP tools within budgets; trace + report per run | Done |
| 12 | Evaluations (known-answer questions, planted contradictions), demo script | Planned |

## Setup instructions

LoreKeeper runs with a **local model in Ollama** (free, offline, the GDD never leaves your machine) or
a **cloud model on Groq** (faster and smarter, needs a free API key). One setting switches between them.

1. **Clone the repository**
   ```bash
   git clone https://github.com/Anewbieprogram3r/gdd-groq.git
   cd gdd-groq
   ```
2. **Install the dependencies** (Python 3.10 or later)
   ```bash
   python -m venv venv
   # Windows: venv\Scripts\activate    macOS/Linux: source venv/bin/activate
   pip install -r requirements.txt
   ```
3. **Set up a model provider** (pick one)
   - *Ollama (default):* install it from https://ollama.com, start it, then run `ollama pull qwen2.5:3b`.
   - *Groq:* get a free API key at https://console.groq.com/keys.
4. **Create your `.env`** by copying the example, then edit it:
   ```bash
   cp .env.example .env        # Windows: copy .env.example .env
   ```
   Set `PROVIDER=ollama` or `PROVIDER=groq`, and for Groq paste your key into `GROQ_API_KEY`.
   `.env` is git-ignored, so the key is never committed.
5. **Run the app**
   ```bash
   python app.py                    # provider from .env
   python app.py --provider groq    # or --provider ollama, overrides .env
   ```
   The first line printed shows the provider and model, e.g.
   `Using ollama (qwen2.5:3b). Loaded 40 chunks from docs/ using bm25 retrieval`.
6. **Open** the local URL Gradio prints (usually http://127.0.0.1:7860).
7. *(Optional, for a team)* run `python app.py --share` to get a temporary public link that teammates
   can open to send suggestions to your inbox.

| Setting | Ollama default | Groq default |
|---|---|---|
| Endpoint | `http://localhost:11434/v1` | `https://api.groq.com/openai/v1` |
| Model | `qwen2.5:3b` | `qwen/qwen3.8-27b` |
| Needs a key | No | Yes (`GROQ_API_KEY`) |

### Troubleshooting

| Problem | Fix |
|---|---|
| Chat shows "Connection error" with Ollama | Ollama isn't running. Open the Ollama app or run `ollama serve`. |
| "model not found" with Ollama | Run `ollama pull qwen2.5:3b` (or the model you set in `MODEL`). |
| `GROQ_API_KEY not found` | Add the key to `.env`, or switch to `PROVIDER=ollama`. |
| `Unknown PROVIDER` | `PROVIDER` must be `ollama` or `groq`. |
| Answers don't cite sources | Small local models follow instructions less reliably. Try `qwen2.5:7b` or Groq. |
| MCP Inspector: a tool times out on Windows | Make sure `mcp_server.py` imports `rank_bm25` at the top (it does); importing numpy in the middle of a tool call froze the stdio pipe. |
| MCP Inspector: "Connection error" from audit/idea tools | Ollama isn't running; start Inspector with `--provider groq`. |
| An applied GDD edit was wrong | `git checkout docs/<file>` restores it, then restart the app. |

### Run the tests

```bash
python -m pytest
```

The tests use a fake model, so they run in about a second with no Ollama or Groq needed.

## Usage examples

All examples use the two example GDDs that ship in `docs/`. Model wording varies from run to run;
the facts and citations are what matter.

**1. Ask a question (Chat tab)**

> **Input:** How many keys open the Lamp Room?
>
> **Output:** The Lamp Room needs 3 keys: Key #1 from the Fishmonger's cellar (Level 02), Key #2 from
> the Tide Pools puzzle (Level 04) and Key #3 from the Storm Warden (Level 06) [1].
> *Sources: Lantern_Tide_GDD.md (Mechanics > The Lamp Room)*

**2. Ask something the GDD doesn't cover (Chat tab)**

> **Input:** What is the multiplayer mode in Lantern Tide?
>
> **Output:** I couldn't find this in the design document.

This reply is forced by code, not left to the model, so LoreKeeper never invents design as canon.

**3. Check a new idea (Review tab)** (real Groq output, trimmed)

> **Input:** The Lamp Room should only need 2 keys
>
> **Output:** ❌ **Conflicts.** *Idea says:* the Lamp Room should only need 2 keys. *GDD says:* "The Lamp
> Room at the top of the lighthouse requires 3 keys" (Lantern_Tide_GDD.md, Mechanics > The Lamp Room).
> **Design review: revise.** "A balance tweak that alters progression pacing but does not break core
> pillars." *Revised idea:* "The Lamp Room requires 2 keys: Key #1 from the Fishmonger's cellar (Level 02)
> and Key #2 from the Tide Pools puzzle (Level 04). The Storm Warden key is removed or repurposed as a
> non-essential reward." **Suggest fix** then previews the exact before → after, and **Apply** writes it
> and saves a new version.

**4. Audit the GDD (Review tab)** (real Groq output, trimmed)

> **Input:** GDD `Lantern_Tide_GDD.md`, click **Audit GDD**
>
> **Output:** 🔴 high: *A:* "Type B crystals only react to coloured light from a prism." (Mechanics > Type A
> and Type B Crystals) *B:* "Tutorial. Teaches mirrors only." (Levels > Level 01 Harbour). "The tutorial
> never introduces prisms, so the player meets a required mechanic without instruction."

Pick the finding, say which side is right, and **Suggest fix** previews a rewrite of the other side.

**5. Send a fix as a teammate, approve it as the owner (Review → Suggestions tabs):** type your name
(e.g. *John*), preview a fix and click **Send as suggestion instead** → *"📨 Sent as suggestion #1"*.
In **Suggestions**, the owner enters 1 and clicks **Approve and apply** → *"Approved suggestion #1.
Saved as v4"*. If Mary suggested a different fix to the same sentence, approving hers afterwards shows
*failed: Expected the text once in Lantern_Tide_GDD.md, found it 0 times*, and the GDD is untouched.

**6. An AI agent reviews the GDD over MCP:** in MCP Inspector, the agent calls
`audit_gdd("Lantern_Tide_GDD.md")` → the prism finding above; `suggest_fix(finding, "a")` → *Before:*
"Tutorial. Teaches mirrors only." *After:* "Tutorial. Teaches that Type B crystals only react to coloured
light from a prism."; `submit_suggestion(fix, "Inspector")` → `{"suggestion_id": 4, "status":
"pending_approval"}`. The fix waits in the Suggestions tab. In testing, the owner rejected it, because
the rewrite dropped mirrors from the tutorial: the reason a person approves every change.

**7. The agent loop does the same on its own:** `python agent.py --gdd Lantern_Tide_GDD.md --provider groq`
(Groq `qwen/qwen3.8-27b`) called `list_gdds` → `audit_gdd` → `suggest_fix` → `search_gdd` three times to
check its fix → `submit_suggestion`, then stopped with `success` after 10 of 14 steps:
*"Audit of Lantern_Tide_GDD.md found one HIGH severity finding: Gap in tutorial onboarding ... Fix
submitted (Suggestion #5, pending owner approval) ... no changes were made to the GDD directly."* Like
the Inspector run, its fix again dropped mirrors, so the owner rejected #5. The same command with
`--provider ollama` (local `qwen2.5:3b`, which also runs the audit) made one correct tool call, but its
audit found no problems (also with Ollama's context window raised from 4096 to 8192 tokens, so the whole
GDD fit), and it stopped with `success` after 2 steps: same tools and guard rails,
a weaker brain that misses the gap.

## Known limitations

- **The audit misses some problems and raises some false alarms.** On the author's team GDD it found a
  real gap (the tutorial never teaches one of the three attacks) but missed that enemies are called
  Type A/B in the design and Fire/Water in the audio file names, and flagged one non-issue. Treat it as
  a second reader, not a guarantee.
- **Small local models judge poorly.** `qwen2.5:3b` answers factual questions well but often says
  "unclear" on obvious conflicts that the Groq model catches.
- **Only Markdown and text GDDs can be edited.** Word and PDF files are read and audited, but fixes can't
  be applied to them. Images in PDFs (art pages) aren't read at all.
- **No logins.** Anyone with the `--share` link can type any name and can also approve suggestions,
  so share it only with your team. Real use would need accounts with an owner role.
- **Edits are not live like Google Docs.** Suggestions are applied one at a time by the owner; if two
  teammates fix the same sentence, the second approval fails safely and must be re-suggested. Versions
  are kept per file name, so two GDDs with the same name in different folders would share a history.
- **The agent is only as good as its model.** In its first live run Qwen invented tool names
  (`list_gds`, `suggest_free`) and left out required arguments; the controller turned each mistake into
  an error message and a used step, and the run ended with `budget_exhausted` instead of doing harm.
  Clearer instructions fixed it, but small local models may still run out of steps.
- **Groq's free tier is rate-limited** (1000 output tokens per minute), so heavy use hits 429 errors;
  wait a minute or switch to Ollama.

## Future improvements

- **Accounts and roles:** logins so only the GDD owner can approve, and teammates see their own
  suggestions' status.
- **A re-audit step for the agent:** after the owner approves its suggestions, the agent re-audits and
  reports which findings are really gone, and evals that compare models on the same planted problems.

## Use LoreKeeper from an AI agent (MCP)

`mcp_server.py` is an MCP server (FastMCP, stdio). Any MCP client, such as Claude Desktop, Cursor or
MCP Inspector, can use LoreKeeper's features as tools:

| Tool | What it does | Changes anything? |
|---|---|---|
| `list_gdds` | file names in the knowledge base | No |
| `search_gdd(query, k)` | best sections, with citations | No |
| `audit_gdd(gdd)` | contradictions and gaps inside one GDD | No |
| `suggest_fix(finding, keep)` | before → after for one audit finding | No (preview) |
| `check_idea(idea)` | lore conflicts + design review | No |
| `list_versions(gdd)`, `diff_versions(gdd, a, b)` | version history and diffs | No |
| `submit_suggestion(fix, author)` | puts a fix in the owner's Suggestions inbox | Only the inbox |
| `list_suggestions()` | fixes waiting for the owner | No |
| resource `gdd://{name}` | the full text of one GDD | No |

**Least privilege:** there is no tool to apply, approve, restore or delete. An agent can read everything
but can only *suggest*; the GDD owner approves in the app. Every tool returns
`{"error": true, "message": "..."}` instead of crashing, and logs go to stderr (stdout carries MCP).

**Try it in MCP Inspector** (needs Node.js):
```bash
npx @modelcontextprotocol/inspector python mcp_server.py --provider groq
```
Connect, then **Tools → List Tools**. (`mcp dev mcp_server.py` also works if you have `uv`.)

**Use it from Claude Desktop (not yet tested by the author):** any MCP host should work. For Claude Desktop, add this to `claude_desktop_config.json` (Settings → Developer → Edit
Config), with your own path, then restart Claude Desktop. The server finds `docs/`, `.env` and the
inbox next to `mcp_server.py`, so it works whatever folder the client starts it in:
```json
{
  "mcpServers": {
    "lorekeeper": {
      "command": "python",
      "args": ["C:/path/to/gdd-groq/mcp_server.py", "--provider", "groq"]
    }
  }
}
```

### Same tools, different brains: `agent.py`

MCP Inspector is one *host* for these tools (Claude Desktop should be another). `agent.py` is a host too: a small MCP client that starts
`mcp_server.py`, hands its tools to **any model with tool calling** (Groq, a local Ollama model, or any
OpenAI-compatible API) and lets that model review a GDD on its own:

```bash
python agent.py --gdd Lantern_Tide_GDD.md --provider groq
python agent.py --gdd Lantern_Tide_GDD.md --provider ollama          # or --model <any tool-calling model>
```

Options: `--max-steps` (default 14 model turns), `--max-suggestions` (default 3).

The model only *proposes* tool calls; the controller (`lorekeeper/agent_loop.py`) decides, following the
contract in [`AGENT.md`](AGENT.md):

- only `list_gdds`, `search_gdd`, `audit_gdd`, `suggest_fix` and `submit_suggestion` may run (a smaller
  tool list keeps the model on task); anything else is refused;
- a step budget and a suggestion budget, and the same fix is never submitted twice in a run;
- a bad tool call (unknown name, missing arguments) is sent back to the model as an error to fix,
  costing one step, instead of crashing the run;
- every run ends with one status (`success`, `budget_exhausted`, `llm_failure`, `tool_failure`) and
  writes a report and a step-by-step trace to `agent_runs/` (git-ignored).

Whatever the agent submits waits in the Suggestions tab like a teammate's fix.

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
  4. **Version** (`versions.save_version`): the GDD before the first fix is saved as v1 and each applied
     fix as the next version, in `gdd_versions/` (git-ignored, outside `docs/` so it is never searched).
     The Versions section compares any two (`difflib`, no AI) and restores any one, saving the current
     text first so a restore can be undone too.
  5. **Or suggest** (`suggestions.SuggestionBox`): instead of applying, a teammate types their name and
     sends the fix to the owner's inbox (SQLite, `suggestions.db`). In the **Suggestions** tab the owner
     approves it (same `apply_edit`, then a version "Suggestion #n by name") or rejects it with a reason.
     If the GDD changed since the fix was written, the quoted text no longer matches, so approval fails
     safely and nothing is overwritten, like a merge conflict in git.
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
The 239 tests replace it with a fake that returns fixed replies, so they run in about a second,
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
