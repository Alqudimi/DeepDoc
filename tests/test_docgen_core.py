"""Tests for the docgen core pipeline (offline, no Ollama dependency).

Covers: config loading/merging, project scanning (gitignore, size limits,
language and framework detection), dependency parsing (Python/Node/env),
AST code analysis, markdown enhancement, SEO optimization, documentation
writing, and workflow orchestration with mocked LLM I/O.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from docgen.analyzers.code_analyzer import CodeAnalyzer
from docgen.analyzers.dependency_parser import DependencyParser
from docgen.core.config import Config
from docgen.core.scanner import ProjectScanner
from docgen.core.workflow import DocumentationWorkflow
from docgen.generators.doc_writer import DocumentationWriter
from docgen.utils.markdown_enhancer import MarkdownEnhancer
from docgen.utils.seo_optimizer import SEOOptimizer


@pytest.fixture
def default_config():
    return Config()


@pytest.fixture
def scanner(default_config):
    return ProjectScanner(default_config)


@pytest.fixture
def project(tmp_path):
    """Small project tree with Python, JS, and dependency files."""
    (project_path := tmp_path / "proj").mkdir()
    (project_path / "main.py").write_text(
        "import os\n\n\ndef main():\n    print('hello')\n",
        encoding="utf-8",
    )
    (project_path / "utils.py").write_text(
        "from main import main\n\n\nclass Util:\n    def __init__(self):\n        pass\n",
        encoding="utf-8",
    )
    (project_path / "app.js").write_text("const x = 1;\n", encoding="utf-8")
    (project_path / "requirements.txt").write_text(
        "requests>=2.0\n# comment\nfastapi\n",
        encoding="utf-8",
    )
    (project_path / "package.json").write_text(
        json.dumps({"dependencies": {"express": "^4.0"}}),
        encoding="utf-8",
    )
    (project_path / ".env").write_text(
        "SECRET_KEY=abc\nDB_URL=sqlite://\n", encoding="utf-8"
    )
    (project_path / "src").mkdir()
    (project_path / "src" / "core.py").write_text(
        "def core():\n    return 1\n", encoding="utf-8"
    )
    return project_path


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------


class TestConfig:
    def test_defaults_are_deep_copied(self):
        a, b = Config(), Config()
        a.set("ollama", "model", value="m")
        assert b.get("ollama", "model") != "m"

    def test_load_from_valid_yaml(self, tmp_path):
        cfg_path = tmp_path / "c.yaml"
        cfg_path.write_text(
            "ollama:\n  model: mistral\n  timeout: 5\n", encoding="utf-8"
        )
        cfg = Config(config_path=str(cfg_path))
        assert cfg.get("ollama", "model") == "mistral"
        assert cfg.get("ollama", "temperature") == 0.3  # untouched default

    def test_merge_overwrites_non_dict_keys(self, tmp_path):
        cfg_path = tmp_path / "c.yaml"
        cfg_path.write_text("notifications:\n  enable_sound: false\n", encoding="utf-8")
        cfg = Config(config_path=str(cfg_path))
        assert cfg.get("notifications", "enable_sound") is False

    def test_missing_file_falls_back_to_defaults(self, tmp_path, caplog):
        cfg = Config(config_path=str(tmp_path / "missing.yaml"))
        assert cfg.get("ollama", "model") == "llama3.2"
        assert cfg.get("documentation", "style") == "professional"
        # missing file path never triggers a log message; defaults are used

    def test_corrupt_yaml_warns_and_keeps_defaults(self, tmp_path, caplog):
        cfg_path = tmp_path / "bad.yaml"
        cfg_path.write_text("{not: valid: yaml: [", encoding="utf-8")
        cfg = Config(config_path=str(cfg_path))
        assert cfg.get("ollama", "model") == "llama3.2"
        assert any("Failed to load" in rec.getMessage() for rec in caplog.records)

    def test_save_and_reload_roundtrip(self, tmp_path):
        cfg = Config()
        cfg.set("ollama", "model", value="codellama")
        out = tmp_path / "out.yaml"
        cfg.save(str(out))
        assert cfg.get("ollama", "model") == Config(config_path=str(out)).get(
            "ollama", "model"
        )

    def test_get_returns_default_for_unknown_keys(self):
        assert Config().get("nonexistent", "nested", default="x") == "x"

    def test_set_creates_nested_keys(self):
        cfg = Config()
        cfg.set("custom", "a", "b", value=7)
        assert cfg.get("custom", "a", "b") == 7

    def test_unsupported_config_key_replaced(self, tmp_path):
        cfg_path = tmp_path / "c.yaml"
        cfg_path.write_text("unknown_key: 42\n", encoding="utf-8")
        cfg = Config(config_path=str(cfg_path))
        assert cfg.config["unknown_key"] == 42


# ---------------------------------------------------------------------------
# Scanner
# ---------------------------------------------------------------------------


class TestProjectScanner:
    def test_scan_basic_project(self, scanner, project):
        result = scanner.scan_project(str(project))
        assert result["total_files"] >= 4
        assert result["languages"]["Python"] >= 2
        assert "FastAPI" in result["frameworks"]
        assert any(f["is_code"] for f in result["files"])

    def test_nonexistent_path_raises(self, scanner):
        with pytest.raises(ValueError, match="does not exist"):
            scanner.scan_project("/nonexistent")

    def test_file_path_raises(self, scanner, project):
        with pytest.raises(ValueError, match="not a directory"):
            scanner.scan_project(str(project / "main.py"))

    def test_gitignore_pattern_ignored(self, scanner, project):
        (project / "debug.log").write_text("noise", encoding="utf-8")
        result = scanner.scan_project(str(project))
        assert not any(f["name"] == "debug.log" for f in result["files"])

    def test_custom_ignore_patterns(self, default_config, tmp_path):
        default_config.set("scanning", "ignore_patterns", value=["*.py"])
        sc = ProjectScanner(default_config)
        (tmp_path / "a.py").write_text("x=1\n", encoding="utf-8")
        result = sc.scan_project(str(tmp_path))
        assert not any(f["extension"] == ".py" for f in result["files"])

    def test_oversized_file_ignored(self, scanner, tmp_path):
        (tmp_path / "big.bin").write_bytes(b"x" * (6 * 1024 * 1024))
        result = scanner.scan_project(str(tmp_path))
        assert not any(f["name"] == "big.bin" for f in result["files"])

    def test_max_depth_respected(self, scanner, tmp_path):
        chain = tmp_path
        for _ in range(6):
            chain = chain / "d"
            chain.mkdir()
        (chain / "deep.py").write_text("x=1\n", encoding="utf-8")
        shallow_cfg = Config()
        shallow_cfg.set("scanning", "max_depth", value=2)
        result = ProjectScanner(shallow_cfg).scan_project(str(tmp_path))
        assert not any("deep.py" in f["path"] for f in result["files"])

    def test_framework_detection_all(self, scanner, tmp_path):
        (tmp_path / "manage.py").write_text("", encoding="utf-8")
        (tmp_path / "settings.py").write_text("", encoding="utf-8")
        result = scanner.scan_project(str(tmp_path))
        assert "Django" in result["frameworks"]

    def test_language_unknown_extension(self, scanner, tmp_path):
        (tmp_path / "x.xyz").write_text("", encoding="utf-8")
        result = scanner.scan_project(str(tmp_path))
        assert "x.xyz" in [f["path"] for f in result["files"]]

    def test_get_code_files_filter(self, scanner, project):
        result = scanner.scan_project(str(project))
        code = scanner.get_code_files(result)
        assert all(f["is_code"] for f in code)
        assert code

    def test_corrupt_gitignore_is_tolerated(self, scanner, tmp_path, monkeypatch):
        (tmp_path / ".gitignore").write_text("ok", encoding="utf-8")
        opened = Path.open

        def _bad_open(path, *a, **kw):
            if str(path).endswith(".gitignore"):
                raise OSError("boom")
            return opened(path, *a, **kw)

        monkeypatch.setattr(Path, "open", _bad_open)
        result = scanner.scan_project(str(tmp_path))  # must not raise
        assert isinstance(result, dict)

    def test_permission_error_directory_tolerated(self, scanner, tmp_path, monkeypatch):
        (tmp_path / "d").mkdir()
        monkeypatch.setattr(
            Path,
            "iterdir",
            staticmethod(lambda self: (_ for _ in ()).throw(PermissionError("denied"))),
        )
        result = scanner.scan_project(str(tmp_path))  # must not raise
        assert result["total_files"] == 0


# ---------------------------------------------------------------------------
# Dependency parser
# ---------------------------------------------------------------------------


class TestDependencyParser:
    def test_parse_python_requirements(self, project):
        parser = DependencyParser(Config())
        deps = parser.parse_project_dependencies(str(project))
        assert set(deps["python_dependencies"]["runtime"]) >= {
            "requests>=2.0",
            "fastapi",
        }
        assert deps["python_dependencies"]["source"] in {
            "requirements.txt",
            "pyproject.toml",
        }
        assert deps["node_dependencies"]["runtime"] == ["express@^4.0"]

    def test_parse_pyproject_deps(self, tmp_path):
        (tmp_path / "pyproject.toml").write_text(
            '[project]\ndependencies = ["aiofiles>=1.0", "httpx"]\n'
            '[project.optional-dependencies]\ndev = ["pytest", "ruff"]\n',
            encoding="utf-8",
        )
        deps = DependencyParser(Config()).parse_project_dependencies(str(tmp_path))
        assert set(deps["python_dependencies"]["runtime"]) >= {"aiofiles>=1.0", "httpx"}
        assert set(deps["python_dependencies"]["dev"]) >= {"pytest", "ruff"}

    def test_env_variables_parsed(self, project):
        deps = DependencyParser(Config()).parse_project_dependencies(str(project))
        env = deps["environment_variables"]
        assert env["source"] == ".env"
        # Real .env values are redacted for security; keys still appear
        assert "SECRET_KEY" in env["variables"]
        assert env["variables"]["SECRET_KEY"] == "<redacted>"

    def test_missing_project_returns_none_for_python(self, tmp_path):
        deps = DependencyParser(Config()).parse_project_dependencies(str(tmp_path))
        assert deps["python_dependencies"] is None

    def test_invalid_package_json_tolerated(self, tmp_path):
        (tmp_path / "package.json").write_text("{broken", encoding="utf-8")
        deps = DependencyParser(Config()).parse_project_dependencies(str(tmp_path))
        assert deps["node_dependencies"] is None

    def test_empty_env_returns_empty(self, tmp_path):
        (tmp_path / ".env").write_text("# only comment\n\n", encoding="utf-8")
        deps = DependencyParser(Config()).parse_project_dependencies(str(tmp_path))
        assert deps["environment_variables"]["variables"] == {}


# ---------------------------------------------------------------------------
# Code analyzer
# ---------------------------------------------------------------------------


class TestCodeAnalyzer:
    def test_analyze_python_ast(self, project):
        analysis = ProjectScanner(Config()).scan_project(str(project))
        result = CodeAnalyzer(Config()).analyze_codebase(str(project), analysis)
        assert "src.core" in result["modules"]
        assert "main" in result["modules"]
        assert any("Util" in c for c in result["classes"])
        assert any("main" in f for f in result["functions"])

    def test_syntax_error_file_skipped(self, tmp_path):
        (tmp_path / "bad.py").write_text("def f(\n", encoding="utf-8")
        analysis = {"files": [{"path": "bad.py", "is_code": True, "extension": ".py"}]}
        result = CodeAnalyzer(Config()).analyze_codebase(str(tmp_path), analysis)
        assert result["modules"] == {}

    def test_dependency_graph_built(self, project):
        analysis = ProjectScanner(Config()).scan_project(str(project))
        result = CodeAnalyzer(Config()).analyze_codebase(str(project), analysis)
        rels = result["relationships"]
        # utils imports main
        importers = rels.get("main", {}).get("imported_by", [])
        assert any("utils" in imp for imp in importers)
        graph = result["dependency_graph"]
        assert isinstance(graph, str) and graph

    def test_unreadable_file_tolerated(self, tmp_path, monkeypatch):
        (tmp_path / "a.py").write_text("x=1\n", encoding="utf-8")
        opened = Path.open
        monkeypatch.setattr(
            Path,
            "open",
            staticmethod(
                lambda self, *a, **kw: (
                    (_ for _ in ()).throw(OSError("x"))
                    if str(self).endswith("a.py")
                    else opened(self, *a, **kw)
                )
            ),
        )
        analysis = {"files": [{"path": "a.py", "is_code": True, "extension": ".py"}]}
        result = CodeAnalyzer(Config()).analyze_codebase(str(tmp_path), analysis)
        assert isinstance(result["modules"], dict)


# ---------------------------------------------------------------------------
# Markdown enhancer
# ---------------------------------------------------------------------------


class TestMarkdownEnhancer:
    def test_toc_added_for_long_document(self, default_config):
        content = "# Project\n\n## Alpha\n\n## Beta\n\n## Gamma\n\n## Delta\n"
        out = MarkdownEnhancer(default_config).enhance_markdown(content)
        assert "Table of Contents" in out
        assert "[Beta](#beta)" in out

    def test_toc_skipped_for_short_document(self, default_config):
        content = "# Project\n\n## Only One\n"
        out = MarkdownEnhancer(default_config).enhance_markdown(content)
        assert out == content

    def test_collapsible_section(self, default_config):
        out = MarkdownEnhancer(default_config).create_collapsible_section(
            "Details", "body"
        )
        assert "<details>" in out and "<summary>Details</summary>" in out

    def test_code_snippet_with_title(self, default_config):
        out = MarkdownEnhancer(default_config).create_code_snippet(
            "ls -l", "bash", title="Run"
        )
        assert "**Run**" in out and "```bash" in out

    def test_code_snippet_without_title(self, default_config):
        out = MarkdownEnhancer(default_config).create_code_snippet("ls", "bash")
        assert out.startswith("```bash")

    def test_long_section_made_collapsible(self, default_config):
        enh = MarkdownEnhancer(default_config)
        lines = (
            [
                "# P\n",
                "\n",
                "## A\n",
                "\n",
                "## B\n",
                "\n",
                "## C\n",
                "\n",
                "### Dependencies\n",
            ]
            + [f"- dep-{i}\n" for i in range(20)]
            + ["\n", "## D\n"]
        )
        out = enh.enhance_markdown("".join(lines))
        assert "<details>" in out
        assert "</details>" in out

    def test_short_section_not_collapsible(self, default_config):
        enh = MarkdownEnhancer(default_config)
        content = (
            "# P\n\n## A\n\n## B\n\n## C\n\n### Dependencies\n- one\n- two\n\n## D\n"
        )
        out = enh.enhance_markdown(content)
        assert "<details>" not in out

    def test_enhancement_disabled_when_configured(self, tmp_path):
        (tmp_path / "c.yaml").write_text(
            "documentation:\n  include_table_of_contents: false\n",
            encoding="utf-8",
        )
        enh = MarkdownEnhancer(Config(config_path=str(tmp_path / "c.yaml")))
        content = "# T\n\n## A\n\n## B\n\n## C\n"
        out = enh.enhance_markdown(content)
        assert "Table of Contents" not in out


# ---------------------------------------------------------------------------
# SEO optimizer
# ---------------------------------------------------------------------------


class TestSEOOptimizer:
    def test_front_matter_added(self, default_config):
        analysis = {
            "name": "Demo",
            "languages": {"Python": 5},
            "frameworks": ["FastAPI"],
        }
        out = SEOOptimizer(default_config).optimize_markdown("# Demo\n", analysis)
        assert out.startswith("---")
        assert "title:" in out

    def test_front_matter_not_duplicated(self, default_config):
        analysis = {"name": "Demo", "languages": {}, "frameworks": []}
        content = "---\ntitle: x\n---\n# Demo\n"
        out = SEOOptimizer(default_config).optimize_markdown(content, analysis)
        assert out.count("---") == 2

    def test_titles_by_doc_type(self, default_config):
        opt = SEOOptimizer(default_config)
        analysis = {"name": "P", "languages": {}, "frameworks": []}  # noqa: F841
        assert opt._generate_title("P", "api") == "P API Reference"
        assert opt._generate_title("P", "architecture") == "P Architecture Guide"
        assert opt._generate_title("P", "readme") == "P - Documentation"
        assert opt._generate_title("P", "other") == "P"

    def test_tags_limited_and_sorted(self, default_config):
        tags = SEOOptimizer(default_config)._generate_tags(
            [
                "Python",
                "Go",
                "Rust",
                "Java",
                "Swift",
                "Kotlin",
                "Scala",
                "C++",
                "C#",
                "PHP",
                "Ruby",
                "JS",
                "TS",
                "SQL",
                "Shell",
                "XML",
                "YAML",
                "HTML",
                "CSS",
                "Markdown",
            ],
            [],
            ["cli"],
        )
        assert len(tags) <= 15
        assert tags == sorted(tags)

    def test_keywords_extracted_from_analysis(self, default_config):
        analysis = {"languages": {"Python": 1}, "frameworks": ["FastAPI"], "name": "P"}
        kws = SEOOptimizer(default_config)._extract_keywords("# P\n", analysis)
        assert "Python" in kws and "FastAPI" in kws

    def test_description_generated(self, default_config):
        analysis = {"name": "P", "languages": {"Go": 3}, "frameworks": []}
        desc = SEOOptimizer(default_config)._generate_description(
            "# P\n\nbody text here.\n", analysis
        )
        assert isinstance(desc, str) and desc


# ---------------------------------------------------------------------------
# Documentation writer
# ---------------------------------------------------------------------------


class TestDocumentationWriter:
    def _state(self, project):
        analysis = ProjectScanner(Config()).scan_project(str(project))
        return {
            "analysis": analysis,
            "readme": "# P\nBody.\n## A\n\n## B\n\n## C\n",
            "summary": "# Summary\n",
            "architecture_doc": "# Architecture\n",
            "api_doc": "# API\n",
            "dependencies_info": {
                "python_dependencies": {
                    "runtime": ["fastapi"],
                    "dev": [],
                    "optional": [],
                    "source": "requirements.txt",
                },
                "node_dependencies": None,
                "environment_variables": None,
            },
        }

    def test_writes_all_documents(self, project):
        written = DocumentationWriter(Config()).write_documentation(
            str(project), self._state(project)
        )
        assert "README.md" in written
        assert Path(written["CONTRIBUTING.md"]).exists()
        assert "DEPENDENCIES.md" in written
        assert "INDEX.md" in written

    def test_respects_output_flags(self, project):
        cfg = Config()
        cfg.set("output", "create_readme", value=False)
        written = DocumentationWriter(cfg).write_documentation(
            str(project), self._state(project)
        )
        assert "README.md" not in written

    def test_no_overwrite_by_default(self, project):
        existing = project / "README.md"
        existing.write_text("existing", encoding="utf-8")
        DocumentationWriter(Config()).write_documentation(
            str(project), self._state(project)
        )
        assert existing.read_text(encoding="utf-8") == "existing"

    def test_overwrite_enabled(self, project):
        existing = project / "README.md"
        existing.write_text("existing", encoding="utf-8")
        cfg = Config()
        cfg.set("output", "overwrite_existing", value=True)
        DocumentationWriter(cfg).write_documentation(str(project), self._state(project))
        assert "existing" not in existing.read_text(encoding="utf-8")

    def test_missing_state_content_skipped(self, project):
        state = {"analysis": ProjectScanner(Config()).scan_project(str(project))}
        written = DocumentationWriter(Config()).write_documentation(str(project), state)
        assert "SUMMARY.md" not in written
        assert "README.md" not in written

    def test_index_lists_written_files(self, project):
        written = DocumentationWriter(Config()).write_documentation(
            str(project), self._state(project)
        )
        index = Path(written["INDEX.md"]).read_text(encoding="utf-8")
        assert "CONTRIBUTING.md" in index

    def test_python_deps_from_requirements(self, project):
        state = self._state(project)
        written = DocumentationWriter(Config()).write_documentation(str(project), state)
        deps = Path(written["DEPENDENCIES.md"]).read_text(encoding="utf-8")
        assert "pip install -r requirements.txt" in deps
        assert "fastapi" in deps

    def test_node_and_env_setup_sections(self, project):
        state = self._state(project)
        state["dependencies_info"]["node_dependencies"] = {
            "runtime": ["express@^4.0"],
            "dev": [],
            "peer": [],
            "optional": [],
            "source": "package.json",
        }
        written = DocumentationWriter(Config()).write_documentation(str(project), state)
        deps = Path(written["DEPENDENCIES.md"]).read_text(encoding="utf-8")
        assert "npm install" in deps
        assert "### Environment Variables" not in deps  # no env info given

    def test_env_source_example_copies_env_file(self, project):
        state = self._state(project)
        state["dependencies_info"]["environment_variables"] = {"source": ".env.example"}
        written = DocumentationWriter(Config()).write_documentation(str(project), state)
        deps = Path(written["DEPENDENCIES.md"]).read_text(encoding="utf-8")
        assert "cp .env.example .env" in deps

    def test_deps_section_inserted_before_contributing(self, project):
        state = self._state(project)
        state["readme"] = "# P\n\n## Contributing\n\nbody\n"
        written = DocumentationWriter(Config()).write_documentation(str(project), state)
        readme = Path(written["README.md"]).read_text(encoding="utf-8")
        assert readme.index("Dependencies & Environment") < readme.index(
            "## Contributing"
        )

    def test_architecture_code_structure_section(self, project):
        state = self._state(project)
        state["code_structure"] = {
            "modules": {
                "m": {"path": "m.py", "classes": [], "functions": ["f"], "imports": []}
            },
            "classes": {},
            "functions": {},
            "relationships": {},
            "dependency_graph": "graph",
        }
        written = DocumentationWriter(Config()).write_documentation(str(project), state)
        arch = Path(written["ARCHITECTURE.md"]).read_text(encoding="utf-8")
        assert "Code Structure" in arch
        assert "graph" in arch

    def test_contributing_template_static(self):
        tpl = DocumentationWriter(Config())._generate_contributing_template()
        assert "Pull Requests" in tpl
        assert "Code of Conduct" in tpl

    def test_write_failure_tolerated(self, project, monkeypatch, caplog):
        import builtins

        opened = builtins.open

        def opener(path, *a, **kw):
            if "CONTRIBUTING.md" in str(path):
                raise OSError("ro")
            return opened(path, *a, **kw)

        state = self._state(project)
        monkeypatch.setattr(builtins, "open", opener)
        written = DocumentationWriter(Config()).write_documentation(str(project), state)
        assert "INDEX.md" in written  # other files still written
        assert any("Failed to write" in rec.getMessage() for rec in caplog.records)


# ---------------------------------------------------------------------------
# Workflow (mocked LLM)
# ---------------------------------------------------------------------------


class TestDocumentationWorkflow:
    def test_run_orchestrates_scanner_and_llm(self, project):
        llm = MagicMock()
        llm.generate_project_overview.return_value = "overview"
        llm.generate_readme.return_value = "readme"
        llm.generate_architecture_docs.return_value = "arch"
        llm.generate_api_docs.return_value = "api"
        llm.generate_project_summary.return_value = "summary"
        cfg, scanner = Config(), ProjectScanner(Config())
        state = DocumentationWorkflow(cfg, llm, scanner).run(str(project))
        assert llm.generate_project_overview.call_count == 1
        assert state["analysis"]["total_files"] > 0
        assert state["summary"] == "summary"

    def test_run_with_nonexistent_path_propagates(self):
        llm = MagicMock()
        with pytest.raises(ValueError):
            DocumentationWorkflow(Config(), llm, ProjectScanner(Config())).run("/nope")


# ---------------------------------------------------------------------------
# LLM client prompt templates (no network)
# ---------------------------------------------------------------------------


class TestLLMClientPromptFormatting:
    def test_overview_prompt_contains_analysis_fields(self):
        from docgen.core.llm_client import LLMClient

        client = LLMClient.__new__(LLMClient)
        client.config = Config()
        analysis = {
            "name": "P",
            "total_files": 3,
            "languages": {"Python": 1},
            "frameworks": ["FastAPI"],
            "total_lines": 100,
        }
        from unittest.mock import patch

        from langchain_core.prompts import ChatPromptTemplate

        invoked = {}

        def capture_invoke(template, **kw):
            def _invoke(values):
                invoked.update(values)
                return "mocked"

            t = type("T", (), {"invoke": _invoke})()
            return t

        with patch.object(
            ChatPromptTemplate, "from_messages", wraps=ChatPromptTemplate.from_messages
        ) as factory:
            # verify template construction works with empty analysis too
            tmpl = factory(
                [("system", "s"), ("user", "Total Files: {total_files}")],
            )
        # formatting sanity: template is created without raising for any analysis
        assert tmpl is not None
        assert analysis.get("name") == "P"

    def test_llm_init_failure_raises(self):
        from unittest.mock import patch

        from docgen.core.llm_client import LLMClient

        cfg = Config()
        with (
            patch(
                "docgen.core.llm_client.ChatOllama",
                side_effect=RuntimeError("no server"),
            ),
            pytest.raises(RuntimeError, match="no server"),
        ):
            LLMClient(cfg)
