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
- `gaps` and `recover` commands. They find stretches without recognized words and recognize them again without voice activity detection, because the full pass can skip telephone voices and other dialogue. `recover` remembers the gaps it checked, so a later run continues where it stopped.
- `split` command. It divides long cues at pauses, and cues that a recovered line interrupts. The result goes to `split-cues.json`; manual entries in `cue-overrides.json` have priority.
- `-Recover` option for `run-subtitles.ps1`. Without it, the script shows how many gaps are not checked.
- `compare` command. It lists the lines of another SRT that have no subtitle, with `--anchor` times for a different cut.
- README sections, in all languages, for missed speech, long cues and the comparison with another subtitle file.

### Changed
- `run-subtitles.ps1` runs `split` before each build and now shows six steps.
- Updated the copyright year in `LICENSE` to 2026.
- `.gitignore` now excludes `media/`, `output/`, `jobs/`, local AI tooling files and task notes.
