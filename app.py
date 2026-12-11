"""
Course Copilot - Step 1 skeleton.

A Gradio chat UI that sends questions to an LLM on Groq.
Step 2 will add RAG over the files in docs/ so answers cite the slides.
"""

import os

import gradio as gr
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

API_KEY = os.environ.get("GROQ_API_KEY")
MODEL = os.environ.get("GROQ_MODEL", "qwen/qwen3.8-27b")
HISTORY_TURNS = 6  # how many recent messages the model sees

SYSTEM_PROMPT = (
    "You are Course Copilot, a study assistant for the DigiPen Singapore "
    "'AI Applications Development' bootcamp (7-18 Dec 2026). "
    "Help the student understand course topics: AI APIs, prompt and context "
    "engineering, harness engineering, RAG, memory, evaluations, MCP and agents. "
    "Be concise and accurate. If you are not sure, say so instead of guessing."
)

if not API_KEY:
    raise SystemExit(
        "GROQ_API_KEY not found. Copy .env.example to .env and add your key."
    )

client = Groq(api_key=API_KEY)


def build_messages(message: str, history: list[dict]) -> list[dict]:
    """System prompt + the last few turns + the new question."""
    recent = [
        {"role": m["role"], "content": m["content"]}
        for m in history[-HISTORY_TURNS:]
        if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)
    ]
    return [{"role": "system", "content": SYSTEM_PROMPT}, *recent,
            {"role": "user", "content": message}]


def chat(message: str, history: list[dict]) -> str:
    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=build_messages(message, history),
            temperature=0.3,
            max_tokens=1024,
        )
        return response.choices[0].message.content
    except Exception as exc:  # show API errors in the chat instead of crashing
        return f"Sorry, the model call failed: {exc}"


demo = gr.ChatInterface(
    fn=chat,
    title="Course Copilot",
    description="Ask me anything about the AI Applications Development bootcamp.",
    examples=[
        "What is the difference between prompt engineering and context engineering?",
        "Explain RAG in simple terms.",
        "What do I need to do to get the certificate?",
    ],
)

if __name__ == "__main__":
    demo.launch()
