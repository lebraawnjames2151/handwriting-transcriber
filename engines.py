"""OCR engines. Each engine turns a list of input files into Markdown text.

Engines are swappable: pick one in the web page, with --engine on the command line,
or set TRANSCRIBER_ENGINE. Only engines whose dependencies are installed are offered.
"""

from __future__ import annotations

import base64
import importlib.util
import io
import os
import shutil
from dataclasses import dataclass

from PIL import Image, ImageOps

try:  # iPhone photos are often HEIC
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:
    pass


@dataclass
class InputFile:
    filename: str
    data: bytes
    media_type: str

    @property
    def is_pdf(self) -> bool:
        return self.media_type == "application/pdf" or self.filename.lower().endswith(".pdf")


# ---------- shared helpers ----------

def pdf_to_images(data: bytes, scale: float = 300 / 72) -> list[Image.Image]:
    """Render each PDF page to an image (300 dpi). Uses pypdfium2, which needs no system install."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    try:
        return [page.render(scale=scale).to_pil() for page in pdf]
    finally:
        pdf.close()


def file_to_pages(f: InputFile) -> list[Image.Image]:
    if f.is_pdf:
        return pdf_to_images(f.data)
    img = Image.open(io.BytesIO(f.data))
    return [ImageOps.exif_transpose(img)]


def preprocess(img: Image.Image) -> Image.Image:
    """Grayscale, boost contrast, and upscale small images. Helps classic OCR on phone photos."""
    img = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=1)
    if max(img.size) < 1500:
        factor = 1500 / max(img.size)
        img = img.resize((int(img.width * factor), int(img.height * factor)), Image.LANCZOS)
    return img


def join_pages(texts: list[str]) -> str:
    if len(texts) == 1:
        return texts[0].strip()
    return "\n\n".join(f"## Page {i}\n\n{t.strip()}" for i, t in enumerate(texts, 1))


# ---------- engines ----------

class Engine:
    name = ""
    label = ""

    def available(self) -> tuple[bool, str]:
        raise NotImplementedError

    def transcribe(self, files: list[InputFile]) -> str:
        raise NotImplementedError


class TesseractEngine(Engine):
    name = "tesseract"
    label = "Tesseract (free, local)"

    def available(self):
        if not importlib.util.find_spec("pytesseract"):
            return False, "pip install pytesseract"
        import pytesseract

        cmd = os.environ.get("TESSERACT_CMD")
        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd
        elif not shutil.which("tesseract"):
            win_default = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
            if os.path.exists(win_default):
                pytesseract.pytesseract.tesseract_cmd = win_default
            else:
                return False, "Tesseract program not found. See README for install steps."
        return True, ""

    def transcribe(self, files):
        import pytesseract

        texts = []
        for f in files:
            for page in file_to_pages(f):
                texts.append(pytesseract.image_to_string(preprocess(page), config="--psm 3"))
        return join_pages(texts)


class EasyOCREngine(Engine):
    name = "easyocr"
    label = "EasyOCR (free, local, large download)"
    _reader = None

    def available(self):
        if not importlib.util.find_spec("easyocr"):
            return False, "pip install easyocr"
        return True, ""

    def transcribe(self, files):
        import easyocr
        import numpy as np

        if EasyOCREngine._reader is None:
            EasyOCREngine._reader = easyocr.Reader(["en"], verbose=False)
        texts = []
        for f in files:
            for page in file_to_pages(f):
                # paragraph=True groups nearby words into lines/blocks in reading order
                lines = EasyOCREngine._reader.readtext(np.array(preprocess(page)), detail=0, paragraph=True)
                texts.append("\n".join(lines))
        return join_pages(texts)


CLAUDE_SYSTEM_PROMPT = """You transcribe handwritten notes into text.

Rules:
- Transcribe exactly what is written. Do not fix spelling or grammar, summarize, or add content.
- Keep the original structure: line breaks, bullet points, numbered lists, indentation, headings.
- Use Markdown only to mirror structure (lists, headings, tables, underlines as emphasis).
- Mark words you cannot read as [illegible]. Mark uncertain readings as [word?].
- Note crossed-out text as ~~text~~ when legible.
- Describe drawings, diagrams, or arrows briefly in brackets, e.g. [Diagram: arrow from "cost" to "margin"].
- Include text in margins, labelled [Margin: ...].
- When there are several pages or images, start each with a heading "## Page N".
- Output only the transcription. No preamble or commentary."""


class ClaudeEngine(Engine):
    """Paid, much more accurate on handwriting. Needs an Anthropic API key."""

    name = "claude"
    label = "Claude API (paid, most accurate)"
    MAX_IMAGE_BYTES = 4_500_000  # API limit is 5 MB per image
    MAX_IMAGE_SIDE = 4000  # API limit is 8000 px
    NATIVE = {"image/jpeg", "image/png", "image/gif", "image/webp"}

    def available(self):
        if not importlib.util.find_spec("anthropic"):
            return False, "pip install anthropic"
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return False, "Set ANTHROPIC_API_KEY"
        return True, ""

    def _image_block(self, f: InputFile) -> dict:
        data, media_type = f.data, f.media_type
        img = None
        convert = media_type not in self.NATIVE
        if not convert:
            img = Image.open(io.BytesIO(data))
            convert = len(data) > self.MAX_IMAGE_BYTES or max(img.size) > self.MAX_IMAGE_SIDE
        if convert:
            img = ImageOps.exif_transpose(img or Image.open(io.BytesIO(data))).convert("RGB")
            img.thumbnail((self.MAX_IMAGE_SIDE, self.MAX_IMAGE_SIDE))
            quality = 90
            while True:
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=quality)
                if buf.tell() <= self.MAX_IMAGE_BYTES or quality <= 50:
                    break
                quality -= 10
            data, media_type = buf.getvalue(), "image/jpeg"
        return {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                            "data": base64.standard_b64encode(data).decode()}}

    def transcribe(self, files):
        import anthropic

        content = []
        for f in files:
            if f.is_pdf:
                content.append({"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                                               "data": base64.standard_b64encode(f.data).decode()}})
            else:
                content.append(self._image_block(f))
        content.append({"type": "text", "text": "Transcribe the handwritten notes above."})

        client = anthropic.Anthropic()
        with client.beta.messages.stream(
            model=os.environ.get("TRANSCRIBER_MODEL", "claude-opus-5-5"),
            max_tokens=64000,
            system=CLAUDE_SYSTEM_PROMPT,
            output_config={"effort": os.environ.get("TRANSCRIBER_EFFORT", "medium")},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": content}],
        ) as stream:
            message = stream.get_final_message()

        if message.stop_reason == "refusal":
            raise RuntimeError("Claude declined to transcribe these files.")
        text = "".join(b.text for b in message.content if b.type == "text").strip()
        if message.stop_reason == "max_tokens":
            text += "\n\n[Cut off: output limit reached. Split the upload into smaller batches.]"
        return text


ENGINES: dict[str, Engine] = {e.name: e for e in (TesseractEngine(), EasyOCREngine(), ClaudeEngine())}


def engine_status() -> list[dict]:
    out = []
    for e in ENGINES.values():
        ok, why = e.available()
        out.append({"name": e.name, "label": e.label, "available": ok, "reason": why})
    return out


def default_engine() -> str:
    wanted = os.environ.get("TRANSCRIBER_ENGINE")
    if wanted in ENGINES:
        return wanted
    for e in ENGINES.values():
        if e.available()[0]:
            return e.name
    return "tesseract"
