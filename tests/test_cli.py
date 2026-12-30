"""End-to-end tests for the command-line interface in offline demo mode."""

from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from web_research_digest.cli import main  # noqa: E402


class CliEndToEndTests(unittest.TestCase):
    def _run_cli(self, *args: str, env_overrides: dict[str, str | None] | None = None):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(SRC) + os.pathsep + env.get("PYTHONPATH", "")
        for key, value in (env_overrides or {}).items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        return subprocess.run(
            [sys.executable, "-m", "web_research_digest", *args],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_digest_command_runs_end_to_end_in_demo_mode(self) -> None:
        completed = self._run_cli(
            "digest", "local-first research workflows", "--provider", "demo", "--max-results", "2"
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stderr, "")
        self.assertIn("# Research Digest: local-first research workflows", completed.stdout)
        self.assertIn("- **Provider:** `demo`", completed.stdout)
        self.assertIn("- **Sources:** 2", completed.stdout)
        self.assertIn("## 1. Local-First Research Workflows for Small Teams", completed.stdout)

    def test_search_command_outputs_valid_json(self) -> None:
        completed = self._run_cli(
            "search", "python standard library", "--max-results", "2", "--format", "json"
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["provider"], "demo")
        self.assertEqual(payload["result_count"], 2)
        self.assertEqual(payload["results"][0]["rank"], 1)

    def test_main_writes_json_to_out_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "digest.json"
            stdout = io.StringIO()
            stderr = io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(
                    [
                        "digest",
                        "ai agent context",
                        "--provider",
                        "demo",
                        "--max-results",
                        "1",
                        "--format",
                        "json",
                        "--out",
                        str(out_path),
                    ]
                )
            self.assertEqual(code, 0)
            self.assertEqual(stdout.getvalue(), "")
            self.assertEqual(stderr.getvalue(), "")
            self.assertTrue(out_path.exists())
            data = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(data["source_count"], 1)
            self.assertEqual(data["documents"][0]["rank"], 1)

    def test_missing_epochal_key_returns_clear_error(self) -> None:
        completed = self._run_cli(
            "digest",
            "latest battery news",
            "--provider",
            "epochal",
            env_overrides={"EPOCHAL_API_KEY": None, "EPOCHAL_BASE_URL": None},
        )
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(completed.stdout, "")
        self.assertIn("EPOCHAL_API_KEY is not set", completed.stderr)
        self.assertIn("--provider demo", completed.stderr)

    def test_version_flag(self) -> None:
        completed = self._run_cli("--version")
        self.assertEqual(completed.returncode, 0)
        self.assertIn("web-research-digest 0.1.0", completed.stdout)

    def test_invalid_max_results_is_rejected(self) -> None:
        completed = self._run_cli("search", "query", "--max-results", "0")
        self.assertEqual(completed.returncode, 2)
        self.assertIn("--max-results must be between 1 and 20", completed.stderr)


if __name__ == "__main__":
    unittest.main()
