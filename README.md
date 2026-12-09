# Handwriting Transcriber

Paste, drag, or pick photos or PDFs of handwritten notes in a local browser page. Each upload is
transcribed and saved as one Markdown file in `transcripts/`. You can correct the text, save the edits,
and search across everything you have saved.

Everything runs on your own computer. Nothing is uploaded anywhere unless you choose the Claude API engine.

## Accuracy: read this first

The default engine is **Tesseract**, which is free and local. It was built for printed text.
On neat block print it does reasonably well. On cursive or messy handwriting it will make many mistakes
and sometimes return gibberish. Expect to correct its output.

Engines are swappable, so you can switch without changing anything else:

| Engine | Cost | Install size | Handwriting accuracy |
|---|---|---|---|
| Tesseract (default) | Free | Small | Poor to fair. Best on clear print. |
| EasyOCR (optional) | Free | About 1 to 2 GB (PyTorch) | Also weak on cursive. Worth comparing on your notes. |
| Claude API (optional) | Paid per page | Small | Much better on handwriting. Needs an API key. |

Tips that help any engine: shoot straight on, in good light, with the page filling the frame. Dark ink on white
paper works best.

## Install

You need Python 3.10 or newer.

### 1. Install the Tesseract program

**Mac** (with [Homebrew](https://brew.sh)):

```bash
brew install tesseract
```

**Windows**, either:

```powershell
winget install UB-Mannheim.TesseractOCR
```

or download the installer from <https://github.com/UB-Mannheim/tesseract/wiki> and keep the default install
folder (`C:\Program Files\Tesseract-OCR`). The app looks there automatically. If you installed somewhere else,
set `TESSERACT_CMD` to the full path of `tesseract.exe`.

### 2. Install the Python packages

**Mac:**

```bash
cd handwriting-transcriber
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows (PowerShell):**

```powershell
cd handwriting-transcriber
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell blocks the activate script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

## Run

With the virtual environment active:

```bash
python app.py
```

Your browser opens <http://127.0.0.1:5000>. Then:

1. Paste an image (Ctrl+V or Cmd+V), drag files onto the box, or click it to choose files. PNG, JPG, HEIC, WebP and PDF work.
2. Optionally type a title. It goes in the filename.
3. Click **Transcribe**. All queued files go into one Markdown file, in order, with a `## Page N` heading per page.
4. Fix mistakes in the text box and click **Save edits**.
5. Use **Search** on the right to find words across all saved transcripts.

Press Ctrl+C in the terminal to stop the app.

There is also a command line version:

```bash
python transcribe_cli.py page1.jpg page2.jpg notes.pdf --title "Board meeting"
```

## Output

Files are saved to `transcripts/` as `YYYY-MM-DD_HHMMSS_title.md`, with a small header:

```markdown
---
title: Board meeting
transcribed: 2026-12-09 14:30
sources: page1.jpg, page2.jpg
engine: tesseract
---

## Page 1
...
```

Set `TRANSCRIBER_OUTPUT_DIR` to save somewhere else, such as a Dropbox or OneDrive folder.
The `transcripts/` folder is git-ignored so your notes are never committed.

## Optional engines

Install from `requirements-optional.txt`, or just the one you want:

- **EasyOCR:** `pip install easyocr`. The first run downloads models.
- **Claude API:** `pip install anthropic`, then set `ANTHROPIC_API_KEY` before starting the app
  (Mac: `export ANTHROPIC_API_KEY=...`, Windows PowerShell: `$env:ANTHROPIC_API_KEY="..."`).
  Get a key at <https://console.anthropic.com>. It uses `claude-opus-5-5` by default.
  Set `TRANSCRIBER_MODEL` to change it.

The engine dropdown only enables engines that are set up, and says what is missing for the others.
Set `TRANSCRIBER_ENGINE` to choose the default.

## Files

- `app.py`: the local web server and page routes
- `templates/index.html`: the browser page
- `engines.py`: the OCR engines (add a new one by subclassing `Engine`)
- `transcriber.py`: runs an engine, saves Markdown, searches saved files
- `transcribe_cli.py`: command line entry point
