#!/usr/bin/env python3
"""Gibt den CHANGELOG-Abschnitt einer Version als Text für das GitHub-Release aus.

Aufruf: python3 .github/release_notes.py X.Y.Z

Der CHANGELOG ist auf feste Breite umbrochen. GitHub zeigt in Release-Texten jeden Umbruch an,
deshalb werden Fortsetzungszeilen wieder zusammengefügt.
"""
import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"


def release_notes(changelog: str, version: str) -> str:
    lines: list[str] = []
    inside = False
    for line in changelog.splitlines():
        if line.startswith("## "):
            inside = line.startswith(f"## [{version}]")
            continue
        if not inside:
            continue
        text = line.strip()
        # Eingerückt und kein eigener Listenpunkt: gehört an die Zeile davor.
        if text and line.startswith(" ") and not re.match(r"([-*+]|\d+\.) ", text) and lines and lines[-1]:
            lines[-1] += " " + text
        else:
            lines.append(line.rstrip())
    return "\n".join(lines).strip()


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Aufruf: release_notes.py X.Y.Z", file=sys.stderr)
        return 2
    notes = release_notes(CHANGELOG.read_text(encoding="utf-8"), argv[0])
    if not notes:
        print(f"Fehler: CHANGELOG.md hat keinen Text unter '## [{argv[0]}]'", file=sys.stderr)
        return 1
    print(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
