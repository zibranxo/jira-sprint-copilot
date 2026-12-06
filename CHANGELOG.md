# Changelog

All notable changes to Jira Sprint Copilot are documented in this file.

## [2.2.0] - 2026-12-07

### Added
- Python package configuration (`pyproject.toml`, `MANIFEST.in`) with the `jira-sprint-copilot` console entry point for global installation via `pipx` or `pip`.
- Bundled asset and working-directory config resolution (`SKILL.md`, `prompts/`, `docs/`, `agents/`, `config/team-map.example.yaml`, `.env`, `team-map.local.yaml`) so `jira-sprint-copilot` runs from any directory.
- `--compile-only` and `--version` CLI flags.
- `.env` file loading (`DEFAULT_BOARD_ID`, `DEFAULT_PROJECT_KEY`, `CODEX_MODEL`).
- Unit test suite in `tests/test_copilot.py` covering validation, approval gates, `.env` defaults, `progress-pulse` snapshots, Windows installation, and packaged execution.
- MIT `LICENSE` and `.gitattributes` enforcing `LF` line endings on `.sh` scripts.

### Fixed
- Windows `python copilot.py install` now falls back to NTFS directory junctions (`mklink /J`) when symlink privileges are unavailable.
- Explicit `--team-map` paths now raise an error if missing instead of silently falling back.
- `progress-pulse` skips compiled prompt artifacts when selecting the previous snapshot.
- Approval audit logging honors `approval.audit_log` and records `started`/`completed`/`failed` accurately only when `codex` executes.
- Normalized `automation/*.sh` line endings (`LF`), added executable permissions (`+x`) on all shell wrappers, updated local `.venv`/`venv` lookup in `scripts/copilot.sh` and `scripts/copilot.ps1`, and aligned `team-map.example.yaml` and `ownership-policy.md` paths.

## [2.1.0] - 2026-11-17

### Added
- Initial release of Jira Sprint Copilot CLI, 9 agile operational modes, ownership scoring policy, JQL query guide, and PowerShell/Bash wrappers.
