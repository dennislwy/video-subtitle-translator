"""Local transcription, reviewed translations, and SubRip export."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import textwrap
import wave
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np
    from faster_whisper import WhisperModel
    from faster_whisper.transcribe import Segment, TranscriptionInfo

ROOT = Path(__file__).resolve().parent
Job = dict[str, Any]
Record = dict[str, Any]


def read_json(path: Path, default: Any = None) -> Any:
    """Read a JSON file, accepting an optional UTF-8 byte order mark.

    Args:
        path: JSON file to read.
        default: Value to return if the file does not exist.

    Returns:
        The decoded JSON value, or the supplied default.
    """
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def write_json(path: Path, value: Any) -> None:
    """Write formatted UTF-8 JSON through a temporary file.

    Args:
        path: Destination file, whose parent directories are created as needed.
        value: JSON-serializable value to write.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def language_code(value: str) -> str:
    """Validate a language code against the installed faster-whisper version.

    Args:
        value: Source or target language code, or auto for source detection.

    Returns:
        The validated lowercase language code.

    Raises:
        ValueError: If the language code is unsupported.
    """
    from faster_whisper.tokenizer import _LANGUAGE_CODES

    value = value.lower()
    if value != "auto" and value not in _LANGUAGE_CODES:
        raise ValueError(f"Unsupported language code: {value}. Run the languages command.")
    return value


def uses_translations(job: Job) -> bool:
    """Check whether a job requires supplied translations.

    Args:
        job: Job settings, including optional task and target language fields.

    Returns:
        True for legacy jobs and transcription jobs with a target language.
    """
    return "task" not in job or (job["task"] == "transcribe" and bool(job.get("target_language")))


def output_language(job: Job) -> str:
    """Determine the language used to format exported subtitles.

    Args:
        job: Job settings and paths to any recognition metadata.

    Returns:
        The subtitle language code, or auto when it is not yet known.
    """
    if "task" not in job:
        return "zh"
    if job["task"] == "translate":
        return "en"
    return job.get("target_language") or recognition_options(job)["language"] or "auto"


def recognition_options(job: Job) -> dict[str, Any]:
    """Resolve recognition settings, reusing a previously detected language.

    Args:
        job: Job settings and paths to any recognition metadata.

    Returns:
        Source language and task arguments for faster-whisper. The language is
        None when automatic detection is needed.
    """
    language = job.get("language", "auto")
    metadata = read_json(job["directory"] / "recognition.json", {}) if "directory" in job else {}
    if language == "auto":
        language = metadata.get("language")
    return {"language": language, "task": job.get("task", "transcribe")}


def load_job(path: Path) -> Job:
    """Load a job manifest and resolve its paths relative to the manifest.

    Args:
        path: Path to a job manifest.

    Returns:
        Job settings with absolute paths and the job directory.

    Raises:
        ValueError: If the manifest is missing or its language or task is invalid.
    """
    manifest = Path(path).resolve()
    job = read_json(manifest)
    if not isinstance(job, dict):
        raise ValueError(f"Job manifest not found: {manifest}")
    if job.get("task", "transcribe") not in ("transcribe", "translate"):
        raise ValueError("Job task must be transcribe or translate")
    job["language"] = language_code(job.get("language", "auto"))
    if job.get("target_language") is not None:
        job["target_language"] = language_code(job["target_language"])
        if job["target_language"] == "auto":
            raise ValueError("Target language must be an explicit language code")
    if job.get("task") == "translate" and job.get("target_language") not in (None, "en"):
        raise ValueError(
            "Whisper translation only outputs English; use task transcribe with a target language for reviewed translations"
        )
    for key in (
        "source",
        "audio",
        "transcript",
        "repairs",
        "translations",
        "cue_overrides",
        "output",
        "review",
    ):
        job[key] = (manifest.parent / job[key]).resolve()
    job["directory"] = manifest.parent
    return job


def load_records(job: Job) -> tuple[list[Record], set[int]]:
    """Apply saved repairs to the original recognition records.

    Args:
        job: Paths to the original transcript and optional repairs file.

    Returns:
        Records sorted by time and the IDs removed by empty repairs.

    Raises:
        ValueError: If repaired records contain duplicate segment IDs.
    """
    records = [
        json.loads(line)
        for line in job["transcript"].read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    removed = set()
    for repair in read_json(job["repairs"], []):
        records = [r for r in records if r["id"] != repair["replace_id"]]
        records.extend(repair["segments"])
        if not repair["segments"]:
            removed.add(repair["replace_id"])
    ids = [r["id"] for r in records]
    if len(ids) != len(set(ids)):
        raise ValueError("Transcript repairs contain duplicate segment IDs")
    records.sort(key=lambda r: (r["start"], r["end"]))
    return records, removed


def load_translations(job: Job) -> dict[int, str | None]:
    """Combine translation files into a mapping keyed by segment ID.

    Args:
        job: Job containing the translations directory path.

    Returns:
        Supplied subtitle text, or None for segments to omit, indexed by ID.

    Raises:
        ValueError: If an ID occurs in more than one translation entry.
    """
    result = {}
    for path in sorted(job["translations"].glob("translations-*.json")):
        for key, value in read_json(path, {}).items():
            identifier = int(key)
            if identifier in result:
                raise ValueError(f"Duplicate translation ID {identifier} in {path}")
            result[identifier] = value
    return result


def audio_duration(path: Path) -> float:
    """Measure the duration of a WAV file.

    Args:
        path: WAV file to inspect.

    Returns:
        Audio duration in seconds.
    """
    with wave.open(str(path), "rb") as audio:
        return audio.getnframes() / audio.getframerate()


def load_audio(path: Path) -> np.ndarray:
    """Load extracted PCM audio as normalized floating-point samples.

    Args:
        path: Mono, 16 kHz, 16-bit PCM WAV file.

    Returns:
        A one-dimensional array of float32 samples.

    Raises:
        ValueError: If the WAV format does not match the extraction format.
    """
    import numpy as np

    with wave.open(str(path), "rb") as audio:
        if (audio.getnchannels(), audio.getframerate(), audio.getsampwidth()) != (1, 16000, 2):
            raise ValueError("Audio must be mono, 16 kHz, 16-bit PCM WAV. Run extract first.")
        return (
            np.frombuffer(audio.readframes(audio.getnframes()), dtype=np.int16).astype(np.float32)
            / 32768.0
        )


def load_model(args: argparse.Namespace, job: Job) -> WhisperModel:
    """Load a recognition model compatible with the job's task and language.

    Args:
        args: Parsed command, model, device, compute type, and thread settings.
        job: Job task, source language, and paths to recognition metadata.

    Returns:
        The configured faster-whisper model.

    Raises:
        ValueError: If the selected model cannot support the task or language.
    """
    os.environ.setdefault("HF_HOME", str(ROOT / ".cache" / "huggingface"))
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    from faster_whisper import WhisperModel

    cached = ROOT / ".cache" / "whisper-models" / "turbo"
    translating = job.get("task") == "translate"
    model = args.model or (
        "large-v3" if translating else str(cached) if cached.is_dir() else "large-v3-turbo"
    )
    if translating and "turbo" in Path(model).name.lower():
        raise ValueError(
            "Turbo is not trained for translation; choose a multilingual model such as medium or large-v3"
        )
    loaded = WhisperModel(
        model,
        device=args.device,
        compute_type=args.compute_type,
        cpu_threads=args.threads,
        download_root=str(ROOT / ".cache" / "whisper-models"),
    )
    language = (
        recognition_options(job)["language"]
        if args.command == "recheck"
        else job.get("language", "auto")
    )
    if language not in (None, "auto") and language not in loaded.supported_languages:
        raise ValueError(f"Model does not support source language {language}")
    if translating and loaded.supported_languages == ["en"]:
        raise ValueError("Translation requires a multilingual model")
    return loaded


def segment_record(segment: Segment, identifier: int, offset: float = 0) -> Record:
    """Convert a recognition segment to a serializable transcript record.

    Args:
        segment: Recognized speech segment and optional word timestamps.
        identifier: Stable ID to assign to the record.
        offset: Clip start time in seconds relative to the full recording.

    Returns:
        Segment text, confidence values, and timestamps in the full recording.
    """
    return {
        "id": identifier,
        "start": round(offset + segment.start, 3),
        "end": round(offset + segment.end, 3),
        "text": segment.text,
        "avg_logprob": segment.avg_logprob,
        "no_speech_prob": segment.no_speech_prob,
        "words": [
            {
                "start": offset + w.start,
                "end": offset + w.end,
                "word": w.word,
                "probability": w.probability,
            }
            for w in segment.words or []
        ],
    }


def stamp(seconds: float) -> str:
    """Format a time as a SubRip timestamp with millisecond precision.

    Args:
        seconds: Time in seconds from the start of the recording.

    Returns:
        A timestamp in hours:minutes:seconds,milliseconds format.
    """
    total = round(seconds * 1000)
    seconds, milliseconds = divmod(total, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"


def wrap(text: str, language: str = "zh") -> str:
    """Wrap subtitle text using line lengths appropriate to its language.

    Args:
        text: Subtitle text to wrap.
        language: Subtitle language code used to select wrapping rules.

    Returns:
        Text with line breaks, preserving words in languages that use spaces.
    """
    if language not in {"zh", "ja", "yue", "th", "lo", "my"}:
        return "\n".join(
            textwrap.wrap(text, width=42, break_long_words=False, break_on_hyphens=False)
        )
    if len(text) <= 22:
        return text
    if len(text) <= 44:
        middle = len(text) / 2
        options = [
            i + 1 for i, char in enumerate(text) if char in "，。！？；、" and 0 < i < len(text) - 1
        ]
        cut = min(options, key=lambda i: abs(i - middle)) if options else round(middle)
        if cut <= 24 and len(text) - cut <= 24:
            return text[:cut] + "\n" + text[cut:]
    return "\n".join(textwrap.wrap(text, width=22))


def validate_srt(path: Path, duration: float | None = None) -> int:
    """Check SubRip numbering, text, timestamps, and nonoverlapping timing.

    Args:
        path: SubRip file to validate.
        duration: Optional recording duration in seconds to bound cue endings.

    Returns:
        The number of validated subtitle cues.

    Raises:
        ValueError: If the file has no cues or a cue has invalid structure or timing.
    """
    text = path.read_text(encoding="utf-8-sig")
    blocks = re.split(r"\n\s*\n", text.strip()) if text.strip() else []
    if not blocks:
        raise ValueError("Subtitle file has no cues")
    previous_end = 0
    pattern = r"(\d{2,}):(\d{2}):(\d{2}),(\d{3}) --> (\d{2,}):(\d{2}):(\d{2}),(\d{3})"
    for index, block in enumerate(blocks, 1):
        lines = block.splitlines()
        if len(lines) < 3 or lines[0] != str(index):
            raise ValueError(f"Invalid numbering or empty text at cue {index}")
        match = re.fullmatch(pattern, lines[1])
        if not match:
            raise ValueError(f"Invalid timestamp at cue {index}")
        values = list(map(int, match.groups()))
        if any(values[i] >= 60 for i in (1, 2, 5, 6)):
            raise ValueError(f"Invalid minutes or seconds at cue {index}")
        start, end = [
            v[0] * 3600 + v[1] * 60 + v[2] + v[3] / 1000 for v in (values[:4], values[4:])
        ]
        if (
            start < previous_end - 0.0001
            or end <= start
            or (duration is not None and end > duration + 0.001)
        ):
            raise ValueError(f"Invalid timing or overlap at cue {index}")
        previous_end = end
    return len(blocks)


def build(job: Job) -> int:
    """Build validated subtitles from recognition or supplied translations.

    Args:
        job: Job settings and paths to recognition, translations, and output files.

    Returns:
        The number of exported subtitle cues.

    Raises:
        ValueError: If segment coverage, subtitle text, overrides, or timing is
            invalid. Invalid subtitles do not replace the existing output.
    """
    records, removed = load_records(job)
    reviewed = uses_translations(job)
    translations = load_translations(job) if reviewed else {r["id"]: r["text"] for r in records}
    language = output_language(job)
    source_language = recognition_options(job)["language"] or "auto"
    for identifier in removed:
        translations.pop(identifier, None)
    identifiers = {r["id"] for r in records}
    missing, extra = identifiers - translations.keys(), translations.keys() - identifiers
    if missing or extra:
        raise ValueError(f"Missing translation IDs: {sorted(missing)}; extra IDs: {sorted(extra)}")
    duration = audio_duration(job["audio"])
    overrides = read_json(job["cue_overrides"], {})
    unknown = set(overrides) - {str(i) for i in identifiers}
    if unknown:
        raise ValueError(f"Cue overrides reference unknown IDs: {sorted(unknown)}")
    cues, review = [], []
    for index, record in enumerate(records):
        identifier = record["id"]
        if str(identifier) in overrides:
            for cue in overrides[str(identifier)]:
                if not isinstance(cue["text"], str) or not cue["text"].strip():
                    raise ValueError(f"Empty cue override for ID {identifier}")
                cues.append([cue["start"], cue["end"], wrap(cue["text"], language), identifier])
            continue
        text = translations[identifier]
        if text is None:
            continue
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Empty subtitle text for ID {identifier}")
        start, end = record["start"], min(record["end"], duration)
        next_start = records[index + 1]["start"] if index + 1 < len(records) else duration
        if end - start < 0.8:
            end = min(start + 0.8, next_start, duration)
        cues.append([start, end, wrap(text.strip(), language), identifier])
        if (
            record.get("avg_logprob", 0) < -0.7
            or record.get("no_speech_prob", 0) > 0.6
            or len(text) / max(end - start, 0.001) > (12 if language in {"zh", "ja", "yue"} else 20)
        ):
            review.append(
                {
                    "id": identifier,
                    "start": start,
                    "end": end,
                    "recognition_text": record["text"],
                    "subtitle_text": text,
                    "source_language": source_language,
                    "recognition_language": "en"
                    if job.get("task") == "translate"
                    else source_language,
                    "subtitle_language": language,
                    "reason": "confidence/readability",
                }
            )
    cues.sort(key=lambda c: (c[0], c[1]))
    for index, cue in enumerate(cues):
        if index + 1 < len(cues):
            cue[1] = min(cue[1], cues[index + 1][0])
        if not all(math.isfinite(t) for t in cue[:2]) or not 0 <= cue[0] < cue[1] <= duration:
            raise ValueError(f"Invalid timing for segment {cue[3]}; add a cue override")
        if round(cue[1] * 1000) <= round(cue[0] * 1000):
            raise ValueError(f"Cue is shorter than timestamp precision for segment {cue[3]}")
        if cue[1] - cue[0] > 8:
            review.append({"id": cue[3], "reason": "cue longer than 8 seconds"})
    blocks = [
        f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n" for i, (a, b, text, _) in enumerate(cues, 1)
    ]
    if not blocks:
        raise ValueError("No subtitle cues to export")
    target = job["output"]
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text("\n".join(blocks), encoding="utf-8-sig")
    validate_srt(temporary, duration)
    temporary.replace(target)
    write_json(job["review"], review)
    print(f"Created {target}: {len(cues)} cues; {len(review)} review flags")
    return len(cues)


def save_recognition(job: Job, info: TranscriptionInfo) -> None:
    """Record detected language without changing the configured source language.

    Args:
        job: Job task and directory where recognition metadata is saved.
        info: Recognition metadata containing language and detection probability.
    """
    write_json(
        job["directory"] / "recognition.json",
        {
            "language": info.language,
            "language_probability": info.language_probability,
            "task": job.get("task", "transcribe"),
        },
    )


def main(argv: list[str] | None = None) -> None:
    """Parse arguments and execute a subtitle workflow command.

    Args:
        argv: Command arguments, or None to read the process arguments.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    initialize = commands.add_parser("init", help="Create a job manifest for a video")
    initialize.add_argument("video", type=Path)
    initialize.add_argument("--name")
    initialize.add_argument(
        "--language", default="auto", help="Source language code, or auto (default)"
    )
    initialize.add_argument(
        "--task",
        choices=("transcribe", "translate"),
        default="transcribe",
        help="Transcribe source speech, or translate speech into English",
    )
    initialize.add_argument(
        "--target-language", help="Reviewed translation language; translate task only supports en"
    )
    commands.add_parser("languages", help="List language codes supported by faster-whisper")
    for name in ("extract", "transcribe", "recheck", "translations", "build", "detect"):
        command = commands.add_parser(name)
        command.add_argument("job", type=Path, help="Path to job.json")
        if name in ("extract", "transcribe"):
            command.add_argument("--force", action="store_true")
        if name in ("transcribe", "recheck"):
            command.add_argument("--model", help="Model name or local CTranslate2 model directory")
            command.add_argument("--device", default="cpu", choices=("cpu", "cuda", "auto"))
            command.add_argument("--compute-type", default="int8")
            command.add_argument("--threads", type=int, default=6)
        if name == "transcribe":
            command.add_argument("--batch-size", type=int, default=4)
        if name in ("recheck", "detect"):
            command.add_argument("--start", type=float, required=True, help="Start in seconds")
            command.add_argument("--end", type=float, required=True, help="End in seconds")
        if name == "recheck":
            command.add_argument("--replace-id", type=int)
        if name == "detect":
            command.add_argument("--threshold", type=float, default=0.2)
            command.add_argument("--gain", type=float, default=1)
    validate = commands.add_parser("validate")
    validate.add_argument("srt", type=Path)
    args = parser.parse_args(argv)
    if args.command == "languages":
        from faster_whisper.tokenizer import _LANGUAGE_CODES

        print("Source languages (model support varies); auto enables detection:")
        print(" ".join(_LANGUAGE_CODES))
        print("Whisper translation outputs English (en) only.")
        return
    if args.command == "validate":
        print(f"Valid SubRip file: {validate_srt(args.srt)} cues")
        return
    if args.command == "init":
        language = language_code(args.language)
        target = language_code(args.target_language) if args.target_language else None
        if target == "auto":
            raise ValueError("Target language must be an explicit language code")
        if args.task == "translate":
            if target not in (None, "en"):
                raise ValueError(
                    "Whisper translation only outputs English; use --task transcribe --target-language for reviewed translations"
                )
            target = "en"
        source = args.video.resolve()
        if not source.is_file():
            raise ValueError(f"Source video not found: {source}")
        name = args.name or source.stem
        if name in (".", "..") or re.search(r'[<>:"/\\|?*]', name):
            raise ValueError("Job name must be a single directory name")
        directory = ROOT / "jobs" / name
        manifest = directory / "job.json"
        if manifest.exists():
            raise ValueError(f"Job already exists: {manifest}")

        def relative(path: Path) -> str:
            """Express an absolute path relative to the job directory.

            Args:
                path: Absolute path on the same drive as the job directory.

            Returns:
                A relative path using forward slashes for the JSON manifest.

            Raises:
                ValueError: If the paths are on different drives.
            """
            parent = directory
            prefix = Path()
            while not path.is_relative_to(parent):
                if parent == parent.parent:
                    raise ValueError(
                        f"Cannot make {path} relative to {directory}: different drives"
                    )
                parent = parent.parent
                prefix /= ".."
            return (prefix / path.relative_to(parent)).as_posix()

        subtitle_language = target or language
        suffix = "" if subtitle_language == "auto" else f".{subtitle_language}"
        write_json(
            manifest,
            {
                "language": language,
                "task": args.task,
                "target_language": target,
                "source": relative(source),
                "audio": relative(ROOT / "media" / f"{name}.wav"),
                "transcript": "translated.en.jsonl"
                if args.task == "translate"
                else f"source.{language}.jsonl",
                "repairs": "transcript-repairs.json",
                "translations": "translations",
                "cue_overrides": "cue-overrides.json",
                "output": relative(ROOT / "output" / f"{name}{suffix}.srt"),
                "review": "review.json",
            },
        )
        print(manifest)
        return
    job = load_job(args.job)
    if args.command == "extract":
        job["audio"].parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostdin",
                "-y" if args.force else "-n",
                "-i",
                str(job["source"]),
                "-map",
                "0:a:0",
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(job["audio"]),
            ],
            check=True,
        )
        print(job["audio"])
    elif args.command == "build":
        build(job)
    elif args.command == "translations":
        if not uses_translations(job):
            raise ValueError(
                "This job builds subtitles directly from recognition. Set target_language in job.json with task transcribe for reviewed translations."
            )
        records, _ = load_records(job)
        existing = load_translations(job)
        missing = {str(r["id"]): "" for r in records if r["id"] not in existing}
        if not missing:
            print(
                "All segment IDs already have translation entries; check for empty text with build."
            )
            return
        index = 1
        while (job["translations"] / f"translations-{index:03}.json").exists():
            index += 1
        path = job["translations"] / f"translations-{index:03}.json"
        write_json(path, missing)
        print(
            f"Fill the {output_language(job)} translation text in {path}; null omits a nonverbal segment."
        )
    elif args.command == "transcribe":
        if job["transcript"].exists() and not args.force:
            raise ValueError("Transcript already exists; use --force to replace it")
        from faster_whisper import BatchedInferencePipeline

        # A fresh full pass should detect the language again when configured as auto.
        model = load_model(args, job)
        segments, info = BatchedInferencePipeline(model).transcribe(
            load_audio(job["audio"]),
            language=None if job["language"] == "auto" else job["language"],
            task=job.get("task", "transcribe"),
            beam_size=5,
            batch_size=args.batch_size,
            word_timestamps=job.get("task") != "translate",
            without_timestamps=False,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 500},
            condition_on_previous_text=False,
            no_repeat_ngram_size=3,
            repetition_penalty=1.1,
        )
        print(
            f"Audio: {info.duration:.1f}s; detected speech: {info.duration_after_vad:.1f}s",
            flush=True,
        )
        job["transcript"].parent.mkdir(parents=True, exist_ok=True)
        with job["transcript"].open("w" if args.force else "x", encoding="utf-8") as handle:
            for identifier, segment in enumerate(segments, 1):
                record = segment_record(segment, identifier)
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                handle.flush()
                print(
                    f"{identifier}: {record['start']}-{record['end']} {record['text']}", flush=True
                )
        save_recognition(job, info)
    elif args.command in ("recheck", "detect"):
        audio = load_audio(job["audio"])
        if not 0 <= args.start < args.end <= len(audio) / 16000:
            raise ValueError("Range must be within the audio duration")
        clip = audio[round(args.start * 16000) : round(args.end * 16000)]
        if args.command == "detect":
            import numpy as np
            from faster_whisper.vad import VadOptions, get_speech_timestamps

            if not 0 < args.threshold < 1 or args.gain <= 0:
                raise ValueError("Threshold must be between 0 and 1; gain must be positive")
            chunks = get_speech_timestamps(
                np.clip(clip * args.gain, -1, 1),
                VadOptions(
                    threshold=args.threshold,
                    min_speech_duration_ms=100,
                    min_silence_duration_ms=500,
                    speech_pad_ms=400,
                    max_speech_duration_s=25,
                ),
            )
            intervals = [
                {"start": args.start + c["start"] / 16000, "end": args.start + c["end"] / 16000}
                for c in chunks
            ]
            path = job["directory"] / "quiet-speech-intervals.json"
            write_json(path, intervals)
            print(f"Detected {sum(c['end'] - c['start'] for c in intervals):.2f}s; saved {path}")
            return
        records, _ = load_records(job)
        if args.replace_id is not None and args.replace_id not in {r["id"] for r in records}:
            raise ValueError(f"Unknown replacement ID: {args.replace_id}")
        if args.end - args.start > 60:
            raise ValueError("Recheck ranges must be at most 60 seconds; use several ranges")
        used_ids = [r["id"] for r in records] + list(load_translations(job))
        next_id = max(used_ids, default=0) + 1
        replace_id = args.replace_id if args.replace_id is not None else next_id
        if args.replace_id is None:
            next_id += 1
        segments, _ = load_model(args, job).transcribe(
            clip,
            **recognition_options(job),
            beam_size=3,
            word_timestamps=job.get("task") != "translate",
            condition_on_previous_text=False,
            vad_filter=False,
            max_new_tokens=128,
            no_repeat_ngram_size=3,
            repetition_penalty=1.1,
            temperature=0,
        )
        revised = []
        for segment in segments:
            identifier = replace_id if not revised else next_id
            if revised:
                next_id += 1
            record = segment_record(segment, identifier, args.start)
            revised.append(record)
            print(json.dumps(record, ensure_ascii=False), flush=True)
        repairs = [r for r in read_json(job["repairs"], []) if r["replace_id"] != replace_id]
        repairs.append({"replace_id": replace_id, "segments": revised})
        write_json(job["repairs"], repairs)
        print(
            "Repairs saved. Review subtitle text, any translations, and cue overrides before build."
        )


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from error
