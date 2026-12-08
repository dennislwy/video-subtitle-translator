"""Verify subtitle exports, recognition settings, and preservation of existing output."""

import json
import tempfile
import unittest
import wave
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

from subtitle import (
    build,
    load_job,
    load_model,
    load_records,
    main,
    read_json,
    validate_srt,
    write_json,
)


class SubtitleWorkflowTests(unittest.TestCase):
    """Exercise subtitle workflows with temporary files and mocked inference."""

    def setUp(self) -> None:
        """Create an isolated legacy job and a five-second PCM audio fixture."""
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.job = {
            key: root / name
            for key, name in {
                "audio": "audio.wav",
                "transcript": "source.jsonl",
                "repairs": "repairs.json",
                "translations": "translations",
                "cue_overrides": "overrides.json",
                "output": "video.part.one.chs.srt",
                "review": "review.json",
            }.items()
        }
        with wave.open(str(self.job["audio"]), "wb") as audio:
            audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            audio.writeframes(b"\0\0" * 16000 * 5)

    def records(self, rows: list[dict[str, Any]]) -> None:
        """Write original recognition records for the test job.

        Args:
            rows: Serializable transcript records to write as JSON lines.
        """
        self.job["transcript"].write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")

    def translations(self, values: dict[str, str | None]) -> None:
        """Write supplied translations for the test job.

        Args:
            values: Segment IDs mapped to subtitle text or None for omission.
        """
        write_json(self.job["translations"] / "translations-001.json", values)

    def test_repairs_and_timing_overrides_keep_translation_ids(self) -> None:
        """Preserve segment IDs while applying repairs and displayed cue overrides."""
        self.records([{"id": 1, "start": 0, "end": 5, "text": "repetition"}])
        write_json(
            self.job["repairs"],
            [
                {
                    "replace_id": 1,
                    "segments": [
                        {"id": 1, "start": 1, "end": 2, "text": "hello"},
                        {"id": 2, "start": 3, "end": 4, "text": "thanks"},
                    ],
                }
            ],
        )
        self.translations({"1": "你好。", "2": "谢谢。"})
        write_json(
            self.job["cue_overrides"], {"1": [{"start": 1.2, "end": 2.2, "text": "早上好。"}]}
        )
        self.assertEqual(build(self.job), 2)
        text = self.job["output"].read_text(encoding="utf-8-sig")
        self.assertIn("00:00:01,200 --> 00:00:02,200\n早上好。", text)
        self.assertNotIn("你好。", text)
        self.assertEqual(validate_srt(self.job["output"], 5), 2)

    def test_missing_translation_does_not_overwrite_existing_subtitles(self) -> None:
        """Preserve existing output when a required translation is missing."""
        self.records([{"id": 1, "start": 1, "end": 2, "text": "hello"}])
        self.job["output"].write_text("existing subtitles", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Missing translation IDs"):
            build(self.job)
        self.assertEqual(self.job["output"].read_text(encoding="utf-8"), "existing subtitles")

    def test_omitted_segment_and_overlap_resolution(self) -> None:
        """Omit null translations and trim overlapping cue endings."""
        self.records(
            [
                {"id": 1, "start": 1, "end": 2.5, "text": "one"},
                {"id": 2, "start": 2, "end": 3, "text": "two"},
                {"id": 3, "start": 4, "end": 5, "text": "noise"},
            ]
        )
        self.translations({"1": "一。", "2": "二。", "3": None})
        self.assertEqual(build(self.job), 2)
        self.assertIn(
            "00:00:01,000 --> 00:00:02,000", self.job["output"].read_text(encoding="utf-8-sig")
        )
        self.assertEqual(validate_srt(self.job["output"], 5), 2)

    def test_bad_override_does_not_overwrite_existing_subtitles(self) -> None:
        """Preserve existing output when an override exceeds the audio duration."""
        self.records([{"id": 1, "start": 1, "end": 2, "text": "hello"}])
        self.translations({"1": "你好。"})
        write_json(self.job["cue_overrides"], {"1": [{"start": 4, "end": 9, "text": "你好。"}]})
        self.job["output"].write_text("previous", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid timing"):
            build(self.job)
        self.assertEqual(self.job["output"].read_text(encoding="utf-8"), "previous")

    def test_duplicate_repair_ids_are_rejected(self) -> None:
        """Reject repairs that reuse another surviving segment's ID."""
        self.records(
            [
                {"id": 1, "start": 1, "end": 2, "text": "one"},
                {"id": 2, "start": 3, "end": 4, "text": "two"},
            ]
        )
        write_json(
            self.job["repairs"],
            [{"replace_id": 1, "segments": [{"id": 2, "start": 1, "end": 2, "text": "duplicate"}]}],
        )
        with self.assertRaisesRegex(ValueError, "duplicate segment IDs"):
            load_records(self.job)

    def initialize(self, *options: str, name: str = "example") -> Path:
        """Create a job through the CLI under the temporary test directory.

        Args:
            *options: Additional arguments for the init command.
            name: Name of the job directory to create.

        Returns:
            The created job's manifest path.
        """
        root = Path(self.temporary.name)
        source = root / "example.mp4"
        source.touch()
        with patch("subtitle.ROOT", root):
            main(["init", str(source), "--name", name, *options])
        return root / "jobs" / name / "job.json"

    def test_default_job_exports_detected_language_without_translations(self) -> None:
        """Export detected-language recognition without using translation files."""
        manifest = self.initialize()
        job = load_job(manifest)
        self.assertEqual(job["language"], "auto")
        self.assertEqual(job["output"].name, "example.srt")
        job["audio"] = self.job["audio"]
        job["transcript"].write_text(
            json.dumps({"id": 1, "start": 1, "end": 4, "text": "Selamat pagi semua."}),
            encoding="utf-8",
        )
        write_json(job["directory"] / "recognition.json", {"language": "ms"})
        # Unused translation files must not change direct transcription output.
        write_json(job["translations"] / "translations-001.json", {"1": "wrong language"})
        self.assertEqual(build(job), 1)
        self.assertIn("Selamat pagi semua.", job["output"].read_text(encoding="utf-8-sig"))
        with self.assertRaisesRegex(ValueError, "builds subtitles directly"):
            main(["translations", str(manifest)])

    def test_reviewed_translation_supports_non_chinese_target(self) -> None:
        """Export supplied French translations of Korean recognition records."""
        manifest = self.initialize("--language", "ko", "--target-language", "fr")
        job = load_job(manifest)
        self.assertEqual(job["output"].name, "example.fr.srt")
        job["audio"] = self.job["audio"]
        job["transcript"].write_text(
            json.dumps({"id": 1, "start": 1, "end": 4, "text": "안녕하세요", "avg_logprob": -1}),
            encoding="utf-8",
        )
        main(["translations", str(manifest)])
        path = job["translations"] / "translations-001.json"
        self.assertEqual(read_json(path), {"1": ""})
        write_json(path, {"1": "Bonjour à tous."})
        self.assertEqual(build(job), 1)
        self.assertIn("Bonjour à tous.", job["output"].read_text(encoding="utf-8-sig"))
        flag = read_json(job["review"])[0]
        self.assertEqual(flag["source_language"], "ko")
        self.assertEqual(flag["subtitle_language"], "fr")
        self.assertEqual(flag["subtitle_text"], "Bonjour à tous.")

    def test_invalid_language_or_translation_target_creates_no_job(self) -> None:
        """Reject unsupported language settings before creating job files."""
        for options in (
            ("--language", "invalid"),
            ("--target-language", "auto"),
            ("--target-language", "invalid"),
            ("--task", "translate", "--target-language", "fr"),
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.initialize(*options)
            self.assertFalse((Path(self.temporary.name) / "jobs").exists())

    def test_recognition_and_recheck_keep_task_and_detected_source_language(self) -> None:
        """Keep recognition tasks and source languages consistent during rechecks."""
        for task, source_language, text in (
            ("transcribe", "auto", "Buenos días a todos."),
            ("translate", "auto", "Good morning, everyone."),
            ("transcribe", "es", "Buenos días a todos."),
        ):
            with self.subTest(task=task, language=source_language):
                root = Path(self.temporary.name)
                name = f"{task}-{source_language}"
                manifest = self.initialize("--task", task, "--language", source_language, name=name)
                job = load_job(manifest)
                # Supply a real short WAV, replacing only model inference.
                job["audio"].parent.mkdir(parents=True, exist_ok=True)
                job["audio"].write_bytes(self.job["audio"].read_bytes())
                segment = SimpleNamespace(
                    start=1,
                    end=4,
                    text=text,
                    avg_logprob=-0.1,
                    no_speech_prob=0.01,
                    words=[],
                )
                info = SimpleNamespace(
                    language="es",
                    language_probability=0.99,
                    duration=5,
                    duration_after_vad=3,
                )
                model = MagicMock(supported_languages=["en", "es"])
                model.transcribe.return_value = ([segment], info)
                with (
                    patch("faster_whisper.WhisperModel", return_value=model) as constructor,
                    patch("faster_whisper.BatchedInferencePipeline") as pipeline,
                    patch("subtitle.ROOT", root),
                ):
                    pipeline.return_value.transcribe.return_value = ([segment], info)
                    main(["transcribe", str(manifest)])
                    call = pipeline.return_value.transcribe.call_args.kwargs
                    self.assertEqual(call["task"], task)
                    self.assertEqual(call["language"], None if source_language == "auto" else "es")
                    self.assertEqual(call["word_timestamps"], task != "translate")
                    self.assertEqual(
                        constructor.call_args.args[0],
                        "large-v3" if task == "translate" else "large-v3-turbo",
                    )
                    main(
                        [
                            "recheck",
                            str(manifest),
                            "--start",
                            "0",
                            "--end",
                            "5",
                            "--replace-id",
                            "1",
                        ]
                    )
                    self.assertEqual(model.transcribe.call_args.kwargs["task"], task)
                    self.assertEqual(model.transcribe.call_args.kwargs["language"], "es")
                    if task == "translate":
                        with self.assertRaisesRegex(ValueError, "Turbo is not trained"):
                            main(
                                [
                                    "recheck",
                                    str(manifest),
                                    "--start",
                                    "0",
                                    "--end",
                                    "5",
                                    "--model",
                                    "turbo",
                                ]
                            )
                self.assertEqual(build(job), 1)
                self.assertIn(text, job["output"].read_text(encoding="utf-8-sig"))

    def test_english_wrapping_preserves_words(self) -> None:
        """Wrap English subtitles without breaking words across lines."""
        self.job.update(task="transcribe", language="en")
        text = "Supercalifragilisticexpialidocious is an unusually long word in this sentence."
        self.records([{"id": 1, "start": 0, "end": 5, "text": text}])
        build(self.job)
        exported = self.job["output"].read_text(encoding="utf-8-sig")
        self.assertIn("Supercalifragilisticexpialidocious", exported)
        self.assertEqual(" ".join(exported.strip().splitlines()[2:]), text)

    def test_english_only_model_rejects_incompatible_jobs(self) -> None:
        """Reject English-only models for non-English sources or translation tasks."""
        root = Path(self.temporary.name)
        write_json(root / "recognition.json", {"language": "es"})
        for command, language, task in (
            ("transcribe", "es", "transcribe"),
            ("recheck", "auto", "transcribe"),
            ("transcribe", "auto", "translate"),
        ):
            with self.subTest(command=command, language=language, task=task):
                args = Namespace(
                    command=command, model="tiny.en", device="cpu", compute_type="int8", threads=1
                )
                job = {"directory": root, "language": language, "task": task}
                with patch(
                    "faster_whisper.WhisperModel",
                    return_value=MagicMock(supported_languages=["en"]),
                ):
                    with self.assertRaisesRegex(
                        ValueError, "does not support|requires a multilingual"
                    ):
                        load_model(args, job)


if __name__ == "__main__":
    unittest.main()
