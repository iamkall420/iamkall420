#!/usr/bin/env python3
"""Xyvara Labs — daily profile content updater.

Rotates genuine, curated content into README.md between the
<!-- DAILY:START --> and <!-- DAILY:END --> markers:
  * an AI tool of the day (real open-source projects, real GitHub links)
  * a developer quote
  * the current date in IST (Asia/Kolkata)

Selection is deterministic by date, so re-running on the same day
produces byte-identical output (idempotent) and the workflow only
commits when the content actually changes.

Usage:
    python3 daily/update.py [--readme PATH] [--date YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo

    IST = ZoneInfo("Asia/Kolkata")
except Exception:  # pragma: no cover - very old Python fallback
    IST = timezone(timedelta(hours=5, minutes=30), name="IST")

START = "<!-- DAILY:START -->"
END = "<!-- DAILY:END -->"

# Curated list of real, well-known open-source AI tools.
# Every entry links to the project's actual GitHub repository.
TOOLS: list[tuple[str, str, str]] = [
    ("Ollama", "ollama/ollama", "Run large language models locally with a single command."),
    ("llama.cpp", "ggml-org/llama.cpp", "Fast LLM inference in pure C/C++ — the engine behind local AI."),
    ("Transformers", "huggingface/transformers", "State-of-the-art ML models for text, vision, audio and more."),
    ("Whisper", "openai/whisper", "Robust speech recognition trained on 680k hours of audio."),
    ("LangChain", "langchain-ai/langchain", "Build applications powered by large language models."),
    ("LlamaIndex", "run-llama/llama_index", "The data framework for connecting LLMs to your own data."),
    ("AutoGen", "microsoft/autogen", "A framework for building multi-agent AI applications."),
    ("CrewAI", "crewAIInc/crewAI", "Orchestrate role-playing, autonomous AI agent crews."),
    ("browser-use", "browser-use/browser-use", "Let AI agents browse and act on the web."),
    ("Aider", "Aider-AI/aider", "AI pair programming right inside your terminal."),
    ("Open WebUI", "open-webui/open-webui", "A self-hosted, user-friendly interface for local LLMs."),
    ("AnythingLLM", "Mintplex-Labs/anything-llm", "Local-first AI workspace with agents and RAG built in."),
    ("Stable Diffusion WebUI", "AUTOMATIC1111/stable-diffusion-webui", "The classic browser interface for Stable Diffusion."),
    ("ComfyUI", "comfyanonymous/ComfyUI", "Node-based interface for powerful diffusion workflows."),
    ("Segment Anything", "facebookresearch/segment-anything", "Promptable image segmentation from Meta AI."),
    ("Ultralytics YOLO", "ultralytics/ultralytics", "Real-time object detection, segmentation and tracking."),
    ("PyTorch", "pytorch/pytorch", "The deep-learning framework behind most modern AI research."),
    ("TensorFlow", "tensorflow/tensorflow", "Google's end-to-end machine-learning platform."),
    ("scikit-learn", "scikit-learn/scikit-learn", "Classic machine learning in Python, done right."),
    ("CLIP", "openai/CLIP", "Connects text and images in one shared embedding space."),
    ("Haystack", "deepset-ai/haystack", "Build production-ready LLM and RAG pipelines."),
    ("Dify", "langgenius/dify", "An open-source platform for LLM app development."),
    ("Flowise", "FlowiseAI/Flowise", "Drag-and-drop builder for LLM flows and agents."),
    ("n8n", "n8n-io/n8n", "Workflow automation with native AI capabilities."),
    ("AutoGPT", "Significant-Gravitas/AutoGPT", "The project that kicked off the autonomous-agent wave."),
    ("Continue", "continuedev/continue", "Open-source AI code assistant for VS Code and JetBrains."),
    ("LobeChat", "lobehub/lobe-chat", "A modern, extensible chat interface for LLMs."),
    ("Semantic Kernel", "microsoft/semantic-kernel", "Microsoft's SDK for building AI agents and apps."),
    ("LangGraph", "langchain-ai/langgraph", "Build stateful, multi-actor LLM applications as graphs."),
    ("Chroma", "chroma-core/chroma", "The open-source embedding database for AI apps."),
    ("Qdrant", "qdrant/qdrant", "High-performance vector search engine written in Rust."),
    ("Weaviate", "weaviate/weaviate", "An open-source vector database for semantic search."),
    ("Milvus", "milvus-io/milvus", "A cloud-native vector database built for scale."),
    ("vLLM", "vllm-project/vllm", "High-throughput, memory-efficient LLM serving."),
    ("Diffusers", "huggingface/diffusers", "Pretrained diffusion models for image, audio and video."),
    ("tiktoken", "openai/tiktoken", "OpenAI's fast BPE tokenizer for counting tokens."),
    ("FAISS", "facebookresearch/faiss", "Billion-scale similarity search from Meta AI."),
    ("Langfuse", "langfuse/langfuse", "Open-source LLM observability and evaluation."),
]

QUOTES: list[tuple[str, str]] = [
    ("Programs must be written for people to read, and only incidentally for machines to execute.", "Harold Abelson"),
    ("Simplicity is the soul of efficiency.", "Austin Freeman"),
    ("First, solve the problem. Then, write the code.", "John Johnson"),
    ("Code is like humor. When you have to explain it, it's bad.", "Cory House"),
    ("Make it work, make it right, make it fast.", "Kent Beck"),
    ("The best error message is the one that never shows up.", "Thomas Fuchs"),
    ("Premature optimization is the root of all evil.", "Donald Knuth"),
    ("Any fool can write code that a computer can understand. Good programmers write code that humans can understand.", "Martin Fowler"),
    ("Talk is cheap. Show me the code.", "Linus Torvalds"),
    ("Experience is the name everyone gives to their mistakes.", "Oscar Wilde"),
    ("In order to be irreplaceable, one must always be different.", "Coco Chanel"),
    ("Knowledge is power.", "Francis Bacon"),
    ("The only way to do great work is to love what you do.", "Steve Jobs"),
    ("Whether you think you can or you think you can't, you're right.", "Henry Ford"),
    ("It always seems impossible until it's done.", "Nelson Mandela"),
    ("The future depends on what you do today.", "Mahatma Gandhi"),
    ("Well done is better than well said.", "Benjamin Franklin"),
    ("What we achieve inwardly will change outer reality.", "Plutarch"),
    ("Quality is not an act, it is a habit.", "Aristotle"),
    ("An investment in knowledge pays the best interest.", "Benjamin Franklin"),
    ("Life is really simple, but we insist on making it complicated.", "Confucius"),
    ("It is during our darkest moments that we must focus to see the light.", "Aristotle"),
    ("Try not to become a man of success, but rather try to become a man of value.", "Albert Einstein"),
]


def today_ist() -> date:
    return datetime.now(IST).date()


def render(day: date) -> str:
    ordinal = day.toordinal()
    name, repo, blurb = TOOLS[ordinal % len(TOOLS)]
    quote, author = QUOTES[(ordinal * 7 + 3) % len(QUOTES)]
    pretty = day.strftime("%A, %d %B %Y")
    return (
        f"{START}\n"
        f"## 🌅 Daily at Xyvara Labs\n\n"
        f"**{pretty} (IST)**\n\n"
        f"### 🛠️ AI Tool of the Day: [{name}](https://github.com/{repo})\n\n"
        f"{blurb}\n\n"
        f"> \"{quote}\"\n"
        f"> — *{author}*\n\n"
        f"<sub>Updated automatically every day by [`daily/update.py`](daily/update.py) — real tools, real links, no filler.</sub>\n"
        f"{END}"
    )


def update_readme(text: str, day: date) -> str:
    block = render(day)
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)
    if pattern.search(text):
        return pattern.sub(lambda _m: block, text, count=1)
    # First run: insert before the chess section if present, else append.
    chess = "<!-- CHESS:START -->"
    if chess in text:
        return text.replace(chess, block + "\n\n---\n\n" + chess, 1)
    return text.rstrip("\n") + "\n\n---\n\n" + block + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--readme",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "README.md",
        help="Path to README.md (default: repo-root README.md)",
    )
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        default=None,
        help="Override date as YYYY-MM-DD (default: today in IST)",
    )
    args = parser.parse_args(argv)

    day = args.date or today_ist()
    original = args.readme.read_text(encoding="utf-8")
    updated = update_readme(original, day)
    if updated == original:
        print(f"No change for {day.isoformat()} (already up to date).")
        return 0
    args.readme.write_text(updated, encoding="utf-8")
    name = TOOLS[day.toordinal() % len(TOOLS)][0]
    print(f"Updated {args.readme} for {day.isoformat()} — tool of the day: {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
