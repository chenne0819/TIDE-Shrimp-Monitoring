"""Check versions without loading the API or connecting to a database."""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import runpy

ROOT = Path(__file__).resolve().parents[2]
VERSION = r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}"


def check_versions(root: Path) -> str:
    version = runpy.run_path(str(root / "web/backend/app/__init__.py"))["__version__"]
    if not re.fullmatch(VERSION, version):
        raise ValueError("Expected a numeric major.minor.patch version")
    frontend = root / "web/frontend"
    manifest = json.loads((frontend / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((frontend / "package-lock.json").read_text(encoding="utf-8"))
    if any(item["version"] != version for item in (manifest, lock, lock["packages"][""])):
        raise ValueError("API, frontend and lockfile versions differ")
    return version


def release_notes(changelog: str, version: str, tag: str | None) -> str:
    sections = re.split(r"(?m)^## ", changelog)[1:]
    if not sections or sections[0].splitlines()[0] != "Unreleased":
        raise ValueError("The first changelog section must be Unreleased")
    if tag is None:
        return f"Version {version} matches across the API, frontend and lockfile."
    if tag != f"v{version}":
        raise ValueError(f"Expected tag v{version}")
    if len(sections) < 2:
        raise ValueError(f"Missing release notes for {tag}")
    title, _, body = sections[1].partition("\n")
    heading = re.fullmatch(r"\[" + re.escape(version) + r"\] - (\d{4}-\d{2}-\d{2})", title)
    if not heading or not body.strip():
        raise ValueError(f"Expected a dated, nonempty entry for {tag} immediately after Unreleased")
    date.fromisoformat(heading[1])
    if any(section.startswith(f"[{version}]") for section in sections[2:]):
        raise ValueError(f"Duplicate changelog entry for {tag}")
    return body.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Require dated notes for this tag and write them to stdout")
    args = parser.parse_args()
    try:
        print(release_notes((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), check_versions(ROOT), args.tag))
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
