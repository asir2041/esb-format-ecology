"""Bundle project source files into one text file for submission."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "ALL_PROJECT_CODE.txt"

INCLUDE_EXT = {".py", ".html", ".css", ".js", ".md", ".txt", ".yml", ".yaml", ".json", ".xml", ".csv", ".toml", ".ini", ".cfg"}
EXCLUDE_PARTS = {"__pycache__", ".git", "instance", ".venv", "venv", "node_modules"}
EXCLUDE_NAMES = {"bootstrap.min.css", "bootstrap.bundle.min.js", "chart.umd.min.js", "ALL_PROJECT_CODE.txt"}
EXCLUDE_PREFIXES = ("ПЗ_", "Defense_Presentation_")


def main() -> None:
    files = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        if any(part in EXCLUDE_PARTS for part in p.parts):
            continue
        if p.name in EXCLUDE_NAMES or p.name.startswith(EXCLUDE_PREFIXES):
            continue
        if p.suffix.lower() not in INCLUDE_EXT and p.name != ".env.example":
            continue
        # skip generated binary docs
        if p.suffix.lower() in {".png", ".pdf", ".docx", ".pptx", ".zip", ".db"}:
            continue
        files.append(p)

    OUT.parent.mkdir(exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        f.write("ESB FORMAT ECOLOGY - FULL PROJECT SOURCE LISTING\n")
        f.write("Project: coursework (Flask)\n")
        f.write("Note: vendored minified libraries (bootstrap/chart.js) are excluded from this listing.\n\n")
        f.write("FILES INCLUDED:\n")
        for p in files:
            f.write(f"- {p.relative_to(ROOT).as_posix()}\n")
        for p in files:
            rel = p.relative_to(ROOT).as_posix()
            f.write("\n" + "=" * 90 + "\n")
            f.write(f"FILE: {rel}\n")
            f.write("=" * 90 + "\n")
            try:
                f.write(p.read_text(encoding="utf-8", errors="replace"))
            except Exception as e:
                f.write(f"[could not read: {e}]")
            if not str(p).endswith("\n"):
                f.write("\n")

    print(f"files={len(files)}")
    print(f"out={OUT} bytes={OUT.stat().st_size}")


if __name__ == "__main__":
    main()
