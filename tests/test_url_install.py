"""Exercise Reword with just the support files named by SKILL.md."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class UrlInstall(unittest.TestCase):
    def test_prompt_from_referenced_files(self):
        # A direct URL has no directory listing. Stage the literal support
        # paths used by this skill without borrowing modules from the checkout.
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        paths = set(re.findall(r"(?:scripts|references|assets)/[\w.-]+", skill))
        with tempfile.TemporaryDirectory() as folder:
            for relative in paths:
                target = Path(folder, relative)
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(ROOT / relative, target)
            run = subprocess.run(
                [sys.executable, "-ESB", "scripts/reword.py", "prompt", "-",
                 "--destination", "email", "--no-voice", "--no-questions"],
                cwd=folder, input="The studio opens at 8 am on Tuesdays.",
                capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertTrue(json.loads(run.stdout)["instructions"])

        # Also cover entry points and data loaded only by other commands.
        for pattern in ("scripts/*.py", "assets/*.json", "assets/*.txt",
                        "assets/*.html", "references/*.md"):
            for path in ROOT.glob(pattern):
                self.assertIn(path.relative_to(ROOT).as_posix(), paths)
