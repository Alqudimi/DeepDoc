# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Full offline test suite for the `docgen` pipeline: config loading, project
  scanning (gitignore handling, size limits, language/framework detection),
  dependency parsing (Python/Node/environment variables with redaction),
  AST-based code analysis, markdown enhancement, SEO optimization,
  documentation writing, and workflow orchestration with mocked LLM I/O.
  Test coverage rises from ~56% to ~80% overall, with 100% coverage on the
  workflow orchestrator and 98%+ on the writer, SEO, and markdown modules.
