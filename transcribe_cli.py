"""Command line use: python transcribe_cli.py page1.jpg page2.jpg notes.pdf --title "Meeting notes"."""

import argparse
import mimetypes
from pathlib import Path

import engines
import transcriber


def main() -> None:
    p = argparse.ArgumentParser(description="Transcribe handwritten notes (images or PDFs) into a Markdown file.")
    p.add_argument("files", nargs="+", type=Path, help="Images or PDFs, transcribed together in the order given")
    p.add_argument("--title", default="", help="Title used in the output filename")
    p.add_argument("--engine", choices=list(engines.ENGINES), help="OCR engine (default: first one set up)")
    args = p.parse_args()

    inputs = [
        engines.InputFile(
            filename=f.name,
            data=f.read_bytes(),
            media_type=mimetypes.guess_type(f.name)[0] or "application/octet-stream",
        )
        for f in args.files
    ]
    result = transcriber.transcribe(inputs, title=args.title, engine=args.engine)
    print(result.text)
    print(f"\nSaved to {result.path}")


if __name__ == "__main__":
    main()
