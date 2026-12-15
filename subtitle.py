"""Local transcription, reviewed translations, and SubRip export."""

from __future__ import annotations

import argparse
import bisect
import itertools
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
    from collections.abc import Iterable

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


def next_identifier(job: Job, records: list[Record]) -> int:
    """Find the first segment ID that no record, translation, or repair uses.

    Args:
        job: Paths to the translations and repairs.
        records: Recognition records with repairs applied.

    Returns:
        An ID greater than every ID in use, including IDs of removed repairs.
    """
    used = [r["id"] for r in records] + list(load_translations(job))
    used += [repair["replace_id"] for repair in read_json(job["repairs"], [])]
    return max(used, default=0) + 1


def speech_gaps(
    records: list[Record], duration: float, minimum: float
) -> list[tuple[float, float]]:
    """Find stretches of the recording without recognized words.

    Word timestamps are used where available, because one segment can span a
    long stretch in which speech was missed.

    Args:
        records: Recognition records with repairs applied.
        duration: Recording duration in seconds.
        minimum: Shortest stretch to report in seconds.

    Returns:
        Start and end times of each stretch in seconds.
    """
    spans = sorted((w["start"], w["end"]) for r in records for w in r.get("words") or [r])
    gaps, previous = [], 0.0
    for start, end in [*spans, (duration, duration)]:
        if start - previous >= minimum:
            gaps.append((previous, start))
        previous = max(previous, end)
    return gaps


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
        if args.command in ("recheck", "recover")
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


def recognize_clip(model: WhisperModel, clip: np.ndarray, job: Job) -> Iterable[Segment]:
    """Recognize a short clip without voice activity detection.

    Args:
        model: Loaded recognition model.
        clip: Mono, 16 kHz audio samples.
        job: Job task, source language, and recognition metadata.

    Returns:
        Recognized segments with times relative to the clip.
    """
    segments, _ = model.transcribe(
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
    return segments


def checked_path(job: Job) -> Path:
    """Locate the list of gaps that recover has already recognized.

    Args:
        job: Job containing the repairs path.

    Returns:
        Path of the list beside the repairs.
    """
    return job["repairs"].with_name("recovered-gaps.json")


def recover(job: Job, model: WhisperModel, gaps: list[tuple[float, float]]) -> int:
    """Recognize speech that the full pass missed and save it as repairs.

    Repairs and the checked gap are saved after each gap, so that a later run
    continues where this one stopped. Each segment gets its own repair, so that
    single lines can be removed.

    Args:
        job: Job settings and paths to the audio, transcript, and repairs.
        model: Loaded recognition model.
        gaps: Start and end times of the stretches to recognize.

    Returns:
        The number of segments added.
    """
    audio = load_audio(job["audio"])
    records, _ = load_records(job)
    first = identifier = next_identifier(job, records)
    repairs = read_json(job["repairs"], [])
    for index, (start, end) in enumerate(gaps, 1):
        print(f"[{index}/{len(gaps)}] {start:.1f}-{end:.1f}", flush=True)
        clip = audio[round(start * 16000) : round(end * 16000)]
        for segment in recognize_clip(model, clip, job):
            if not re.search(r"\w", segment.text):
                continue
            record = segment_record(segment, identifier, start)
            repairs.append({"replace_id": identifier, "segments": [record]})
            identifier += 1
            uncertain = " (uncertain)" if low_confidence(record) else ""
            print(
                f"{record['id']}: {record['start']}-{record['end']} {record['text']}{uncertain}",
                flush=True,
            )
        write_json(job["repairs"], repairs)
        write_json(checked_path(job), [*read_json(checked_path(job), []), [start, end]])
    return identifier - first


def low_confidence(record: Record) -> bool:
    """Check whether recognition confidence is low enough to need a review.

    Args:
        record: Transcript record with optional confidence values.

    Returns:
        True for a low log probability or a high no-speech probability.
    """
    return record.get("avg_logprob", 0) < -0.7 or record.get("no_speech_prob", 0) > 0.6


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


def word_groups(words: list[Record], pause: float, longest: float) -> list[list[Record]]:
    """Group words at pauses, then divide long groups at their widest pause.

    Args:
        words: Word records in time order.
        pause: Silence in seconds that starts a new group.
        longest: Longest group in seconds that is not divided further.

    Returns:
        Groups of consecutive words in time order.
    """
    if len(words) < 2:
        return [words]
    silences = [b["start"] - a["end"] for a, b in zip(words, words[1:])]
    widest = max(silences)
    if widest <= pause and words[-1]["end"] - words[0]["start"] <= longest:
        return [words]
    cut = silences.index(widest) + 1
    return word_groups(words[:cut], pause, longest) + word_groups(words[cut:], pause, longest)


def split_cue(words: list[Record], text: str, pause: float, longest: float) -> list[dict[str, Any]]:
    """Divide a segment's subtitle text into cues that follow its speech.

    Args:
        words: Recognized words of the segment.
        text: Subtitle text, either the recognized words or a translation.
        pause: Silence in seconds that separates cues.
        longest: Longest cue in seconds.

    Returns:
        Cues with start, end, and text. Translated clauses are placed by their
        relative position in the text, so their timing is an estimate.
    """
    groups = word_groups(words, pause, longest)
    texts = ["".join(w["word"] for w in group) for group in groups]
    if "".join(texts).strip() != text:
        bounds = list(itertools.accumulate(len(t.strip()) for t in texts))
        texts = [""] * len(groups)
        position = 0
        # Latin punctuation needs a following space, so that 3.5 stays in one clause.
        for clause in re.split(r"(?<=[，。！？；…])|(?<=[,.!?;]\s)", text):
            middle = (position + len(clause) / 2) / len(text) * bounds[-1]
            position += len(clause)
            texts[min(bisect.bisect_left(bounds, middle), len(groups) - 1)] += clause
    cues = []
    for group, cue_text in zip(groups, texts):
        cue_text = cue_text.strip().rstrip("，")
        if not cue_text:
            continue
        start = group[0]["start"]
        # Leave short speech on screen long enough to read.
        end = max(group[-1]["end"], start + 0.6 + 0.18 * len(cue_text))
        cues.append(
            {
                "start": round(start, 3),
                "end": round(min(end, start + longest), 3),
                "text": cue_text,
            }
        )
    return cues


def split_path(job: Job) -> Path:
    """Locate the file of automatically divided cues.

    Args:
        job: Job containing the cue overrides path.

    Returns:
        Path of the generated file beside the manual cue overrides.
    """
    return job["cue_overrides"].with_name("split-cues.json")


def split_long_cues(job: Job, longest: float, pause: float) -> int:
    """Divide long segments and segments interrupted by others into cues.

    A recovered segment can start in a pause of an earlier segment. Undivided,
    the earlier cue would end there, before its last words. The generated file
    is replaced on each call and stores the text that it divides, so that the
    build can ignore it after that text changes.

    Args:
        job: Job settings and paths to recognition, translations, and overrides.
        longest: Longest cue in seconds.
        pause: Silence in seconds that separates cues.

    Returns:
        The number of segments divided. Segments with manual overrides are skipped.
    """
    records, _ = load_records(job)
    translations = load_translations(job) if uses_translations(job) else None
    duration = audio_duration(job["audio"])
    overrides = read_json(job["cue_overrides"], {})
    result = {}
    for index, record in enumerate(records):
        identifier = record["id"]
        text = record["text"] if translations is None else translations.get(identifier)
        words = record.get("words")
        if not words or not text or not text.strip() or str(identifier) in overrides:
            continue
        next_start = records[index + 1]["start"] if index + 1 < len(records) else duration
        if record["end"] - record["start"] <= longest and next_start >= words[-1]["start"]:
            continue
        cues = split_cue(words, text.strip(), pause, longest)
        for cue in cues:
            cue["end"] = min(cue["end"], duration)
        result[str(identifier)] = {"start": record["start"], "text": text, "cues": cues}
    write_json(split_path(job), result)
    return len(result)


def seconds(value: str) -> float:
    """Convert a time in seconds or hours:minutes:seconds format.

    Args:
        value: Time such as 388.5, 6:28.5, or 00:06:28,500.

    Returns:
        Time in seconds.

    Raises:
        ValueError: If the time is malformed.
    """
    total = 0.0
    for part in value.replace(",", ".").split(":"):
        total = total * 60 + float(part)
    return total


def anchor(value: str) -> tuple[float, float]:
    """Parse a pair of matching times in a reference file and the video.

    Args:
        value: Two times joined by an equals sign, such as 366=388.3.

    Returns:
        The reference time and the video time in seconds.

    Raises:
        ValueError: If the value is not a pair of valid times.
    """
    reference, video = value.split("=")
    return seconds(reference), seconds(video)


def align(time: float, anchors: list[tuple[float, float]]) -> float:
    """Convert a reference time to video time.

    Args:
        time: Time in the reference file in seconds.
        anchors: Matching reference and video times, sorted by reference time.

    Returns:
        Video time, interpolated between anchors. The offset of the nearest
        anchor applies before the first and after the last one.
    """
    if not anchors:
        return time
    index = bisect.bisect([a for a, _ in anchors], time)
    if index in (0, len(anchors)):
        reference, video = anchors[min(index, len(anchors) - 1)]
        return time + video - reference
    (a, b), (c, d) = anchors[index - 1], anchors[index]
    return b + (time - a) * (d - b) / (c - a)


def read_cues(path: Path) -> list[tuple[float, float, str]]:
    """Read cues from a SubRip file without checking numbering or overlaps.

    Args:
        path: UTF-8 SubRip file, which can come from another source.

    Returns:
        Start time, end time, and text on one line for each cue with text.

    Raises:
        ValueError: If the file has no cues.
    """
    cues = []
    time = r"(\d+:\d+:\d+[,.]\d+)"
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig")):
        match = re.search(rf"{time}\s*-->\s*{time}[^\n]*\n(.*)", block, re.DOTALL)
        if match and match[3].strip():
            cues.append((seconds(match[1]), seconds(match[2]), " ".join(match[3].split())))
    if not cues:
        raise ValueError(f"No subtitle cues found in {path}")
    return cues


def uncovered_cues(
    cues: list[tuple[float, float, str]],
    reference: list[tuple[float, float, str]],
    anchors: list[tuple[float, float]],
    tolerance: float,
) -> list[tuple[float, float, str]]:
    """Find reference cues shown at a time when the subtitles show nothing.

    Args:
        cues: Cues of the subtitle file to check.
        reference: Cues of another subtitle file for the same video.
        anchors: Matching reference and video times.
        tolerance: Allowed timing difference in seconds.

    Returns:
        Uncovered reference cues in video time.
    """
    anchors = sorted(anchors)
    missing = []
    for start, end, text in reference:
        start, end = align(start, anchors), align(end, anchors)
        if not any(a < end + tolerance and b > start - tolerance for a, b, _ in cues):
            missing.append((start, end, text))
    return sorted(missing)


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
    divided = read_json(split_path(job), {})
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
        shown = [{"start": start, "end": end, "text": text.strip()}]
        split = divided.get(str(identifier))
        if split and (split["start"], split["text"]) == (record["start"], text):
            shown = split["cues"]
        cues.extend([c["start"], c["end"], wrap(c["text"], language), identifier] for c in shown)
        limit = 12 if language in {"zh", "ja", "yue"} else 20
        if low_confidence(record) or any(
            len(c["text"]) / max(c["end"] - c["start"], 0.001) > limit for c in shown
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
    for name, description in (
        ("extract", None),
        ("transcribe", None),
        ("gaps", "List stretches without recognized words"),
        ("recover", "Recognize the gaps again without voice activity detection"),
        ("recheck", None),
        ("translations", None),
        ("split", "Divide long cues at pauses"),
        ("build", None),
        ("detect", None),
    ):
        command = commands.add_parser(name, help=description)
        command.add_argument("job", type=Path, help="Path to job.json")
        if name in ("extract", "transcribe", "recover"):
            command.add_argument("--force", action="store_true")
        if name in ("transcribe", "recheck", "recover"):
            command.add_argument("--model", help="Model name or local CTranslate2 model directory")
            command.add_argument("--device", default="cpu", choices=("cpu", "cuda", "auto"))
            command.add_argument("--compute-type", default="int8")
            command.add_argument("--threads", type=int, default=6)
        if name == "transcribe":
            command.add_argument("--batch-size", type=int, default=4)
        if name in ("recheck", "detect"):
            command.add_argument("--start", type=float, required=True, help="Start in seconds")
            command.add_argument("--end", type=float, required=True, help="End in seconds")
        if name in ("gaps", "recover"):
            command.add_argument(
                "--min-gap", type=float, default=4, help="Shortest gap in seconds (default: 4)"
            )
            command.add_argument("--start", type=float, default=0, help="Start in seconds")
            command.add_argument("--end", type=float, help="End in seconds")
        if name == "split":
            command.add_argument(
                "--max-duration", type=float, default=8, help="Longest cue in seconds (default: 8)"
            )
            command.add_argument(
                "--pause",
                type=float,
                default=1.2,
                help="Silence in seconds that separates cues (default: 1.2)",
            )
        if name == "recheck":
            command.add_argument("--replace-id", type=int)
        if name == "detect":
            command.add_argument("--threshold", type=float, default=0.2)
            command.add_argument("--gain", type=float, default=1)
    validate = commands.add_parser("validate")
    validate.add_argument("srt", type=Path)
    compare = commands.add_parser(
        "compare", help="List lines of a reference SRT that have no subtitle"
    )
    compare.add_argument("srt", type=Path, help="Subtitle file to check")
    compare.add_argument("reference", type=Path, help="Other UTF-8 SRT for the same video")
    compare.add_argument(
        "--anchor",
        type=anchor,
        action="append",
        default=[],
        metavar="REF=VIDEO",
        help="Matching times in the reference and the video; repeat for a different cut",
    )
    compare.add_argument(
        "--tolerance", type=float, default=0.8, help="Timing tolerance in seconds (default: 0.8)"
    )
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
    if args.command == "compare":
        reference = read_cues(args.reference)
        missing = uncovered_cues(read_cues(args.srt), reference, args.anchor, args.tolerance)
        for start, end, text in missing:
            print(f"{start:.1f}-{end:.1f} {text}")
        print(f"{len(missing)} of {len(reference)} reference lines have no subtitle")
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
    elif args.command == "split":
        if args.max_duration <= 0 or args.pause <= 0:
            raise ValueError("Maximum duration and pause must be positive")
        print(f"Divided {split_long_cues(job, args.max_duration, args.pause)} segments into cues")
    elif args.command in ("gaps", "recover"):
        duration = audio_duration(job["audio"])
        limit = duration if args.end is None else args.end
        if args.min_gap <= 0 or not 0 <= args.start < limit <= duration:
            raise ValueError("Minimum gap must be positive; range must be within the audio")
        records, _ = load_records(job)
        gaps = [
            (max(start, args.start), min(end, limit))
            for start, end in speech_gaps(records, duration, args.min_gap)
            if min(end, limit) - max(start, args.start) >= args.min_gap
        ]
        checked = read_json(checked_path(job), [])
        # Recovered words divide a checked gap into smaller ones, which stay checked.
        pending = [
            (start, end)
            for start, end in gaps
            if not any(a <= start + 0.01 and end - 0.01 <= b for a, b in checked)
        ]
        if args.command == "gaps":
            for gap in gaps:
                start, end = gap
                note = "" if gap in pending else " (checked)"
                print(f"{start:.1f}-{end:.1f} ({end - start:.1f}s) at {stamp(start)}{note}")
        elif args.force:
            pending = gaps
        total = sum(end - start for start, end in pending)
        if args.command == "gaps":
            print(
                f"{len(gaps)} gaps without recognized words; {len(pending)} not checked by recover ({total:.0f}s)"
            )
            return
        if not pending:
            print("No unchecked gaps; use --force to recognize them again")
            return
        print(f"Recognizing {len(pending)} gaps; {total:.0f}s in total", flush=True)
        added = recover(job, load_model(args, job), pending)
        print(
            f"Added {added} segments to {job['repairs']}. Recognition can invent text over music or silence: review each line before build."
        )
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
        # The gaps of a new transcript are different, so check them again.
        checked_path(job).unlink(missing_ok=True)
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
        next_id = next_identifier(job, records)
        replace_id = args.replace_id if args.replace_id is not None else next_id
        if args.replace_id is None:
            next_id += 1
        revised = []
        for segment in recognize_clip(load_model(args, job), clip, job):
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
