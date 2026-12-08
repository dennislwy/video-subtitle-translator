# Video Subtitle Translator

A local workflow for transcribing video dialogue and translating subtitles across the languages supported by faster-whisper. It extracts audio with FFmpeg, recognizes speech locally, and exports validated UTF-8 SubRip (`.srt`) files.

Choose a workflow when creating a job:

| Job options | Recognition output | Subtitle text |
| --- | --- | --- |
| Default (`--task transcribe`) | Speech in its original language | Recognition text, with optional cue overrides |
| `--task translate` | English translation of speech | English recognition output, with optional cue overrides |
| `--target-language CODE` | Speech in its original language | Reviewed translations you supply in the chosen language |

Whisper's built-in translation task outputs **English only**. Other translation targets require text supplied manually or with an assistant; no external translation API is configured. Supported source languages depend on the selected model. English-only models cannot transcribe other languages. See the [faster-whisper API](https://github.com/SYSTRAN/faster-whisper/blob/v1.2.1/faster_whisper/transcribe.py) and [Whisper task and model documentation](https://github.com/openai/whisper#available-models-and-languages).

## Setup

Requirements: Python 3.11 or newer, [uv](https://docs.astral.sh/uv/), and FFmpeg on PATH.

```powershell
uv sync
uv run python subtitle.py --help
```

Transcription uses `.cache/whisper-models/turbo` when present, otherwise `large-v3-turbo` from Hugging Face. English translation defaults to `large-v3`, because turbo is not trained for translation. Pass `--model medium` or another suitable multilingual model to choose a smaller translation model, or `--model PATH` to use a local CTranslate2 model directory. Model names and directory names containing `turbo` are rejected for translation; ensure other custom model directories contain a translation-capable model. CPU/int8 is the default; GPU options are available through `--device` and `--compute-type`.

Model installation requires network access. Audio processing uses the local machine. No translation service, API key, remote repository, or upload is configured.

## Transcribe a video

Put a video in `media/`, or use an absolute video path.

```powershell
uv run python subtitle.py init media/my-video.mp4
uv run python subtitle.py extract jobs/my-video/job.json
uv run python subtitle.py transcribe jobs/my-video/job.json
uv run python subtitle.py build jobs/my-video/job.json
uv run python subtitle.py validate output/my-video.srt
```

The source language defaults to automatic detection. Use `--language es`, `--language ko`, `--language ms`, or another supported code to set it explicitly. List codes from the installed faster-whisper version with:

```powershell
uv run python subtitle.py languages
```

Automatic detection writes its result to `recognition.json` in the job directory. Rechecks reuse that detected source language. A full transcription pass with `--force` detects it again. Detection chooses a source language for the recording; it does not promise accurate recognition of every language in mixed-language dialogue.

Explicit source-language jobs export `output/my-video.CODE.srt`. Automatic-language jobs use `output/my-video.srt`; the filename stays the same after detection. Use `--name` to create separate jobs for multiple workflows on the same video.

The extraction command creates a mono, 16 kHz, 16-bit PCM WAV. Existing WAV and transcript files are protected unless `--force` is supplied. The `transcribe` command runs the job's configured task, including English translation.

## Translate speech into English

```powershell
uv run python subtitle.py init media/my-video.mp4 --name my-video-english --language es --task translate
uv run python subtitle.py extract jobs/my-video-english/job.json
uv run python subtitle.py transcribe jobs/my-video-english/job.json --model medium
uv run python subtitle.py build jobs/my-video-english/job.json
uv run python subtitle.py validate output/my-video-english.en.srt
```

Omit `--language` for automatic detection. This task stores English recognition output in `translated.en.jsonl`; it does not create an original-language transcript. Rechecks also translate into English. Word alignment is disabled for this task; segment timestamps are used for subtitle timing.

## Supply reviewed translations into another language

For example, transcribe Japanese dialogue and supply Simplified Chinese subtitles:

```powershell
uv run python subtitle.py init media/my-video.mp4 --name my-video-chinese --language ja --target-language zh
uv run python subtitle.py extract jobs/my-video-chinese/job.json
uv run python subtitle.py transcribe jobs/my-video-chinese/job.json
uv run python subtitle.py translations jobs/my-video-chinese/job.json
```

Read the Japanese transcript and fill `jobs/my-video-chinese/translations/translations-001.json` with Simplified Chinese text. Keep each numeric segment ID. Use `null` to omit a nonverbal segment. Empty strings stop the build. Translation files must not repeat IDs. `--target-language` uses faster-whisper language codes and must be explicit; `auto` is only available for the source language.

```json
{
  "1": "早上好。",
  "2": "今天请多关照。",
  "3": null
}
```

Then export:

```powershell
uv run python subtitle.py build jobs/my-video-chinese/job.json
uv run python subtitle.py validate output/my-video-chinese.zh.srt
```

The builder applies transcript repairs and cue overrides, checks translation coverage for reviewed translation jobs, wraps text according to the subtitle language, resolves cue overlaps, and validates numbering and timestamp bounds before replacing the output. It preserves words for languages that use spaces and uses shorter lines for languages such as Chinese and Japanese. It saves low-confidence and readability flags in the job's `review.json`, with language-neutral text fields and language codes.

The language code `zh` does not select a Chinese script automatically; supply Simplified or Traditional Chinese text as needed.

## Review a difficult passage

Recheck a range of at most 60 seconds without speech detection. Times are seconds from the start of the video.

```powershell
uv run python subtitle.py recheck jobs/my-video/job.json --start 130 --end 176 --replace-id 61
```

Omit `--replace-id` to add a previously missed passage. New segments receive unused IDs. Repairs are saved separately from the original transcript. Review the new text and any old cue overrides, then rebuild. For reviewed translation jobs, also run `translations` to create entries for new IDs and fill or update the affected translations. Direct transcription and English translation jobs do not need translation JSON files. To omit a recognized nonverbal segment in a direct job, set its cue override to an empty list.

For quiet audio, list candidate speech intervals:

```powershell
uv run python subtitle.py detect jobs/my-video/job.json --start 890 --end 1000 --threshold 0.2 --gain 1
```

Speech detection can miss whispers and can mistake vocalizations for speech. Recognition can invent text in noisy or nonverbal sections. Do not translate inconsistent recognition output as if it were reliable. Check the source and mark unresolved words in the subtitle language, for example `[inaudible]` or `［听不清］`.

Long pauses can distort automatic word timestamps, especially when clips from distant parts of a video are combined. Split or retime a passage with `cue-overrides.json`:

```json
{
  "61": [
    {"start": 131.72, "end": 132.52, "text": "不会吧！"}
  ]
}
```

An override replaces the displayed cues for that segment ID. It does not change the original transcript. In reviewed translation jobs, the ID must still have an entry in the translation files.

## Migrated work

The local `2015-03-27` job includes the original transcript, repairs, nine translation files, cue overrides, review reports, logs, and the original session scripts. Its source video, extracted WAV, final subtitles, and downloaded model are also copied into this repository's local folders.

```powershell
uv run python subtitle.py build jobs/2015-03-27/job.json
uv run python subtitle.py validate output/2015-03-27.chs.srt
```

The output contains 274 cues, with one unclear passage marked `［听不清］`. `jobs/2015-03-27/migration.json` records the original subtitle checksum. Existing manifests without a `task` field retain the original reviewed Chinese translation workflow and `.chs.srt` output path. New manifests use the options above. The scripts under `jobs/2015-03-27/original-scripts/` are an archive of the original fixed-path scripts; use `subtitle.py` for new work.

The media, job contents, outputs, models, and virtual environments are excluded from Git. They are local working data, so back them up separately if needed. Source files remain in the downloader repository as well.

## Development

```powershell
uv run python -m unittest discover -s tests -v
uv run ruff check .
uv run ruff format --check .
```

There is no Git remote configured. This project was split from `m3u8-video-downloader`; it does not modify the downloader application.
