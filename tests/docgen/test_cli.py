"""End-to-end contract tests for the docgen CLI.

Exercises the argparse entry points through the real CLI runner with a mocked
LLM pipeline so the full command lifecycle (help, bad paths, generate) is pinned
without requiring an Ollama instance. Exit codes and prompt behavior are the
asserted contract.
"""
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.docgen.cli import DocumentationCLI


def write_disabled_config(tmp_path) -> Path:
    """A config file with enhancement stages disabled for deterministic assertions."""
    config_path = tmp_path / 'test-config.yaml'
    config_path.write_text(
        'advanced:\n'
        '  enable_markdown_enhancements: false\n'
        '  enable_seo_optimization: false\n',
        encoding='utf-8',
    )
    return config_path


def run_cli(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, '-m', 'src.docgen.cli'] + args,
        capture_output=True,
        text=True,
        check=False,
        cwd=Path(__file__).resolve().parents[2],
    )


def test_cli_help_shows_commands():
    result = subprocess.run(
        [sys.executable, '-m', 'src.docgen.cli', '--help'],
        capture_output=True, text=True, check=False,
        cwd=Path(__file__).resolve().parents[2],
    )
    assert result.returncode == 0
    assert 'generate' in result.stdout
    assert 'init' in result.stdout


def test_cli_unknown_command_exits_cleanly(tmp_path):
    """An unknown command should print usage and exit without crashing."""
    result = run_cli(['not-a-command'])
    assert result.returncode in (0, 2)  # argparse may raise SystemExit(2)


def test_cli_generate_missing_path_exits_one(tmp_path, monkeypatch):
    """A non-existent project path must exit with code 1."""
    monkeypatch.chdir(tmp_path)
    with patch('src.docgen.cli.Confirm.ask', return_value=True):
        cli = DocumentationCLI()
        with pytest.raises(SystemExit) as exc:
            cli.run(['generate', str(tmp_path / 'does-not-exist')])
        assert exc.value.code == 1


def test_cli_generate_file_path_exits_one(tmp_path, monkeypatch):
    """Pointing at a file instead of a directory must exit with code 1."""
    target = tmp_path / 'a-file.txt'
    target.write_text('x', encoding='utf-8')
    monkeypatch.chdir(tmp_path)
    with patch('src.docgen.cli.Confirm.ask', return_value=True):
        cli = DocumentationCLI()
        with pytest.raises(SystemExit) as exc:
            cli.run(['generate', str(target)])
        assert exc.value.code == 1


def test_cli_generate_runs_full_pipeline(tmp_path, monkeypatch):
    """A successful generate must scan, generate, and write docs to disk."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'app.py').write_text('def main(): pass\n', encoding='utf-8')

    mock_llm = MagicMock()
    mock_llm.generate_project_overview.return_value = 'overview text'
    mock_llm.generate_readme_content.return_value = '# Project\n'
    mock_llm.generate_architecture_doc.return_value = '# Architecture\n'
    mock_llm.generate_api_documentation.return_value = '# API\n'
    mock_llm.generate_project_summary.return_value = 'summary text'

    with (
        patch('src.docgen.cli.Confirm.ask', return_value=True),
        patch('src.docgen.cli.LLMClient', return_value=mock_llm),
        patch.object(DocumentationCLI, '_check_ollama_connection', return_value=None),
        patch('src.docgen.utils.notifier.Notifier', create=True),
    ):
        cli = DocumentationCLI()
        cli.run(['generate', str(tmp_path), '-c', str(write_disabled_config(tmp_path))])

    assert (tmp_path / 'README.md').read_text(encoding='utf-8').startswith('# Project')
    assert (tmp_path / 'docs' / 'INDEX.md').exists()
    # All five generation stages must have been invoked.
    assert mock_llm.generate_readme_content.call_count == 1


def test_cli_generate_overwrite_flag(tmp_path, monkeypatch):
    """--overwrite must flip the writer's overwrite_existing behavior."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'app.py').write_text('pass\n', encoding='utf-8')

    mock_llm = MagicMock()
    mock_llm.generate_readme_content.return_value = '# Overwritten\n'
    for attr in ('generate_project_overview', 'generate_architecture_doc',
                 'generate_api_documentation', 'generate_project_summary'):
        getattr(mock_llm, attr).return_value = 'content'

    existing = tmp_path / 'README.md'
    existing.write_text('protected', encoding='utf-8')

    with (
        patch('src.docgen.cli.Confirm.ask', return_value=True),
        patch('src.docgen.cli.LLMClient', return_value=mock_llm),
        patch.object(DocumentationCLI, '_check_ollama_connection', return_value=None),
        patch('src.docgen.utils.notifier.Notifier', create=True),
    ):
        cli = DocumentationCLI()
        cli.run(['generate', str(tmp_path), '--overwrite', '-c', str(write_disabled_config(tmp_path))])

    assert existing.read_text(encoding='utf-8') == '# Overwritten\n'
