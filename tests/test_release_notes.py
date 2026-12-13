"""Text des GitHub-Releases aus dem CHANGELOG (.github/release_notes.py)."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("release_notes", ROOT / ".github" / "release_notes.py")
release_notes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_notes)

CHANGELOG = """# Changelog

## [Unreleased]

## [1.10.0] - 2026-02-01

### Hinzugefügt
- Erster Punkt, der über
  zwei Zeilen geht.
  - Unterpunkt, ebenfalls
    umbrochen.
- Zweiter Punkt.

## [1.1.0] - 2026-01-01

### Behoben
- Alt.
"""


def test_abschnitt_der_version_ohne_umbrueche():
    assert release_notes.release_notes(CHANGELOG, "1.10.0") == (
        "### Hinzugefügt\n"
        "- Erster Punkt, der über zwei Zeilen geht.\n"
        "  - Unterpunkt, ebenfalls umbrochen.\n"
        "- Zweiter Punkt."
    )


def test_letzter_abschnitt_und_keine_verwechslung():
    assert release_notes.release_notes(CHANGELOG, "1.1.0") == "### Behoben\n- Alt."


def test_fehlende_oder_leere_version():
    assert release_notes.release_notes(CHANGELOG, "1.1") == ""
    assert release_notes.release_notes(CHANGELOG, "Unreleased") == ""
    assert release_notes.main(["9.9.9"]) == 1
