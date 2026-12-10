# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/2.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]
### Added
- `subtitle.py` command line tool with `init`, `extract`, `transcribe`, `translations`, `build`, `validate`, `recheck`, `detect` and `languages` commands.
- Local speech recognition with faster-whisper. Three subtitle modes: transcribe, translate to English, and reviewed translations into any language.
- SRT validation for numbering, timing and overlaps. Subtitles are built in a temporary file, so a failed build never replaces existing subtitles.
- `review.json` flags for low-confidence segments, fast reading speeds and long cues.
- Repair tools: `recheck` to recognize a short passage again, `detect` to find quiet speech, and `cue-overrides.json` to set cue timing and text by hand.
- `run-subtitles.ps1` one-command PowerShell workflow. It reuses finished steps on the next run.
- README sections for workflows, model choice by language pair, option and command tables, and review and repair.
- Translated READMEs in `docs/readme/`: Simplified Chinese, Traditional Chinese, Japanese, Korean and Malay. The English README links to them.
- Rule in `AGENTS.md` to update the translated READMEs whenever the root `README.md` changes.

### Changed
- Updated the copyright year in `LICENSE` to 2026.
- `.gitignore` now excludes `media/`, `output/`, `jobs/`, local AI tooling files and task notes.
