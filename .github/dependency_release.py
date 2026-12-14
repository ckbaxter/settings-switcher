#!/usr/bin/env python3
"""Bereitet ein Release vor, wenn sich seit dem letzten Tag nur Abhängigkeiten geändert haben.

  python3 .github/dependency_release.py [--dry-run]

Verglichen wird mit dem Tag v<VERSION>. Haben sich in den unten genannten requirements-Dateien
Versionen oder in den Dockerfiles die Base Images (FROM) geändert, werden VERSION (Patch) und
CHANGELOG.md angepasst. Einträge unter "Unreleased" wandern mit in die neue Version.
Committen, taggen und bauen übernimmt der Workflow "Abhängigkeits-Release".

Übersprungen wird (mit Warnung), wenn die aktuelle Version noch keinen Tag hat oder sich im
Image auch etwas anderes geändert hat: Das muss erst getestet und von Hand veröffentlicht werden.

Braucht die Git-Historie samt Tags. In GitHub Actions landet die neue Version in $GITHUB_OUTPUT.
"""
import argparse
import os
import re
import subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

IMAGE_PATHS = ["runner", "editor", "recorder", "shared"]
REQUIREMENTS = ["runner/requirements.txt", "editor/requirements.txt"]
DOCKERFILES = ["runner/Dockerfile", "editor/Dockerfile", "recorder/Dockerfile"]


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
            m = re.fullmatch(r"([A-Za-z0-9._\[\]-]+)\s*(?:==|>=|~=)\s*([A-Za-z0-9.+!*-]+)", line)
            if not m:
                raise Skip(f"Zeile in requirements nicht lesbar: {line}")
            pins[m.group(1)] = m.group(2)
        return pins

    a, b = parse(old), parse(new)
    if a.keys() != b.keys():
        raise Skip("in requirements wurden Pakete ergänzt oder entfernt")
    return [f"{p} {a[p]} → {b[p]}" for p in b if a[p] != b[p]]


def dockerfile_changes(old, new):
    def split(text):
        lines = text.splitlines()
        images = [ln.split()[1] for ln in lines if ln.startswith("FROM ")]
        return images, [ln for ln in lines if not ln.startswith("FROM ")]

    (old_images, old_rest), (new_images, new_rest) = split(old), split(new)
    if old_rest != new_rest or len(old_images) != len(new_images):
        raise Skip("in einem Dockerfile wurde mehr als das Base Image geändert")
    return [f"Basis-Image {a} → {b}" for a, b in zip(old_images, new_images) if a != b]


def dependency_changes(version):
    tag = f"v{version}"
    if not git("tag", "--list", tag).strip():
        raise Skip(f"Tag {tag} fehlt – diese Version ist noch nicht veröffentlicht")

    changed = set(git("diff", "--name-only", tag, "HEAD", "--", *IMAGE_PATHS).split())
    other = changed - set(REQUIREMENTS) - set(DOCKERFILES)
    if other:
        raise Skip(f"seit {tag} wurde auch geändert: {', '.join(sorted(other))}")

    changes = []
    for files, compare in ((REQUIREMENTS, requirement_changes), (DOCKERFILES, dockerfile_changes)):
        for path in files:
            if path in changed:
                changes += compare(git("show", f"{tag}:{path}"), read(path))
    return list(dict.fromkeys(changes))  # gleiche Änderung in mehreren Dateien nur einmal


def add_to_changelog(text, version, line, day):
    """Macht aus "Unreleased" plus der Abhängigkeits-Zeile den Abschnitt der neuen Version."""
    m = re.search(r"^## \[Unreleased\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.M | re.S)
    if not m:
        raise SystemExit("Fehler: CHANGELOG.md hat keinen Abschnitt '## [Unreleased]'")
    body = m.group(1).strip()
    if re.search(r"^### Geändert$", body, re.M):
        body = re.sub(r"^### Geändert\n", lambda _: f"### Geändert\n{line}\n", body, count=1, flags=re.M)
    else:
        body = f"{body}\n\n### Geändert\n{line}".strip()
    section = f"## [Unreleased]\n\n## [{version}] - {day}\n\n{body}\n\n"
    return text[:m.start()] + section + text[m.end():]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts schreiben")
    args = ap.parse_args()

    current = read("VERSION").strip()
    try:
        changes = dependency_changes(current)
    except Skip as e:
        print(f"::warning::Kein Release: {e}")
        return
    if not changes:
        print(f"Keine neuen Abhängigkeiten seit v{current}")
        return

    major, minor, patch = current.split(".")
    version = f"{major}.{minor}.{int(patch) + 1}"
    line = f"- Abhängigkeiten aktualisiert: {', '.join(changes)}."
    print(f"v{version}: {line[2:]}")
    if args.dry_run:
        return

    changelog = add_to_changelog(read("CHANGELOG.md"), version, line, date.today().isoformat())
    (ROOT / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    (ROOT / "VERSION").write_text(version + "\n", encoding="utf-8")

    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as f:
            f.write(f"version={version}\n")


if __name__ == "__main__":
    main()
