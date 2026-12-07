"""Phase 0 setup verification tests."""

import importlib
import os
import subprocess
import unittest
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent


class TestPhase0Setup(unittest.TestCase):
    """Verify folders, dependencies, .env loading, and .gitignore rules."""

    def test_required_directories_exist(self) -> None:
        for folder in ("Data", "docs", "src", "tests", "chroma_db"):
            with self.subTest(folder=folder):
                self.assertTrue((ROOT_DIR / folder).is_dir(), f"Missing folder: {folder}")

    def test_required_packages_importable(self) -> None:
        for pkg in ("fastembed", "chromadb", "groq", "openpyxl", "dotenv", "fastapi", "uvicorn"):
            with self.subTest(package=pkg):
                mod = importlib.import_module(pkg)
                self.assertIsNotNone(mod)

    def test_disallowed_heavy_packages_absent(self) -> None:
        for pkg in ("torch", "sentence_transformers"):
            with self.subTest(disallowed=pkg):
                with self.assertRaises(ImportError):
                    importlib.import_module(pkg)

    def test_dotenv_loads(self) -> None:
        env_path = ROOT_DIR / ".env"
        self.assertTrue(env_path.is_file(), ".env file is missing")
        loaded = load_dotenv(dotenv_path=env_path, override=True)
        self.assertTrue(loaded, "python-dotenv failed to load .env")
        self.assertIn("GROQ_API_KEY", os.environ)

    def test_gitignore_hides_env(self) -> None:
        gitignore_text = (ROOT_DIR / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".env", gitignore_text.splitlines())
        # If inside a git repo, also verify git check-ignore
        if (ROOT_DIR / ".git").exists():
            res = subprocess.run(
                ["git", "check-ignore", ".env"],
                cwd=ROOT_DIR,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, ".env is not ignored by git")


if __name__ == "__main__":
    unittest.main()
