"""
Course Copilot - a study assistant for the AI Applications Development bootcamp.

Step 2: answers are grounded in the files in docs/ (RAG) and cite their sources.
Every question is saved to a local study log.
"""

import os
import re

import gradio as gr
from dotenv import load_dotenv
from groq import Groq

from copilot.ingest import load_docs
from copilot.memory import StudyLog
from copilot.retriever import make_retriever

load_dotenv()

API_KEY = os.environ.get("GROQ_API_KEY")
MODEL = os.environ.get("GROQ_MODEL", "qwen/qwen3.8-27b")
RETRIEVER = os.environ.get("RETRIEVER", "bm25")  # "bm25" or "embeddings"
TOP_K = 5            # chunks sent to the model per question
HISTORY_TURNS = 6    # recent chat messages the model sees
NOT_FOUND = "I couldn't find this in the course material."

SYSTEM_PROMPT = f"""You are Course Copilot, a study assistant for the DigiPen Singapore
"AI Applications Development" bootcamp (7-18 Dec 2026).

Answer using ONLY the numbered course excerpts provided with each question.
- Cite the excerpts you used with their numbers in square brackets, e.g. [1] or [2][4].
- If the excerpts do not contain the answer, start your reply with exactly:
  "{NOT_FOUND}"
  You may then give a short general answer, clearly labelled "General knowledge (not from the course):".
- Be concise. Use short paragraphs or bullet points."""

if not API_KEY:
    raise SystemExit("GROQ_API_KEY not found. Copy .env.example to .env and add your key.")

client = Groq(api_key=API_KEY)
chunks = load_docs("docs")
retriever = make_retriever(chunks, RETRIEVER)
study_log = StudyLog()
print(f"Loaded {len(chunks)} chunks from docs/ using {RETRIEVER} retrieval")


def build_context(hits) -> str:
    return "\n\n".join(
        f"[{i}] Source: {chunk.citation}\n{chunk.text}" for i, (chunk, _) in enumerate(hits, 1)
    )


def build_messages(message: str, history: list[dict], context: str) -> list[dict]:
    recent = [
        {"role": m["role"], "content": m["content"]}
        for m in history[-HISTORY_TURNS:]
        if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)
    ]
    user_turn = f"Course excerpts:\n{context or '(no relevant excerpts found)'}\n\nQuestion: {message}"
    return [{"role": "system", "content": SYSTEM_PROMPT}, *recent,
            {"role": "user", "content": user_turn}]


def cited_numbers(answer: str, n_hits: int) -> list[int]:
    """Excerpt numbers the model cited, e.g. "[1][3]" -> [1, 3]. Falls back to all."""
    nums = sorted({int(x) for x in re.findall(r"\[(\d+)\]", answer) if 1 <= int(x) <= n_hits})
    return nums or list(range(1, n_hits + 1))


def format_sources(hits, numbers: list[int]) -> str:
    lines = [f"[{i}] {hits[i - 1][0].citation}" for i in numbers]
    return "\n\n---\n**Sources**\n" + "\n".join(lines) if lines else ""


def chat(message: str, history: list[dict]) -> str:
    hits = retriever.search(message, TOP_K)
    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=build_messages(message, history, build_context(hits)),
            temperature=0.2,
            max_tokens=1024,
        )
        answer = response.choices[0].message.content or ""
    except Exception as exc:  # show API errors in the chat instead of crashing
        return f"Sorry, the model call failed: {exc}"

    answered = bool(hits) and not answer.strip().startswith(NOT_FOUND)
    if not answered:
        study_log.record(message, [], False)
        return answer
    numbers = cited_numbers(answer, len(hits))
    study_log.record(message, [hits[i - 1][0].source for i in numbers], True)
    return answer + format_sources(hits, numbers)


def history_table():
    rows = study_log.recent(30)
    return [[t, q, s or "-", "yes" if a else "no"] for t, q, s, a in rows]


def topics_table():
    return [[s, n] for s, n in study_log.source_counts()]


with gr.Blocks(title="Course Copilot") as demo:
    gr.Markdown("# Course Copilot\nAsk about the AI Applications Development bootcamp. "
                "Answers come from the course slides and labs in `docs/`, with sources.")
    with gr.Tab("Chat"):
        gr.ChatInterface(
            fn=chat,
            examples=[
                "What do I need to do to get the certificate?",
                "Why would I run a model locally with Ollama?",
                "How should I choose a chunk size for RAG?",
            ],
        )
    with gr.Tab("Study history"):
        refresh = gr.Button("Refresh")
        history_df = gr.Dataframe(headers=["When", "Question", "Sources used", "Found in course?"],
                                  value=history_table, interactive=False, wrap=True)
        gr.Markdown("### Material you've studied most")
        topics_df = gr.Dataframe(headers=["Course file", "Questions"], value=topics_table,
                                 interactive=False)
        refresh.click(lambda: (history_table(), topics_table()), outputs=[history_df, topics_df])

if __name__ == "__main__":
    demo.launch()
