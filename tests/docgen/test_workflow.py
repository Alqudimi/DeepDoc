"""Orchestration contract tests for DocumentationWorkflow.

The workflow pipes scanner output through every LLM generation step and collects
a complete state dict. The LLM client is fully mocked so no Ollama instance or
network access is needed; the test asserts the state contract instead.
"""
from unittest.mock import MagicMock

import pytest

from src.docgen.core.config import Config
from src.docgen.core.workflow import DocumentationWorkflow


def _make_workflow():
    scanner = MagicMock()
    llm = MagicMock()
    for attr in (
        'generate_project_overview',
        'generate_readme_content',
        'generate_architecture_doc',
        'generate_api_documentation',
        'generate_project_summary',
    ):
        getattr(llm, attr).return_value = f'generated content from {attr}'
    return DocumentationWorkflow(Config(), llm, scanner), llm, scanner


def test_workflow_runs_all_generation_steps(tmp_path):
    workflow, llm, scanner = _make_workflow()
    analysis = {'name': 'p', 'languages': {'Python': 1}, 'files': [], 'frameworks': []}
    scanner.scan_project.return_value = analysis

    workflow.run(str(tmp_path))

    llm.generate_project_overview.assert_called_once_with(analysis)
    llm.generate_readme_content.assert_called_once()
    llm.generate_architecture_doc.assert_called_once_with(analysis)
    llm.generate_api_documentation.assert_called_once()
    llm.generate_project_summary.assert_called_once_with(analysis, 'generated content from generate_project_overview')


def test_workflow_state_has_all_sections(tmp_path):
    workflow, _llm, scanner = _make_workflow()
    scanner.scan_project.return_value = {'name': 'p', 'files': []}

    state = workflow.run(str(tmp_path))

    assert 'analysis' in state
    assert 'overview' in state
    assert 'readme' in state
    assert 'architecture' in state
    assert 'api' in state
    assert 'summary' in state


def test_workflow_raises_when_scanner_fails(tmp_path):
    """A scanner failure must propagate; the workflow should not swallow it."""
    workflow, llm, scanner = _make_workflow()
    scanner.scan_project.side_effect = ValueError('project path broken')

    with pytest.raises(ValueError, match='project path broken'):
        workflow.run(str(tmp_path))

    llm.generate_project_overview.assert_not_called()
    llm.generate_readme_content.assert_not_called()


def test_workflow_llm_failure_propagates(tmp_path):
    """An LLM generation failure must propagate rather than be masked."""
    workflow, llm, scanner = _make_workflow()
    scanner.scan_project.return_value = {'name': 'p', 'files': []}
    llm.generate_readme_content.side_effect = RuntimeError('llm down')

    with pytest.raises(RuntimeError, match='llm down'):
        workflow.run(str(tmp_path))
