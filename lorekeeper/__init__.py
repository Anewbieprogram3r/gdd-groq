"""
LoreKeeper core package. Everything here is plain Python with no UI, so it can be tested.

- ingest.py        load GDD files (.md, .txt, .pdf, .docx) and split them into citable chunks
- retriever.py     find the chunks most relevant to a question (BM25 or embeddings)
- audit.py         audit one GDD for contradictions and gaps; turn a finding into a fix
- ideas.py         check a new idea: lore check, design review, and suggested GDD fixes
- edits.py         safely apply one text edit to a GDD file
- uploads.py       copy uploaded files into docs/uploads/, or clear them
- skeleton.py      draft a brand-new GDD from a pitch; save it as Markdown or Word
- question_log.py  SQLite log of questions and answers, with JSON/Markdown/Word export

See ARCHITECTURE.md at the repo root for how the pieces fit together.
"""
