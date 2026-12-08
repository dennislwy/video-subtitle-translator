# Video Subtitle Translator

A local workflow for transcribing video dialogue and translating subtitles across the languages supported by faster-whisper. It extracts audio with FFmpeg, recognizes speech locally, and exports validated UTF-8 SubRip (`.srt`) files.

Choose a workflow when creating a job:

| Job options                   | Recognition output              | Subtitle text                                           |
| ----------------------------- | ------------------------------- | ------------------------------------------------------- |
| Default (`--task transcribe`) | Speech in its original language | Recognition text, with optional cue overrides           |
| `--task translate`            | English translation of speech   | English recognition output, with optional cue overrides |
| `--target-language CODE`      | Speech in its original language | Reviewed translations you supply in the chosen language |

Whisper's built-in translation task outputs **English only**. Other translation targets require text supplied manually or with an assistant; no external translation API is configured. Supported source languages depend on the selected model. English-only models cannot transcribe other languages. See the [faster-whisper API](https://github.com/SYSTRAN/faster-whisper/blob/v1.2.1/faster_whisper/transcribe.py) and [Whisper task and model documentation](https://github.com/openai/whisper#available-models-and-languages).

## Setup

Requirements: Python 3.11 or newer, [uv](https://docs.astral.sh/uv/), and FFmpeg on PATH.

```powershell
uv sync
uv run python subtitle.py --help
```

Model installation requires network access. Audio processing uses the local machine. No translation service, API key, remote repository, or upload is configured.

The media, job contents, outputs, models, and virtual environments are excluded from Git. Back up these local working files separately when needed.

## Run the workflow with PowerShell

Use `run-subtitles.ps1` to create a job, extract audio, recognize speech, build the SRT, and validate it with one command. It requires PowerShell 5.1 or newer, uv, and FFmpeg. `uv run` installs project dependencies as needed, and recognition downloads the selected model on first use.

```powershell
# Japanese speech into English subtitles
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -Task translate -Model medium

# Japanese speech into Japanese subtitles, in a separate job
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -Name video-japanese

# Automatic source-language detection and original-language subtitles
.\run-subtitles.ps1 -VideoPath .\media\another-video.mp4
```

Paths containing spaces must be quoted. The script can be invoked from another directory; relative video and local model paths are resolved from your current directory. Jobs and outputs are stored in this repository. For the first example, the result is `output/video.en.srt`.

The job name defaults to the video's filename without its extension. Use `-Name` for separate videos with the same filename or for multiple workflows on one video. For existing jobs, the script uses the saved source language, task, and target language; explicitly supplied settings must match. Existing audio and completed recognition are reused, then the SRT is rebuilt and validated. For jobs created by the current CLI, a missing `recognition.json` or one older than the transcript causes the script to stop instead of reusing potentially interrupted recognition.

Pass `-Force` to repeat extraction and recognition. This replaces the audio and transcript while retaining translations, repairs, and cue overrides, which need review if segment IDs or timing change. Without `-Force`, `-Model` and other inference options only apply when recognition has not already completed. Changing models on a completed job requires `-Force` or a new `-Name`.

Optional inference settings are `-Model`, `-Device cpu|cuda|auto`, `-ComputeType` (default `int8`), `-Threads` (default `6`), and `-BatchSize` (default `4`). Source language defaults to `auto` and task defaults to `transcribe` for new jobs. A failed CLI step stops the script with a nonzero exit code.

For Japanese-to-Chinese subtitles, prepare a reviewed translation job:

```powershell
.\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -TargetLanguage zh -Name video-chinese
```

The script pauses successfully after preparing `jobs/video-chinese/translations/translations-*.json` when entries contain empty text. Fill those entries with Chinese translations, or use `null` to omit nonverbal segments. Run the same command again to build and validate the Chinese SRT. Whisper does not automatically translate speech into Chinese.

If Windows blocks execution of the local script, run it with a process-only execution policy:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run-subtitles.ps1 -VideoPath .\media\video.mp4 -Language ja -Task translate -Model medium
```

## Model selection

Set `--model` on both `transcribe` and `recheck` when choosing a model. The model choice is not saved in `job.json`; omitting the option uses the task's default again.

| Multilingual model | Parameters | Transcribe source language | Translate speech into English | Suggested use |
| ------------------ | ---------- | -------------------------- | ----------------------------- | ------------- |
| `tiny` | 39 million | Yes | Yes | Quick trials with the smallest model |
| `base` | 74 million | Yes | Yes | Lightweight transcription |
| `small` | 244 million | Yes | Yes | A smaller alternative to medium |
| `medium` | 769 million | Yes | Yes | Japanese-to-English translation with fewer parameters than large |
| `large-v3` (alias `large`) | 1.55 billion | Yes | Yes | Default for English translation |
| `large-v3-turbo` (alias `turbo`) | 809 million | Yes | No | Default for faster multilingual transcription |

Parameter counts and task support follow the [upstream Whisper documentation](https://github.com/openai/whisper#available-models-and-languages). Actual memory use and speed depend on the hardware, CTranslate2 compute type, and batch size; parameter counts are not RAM or VRAM requirements. Recognition quality varies by language and recording.

- **Japanese subtitles:** start with `large-v3-turbo` to transcribe Japanese speech.
- **Japanese → English:** start with `medium`, or use the default `large-v3`. Turbo is not trained for translation, and this CLI rejects model names or directory names containing `turbo` for `--task translate`.
- **Japanese → Chinese:** transcribe with a multilingual model, then supply reviewed Chinese translations. Selecting a model does not enable automatic Chinese translation.
- **English transcription only:** `tiny.en`, `base.en`, `small.en`, and `medium.en` are available. These models cannot recognize Japanese or perform the translation task in this CLI.

Transcription automatically uses `.cache/whisper-models/turbo` when that directory exists; otherwise it selects `large-v3-turbo`. English translation selects `large-v3` unless overridden. CPU with `--compute-type int8` is the default; GPU options are available through `--device` and `--compute-type`.

For an existing Japanese-to-English job, select a model when recognizing or reviewing audio:

```powershell
uv run python subtitle.py transcribe jobs/my-video-english/job.json --model medium
uv run python subtitle.py recheck jobs/my-video-english/job.json --start 130 --end 176 --replace-id 61 --model medium
```

Use `--model PATH` for a local CTranslate2 model directory. Ensure custom models support the required language and task.

Additional names include `large-v1`, `large-v2`, and distilled models. To list every model alias provided by the installed faster-whisper version:

```powershell
uv run python -c "from faster_whisper.utils import available_models; print('\n'.join(available_models()))"
```

The alias list comes from [faster-whisper's model registry](https://github.com/SYSTRAN/faster-whisper/blob/v1.2.1/faster_whisper/utils.py). An alias being available does not guarantee support for every language or task; check the model card before selecting a distilled model.

## Transcribe a video

Put a video in `media/`, or use an absolute video path.

```powershell
# 1. Initialize the job
uv run python subtitle.py init media/my-video.mp4

# 2. Extract audio from the video
uv run python subtitle.py extract jobs/my-video/job.json

# 3. Transcribe the extracted audio
uv run python subtitle.py transcribe jobs/my-video/job.json

# 4. Build and validate the subtitles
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
# 1. Initialize and set up the translation job
uv run python subtitle.py init media/my-video.mp4 --name my-video-english --language es --task translate

# 2. Extract audio from the video
uv run python subtitle.py extract jobs/my-video-english/job.json

# 3. Transcribe the audio into English
uv run python subtitle.py transcribe jobs/my-video-english/job.json --model medium

# 4. Build and validate the subtitles
uv run python subtitle.py build jobs/my-video-english/job.json
uv run python subtitle.py validate output/my-video-english.en.srt
```

Omit `--language` for automatic detection. This task stores English recognition output in `translated.en.jsonl`; it does not create an original-language transcript. Rechecks also translate into English. Word alignment is disabled for this task; segment timestamps are used for subtitle timing.

## Supply reviewed translations into another language

For example, transcribe Japanese dialogue and supply Simplified Chinese subtitles:

```powershell
# 1. Create a Japanese → Chinese job
uv run python subtitle.py init media/my-video.mp4 --name my-video-chinese --language ja --target-language zh

# 2. Extract the audio
uv run python subtitle.py extract jobs/my-video-chinese/job.json

# 3. Recognize Japanese speech and translate it into Chinese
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

## Development

```powershell
uv run python -m unittest discover -s tests -v
uv run ruff check .
uv run ruff format --check .
```
