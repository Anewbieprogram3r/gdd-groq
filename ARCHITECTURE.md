# LoreKeeper architecture

A guide to how the code fits together. For setup, see [README.md](README.md).

## The big picture

```
                 ┌────────────────────────── app.py (Gradio UI + glue) ──────────────────────────┐
                 │                                                                                │
   Chat tab      │  question ─► retriever.search ─► top 8 chunks ─► LLM ─► answer + [n] sources   │
                 │                                                          └─► question_log      │
                 │  Download JSON / Markdown / Word, Clear history ─► question_log.export_*/clear │
                 │                                                                                │
   Review tab    │  GDD file ─► audit.audit_gdd ─► findings (A vs B, both cited)                  │
                 │                └─► audit.fix_for_finding(keep A|B) ─┐                          │
                 │  idea ─► ideas.check_idea ─► lore + design review   │                          │
                 │            └─► ideas.propose_fix ◄──────────────────┘                          │
                 │                    └─► preview ─► edits.apply_edit (no AI) ─► GDD file         │
                 │  versions.save_version (v1 original, v2.. each fix) ─► list / diff / restore   │
                 │  or preview ─► suggestions.submit (name) ─► inbox (suggestions.db)             │
                 │                                                                                │
   Suggestions   │  inbox ─► approve: apply_edit + save_version (stale text fails) | reject       │
                 │                                                                                │
   Documents tab │  files ─► uploads.save_uploads ─► docs/uploads/ ─► ingest.load_docs ─► rebuild │
                 │                                                                                │
   New GDD       │  pitch ─► skeleton.make_skeleton ─► preview ─► save_skeleton (.md/.docx)       │
                 │                                                                                │
   Question log  │  question_log.recent / source_counts ─► tables                                 │
                 └────────────────────────────────────────────────────────────────────────────────┘
```

Outside the app, AI agents use the same functions through MCP and can only reach the inbox:

```
   Claude Desktop / MCP Inspector ──┐
                                    ├─► mcp_server.py (tools) ─► audit / ideas / search / versions
   agent.py (Groq, Ollama, ...) ────┘                          └─► suggestions.submit ─► inbox
     └─ agent_loop.run_agent: allowed tools, step + suggestion budgets, trace + report
```

`app.py` holds the UI and the model client. Everything under `lorekeeper/` is plain Python with
no UI and no network calls, so it is fully covered by fast tests (the model is passed in as a
function, and the tests pass a fake one).

## Files

### `app.py`
- **Settings** come from `.env`: `PROVIDER` (`ollama` or `groq`, overridable with `--provider`),
  `MODEL`, `RETRIEVER`, `MAX_TOKENS` (default 900, because Groq's free tier allows 1000 output
  tokens per minute). Constants: `TOP_K = 8` chunks per question, `HISTORY_TURNS = 6`.
- **The model** comes from `lorekeeper/llm.py` (shared with `mcp_server.py`): `settings_from_env`,
  `make_client` (one OpenAI-compatible client for either provider; Ollama and Groq speak the same API)
  and `make_llm`, which wraps it as `call_llm(messages) -> str`. A bad setting stops the app with a clear message.
- **Start-up** loads `docs/` into chunks, builds the retriever and opens the question log.
- **Chat:** `chat()` retrieves excerpts, numbers them `[1]..[8]` (`build_context`), sends the system
  prompt + recent history + excerpts (`build_messages`), then appends only the sources the model
  actually cited (`cited_numbers`, `format_sources`). If the reply starts with the exact
  "I couldn't find this in the design document." string, the reply is cut down to exactly that
  (strict grounding: no general knowledge or guesses) and logged as not found. No retrieved
  excerpts means no model call at all. Every answer is saved with its question.
- **Under the chat:** `download_json()`, `download_markdown()` and `download_docx()` write an
  export to the temp folder and reveal it in a file box; `clear_history()` wipes the log (with a
  warning above the button).
- **Review:** `call_llm()` adapts the client to `llm(messages) -> str`.
  - *Audit the GDD:* `gdd_files()` fills the dropdown; `run_audit(source)` renders numbered findings
    (🔴 high / 🟡 low, both sections cited); `suggest_audit_fix(audit, number, keep)` previews a fix
    for one finding, rewriting the side the user did not keep.
  - *Check a new idea:* `run_check()` renders the lore + design review; `suggest_fix()` previews a fix.
  - `apply_fix()` writes either kind of fix and rebuilds the index. Before the first edit of a file
    it saves the original as v1; after each edit it saves the result as the next version, noted
    "Fix: <reason>" (`short()` keeps notes to one line). The last audit, review and fix are kept
    between clicks in `gr.State`.
  - *Versions:* `show_versions()` fills the table (or a "No versions yet" hint); after either Apply
    button, `versions_after_fix()` switches the section to the edited GDD and refreshes it.
    `show_diff()` renders `diff_versions` as HTML, removed lines red and added lines green.
    `restore_gdd()` restores a version and rebuilds the index. Settings: `VERSIONS_DIR = "gdd_versions"`.
- **Suggestions:** a name box at the top of Review; the "Send as suggestion" buttons under each fix
  call `send_suggestion(fix, author)` instead of applying. The Suggestions tab shows pending fixes and
  history (`suggestion_tables()`); `decide_suggestion(sid, approve, reason)` approves or rejects one
  and rebuilds the index. `python app.py --share` gives teammates a temporary public link.
- **Documents:** `add_documents()` saves uploads and `clear_documents()` (Clear uploads, with a
  warning) empties `docs/uploads/`; both rebuild `chunks` and `retriever` (as globals)
  so new files are searchable without a restart.
- **New GDD:** `generate_gdd()` drafts a GDD from a pitch (kept in `gr.State`); `save_gdd(skel, fmt)`
  writes it to `docs/uploads/` as Markdown or Word and rebuilds the index, so Chat can answer about it
  at once. `download_gdd_md()` / `download_gdd_docx()` give a copy without saving.

### `lorekeeper/llm.py`: the model client
- `settings_from_env(argv)` reads `PROVIDER`, `GROQ_API_KEY`, `MODEL`, `MAX_TOKENS` (`--provider` wins).
- `make_client(provider, api_key, model)` returns `(client, model)`; raises `ValueError` for an unknown
  provider or a missing Groq key. `make_llm(client, model, max_tokens)` returns `llm(messages) -> str`.

### `mcp_server.py`: LoreKeeper tools for an AI agent
- FastMCP over stdio. Tools: `list_gdds`, `search_gdd`, `audit_gdd`, `suggest_fix`, `check_idea`,
  `list_versions`, `diff_versions`, `submit_suggestion`, `list_suggestions`; resource `gdd://{name}`.
- Least privilege: nothing can apply, approve or restore. The agent's only write is `submit_suggestion`,
  which lands in the same inbox as teammates' fixes. Every tool returns `{"error": True, "message"}`
  instead of raising.
- Settings like the app (`.env`, `--provider`); the model is built lazily by `get_llm()`, so a bad key
  only fails the tools that need the model. The knowledge base is reloaded on every call
  (`knowledge_base()`), so fixes applied in the app are seen at once.
- `rank_bm25` (and so numpy) is imported at start-up: importing it during the first tool call froze the
  stdio pipe on Windows. Logs go to stderr because stdout carries the MCP messages.

### `agent.py` + `lorekeeper/agent_loop.py`: the agent loop (any model)
- `agent.py` is an MCP client: it starts `mcp_server.py` over stdio, lists its tools, and wires a model
  (`make_llm_step`, OpenAI tool-calling format, Groq / Ollama / any compatible API) and the MCP session
  into `run_agent`. Reports and traces go to `agent_runs/` (git-ignored).
- `run_agent(goal, llm_step, call_tool, tools, max_steps, max_suggestions)` is the bounded loop. The
  model proposes tool calls; `AgentRun.check_call` refuses tools outside `ALLOWED_TOOLS`, a full
  suggestion budget and repeat submits; `record` remembers submitted fixes (idempotency).
- A provider error `tool_use_failed` (invented tool name, missing arguments) is logged as
  `invalid_tool_call` and returned to the model as a user message with the reason, costing a step.
  Other model errors end the run with `llm_failure`; a raising MCP call ends it with `tool_failure`.
- The model and the tools are passed in, so the tests use a scripted model and fake tools.
  The contract (goal, state, tools, authority, evidence and exit) is in `AGENT.md`.

### `lorekeeper/ingest.py`: files to chunks
- `Chunk(text, source, location)` with `.citation`, e.g. `gdd.md (Levels > Nancie)`.
- One loader per type, registered in `LOADERS`: Markdown splits by heading path, Word by Heading
  styles, PDF per page, text by size. Long sections are cut to ≤ 1200 characters with 150 overlap.
- Hardened against messy input: non-UTF-8 text falls back to cp1252, a style named just "Heading"
  counts as level 1, and `load_docs` skips (and prints) any file that fails instead of crashing.

### `lorekeeper/retriever.py`: question to relevant chunks
- `BM25Retriever` (default): keyword ranking, offline, no model download. The citation is indexed
  too, so heading names match. Chunks with zero overlap are never returned; an empty knowledge
  base returns `[]`.
- `EmbeddingRetriever` (optional): semantic search with sentence-transformers.

### `lorekeeper/audit.py`: audit a GDD (linter style)
- Three steps: **find** (`audit_gdd`), **suggest** (`fix_for_finding`), **apply** (`edits.apply_edit`).
- `audit_gdd(chunks, llm, source)` takes every section of ONE file (skipping heading-only chunks
  under 40 characters), numbers them, and makes **one** model call: the GDD is only a few thousand
  tokens, so no retrieval is needed. The prompt asks for CONTRADICTIONS (pay attention to names,
  including asset and audio file names) and GAPS (e.g. a tutorial that leaves out a mechanic).
- Findings are validated in code: section numbers must be different and in range, duplicate pairs
  are dropped, severity becomes `high` or `low`, and citations come from our chunks, not the model.
- `fix_for_finding(finding, keep, chunks, llm)`: the user says which side is right (`"a"` or `"b"`);
  the other side is rewritten through `ideas.propose_fix`, so audit fixes get the same quote
  matching and safety checks as idea fixes.

### `lorekeeper/ideas.py`: check a new idea
- `check_idea(idea, retriever, llm)` makes **one** model call that returns two verdicts:
  - **Lore:** `consistent` / `conflicts` / `unclear`, i.e. does the idea contradict a stated fact?
  - **Design:** `accept` / `revise` / `reject`, i.e. does it fit the pillars, scope and tone?
- The model's answer is never trusted blindly. `parse_json` digs JSON out of chatty replies,
  and `cite()` drops any conflict or reason whose excerpt number isn't a real retrieved chunk.
  On top of that, a reject needs at least one cited reason, an idea with lore conflicts can't be
  accepted, and no matching chunks means no model call at all.
- `propose_fix(idea, conflict, chunks, llm)` asks for a `{before, after}` edit to the cited section.
  `find_quote` matches the model's "before" against the real text while tolerating
  line-break and `'` vs `’` differences, then hands back the **real** text for `apply_edit`.

### `lorekeeper/versions.py`: v1, v2, ... of each GDD
- Stored as `gdd_versions/<GDD file name>/v1.md, v2.md, ...` plus `log.json` (`[{n, time, note}]`).
  The folder is git-ignored and outside `docs/`, so snapshots are never indexed or committed.
- `save_version(path, note, store)` copies the file's bytes (CRLF kept) and returns the new number.
  `list_versions` returns the log, oldest first; `read_version` returns one version's text.
- `restore_version(path, n, store)` looks up v{n} first (a bad number raises `ValueError` and changes
  nothing), saves the current text as "Before restoring v{n}", then copies v{n} back.
- `diff_versions(name, a, b, store)` is a unified diff from `difflib` ("" when identical). No AI anywhere.

### `lorekeeper/suggestions.py`: the team inbox
- `SuggestionBox(path, docs_root, versions_dir)` is a SQLite table (`suggestions.db`, git-ignored) of
  suggested fixes: time, author, file, before, after, reason, status (`pending`, `approved`,
  `rejected`, `failed`), note and the version an approval created.
- `submit(fix, author)` checks the fix has a file, before and after (blank name → "anonymous").
  `pending()` lists oldest first; `history()` lists decided ones, newest first.
- `approve(sid)` saves v1 if the file has no versions yet, applies the fix with `apply_edit`, then saves a
  version "Suggestion #n by name: reason". If the before-text is no longer in the GDD (someone else's
  fix changed it), `apply_edit` refuses, the suggestion is marked `failed` with the reason, and the
  file is untouched: a merge conflict that fails safely. `reject(sid, reason)` only records the decision.
- An AI agent (via MCP) is meant to use only `submit`, so a person always approves GDD changes.

### `lorekeeper/edits.py`: the only code that writes to the GDD
- `apply_edit(path, before, after, root="docs")` replaces one exact piece of text. It refuses
  (raises `ValueError`, file untouched) if the file is outside `docs/`, isn't `.md`/`.txt`, doesn't
  exist, or the text appears 0 or 2+ times. It keeps Windows line endings. Undo with `git checkout`.

### `lorekeeper/uploads.py`
- `save_uploads(files, upload_dir)` copies supported files (by `LOADERS`) into `docs/uploads/`
  (git-ignored, so uploaded GDDs are never committed) and reports what was added or skipped.
- `clear_uploads(upload_dir)` deletes every file inside `docs/uploads/` (subfolders too), keeps the
  folder, and never touches anything outside it, so the main GDD in `docs/` is safe. Deletion is
  permanent: uploads and saved New GDDs are not in git.

### `lorekeeper/skeleton.py`: new GDDs from a pitch
- `SECTIONS` is the template: Overview, Story, Characters, Core Gameplay Loop, Mechanics, Enemies,
  Levels, UI, Audio, Art Style, Scope.
- `make_skeleton(pitch, llm, title="")` makes one JSON call, then forces the reply into the template:
  every section present and in order, missing or empty ones become `TBD`, unknown headings dropped,
  list content becomes bullets. The prompt says to use only what the pitch says or implies.
- `to_markdown()` and `save_docx()` render it; `save_skeleton(skel, folder, fmt="md"|"docx")` saves
  `<Title>_GDD.<fmt>` with a safe filename and never overwrites (adds `_2`, `_3`, ...). Markdown is
  the better choice for a GDD you'll keep working on, because `apply_edit` can't edit Word files.

### `lorekeeper/question_log.py`
- `QuestionLog` is a SQLite file (`question_log.db`, git-ignored) holding the time, question, answer,
  cited files and found/not found for each entry. It is capped at 500 entries (oldest deleted first)
  and upgrades older log files that lack the answer column. `entries()` returns dicts for export;
  `export_json()`, `export_markdown()` and `export_docx()` write them out (the Word export runs
  answers through `plain()` so Markdown bullets and bold don't show as symbols); `clear()` wipes
  the history.

## Tests (`tests/`)

| File | Covers |
|---|---|
| `test_ingest.py` | messy docs: no headings, odd encodings, empty files, image-only PDFs, a broken file among good ones |
| `test_docx.py` | Word headings become citations |
| `test_retriever.py` | ranking, stop words, empty knowledge base, no-match queries |
| `test_upload.py` | supported vs skipped files, mixed batches, empty selection, missing folder |
| `test_clear_uploads.py` | uploads removed (subfolders too), folder kept, files outside never touched, empty or missing folder |
| `test_ideas.py` | JSON parsing, lore verdicts, made-up citations dropped, model errors |
| `test_review.py` | design review rules (reject needs evidence, conflicts can't be accepted) |
| `test_fixes.py` | suggested fixes must quote the GDD; real-model quirks (blank lines, curly quotes) |
| `test_audit.py` | findings validated (bad/out-of-range/duplicate numbers, severity), citations from our chunks, one file only, model errors, fix rewrites the side not kept |
| `test_versions.py` | numbering per file, snapshots unaffected by later edits, restore undoable, bad version leaves file alone, CRLF and Unicode kept, diffs |
| `test_suggestions.py` | submit validation, pending/history order, inbox survives a restart, approve applies + saves versions, reject, stale text or missing GDD fails safely, double decisions refused |
| `test_llm.py` | settings from .env and `--provider`, client per provider, missing key / bad provider errors, llm wrapper |
| `test_mcp_server.py` | exact tool list with no write tools, descriptions, search/audit/fix/idea/versions results, error dicts never raise, resource can't leave docs/, suggestions stay pending |
| `test_agent_loop.py` | tool format, allowed tools only, budgets, no double submits, bad JSON arguments, invented tool names recovered, model/tool failures, success summary, report + trace saved |
| `test_edits.py` | every refusal case leaves the file untouched; CRLF preserved |
| `test_question_log.py` | answers saved, size cap, old-database upgrade, JSON/Markdown export |
| `test_skeleton.py` | template order, TBD for gaps, junk headings dropped, title rules, bad JSON, safe filenames, no overwrite, Markdown and Word saves load into the knowledge base |
| `test_export_docx.py` | Word export: title, one Heading 2 per question, sources, Markdown cleaned up |

Test data lives in `tests/fixtures/` or is generated in a temporary folder, never in `docs/`.
Run everything with `python -m pytest`.

## Design choices in one line each

- **RAG with citations, not fine-tuning:** the GDD changes weekly; retrieval picks up edits instantly
  and every answer can be checked against its source.
- **BM25 by default:** game docs are full of exact names ("Type B", "Nancie"); keyword search nails
  those, runs offline and needs no model download.
- **Ollama or Groq behind one client:** local keeps an unreleased design private; cloud is faster
  and smarter. The same code serves both.
- **The model suggests, plain code decides:** every model output is validated, and only
  `apply_edit` (no AI) can write to the GDD.
- **SQLite for history, JSON/Markdown/Word as exports:** safe concurrent writes and a size cap,
  with readable files on demand.
