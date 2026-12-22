"""Tests for the RepoLens CLI interface across all subcommands."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from repolens import __version__
from repolens.cli import main
from repolens.engine import RepoLensEngine


def test_cli_version():
    runner = CliRunner()
    result = runner.invoke(main, ["--version"])
    assert result.exit_code == 0
    assert f"repolens, version {__version__}" in result.output
    assert "repolens, version 0.1.2" in result.output


def test_cli_help():
    runner = CliRunner()
    result = runner.invoke(main, ["--help"])
    assert result.exit_code == 0
    assert "Understand how a codebase works" in result.output
    assert "scan" in result.output
    assert "onboard" in result.output
    assert "hotspots" in result.output
    assert "map" in result.output
    assert "explain" in result.output


def test_cli_full_report_terminal(tmp_path: Path):
    (tmp_path / "README.md").write_text("# Test Repo\n", encoding="utf-8")
    (tmp_path / "main.py").write_text("def run():\n    pass\nif __name__ == '__main__':\n    run()\n", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(main, [str(tmp_path)])
    assert result.exit_code == 0
    assert "RepoLens" in result.output
    assert "RECOMMENDED READING ORDER" in result.output
    assert "APPLICATION ENTRY POINTS" in result.output


def test_cli_onboard_command(tmp_path: Path):
    (tmp_path / "README.md").write_text("# Test Repo\n", encoding="utf-8")
    (tmp_path / "main.py").write_text("print('test')", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(main, ["onboard", str(tmp_path)])
    assert result.exit_code == 0
    assert "YOUR FIRST 30 MINUTES" in result.output
    assert "0-3 min" in result.output
    assert "README.md" in result.output


def test_cli_hotspots_command(tmp_path: Path):
    (tmp_path / "main.py").write_text("import utils\n", encoding="utf-8")
    (tmp_path / "utils.py").write_text("def h(): pass\n", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(main, ["hotspots", str(tmp_path)])
    assert result.exit_code == 0
    assert "Structural Code Hotspots" in result.output


def test_cli_map_command(tmp_path: Path):
    (tmp_path / "main.py").write_text("from . import utils\n", encoding="utf-8")
    (tmp_path / "utils.py").write_text("x = 1\n", encoding="utf-8")

    runner = CliRunner()
    res_mermaid = runner.invoke(main, ["map", str(tmp_path), "--format", "mermaid"])
    assert res_mermaid.exit_code == 0
    assert "graph TD" in res_mermaid.output

    res_dot = runner.invoke(main, ["map", str(tmp_path), "--format", "dot"])
    assert res_dot.exit_code == 0
    assert "digraph" in res_dot.output


def test_cli_explain_command(tmp_path: Path):
    (tmp_path / "service.py").write_text("class MyService:\n    def do_work(self): pass\n", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(main, ["explain", "service.py", "--repo", str(tmp_path)])
    assert result.exit_code == 0
    assert "RepoLens Explain: service.py" in result.output
    assert "MyService" in result.output


def test_cli_report_json(tmp_path: Path):
    (tmp_path / "README.md").write_text("# Test Repo\n", encoding="utf-8")
    (tmp_path / "main.py").write_text("x = 10\n", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(main, ["report", str(tmp_path), "--format", "json"])
    assert result.exit_code == 0

    data = json.loads(result.output)
    assert "summary" in data
    assert "reading_order" in data
    assert "onboarding" in data
    assert "graph" in data


@pytest.mark.parametrize(
    ("command", "flag", "heading"),
    [("report", "--output", "Project:"), ("onboard", "-o", "YOUR FIRST 30 MINUTES")],
)
def test_cli_text_output(tmp_path: Path, command: str, flag: str, heading: str):
    repo = tmp_path / "demo"
    repo.mkdir()
    (repo / "README.md").write_text("# Test Repo\n", encoding="utf-8")
    runner = CliRunner()
    args = [command, str(repo)]
    default = runner.invoke(main, args)
    assert default.exit_code == 0
    assert heading in default.output

    dest = tmp_path / "résumé notes.txt"
    result = runner.invoke(main, [*args, flag, str(dest)], env={"FORCE_COLOR": "1"})
    assert result.exit_code == 0
    assert result.output == ""
    text = dest.read_text(encoding="utf-8")
    assert heading in text
    assert "-" * 60 in text
    assert "\x1b" not in text


@pytest.mark.parametrize(
    ("args", "flag"),
    [(["report", "--format", "json"], "-o"), (["onboard", "--json"], "--output")],
)
def test_cli_json_output_matches_stdout(tmp_path: Path, args: list[str], flag: str):
    (tmp_path / "main.py").write_text("x = 10\n", encoding="utf-8")
    runner = CliRunner()
    default = runner.invoke(main, [*args, str(tmp_path)])
    assert default.exit_code == 0

    # A new report inside the repository must not appear in its own scan.
    dest = tmp_path / "analysis.txt"
    result = runner.invoke(main, [*args, str(tmp_path), flag, str(dest)])
    assert result.exit_code == 0
    assert result.output == ""
    assert json.loads(dest.read_text(encoding="utf-8")) == json.loads(default.output)


@pytest.mark.parametrize("command", ["report", "onboard"])
def test_cli_output_write_error(tmp_path: Path, command: str):
    dest = tmp_path / "missing" / "report.txt"
    result = CliRunner().invoke(main, [command, str(tmp_path), "-o", str(dest)])
    assert result.exit_code == 1
    assert "Cannot write report" in result.output
    assert "report.txt" in result.output


@pytest.mark.parametrize("command", ["report", "onboard"])
def test_cli_output_survives_failed_analysis(tmp_path: Path, command: str, monkeypatch):
    def fail_analysis(self):
        raise ValueError("analysis failed")

    monkeypatch.setattr(RepoLensEngine, "analyze", fail_analysis)
    dest = tmp_path / "previous.txt"
    dest.write_text("previous report", encoding="utf-8")
    result = CliRunner().invoke(main, [command, str(tmp_path), "-o", str(dest)])
    assert result.exit_code != 0
    assert dest.read_text(encoding="utf-8") == "previous report"


def test_cli_ignore_flag(tmp_path: Path):
    (tmp_path / "README.md").write_text("# Test Repo\n", encoding="utf-8")
    (tmp_path / "main.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "secret.py").write_text("key = 'secret'\n", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(main, [str(tmp_path), "-i", "secret.py", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    scanned_files = [f["rel_path"] for f in data["files"]]
    assert "main.py" in scanned_files
    assert "secret.py" not in scanned_files


def test_cli_invalid_input_returns_nonzero():
    """Verifies that invalid or non-existent paths return appropriate non-zero exit codes."""
    runner = CliRunner()
    result = runner.invoke(main, ["non_existent_directory_12345"])
    assert result.exit_code != 0


def test_cli_unicode_and_spaces_json_output(tmp_path: Path):
    """Verifies that JSON output remains completely valid when paths contain spaces and Unicode characters."""
    special_dir = tmp_path / "Repo with spaces & 🚀 unicode"
    special_dir.mkdir()
    (special_dir / "módulo_principal.py").write_text("x = 'café'\n", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(main, ["report", str(special_dir), "--format", "json"])
    assert result.exit_code == 0

    data = json.loads(result.output)
    assert "summary" in data
    assert any("módulo_principal.py" in f["rel_path"] for f in data["files"])


def test_cli_python_m_execution():
    """Verifies that python -m repolens works seamlessly via __main__.py."""
    import subprocess
    import sys

    res = subprocess.run(
        [sys.executable, "-m", "repolens", "--version"],
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0
    assert "repolens, version" in res.stdout


def test_cli_root_format_option(tmp_path: Path):
    """Verifies that the root CLI invocation accepts --format json directly."""
    (tmp_path / "README.md").write_text("# Test Repo\n", encoding="utf-8")
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")

    runner = CliRunner()
    result = runner.invoke(main, [str(tmp_path), "--format", "json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert "summary" in data
    assert "modules" in data
    assert "app.py" in data["modules"]

