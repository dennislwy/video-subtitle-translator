<div align="center">

# Video Subtitle Translator

*Transcribe video dialogue on your own machine and export clean, validated subtitles in any language.*

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![faster-whisper](https://img.shields.io/badge/faster--whisper-1.2-555)](https://github.com/SYSTRAN/faster-whisper)
[![uv](https://img.shields.io/badge/managed%20with-uv-DE5FE9)](https://docs.astral.sh/uv/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[Features](#features) • [Quick start](#quick-start) • [Workflows](#workflows) • [Models](#choose-a-model) • [Reference](#reference) • [Review and repair](#review-and-repair) • [Development](#development)

**English** | [简体中文](docs/readme/README_CN.md) | [繁體中文](docs/readme/README_TW.md) | [日本語](docs/readme/README_JA.md) | [한국어](docs/readme/README_KO.md) | [Bahasa Melayu](docs/readme/README_MY.md)

</div>

Video Subtitle Translator extracts audio with FFmpeg, recognizes speech with [faster-whisper](https://github.com/SYSTRAN/faster-whisper), and builds SubRip (`.srt`) files that are checked for numbering, timing and overlaps before they are written. Everything runs locally: there is no cloud API, API key or upload.

> [!NOTE]
> Whisper can translate speech into **English only**. For any other target language (for example, Japanese speech to Chinese subtitles), the workflow prepares JSON files that you fill with reviewed translations, by hand or with an assistant.

## Features

- **One-command workflow**: `run-subtitles.ps1` creates the job, extracts audio, recognizes speech, builds and validates the SRT, and reuses finished steps on the next run.
- **Three subtitle modes**: original-language transcription, Whisper translation into English, or reviewed translations into any language.
- **Safe output**: subtitles are built in a temporary file and validated first. A failed build never replaces existing subtitles.
- **Review flags**: low-confidence segments, fast reading speeds and long cues are listed in `review.json`.
- **Targeted repairs**: re-recognize a short passage, recover missed quiet speech, or retime cues without changing the original transcript.
- **Missed speech recovery**: find stretches without recognized words, recognize them again, and compare the result with another subtitle file.
- **Language-aware layout**: word-preserving line wrapping for languages with spaces, shorter lines for Chinese, Japanese and similar scripts.

## How it works

```mermaid
flowchart LR
    V[Video] -->|extract| A["WAV audio<br/>mono, 16 kHz"]
    A -->|transcribe| T["Transcript<br/>source.LANG.jsonl"]
    T -->|translations| J["translations-*.json<br/>reviewed text"]
    T -->|build| S[".srt file"]
    J -->|build| S
    S -->|validate| OK[Validated subtitles]
```

Each video is processed in a **job**: a folder in `jobs/<name>/` with a `job.json` manifest that stores the source language, task, target language and file paths.

## Quick start

### Prerequisites

- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/)
- [FFmpeg](https://ffmpeg.org/) on `PATH`
- PowerShell 5.1 or newer, for `run-subtitles.ps1`

### Install

```powershell
uv sync
uv run python subtitle.py --help
```

The first recognition downloads the selected model to `.cache/whisper-models/`, so it needs network access once.

### Run

Put a video in `media/` and run one command:

```powershell
# Japanese speech into English subtitles (Whisper translation)
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Task translate -Model medium
```

The result is `output/interview.en.srt`.

> [!TIP]
> If Windows blocks the script, run it with a process-only execution policy:
> `powershell -NoProfile -ExecutionPolicy Bypass -File .\run-subtitles.ps1 -VideoPath .\media\interview.mp4`

Recognition on a CPU takes time. As a guide, a two-hour video with about 26 minutes of speech took 25–35 minutes with the default `turbo` model and `-Threads 16`.

## Workflows

| Mode                 | Job options              | Subtitle text comes from                    |
| -------------------- | ------------------------ | ------------------------------------------- |
| Transcribe (default) | `--task transcribe`      | Recognized speech, in the original language |
| Translate to English | `--task translate`       | Whisper's English translation of the speech |
| Reviewed translation | `--target-language CODE` | Translations you supply, in any language    |

### Transcribe in the original language

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Name interview-ja
```

Omit `-Language` to detect the language automatically. The detected language is saved in `jobs/<name>/recognition.json`.

### Translate speech into English

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -Task translate -Model medium
```

Use `medium` or `large-v3` (the default for this task). The `turbo` model is not trained for translation, and the CLI rejects it.

### Supply reviewed translations

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -TargetLanguage zh -Name interview-zh
```

1. The script recognizes the speech, writes `jobs/interview-zh/translations/translations-001.json`, and pauses.
2. Fill each entry with the translated text. Keep the numeric segment IDs. Use `null` to omit a nonverbal segment.

   ```json
   {
     "1": "早上好。",
     "2": "请多关照。",
     "3": null
   }
   ```

3. Run the same command again to build and validate `output/interview-zh.zh.srt`.

Recognition can miss speech. Add `-Recover` to the first run, so that the file also contains the [missed speech](#recover-missed-speech) and each line has its full context.

Empty strings stop the build. The code `zh` does not choose a script, so supply Simplified or Traditional Chinese as you need.

> [!TIP]
> **Several languages from one recognition pass.** Recognition is the slow step. To add a second target language without recognizing the audio again:
>
> 1. Create the second job: `uv run python subtitle.py init media/interview.mp4 --name interview-en --language ja --target-language en`
> 2. Copy `media/interview-zh.wav` to `media/interview-en.wav`.
> 3. Copy `source.ja.jsonl` from `jobs/interview-zh/` to `jobs/interview-en/`, **then** copy `recognition.json`. The script refuses to reuse a transcript that is newer than `recognition.json`.
> 4. Run `run-subtitles.ps1` with `-Name interview-en` and fill the new translation file.

### Name the output after the video

The output file is named after the job: `output/<name>.<language>.srt`, or `output/<name>.srt` for jobs with automatic language detection. A custom `-Name` therefore changes the file name. To keep the video's name, so that players load the subtitles automatically, set `output` in `jobs/<name>/job.json` before you build:

```json
"output": "../../output/interview.zh.srt"
```

## Choose a model

### Recommended models by language pair

faster-whisper runs OpenAI's Whisper models, so it can only translate speech into English. For the best subtitles, transcribe with the model that is most accurate for the source language, then supply the translation as text.

| Source → target    | Recognition model          | Workflow             | Single-pass option                |
| ------------------ | -------------------------- | -------------------- | --------------------------------- |
| Japanese → English | `large-v3-turbo` (default) | `-TargetLanguage en` | `-Task translate -Model large-v3` |
| Japanese → Chinese | `large-v3-turbo` (default) | `-TargetLanguage zh` | None                              |
| Korean → English   | `large-v3`                 | `-TargetLanguage en` | `-Task translate -Model large-v3` |
| Korean → Chinese   | `large-v3`                 | `-TargetLanguage zh` | None                              |

```powershell
# Japanese: the default turbo model recognizes the speech, then you supply the translations
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -TargetLanguage zh -Name video-zh

# Korean: use the full model for recognition
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -TargetLanguage zh -Name video-zh -Model large-v3

# Single-pass English translation: no text to supply, lower quality
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ko -Task translate -Model large-v3
```

Why these choices:

- **Single-pass translation is rough.** The [Whisper paper](https://arxiv.org/abs/2212.04356) gives `large-v2` a FLEURS speech-to-English BLEU of 18.9 for Japanese and 21.3 for Korean (`medium`: 14.9 and 19.2). A text translation that sees the whole conversation is usually better.
- **Turbo cannot translate.** It is `large-v3` with 4 decoder layers instead of 32, and it was not trained for translation. The CLI rejects it for `--task translate`.
- **Japanese recognition is already accurate** (5.3% character error rate for `large-v2`), so turbo gives a large speed gain for a small loss.
- **Korean recognition has more errors** (14.3% word error rate for `large-v2`), so the full `large-v3` model is worth the extra time. Try turbo on one video if speed matters more.
- **One transcript serves both targets.** Make the English and Chinese jobs from one recognition pass (see the [tip above](#supply-reviewed-translations)).

> [!NOTE]
> On a CPU, `large-v3` is clearly slower than turbo: it has the same encoder and an eight times larger decoder. Test it on one video before a large batch. `distil-large-v3` is English-only and does not work for Japanese or Korean.

### All models

| Model                      | Parameters | Transcribe | Translate to English | Use it for                                                          |
| -------------------------- | ---------- | :--------: | :------------------: | ------------------------------------------------------------------- |
| `tiny`                     | 39 M       |    Yes     |         Yes          | Quick trials                                                        |
| `base`                     | 74 M       |    Yes     |         Yes          | Lightweight transcription                                           |
| `small`                    | 244 M      |    Yes     |         Yes          | A smaller alternative to `medium`                                   |
| `medium`                   | 769 M      |    Yes     |         Yes          | English translation with fewer parameters                           |
| `large-v3` (`large`)       | 1.55 B     |    Yes     |         Yes          | Default for English translation; recommended for Korean recognition |
| `large-v3-turbo` (`turbo`) | 809 M      |    Yes     |          No          | Default for transcription                                           |

- Transcription uses `.cache/whisper-models/turbo` when that folder exists, otherwise `large-v3-turbo`.
- English-only models (`tiny.en`, `base.en`, `small.en`, `medium.en`) cannot recognize other languages or translate.
- `--model PATH` loads a local CTranslate2 model folder.
- The model is not saved in `job.json`. Pass `--model` again to `transcribe`, `recover` and `recheck` if you do not want the default.

To list every model name in the installed faster-whisper version:

```powershell
uv run python -c "from faster_whisper.utils import available_models; print('\n'.join(available_models()))"
```

Task support follows the [Whisper model documentation](https://github.com/openai/whisper#available-models-and-languages). Parameter counts are not memory requirements.

## Reference

### `run-subtitles.ps1` options

| Option            | Default         | Description                                                                 |
| ----------------- | --------------- | --------------------------------------------------------------------------- |
| `-VideoPath`      | (required)      | Video file. Quote paths that contain spaces.                                |
| `-Name`           | Video file name | Job name. Use a new name for each workflow on the same video.               |
| `-Language`       | `auto`          | Source language code.                                                       |
| `-Task`           | `transcribe`    | `transcribe` or `translate` (English only).                                 |
| `-TargetLanguage` | —               | Language for reviewed translations.                                         |
| `-Model`          | Task default    | Model name or local model folder.                                           |
| `-Device`         | `cpu`           | `cpu`, `cuda` or `auto`.                                                    |
| `-ComputeType`    | `int8`          | CTranslate2 compute type.                                                   |
| `-Threads`        | `6`             | CPU threads.                                                                |
| `-BatchSize`      | `4`             | Batch size for recognition.                                                 |
| `-Recover`        | —               | Recognize stretches without words again, before translation. Slow.          |
| `-Force`          | —               | Extract and recognize again. Keeps translations, repairs and cue overrides. |

For an existing job, the script uses the saved language, task and target. Settings that you pass must match them. Model and inference options apply only when recognition runs. To change the model of a finished job, use `-Force` or a new `-Name`.

### `subtitle.py` commands

Run `uv run python subtitle.py <command> --help` for all options.

| Command            | Description                                                                                    |
| ------------------ | ---------------------------------------------------------------------------------------------- |
| `init VIDEO`       | Create `jobs/<name>/job.json`. Options: `--name`, `--language`, `--task`, `--target-language`. |
| `extract JOB`      | Extract mono, 16 kHz, 16-bit PCM audio to `media/<name>.wav`.                                  |
| `transcribe JOB`   | Recognize the whole recording with voice activity detection.                                   |
| `gaps JOB`         | List stretches without recognized words (`--min-gap`, `--start`, `--end`).                     |
| `recover JOB`      | Recognize those stretches again without voice activity detection (`--force`).                  |
| `translations JOB` | Create a translation file with empty entries for segment IDs that have none.                   |
| `split JOB`        | Divide long cues at pauses (`--max-duration`, `--pause`).                                      |
| `build JOB`        | Apply repairs and overrides, build the SRT, validate it and write `review.json`.               |
| `validate SRT`     | Check numbering, timestamps and overlaps of an SRT file.                                       |
| `compare SRT REF`  | List lines of another SRT that have no subtitle (`--anchor`, `--tolerance`).                   |
| `recheck JOB`      | Recognize a passage of 60 seconds or less again (`--start`, `--end`, `--replace-id`).          |
| `detect JOB`       | List candidate speech intervals in quiet audio (`--start`, `--end`, `--threshold`, `--gain`).  |
| `languages`        | List the language codes of the installed faster-whisper version.                               |

`extract` and `transcribe` do not replace existing files unless you add `--force`.

### Job files

| Path                                           | Content                                                                         |
| ---------------------------------------------- | ------------------------------------------------------------------------------- |
| `jobs/<name>/job.json`                         | Job settings and file paths                                                     |
| `jobs/<name>/source.<lang>.jsonl`              | Transcript, one segment per line (`translated.en.jsonl` for the translate task) |
| `jobs/<name>/recognition.json`                 | Detected language and task                                                      |
| `jobs/<name>/translations/translations-*.json` | Reviewed translations, keyed by segment ID                                      |
| `jobs/<name>/transcript-repairs.json`          | Segments from `recover` and `recheck`                                           |
| `jobs/<name>/recovered-gaps.json`              | Stretches that `recover` has checked                                            |
| `jobs/<name>/cue-overrides.json`               | Manual cue timing and text                                                      |
| `jobs/<name>/split-cues.json`                  | Cues divided by `split`                                                         |
| `jobs/<name>/review.json`                      | Review flags from the last build                                                |
| `media/<name>.wav`                             | Extracted audio                                                                 |
| `output/`                                      | Exported subtitles (UTF-8 with BOM)                                             |

> [!IMPORTANT]
> `build`, `split`, `gaps`, `recover`, `recheck` and `detect` read the extracted WAV file: `build` uses its duration to limit cue timing. If you delete the WAV, run `extract` again first. `run-subtitles.ps1` does this automatically.

`media/`, `jobs/` and `output/` are excluded from Git. Back them up separately if you need them.

## Review and repair

### Review flags

After each build, `review.json` lists the segments to check:

- **`confidence/readability`**: average log probability below -0.7, no-speech probability above 0.6, or more than 12 characters per second (Chinese, Japanese, Cantonese) or 20 characters per second (other languages).
- **`cue longer than 8 seconds`**: a cue that stays on screen for a long time.

The flags are warnings. They do not stop the build.

### Recover missed speech

The full recognition pass uses voice activity detection, which can skip telephone voices, quiet speech and even normal dialogue. `validate` and `review.json` do not report missing speech. Add `-Recover` to the script to recognize the stretches without words again:

```powershell
.\run-subtitles.ps1 -VideoPath .\media\interview.mp4 -Language ja -TargetLanguage zh -Name interview-zh -Recover
```

Without `-Recover`, the script only shows how many stretches it did not check. You can also run the commands yourself, after recognition and before you translate:

```powershell
uv run python subtitle.py gaps jobs/interview-zh/job.json
uv run python subtitle.py recover jobs/interview-zh/job.json --model large-v3 --threads 16
uv run python subtitle.py translations jobs/interview-zh/job.json
```

- `gaps` measures between words, because one segment can span a long stretch with missed speech. The default minimum is 4 seconds.
- `recover` recognizes every gap and saves the results after each one, so you can stop it. The next run continues with the gaps that it did not check. To recognize all gaps again, use `--force`. It is slow: with `large-v3` on a CPU, 86 seconds of audio took about 4 minutes.
- `translations` creates a new file for the recovered segments.

Read each recovered line. Recognition can invent text over music or silence, such as "Thank you for watching". To omit a line, use `null` as its translation. In jobs without translations, empty its `segments` list in `transcript-repairs.json`.

### Recheck a difficult passage

```powershell
uv run python subtitle.py recheck jobs/interview-ja/job.json --start 130 --end 176 --replace-id 61
```

Times are seconds from the start of the video. Omit `--replace-id` to add a passage that was missed. Repairs go to `transcript-repairs.json`, and new segments get unused IDs. For reviewed translation jobs, run `translations` again and fill the new entries.

### Find quiet speech

```powershell
uv run python subtitle.py detect jobs/interview-ja/job.json --start 890 --end 1000 --threshold 0.2 --gain 1
```

The intervals are saved to `quiet-speech-intervals.json` in the job folder. Speech detection can miss whispers and can mistake other sounds for speech.

> [!WARNING]
> Recognition can invent text in noisy or nonverbal sections. Do not translate such text as if it were reliable. Check the audio, and mark unclear words in the subtitle language, for example `[inaudible]` or `［听不清］`.

### Split long cues

```powershell
uv run python subtitle.py split jobs/interview-zh/job.json
uv run python subtitle.py build jobs/interview-zh/job.json
```

`split` divides cues longer than 8 seconds at pauses, and cues that a recovered line interrupts. `run-subtitles.ps1` runs it before each build. The result goes to `split-cues.json`. Do not edit this file, because each run replaces it. To set the timing yourself, use `cue-overrides.json`, which has priority. Translated text is placed by its relative position, so check the timing. After you edit a translation, run `split` again before `build`; until then, `build` shows that segment as one cue.

### Override cue timing

Long pauses can distort word timestamps. Replace the cues of a segment in `cue-overrides.json`:

```json
{
  "61": [
    {"start": 131.72, "end": 132.52, "text": "No way!"}
  ]
}
```

An override does not change the transcript. An empty list omits the segment. In reviewed translation jobs, the segment must still have a translation entry.

### Compare with another subtitle file

```powershell
uv run python subtitle.py compare output/interview-zh.zh.srt other.srt --anchor 0:45.7=1:08.6 --anchor 1:24:05=1:24:22
```

`compare` lists the lines of another UTF-8 SRT that fall where your file has no subtitle. The files can be in different languages. If the other file is for a different cut, give matching times as `--anchor REFERENCE=VIDEO`. One anchor sets a fixed offset. Times between two anchors are interpolated. Some lines are text on the screen, so look at the video too.

## Development

```powershell
uv run python -m unittest discover -s tests -v
uv run ruff check .
uv run ruff format --check .
```

Python code follows the rules in [`.claude/rules/python-style.md`](.claude/rules/python-style.md): Google-style docstrings, type hints on every function, and `pathlib.Path` for file paths.
