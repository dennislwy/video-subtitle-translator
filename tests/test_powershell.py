"""Exercise the PowerShell workflow with real CLI commands and mocked recognition."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")

# Run the real Python CLI without uv environment setup or model downloads.
# The wrapper still executes its actual PowerShell command handling, and FFmpeg
# still extracts audio. Only neural inference is replaced with fixed output.
RUNNER = """\
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import subtitle

arguments = sys.argv[1:]
assert arguments[:2] == ["run", "--project"], arguments
assert arguments[3] == "python", arguments
command = arguments[5:]
with Path(os.environ["SUBTITLE_TEST_LOG"]).open("a", encoding="utf-8") as handle:
    handle.write(json.dumps(command) + "\\n")
if os.environ.get("SUBTITLE_TEST_FAIL") == command[0]:
    raise SystemExit(23)
if command[0] == "transcribe":
    job = subtitle.load_job(Path(command[1]))
    text = "Good morning." if job.get("task") == "translate" else "おはようございます。"
    segment = SimpleNamespace(
        start=0.1, end=1.5, text=text, avg_logprob=-0.1,
        no_speech_prob=0.01, words=[],
    )
    info = SimpleNamespace(
        language="ja", language_probability=0.99, duration=2, duration_after_vad=1.4,
    )
    with (
        patch("subtitle.load_model", return_value=MagicMock()),
        patch("faster_whisper.BatchedInferencePipeline") as pipeline,
    ):
        pipeline.return_value.transcribe.return_value = ([segment], info)
        subtitle.main(command)
elif command[0] == "recover":
    model = MagicMock()
    model.transcribe.return_value = ([
        SimpleNamespace(
            start=0.5, end=1.5, text="もしもし。", avg_logprob=-0.1, no_speech_prob=0.01, words=[],
        )
    ], None)
    with patch("subtitle.load_model", return_value=model) as loader:
        subtitle.main(command)
    print("Model loads:", loader.call_count)
else:
    subtitle.main(command)
"""

HARNESS = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
function global:uv {
    & $env:SUBTITLE_TEST_PYTHON $env:SUBTITLE_TEST_RUNNER @args
}
$parameters = @{}
$values = $env:SUBTITLE_TEST_PARAMETERS | ConvertFrom-Json
foreach ($property in $values.PSObject.Properties) {
    $parameters[$property.Name] = $property.Value
}
& $env:SUBTITLE_TEST_SCRIPT @parameters
"""


@unittest.skipUnless(POWERSHELL and shutil.which("ffmpeg"), "PowerShell and FFmpeg are required")
class PowerShellWorkflowTests(unittest.TestCase):
    """Verify stage ordering, reuse, manual translation, and failure handling."""

    def setUp(self) -> None:
        """Create a temporary project with a short audio source and a CLI runner."""
        temporary = tempfile.TemporaryDirectory(prefix="subtitle pipeline ")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.project = self.directory / "project [one]"
        self.project.mkdir()
        self.script = self.project / "run-subtitles.ps1"
        shutil.copyfile(ROOT / "run-subtitles.ps1", self.script)
        shutil.copyfile(ROOT / "subtitle.py", self.project / "subtitle.py")
        self.runner = self.project / "runner.py"
        self.runner.write_text(RUNNER, encoding="utf-8")
        self.log = self.directory / "commands.jsonl"
        self.source = self.directory / "Japanese clip [01].wav"
        with wave.open(str(self.source), "wb") as audio:
            audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            audio.writeframes(b"\0\0" * 16000 * 2)
        self.manifest = self.project / "jobs" / self.source.stem / "job.json"

    def run_pipeline(
        self, *, fail: str = "", **parameters: Any
    ) -> subprocess.CompletedProcess[str]:
        """Run the actual wrapper with an inference stub and capture its output.

        Args:
            fail: CLI command to fail with a nonzero native exit status.
            **parameters: Named parameters passed to the PowerShell script.

        Returns:
            Process result containing exit status and captured UTF-8 output.
        """
        environment = dict(os.environ)
        environment.update(
            SUBTITLE_TEST_PYTHON=sys.executable,
            SUBTITLE_TEST_RUNNER=str(self.runner),
            SUBTITLE_TEST_SCRIPT=str(self.script),
            SUBTITLE_TEST_LOG=str(self.log),
            SUBTITLE_TEST_FAIL=fail,
            SUBTITLE_TEST_PARAMETERS=json.dumps({"VideoPath": str(self.source), **parameters}),
            PYTHONIOENCODING="utf-8",
        )
        return subprocess.run(
            [
                str(POWERSHELL),
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                HARNESS,
            ],
            cwd=self.directory,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=90,
        )

    def commands(self) -> list[list[str]]:
        """Return CLI calls recorded by the test runner."""
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def assert_success(self, result: subprocess.CompletedProcess[str]) -> None:
        """Assert script success with captured output included on failure.

        Args:
            result: Completed PowerShell process to inspect.
        """
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_translation_exports_subtitles_and_reuses_completed_work(self) -> None:
        """Run all stages with spaced paths, then reuse the existing English job."""
        result = self.run_pipeline(
            Language="ja",
            Task="translate",
            Model="medium",
            Device="cuda",
            ComputeType="float16",
            Threads=2,
            BatchSize=3,
        )
        self.assert_success(result)
        commands = self.commands()
        self.assertEqual(
            [call[0] for call in commands],
            ["init", "extract", "transcribe", "gaps", "split", "build", "validate"],
        )
        recognition = commands[2]
        for flag, value in (
            ("--model", "medium"),
            ("--device", "cuda"),
            ("--compute-type", "float16"),
            ("--threads", "2"),
            ("--batch-size", "3"),
        ):
            self.assertEqual(recognition[recognition.index(flag) + 1], value)
        output = self.project / "output" / f"{self.source.stem}.en.srt"
        self.assertIn("Good morning.", output.read_text(encoding="utf-8-sig"))
        self.log.unlink()
        self.assert_success(self.run_pipeline())
        self.assertEqual(
            [call[0] for call in self.commands()], ["gaps", "split", "build", "validate"]
        )

    def test_force_repeats_extraction_and_recognition(self) -> None:
        """Forward force to both protected stages when explicitly requested."""
        local_model = self.directory / "local model [test]"
        local_model.mkdir()
        self.assert_success(self.run_pipeline(Language="ja", Model=local_model.name))
        recognition = self.commands()[2]
        self.assertEqual(recognition[recognition.index("--model") + 1], str(local_model))
        self.log.unlink()
        self.assert_success(self.run_pipeline(Force=True))
        commands = self.commands()
        self.assertEqual(
            [call[0] for call in commands],
            ["extract", "transcribe", "gaps", "split", "build", "validate"],
        )
        self.assertIn("--force", commands[0])
        self.assertIn("--force", commands[1])

    def test_reviewed_translation_pauses_until_text_is_supplied(self) -> None:
        """Prepare Chinese entries, then resume to export supplied translations."""
        result = self.run_pipeline(Language="ja", TargetLanguage="zh")
        self.assert_success(result)
        self.assertIn("Paused:", result.stdout)
        self.assertEqual(
            [call[0] for call in self.commands()],
            ["init", "extract", "transcribe", "gaps", "translations"],
        )
        output = self.project / "output" / f"{self.source.stem}.zh.srt"
        self.assertFalse(output.exists())
        translation = self.manifest.parent / "translations" / "translations-001.json"
        translation.write_text(json.dumps({"1": "早上好。"}, ensure_ascii=False), encoding="utf-8")
        self.log.unlink()
        self.assert_success(self.run_pipeline())
        self.assertEqual(
            [call[0] for call in self.commands()],
            ["gaps", "translations", "split", "build", "validate"],
        )
        self.assertIn("早上好。", output.read_text(encoding="utf-8-sig"))

    def test_recover_adds_lines_before_translation_and_runs_once(self) -> None:
        """Recover missed speech before the pause and skip it on the next run."""
        with wave.open(str(self.source), "wb") as audio:
            audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            audio.writeframes(b"\0\0" * 16000 * 10)
        options = {"Language": "ja", "TargetLanguage": "zh", "Model": "large-v3", "Recover": True}
        result = self.run_pipeline(**options)
        self.assert_success(result)
        self.assertIn("Model loads: 1", result.stdout)
        commands = self.commands()
        self.assertEqual(
            [call[0] for call in commands],
            ["init", "extract", "transcribe", "recover", "translations"],
        )
        self.assertEqual(commands[3][commands[3].index("--model") + 1], "large-v3")
        translation = self.manifest.parent / "translations" / "translations-001.json"
        self.assertEqual(json.loads(translation.read_text(encoding="utf-8")), {"1": "", "2": ""})
        translation.write_text(
            json.dumps({"1": "早上好。", "2": "喂？"}, ensure_ascii=False), encoding="utf-8"
        )
        result = self.run_pipeline(**options)
        self.assert_success(result)
        self.assertIn("Model loads: 0", result.stdout)
        output = self.project / "output" / f"{self.source.stem}.zh.srt"
        self.assertIn("喂？", output.read_text(encoding="utf-8-sig"))
        # A run without the option reports that no gap is left to check.
        result = self.run_pipeline()
        self.assert_success(result)
        self.assertIn("0 not checked by recover", result.stdout)
        self.assertNotIn("Add -Recover", result.stdout)

    def test_native_command_failure_stops_the_workflow(self) -> None:
        """Stop on a nonzero inference exit status before exporting any output."""
        result = self.run_pipeline(Task="translate", fail="transcribe")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("exit code 23", result.stderr)
        self.assertEqual([call[0] for call in self.commands()], ["init", "extract", "transcribe"])
        self.assertFalse((self.project / "output").exists())

    def test_existing_job_settings_and_incomplete_recognition_are_protected(self) -> None:
        """Reject mismatched tasks or sources and transcripts lacking completion metadata."""
        self.assert_success(self.run_pipeline(Language="ja", Task="translate"))
        self.log.unlink()
        result = self.run_pipeline(Task="transcribe")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("different Task", result.stderr)
        other_source = self.directory / "other.wav"
        shutil.copyfile(self.source, other_source)
        result = self.run_pipeline(VideoPath=str(other_source), Name=self.source.stem)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("different video", result.stderr)
        (self.manifest.parent / "recognition.json").unlink()
        result = self.run_pipeline()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("may be incomplete", result.stderr)
        self.assertEqual(self.commands(), [])


if __name__ == "__main__":
    unittest.main()
