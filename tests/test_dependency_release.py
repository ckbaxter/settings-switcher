"""Skript scripts/dependency_release.py gegen ein erfundenes Git-Repo."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "dependency_release.py"
pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git fehlt")

CHANGELOG = "# Changelog\n\n## [Unreleased]\n\n## [1.2.3] - 2026-01-01\n\n### Behoben\n- etwas\n"
DOCKERFILE = "FROM python:3.15-slim\nCMD [\"python\", \"app.py\"]\n"


def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                    "-c", "tag.gpgsign=false", *args], cwd=repo, check=True, capture_output=True)


def write(repo, path, text):
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text(text, encoding="utf-8")


def commit(repo, **files):
    for path, text in files.items():
        write(repo, {"req": "runner/requirements.txt", "req2": "editor/requirements.txt", "docker": "runner/Dockerfile",
                     "docker2": "recorder/Dockerfile", "app": "shared/schema.py",
                     "log": "CHANGELOG.md"}[path], text)
    git(repo, "add", "-A")
    git(repo, "commit", "-m", "x")


@pytest.fixture
def repo(tmp_path):
    write(tmp_path, "scripts/dependency_release.py", SCRIPT.read_text(encoding="utf-8"))
    write(tmp_path, "VERSION", "1.2.3\n")
    git(tmp_path, "init", "-q")
    commit(tmp_path, req="flask==3.1.0\n", req2="flask==3.1.0\n", docker=DOCKERFILE, docker2=DOCKERFILE, app="x = 1\n", log=CHANGELOG)
    git(tmp_path, "tag", "-a", "v1.2.3", "-m", "x")
    return tmp_path


def run(repo, *args):
    r = subprocess.run([sys.executable, str(repo / "scripts" / "dependency_release.py"), *args],
                       capture_output=True, text=True, encoding="utf-8", timeout=60,
                       env={"PATH": __import__("os").environ["PATH"], "PYTHONIOENCODING": "utf-8"})
    assert r.returncode == 0, r.stderr
    version = (repo / "VERSION").read_text(encoding="utf-8").strip()
    return r.stdout, version, (repo / "CHANGELOG.md").read_text(encoding="utf-8")


def test_release_bei_neuen_abhaengigkeiten(repo):
    new = DOCKERFILE.replace("3.15", "3.16")
    commit(repo, req="flask==3.1.1\n", req2="flask==3.1.1\n", docker=new, docker2=new)
    _, version, log = run(repo)
    assert version == "1.2.4"
    assert "## [Unreleased]\n\n## [1.2.4] - " in log
    assert "(flask 3.1.0 → 3.1.1, Basis-Image python:3.15-slim → python:3.16-slim)." in log
    assert log.endswith("## [1.2.3] - 2026-01-01\n\n### Behoben\n- etwas\n")


def test_dry_run_schreibt_nichts(repo):
    commit(repo, req="flask==3.1.1\n")
    out, version, log = run(repo, "--dry-run")
    assert "v1.2.4:" in out
    assert (version, log) == ("1.2.3", CHANGELOG)


def test_ohne_neue_abhaengigkeiten(repo):
    out, version, _ = run(repo)
    assert "Keine neuen Abhängigkeiten" in out and version == "1.2.3"


@pytest.mark.parametrize("files, grund", [
    ({"req": "flask==3.1.1\n", "app": "x = 2\n"}, "shared/schema.py"),
    ({"req": "flask==3.1.1\nnew==1.0\n"}, "ergänzt oder entfernt"),
    ({"req": "flask>=3.1.1\n"}, "keine feste Version"),
    ({"docker": DOCKERFILE + "USER nobody\n"}, "mehr als das Basis-Image"),
    ({"req": "flask==3.1.1\n", "log": CHANGELOG.replace("[Unreleased]\n", "[Unreleased]\n- Neu\n")}, "schon Einträge"),
])
def test_uebersprungen(repo, files, grund):
    commit(repo, **files)
    out, version, _ = run(repo)
    assert "::warning::" in out and grund in out
    assert version == "1.2.3"
