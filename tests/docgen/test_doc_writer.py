"""Contract tests for the DocumentationWriter output stage.

Pins how generated documentation actually lands on disk: directory creation,
file selection from workflow state, the overwrite guard, and the lazy enhancer
wiring. The LLM chain is completely bypassed — tests inject synthetic state.
"""
from pathlib import Path

from src.docgen.core.config import Config
from src.docgen.generators.doc_writer import DocumentationWriter


def _make_writer(config: Config) -> DocumentationWriter:
    writer = DocumentationWriter(config)
    return writer


def _base_state(**overrides) -> dict:
    state = {
        'analysis': {
            'name': 'test-project',
            'languages': {'Python': 2},
            'frameworks': [],
        },
        'readme': '# Test Project\nA readme body.\n',
        'architecture_doc': '# Architecture\nAn architecture body.\n',
        'summary': 'A concise project summary.\n',
        'api': '# API\nEndpoints here.\n',
        'contributing': '# Contributing\nRules.\n',
    }
    state.update(overrides)
    return state


def test_writer_creates_docs_directory_and_files(tmp_path: Path):
    """A successful write must create the docs directory and report each file."""
    config = Config()
    writer = _make_writer(config)
    written = writer.write_documentation(str(tmp_path), _base_state())
    assert (tmp_path / 'README.md').exists()
    assert (tmp_path / 'docs' / 'ARCHITECTURE.md').exists()
    assert (tmp_path / 'docs' / 'INDEX.md').exists()
    assert (tmp_path / 'SUMMARY.md').exists()
    assert 'README.md' in written
    assert 'INDEX.md' in written
    # Docs directory should exist with at least INDEX and ARCHITECTURE
    assert (tmp_path / 'docs').is_dir()
    assert (tmp_path / 'docs' / 'CONTRIBUTING.md').exists()


def test_writer_skips_readme_when_disabled(tmp_path: Path):
    """create_readme=false must not touch the README at all."""
    config = Config()
    config.set('output', 'create_readme', value=False)
    written = _make_writer(config).write_documentation(str(tmp_path), _base_state())
    assert not (tmp_path / 'README.md').exists()
    assert 'README.md' not in written


def test_writer_skips_files_when_state_missing(tmp_path: Path):
    """Missing sections in workflow state must not crash or emit empty docs."""
    config = Config()
    written = _make_writer(config).write_documentation(
        str(tmp_path), {'analysis': {}, 'readme': '# Only readme\n'}
    )
    assert (tmp_path / 'README.md').exists()
    assert 'SUMMARY.md' not in written
    assert 'ARCHITECTURE.md' not in written


def test_writer_protection_without_overwrite(tmp_path: Path):
    """Existing docs must not be overwritten unless overwrite_existing=True."""
    config = Config()
    (tmp_path / 'README.md').write_text('existing content', encoding='utf-8')
    written = _make_writer(config).write_documentation(
        str(tmp_path), _base_state(readme='# New readme\n')
    )
    assert (tmp_path / 'README.md').read_text(encoding='utf-8') == 'existing content'
    assert 'README.md' not in written


def test_writer_overwrite_replaces_existing(tmp_path: Path):
    """With overwrite_existing=True the writer must replace protected files."""
    config = Config()
    config.set('output', 'overwrite_existing', value=True)
    (tmp_path / 'README.md').write_text('old content', encoding='utf-8')
    written = _make_writer(config).write_documentation(
        str(tmp_path), _base_state(readme='# New readme\n')
    )
    assert '# New readme' in (tmp_path / 'README.md').read_text(encoding='utf-8')
    assert 'README.md' in written


def test_writer_lazy_enhancers_not_created_by_default(tmp_path: Path):
    """Enhancers are lazily built and must not leak into the config-less write."""
    config = Config()
    writer = _make_writer(config)
    # Internal lazy slots start unset regardless of public access path.
    assert writer._markdown_enhancer is None
    assert writer._seo_optimizer is None


def test_writer_custom_docs_directory(tmp_path: Path):
    """docs_directory config must redirect generated docs to the chosen folder."""
    config = Config()
    config.set('output', 'docs_directory', value='documentation')
    written = _make_writer(config).write_documentation(str(tmp_path), _base_state())
    assert (tmp_path / 'documentation' / 'INDEX.md').exists()
    assert '/docs/' not in str(written.get('INDEX.md', ''))
    assert str(written['INDEX.md']).startswith(str(tmp_path / 'documentation' / 'INDEX.md'))


def test_writer_write_file_creates_parent_dirs(tmp_path: Path):
    """_write_file must create nested parent directories on demand."""
    config = Config()
    writer = _make_writer(config)
    target = tmp_path / 'deep' / 'nested' / 'dir' / 'file.md'
    writer._write_file(target, '# content\n')
    assert target.read_text(encoding='utf-8') == '# content\n'
