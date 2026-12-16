"""Release packaging, contribution entry points and isolated verification tools."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest
import yaml

from app import __version__

ROOT = Path(__file__).resolve().parents[4]
WEB = ROOT / "web"


@pytest.fixture
def release_tool(monkeypatch):
    monkeypatch.syspath_prepend(str(WEB / "scripts"))
    import release
    return release


def test_release_version_tracks_api_and_both_npm_metadata_files(client, release_tool):
    assert release_tool.check_versions(ROOT) == __version__ == client.app.openapi()["info"]["version"]
    assert __version__ in release_tool.release_notes((ROOT / "CHANGELOG.md").read_text("utf-8"), __version__, None)


def test_release_rejects_stale_lock(tmp_path, release_tool):
    api = tmp_path / "web/backend/app"
    ui = tmp_path / "web/frontend"
    for directory in (api, ui):
        directory.mkdir(parents=True)
    (api / "__init__.py").write_text('__version__ = "1.2.3"')
    (ui / "package.json").write_text('{"version":"1.2.3"}')
    (ui / "package-lock.json").write_text('{"version":"1.2.3","packages":{"":{"version":"1.2.2"}}}')
    with pytest.raises(ValueError, match="differ"):
        release_tool.check_versions(tmp_path)


NOTES = "# Changes\n\n## Unreleased\n\nFuture\n\n## [1.2.3] - 2026-12-16\n\n### Fixed\n\n- Example\n\n## [1.0.0] - 2026-10-10\nOld"


def test_release_extracts_only_tagged_notes(release_tool):
    assert release_tool.release_notes(NOTES, "1.2.3", "v1.2.3") == "### Fixed\n\n- Example"


@pytest.mark.parametrize("tag,content", [
    ("v1.2.4", NOTES), ("v1.2.3", "## Unreleased\n"),
    ("v1.2.3", NOTES.replace("12-16", "02-30")),
    ("v1.2.3", NOTES.replace("### Fixed\n\n- Example", "")),
    ("v1.2.3", NOTES.replace("1.0.0", "1.2.3")),
])
def test_invalid_releases_do_not_make_drafts(release_tool, tag, content):
    with pytest.raises(ValueError):
        release_tool.release_notes(content, "1.2.3", tag)


def test_issue_forms_and_update_targets():
    github = ROOT / ".github"
    for kind in ("feature", "bug"):
        form = yaml.safe_load((github / f"ISSUE_TEMPLATE/{kind}.yml").read_text("utf-8"))
        fields = [part for part in form["body"] if part["type"] != "markdown"]
        assert fields and len({field["id"] for field in fields}) == len(fields)
        assert all(field["attributes"]["label"] for field in fields)
        assert any(field.get("validations", {}).get("required") for field in fields)
    updates = yaml.safe_load((github / "dependabot.yml").read_text("utf-8"))["updates"]
    targets = {"npm": "package.json", "pip": "requirements.txt", "docker": "Dockerfile",
               "github-actions": ".github/workflows/ci.yml"}
    for entry in updates:
        folders = entry.get("directories") or [entry["directory"]]
        for folder in folders:
            assert (ROOT / folder.lstrip("/") / targets[entry["package-ecosystem"]]).is_file()


def test_release_requires_green_ci_and_uses_pinned_actions():
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text("utf-8"))
    assert workflow["permissions"] == {"contents": "read"}
    jobs = workflow["jobs"]
    draft = jobs["draft-release"]
    assert "refs/tags/v" in draft["if"] and "push" in draft["if"]
    assert set(draft["needs"]) >= {"backend", "frontend", "tracking", "e2e", "docker", "postgres"}
    assert "--draft" in draft["steps"][-1]["run"] and "--verify-tag" in draft["steps"][-1]["run"]
    for job in jobs.values():
        for step in job["steps"]:
            if "uses" in step:
                assert re.fullmatch(r"[^@]+@[0-9a-f]{40}", step["uses"])


def test_stack_check_ignores_deployment_configuration(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(WEB / "scripts"))
    import test_compose
    for key in ("DATABASE_URL", "POSTGRES_PASSWORD", "TIDE_AUTH_ENABLED", "TIDE_MODEL_DIR",
                "TIDE_AI_PROVIDER", "OPENAI_API_KEY", "COMPOSE_FILE", "COMPOSE_PROJECT_NAME"):
        monkeypatch.setenv(key, "private")
    env = test_compose.isolated_environment(tmp_path)
    assert "TIDE_AUTH_ENABLED" not in env and "TIDE_AI_PROVIDER" not in env
    assert env["TIDE_MODEL_DIR"] == tmp_path.as_posix()
    assert "OPENAI_API_KEY" not in env and "DATABASE_URL" not in env and "COMPOSE_FILE" not in env
    assert env["POSTGRES_PASSWORD"] != "private" and env["TIDE_BIND_ADDRESS"] == "127.0.0.1"
    assert len({env[key] for key in ("POSTGRES_PORT", "TIDE_WEB_PORT", "TIDE_API_PORT")}) == 3


def test_synthetic_benchmark_cli_uses_private_storage(tmp_path):
    script = WEB / "backend/scripts/benchmark_pipeline.py"
    env = dict(os.environ, DATABASE_URL="invalid://should-not-be-used", STORAGE_ROOT=str(tmp_path / "untouched"))
    command = [sys.executable, str(script), "--seconds", "1", "--fps", "4", "--runs", "1", "--size", "160x120"]
    result = subprocess.run(command, cwd=tmp_path, env=env, check=True, timeout=60, capture_output=True)
    report = json.loads(result.stdout)
    assert not report["inference"] and report["median"] == report["runs"][0]
    assert report["median"]["frames_per_second"] > 0 and report["median"]["sampled_peak_rss_mib"] > 0
    assert not (tmp_path / "untouched").exists()
