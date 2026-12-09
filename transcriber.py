"""Run an engine on uploaded files, save one Markdown file per upload, and search saved transcripts."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from engines import ENGINES, InputFile, default_engine  # noqa: F401  (InputFile re-exported)

OUTPUT_DIR = Path(os.environ.get("TRANSCRIBER_OUTPUT_DIR", Path(__file__).parent / "transcripts"))


@dataclass
class Result:
    text: str
    path: Path
    engine: str


def _slug(text: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return s[:60] or "notes"


def transcribe(files: list[InputFile], title: str = "", engine: str | None = None) -> Result:
    if not files:
        raise ValueError("No files provided.")
    engine = engine or default_engine()
    if engine not in ENGINES:
        raise ValueError(f"Unknown engine: {engine}")
    ok, why = ENGINES[engine].available()
    if not ok:
        raise RuntimeError(f"{ENGINES[engine].label} is not set up: {why}")
    text = ENGINES[engine].transcribe(files)
    path = save(text, files, title, engine)
    return Result(text=text, path=path, engine=engine)


def save(text: str, files: list[InputFile], title: str, engine: str) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    title = title or Path(files[0].filename).stem
    path = OUTPUT_DIR / f"{now:%Y-%m-%d_%H%M%S}_{_slug(title)}.md"
    header = (
        "---\n"
        f"title: {title}\n"
        f"transcribed: {now:%Y-%m-%d %H:%M}\n"
        f"sources: {', '.join(f.filename for f in files)}\n"
        f"engine: {engine}\n"
        "---\n\n"
    )
    path.write_text(header + text + "\n", encoding="utf-8")
    return path


def update_body(name: str, text: str) -> Path:
    """Replace a saved transcript's text, keeping its header. Used to save manual corrections."""
    path = OUTPUT_DIR / Path(name).name
    if path.suffix != ".md" or not path.exists():
        raise FileNotFoundError(name)
    old = path.read_text(encoding="utf-8")
    header = ""
    if old.startswith("---\n"):
        end = old.find("\n---\n", 4)
        if end != -1:
            header = old[: end + 5] + "\n"
    path.write_text(header + text.strip() + "\n", encoding="utf-8")
    return path


def search(query: str, context: int = 60) -> list[dict]:
    """Case-insensitive search across saved transcripts. All words must appear in a file."""
    words = [w.lower() for w in query.split() if w]
    if not words or not OUTPUT_DIR.exists():
        return []
    results = []
    for p in sorted(OUTPUT_DIR.glob("*.md"), reverse=True):
        text = p.read_text(encoding="utf-8", errors="replace")
        low = text.lower()
        if not all(w in low for w in words):
            continue
        snippets = []
        for m in re.finditer(re.escape(words[0]), low):
            s, e = max(0, m.start() - context), min(len(text), m.end() + context)
            snippets.append(("…" if s else "") + text[s:e].replace("\n", " ") + ("…" if e < len(text) else ""))
            if len(snippets) == 3:
                break
        results.append({"file": p.name, "hits": low.count(words[0]), "snippets": snippets})
    return results
