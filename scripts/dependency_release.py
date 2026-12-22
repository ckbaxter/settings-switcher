#!/usr/bin/env python3
"""Bereitet ein Release vor, wenn sich seit dem letzten Tag nur Abhängigkeiten geändert haben.

  python3 scripts/dependency_release.py [--dry-run]

Geprüft wird seit dem Tag der aktuellen Version (Datei VERSION), was ins Image wandert:
  requirements.txt und Dockerfile (FROM) in runner/, editor/ und recorder/  → neues Patch-Release

Passt etwas davon, werden die Patch-Version in VERSION erhöht und ein Abschnitt in CHANGELOG.md ergänzt.
Committen, taggen und bauen übernimmt der Workflow „Abhängigkeits-Release“.

Übersprungen wird (mit Warnung), wenn die aktuelle Version noch keinen Tag hat, sich im Image auch etwas
anderes als Abhängigkeitsversionen geändert hat oder unter [Unreleased] schon etwas steht: Das wird von Hand mit
"make release" veröffentlicht.

Braucht die Git-Historie samt Tags (actions/checkout mit fetch-depth: 0).
In GitHub Actions landet die neue Version in $GITHUB_OUTPUT (version=…).
"""
import argparse
import os
import re
import subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = ("runner/requirements.txt", "editor/requirements.txt")
DOCKERFILES = ("runner/Dockerfile", "editor/Dockerfile", "recorder/Dockerfile")
IMAGE_PATHS = ("runner", "editor", "recorder", "shared")  # was ins Image wandert (VERSION ändert sich nur mit einem Release)


class Skip(Exception):
    pass


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def requirement_changes(old, new):
    def parse(text):
        pins = {}
        for line in text.splitlines():
            line = line.split("#")[0].strip()
            if not line:
                continue
            m = re.fullmatch(r"([A-Za-z0-9._\[\]-]+)==(\S+)", line)
            if not m:
                raise Skip(f"Zeile in requirements.txt ist keine feste Version: {line}")
            pins[m.group(1)] = m.group(2)
        return pins

    a, b = parse(old), parse(new)
    if a.keys() != b.keys():
        raise Skip("in requirements.txt wurden Pakete ergänzt oder entfernt")
    return [f"{p} {a[p]} → {b[p]}" for p in b if a[p] != b[p]]


def dockerfile_changes(old, new):
    def split(text):
        lines = text.splitlines()
        images = [ln.split()[1] for ln in lines if ln.startswith("FROM ")]
        return images, [ln for ln in lines if not ln.startswith("FROM ")]

    (old_images, old_rest), (new_images, new_rest) = split(old), split(new)
    if old_rest != new_rest or len(old_images) != len(new_images):
        raise Skip("im Dockerfile wurde mehr als das Basis-Image geändert")
    return [f"Basis-Image {a} → {b}" for a, b in zip(old_images, new_images) if a != b]


def dependency_changes(version):
    tag = f"v{version}"
    if not git("tag", "--list", tag).strip():
        raise Skip(f"Tag {tag} fehlt, diese Version ist noch nicht veröffentlicht")

    changed = set(git("diff", "--name-only", tag, "HEAD", "--", *IMAGE_PATHS).splitlines())
    other = changed - set(REQUIREMENTS) - set(DOCKERFILES)
    if other:
        raise Skip(f"seit {tag} wurde auch geändert: {', '.join(sorted(other))}")

    changes = []
    for files, compare in ((REQUIREMENTS, requirement_changes), (DOCKERFILES, dockerfile_changes)):
        for path in files:
            if path in changed:
                changes += compare(git("show", f"{tag}:{path}"), read(path))
    return list(dict.fromkeys(changes))  # gleiche Änderung in mehreren Dateien nur einmal


def add_entry(changelog, version, day, text):
    """Neuer Versionsabschnitt direkt unter einem leeren [Unreleased]."""
    m = re.search(r"^## \[Unreleased\][^\n]*\n(.*?)(?=^## \[|\Z)", changelog, re.M | re.S)
    if not m:
        raise Skip("Der Changelog hat keinen Abschnitt '## [Unreleased]'")
    if m.group(1).strip():
        raise Skip("unter [Unreleased] stehen schon Einträge")
    entry = f"\n## [{version}] - {day}\n\n### Geändert\n- {text}\n\n"
    return changelog[:m.start(1)] + entry + changelog[m.end(1):]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts schreiben")
    args = ap.parse_args()

    current = read("VERSION").strip()
    try:
        changes = dependency_changes(current)
        if not changes:
            print(f"Keine neuen Abhängigkeiten seit v{current}")
            return
        major, minor, patch = current.split(".")
        version = f"{major}.{minor}.{int(patch) + 1}"
        if git("tag", "--list", f"v{version}").strip():
            raise Skip(f"Tag v{version} existiert schon")
        text = f"Technische Komponenten im Hintergrund wurden aktualisiert ({', '.join(changes)})."
        changelog = add_entry(read("CHANGELOG.md"), version, date.today().isoformat(), text)
    except Skip as e:
        print(f"::warning::Kein Abhängigkeits-Release: {e}")
        return

    print(f"v{version}: {text}")
    if args.dry_run:
        return

    (ROOT / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    (ROOT / "VERSION").write_text(version + "\n", encoding="utf-8")

    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"version={version}\n")


if __name__ == "__main__":
    main()
