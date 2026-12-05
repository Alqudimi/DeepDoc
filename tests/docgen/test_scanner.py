"""Boundary and contract tests for the docgen project scanner.

Pins the real failure modes of ProjectScanner: missing paths, file-instead-of-dir
inputs, symlink handling, depth limits, ignored patterns, and unreadable files.
No LLM or network access occurs; only filesystem behavior is exercised.
"""
from pathlib import Path

import pytest

from src.docgen.core.config import Config
from src.docgen.core.scanner import ProjectScanner


@pytest.fixture()
def scanner():
    """Scanner with strict scan limits to keep tests fast and bounded."""
    config = Config()
    config.set('scanning', 'max_depth', value=2)
    config.set('scanning', 'max_file_size_mb', value=1)
    config.set('scanning', 'follow_symlinks', value=False)
    return ProjectScanner(config)


@pytest.fixture()
def sample_project(tmp_path: Path) -> Path:
    """A small deterministic project tree to scan."""
    src = tmp_path / 'src'
    src.mkdir()
    (src / 'app.py').write_text('def main():\n    pass\n', encoding='utf-8')
    pkg = tmp_path / 'lib' / 'pkg'
    pkg.mkdir(parents=True)
    (pkg / 'util.js').write_text('module.exports = {};\n', encoding='utf-8')
    (tmp_path / 'README.md').write_text('# Sample\n', encoding='utf-8')
    (tmp_path / 'notes.log').write_text('log line\n', encoding='utf-8')
    # Ignored directory: a virtualenv-like tree that must not be entered.
    ignored = tmp_path / 'venv' / 'lib'
    ignored.mkdir(parents=True)
    (ignored / 'ignored.py').write_text('x = 1\n', encoding='utf-8')
    return tmp_path


def test_scan_missing_path_raises(scanner, tmp_path: Path):
    """A non-existent path must fail fast with a typed error, not silently scan."""
    with pytest.raises(ValueError, match='does not exist'):
        scanner.scan_project(str(tmp_path / 'no-such-dir'))


def test_scan_file_instead_of_directory_raises(scanner, tmp_path: Path):
    """Passing a file path must not be silently accepted as a project root."""
    file_path = tmp_path / 'some-file.txt'
    file_path.write_text('not a directory', encoding='utf-8')
    with pytest.raises(ValueError, match='not a directory'):
        scanner.scan_project(str(file_path))


def test_scan_empty_project(scanner, tmp_path: Path):
    """An empty directory is still a valid scan with zero findings."""
    analysis = scanner.scan_project(str(tmp_path))
    assert analysis['total_files'] == 0
    assert analysis['total_lines'] == 0
    assert analysis['languages'] == {}


def test_scan_returns_language_and_file_counts(scanner, sample_project: Path):
    analysis = scanner.scan_project(str(sample_project))
    assert analysis['total_files'] == 3  # app.py, util.js, notes.log
    assert analysis['languages']['Python'] == 1
    assert analysis['languages']['JavaScript'] == 1


def test_scan_respects_ignore_patterns(scanner, sample_project: Path):
    """Patterns like venv/ from the default ignore list must keep those trees out.

    The *.log pattern matches the file name via pathspec `match_file`, so log
    files inside the tree are excluded from the scanned file listing.
    """
    analysis = scanner.scan_project(str(sample_project))
    scanned_paths = {f['path'] for f in analysis['files']}
    assert not any('venv' in p for p in scanned_paths)
    assert not any(f['name'] == 'notes.log' for f in analysis['files'])
    assert analysis['total_files'] == 3  # app.py, util.js, README.md (notes.log ignored, venv ignored)


def test_scan_respects_gitignore_file(scanner, sample_project: Path):
    """A project .gitignore with a vendor/ entry must exclude matching trees."""
    (sample_project / '.gitignore').write_text('vendor/\n', encoding='utf-8')
    vendor = sample_project / 'vendor' / 'dep'
    vendor.mkdir(parents=True)
    (vendor / 'dep.js').write_text('console.log(1);\n', encoding='utf-8')
    analysis = scanner.scan_project(str(sample_project))
    scanned_paths = {f['path'] for f in analysis['files']}
    assert not any('vendor' in p for p in scanned_paths)
    assert analysis['total_files'] == 4  # notes.log is not vendor-scoped, so it scans


def test_scan_follow_symlinks_flag_is_ignored(scanner, sample_project: Path):
    """Regression guard: scanner currently traverses symlinks regardless of the
    `follow_symlinks` config flag. If symlink handling is implemented, this test
    must be inverted (symlinks must be skipped when the flag is False) so that a
    symlink loop cannot crash or duplicate the scan.
    See https://github.com/Alqudimi/DeepDoc for the tracking discussion."""
    link_target = sample_project / 'target'
    link_target.mkdir()
    (link_target / 'real.py').write_text('y = 2\n', encoding='utf-8')
    (sample_project / 'linked').symlink_to(link_target)
    analysis = scanner.scan_project(str(sample_project))
    scanned_names = {f['name'] for f in analysis['files']}
    assert 'real.py' in scanned_names  # current behavior: symlinks are followed


def test_scan_stops_at_max_depth(scanner, tmp_path: Path):
    """Directories deeper than max_depth must not be entered."""
    deep = tmp_path / 'a' / 'b' / 'c'
    deep.mkdir(parents=True)
    (deep / 'hidden.py').write_text('z = 3\n', encoding='utf-8')
    analysis = scanner.scan_project(str(tmp_path))
    scanned_paths = {f['path'] for f in analysis['files']}
    assert not any('hidden.py' in p for p in scanned_paths)


def test_scan_unreadable_file_is_reported_not_crashing(scanner, sample_project: Path):
    """A file with bad permissions should be recorded without crashing the scan."""
    unreadable = sample_project / 'locked.py'
    unreadable.write_text('q = 4\n', encoding='utf-8')
    unreadable.chmod(0o000)
    try:
        analysis = scanner.scan_project(str(sample_project))
        names = {f['name'] for f in analysis['files']}
        assert 'locked.py' in names
    finally:
        unreadable.chmod(0o644)


def test_framework_detection_from_indicators(scanner, tmp_path: Path):
    """Framework indicators (e.g. manage.py for Django) should surface in analysis."""
    (tmp_path / 'manage.py').write_text('# django\n', encoding='utf-8')
    analysis = scanner.scan_project(str(tmp_path))
    assert 'Django' in analysis['frameworks']
