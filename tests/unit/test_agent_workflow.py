"""Unit tests for the scripts/agent worktree workflow and .githooks/commit-msg guard."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AGENT_SCRIPT = REPO_ROOT / "scripts" / "agent"
COMMIT_MSG_HOOK = REPO_ROOT / ".githooks" / "commit-msg"


def _run(cmd: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged = {**os.environ, **(env or {})}
    return subprocess.run(cmd, cwd=cwd, env=merged, capture_output=True, text=True, check=False)


def _init_temp_repo(root: Path) -> Path:
    repo = root / "repo"
    repo.mkdir()
    _run(["git", "init", "-b", "main"], cwd=repo)
    _run(["git", "config", "user.name", "Test User"], cwd=repo)
    _run(["git", "config", "user.email", "test@example.com"], cwd=repo)
    (repo / "README.md").write_text("# temp repo\n", encoding="utf-8")
    _run(["git", "add", "README.md"], cwd=repo)
    _run(["git", "commit", "-m", "chore: initial commit"], cwd=repo)
    return repo


class TestAgentWorkflow(unittest.TestCase):
    def test_doctor_and_list_on_temp_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp))
            res_list = _run([str(AGENT_SCRIPT), "list"], cwd=repo)
            self.assertEqual(res_list.returncode, 0, res_list.stderr)
            self.assertIn("main", res_list.stdout)
            self.assertIn("clean", res_list.stdout)

            # Doctor runs cleanly and reports repository & worktree diagnostics (may warn on missing .venv/hooks)
            res_doc = _run([str(AGENT_SCRIPT), "doctor"], cwd=repo)
            self.assertIn("Repository:", res_doc.stdout)
            self.assertIn("Active worktrees:", res_doc.stdout)

    def test_invalid_branch_rejection_and_main_commit_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _init_temp_repo(root)
            wt_env = {"STJARNA_WORKTREE_ROOT": str(root / "worktrees")}

            for bad_branch in ("bad/slug", "no-slash", "feat/Bad_Caps", "main"):
                res = _run([str(AGENT_SCRIPT), "start", bad_branch], cwd=repo, env=wt_env)
                self.assertNotEqual(res.returncode, 0, f"expected rejection for {bad_branch}")
                self.assertIn("invalid branch name", res.stderr)

            # Refuse direct commit on main
            (repo / "note.txt").write_text("hello\n", encoding="utf-8")
            _run(["git", "add", "note.txt"], cwd=repo)
            res_main = _run([str(AGENT_SCRIPT), "commit", "feat: add note"], cwd=repo)
            self.assertNotEqual(res_main.returncode, 0)
            self.assertIn("default branch", res_main.stderr)

    def test_worktree_start_conventional_commit_attribution_and_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _init_temp_repo(root)
            wt_root = root / "worktrees"
            wt_env = {"STJARNA_WORKTREE_ROOT": str(wt_root)}

            # Start isolated worktree
            res_start = _run([str(AGENT_SCRIPT), "start", "feat/test-wt"], cwd=repo, env=wt_env)
            self.assertEqual(res_start.returncode, 0, res_start.stderr)
            wt_path = Path(res_start.stdout.strip())
            self.assertEqual(wt_path, wt_root / "feat" / "test-wt")
            self.assertTrue(wt_path.is_dir())

            # List shows both main and feat/test-wt
            res_list = _run([str(AGENT_SCRIPT), "list"], cwd=repo, env=wt_env)
            self.assertIn("feat/test-wt", res_list.stdout)

            # Stage a file inside the isolated worktree
            (wt_path / "feature.txt").write_text("ok\n", encoding="utf-8")
            _run(["git", "add", "feature.txt"], cwd=wt_path)

            # Reject non-conventional subject, >72 chars, and trailing period
            bad_long = "feat: " + ("x" * 70)
            for bad_msg in ("add feature without type", bad_long, "feat: trailing period."):
                res_bad = _run([str(AGENT_SCRIPT), "commit", bad_msg], cwd=wt_path, env=wt_env)
                self.assertNotEqual(res_bad.returncode, 0, f"expected failure for {bad_msg!r}")

            # Reject disallowed attribution in body (built dynamically to keep test file clean)
            disallowed_body = "Co-" + "Authored-By: Example <test@example.com>"
            res_attr = _run(
                [str(AGENT_SCRIPT), "commit", "feat: add feature", disallowed_body], cwd=wt_path, env=wt_env
            )
            self.assertNotEqual(res_attr.returncode, 0)
            self.assertIn("disallowed attribution", res_attr.stderr)

            # Valid Conventional Commit succeeds in the isolated worktree
            res_ok = _run([str(AGENT_SCRIPT), "commit", "feat: add isolated worktree feature"], cwd=wt_path, env=wt_env)
            self.assertEqual(res_ok.returncode, 0, res_ok.stderr)

            # Remove worktree and local branch via done --force
            res_done = _run([str(AGENT_SCRIPT), "done", "--force", "feat/test-wt"], cwd=repo, env=wt_env)
            self.assertEqual(res_done.returncode, 0, res_done.stderr)
            self.assertFalse(wt_path.exists())
            branch_check = _run(["git", "show-ref", "--verify", "refs/heads/feat/test-wt"], cwd=repo)
            self.assertNotEqual(branch_check.returncode, 0)

    def test_worktree_auto_symlinks_safe_done_prune_and_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = _init_temp_repo(root)
            # Ignore local caches just like the real repo so symlinks keep the worktree clean
            (repo / ".gitignore").write_text(".venv\n/data\nweb/node_modules\n", encoding="utf-8")
            _run(["git", "add", ".gitignore"], cwd=repo)
            _run(["git", "commit", "-m", "chore: add gitignore"], cwd=repo)

            # Seed primary checkout caches with sentinel files
            venv_dir = repo / ".venv"
            data_dir = repo / "data"
            venv_dir.mkdir()
            data_dir.mkdir()
            (venv_dir / "sentinel.txt").write_text("keep-venv\n", encoding="utf-8")
            (data_dir / "sentinel.txt").write_text("keep-data\n", encoding="utf-8")

            wt_root = root / "worktrees"
            wt_env = {"STJARNA_WORKTREE_ROOT": str(wt_root)}

            res_start = _run([str(AGENT_SCRIPT), "start", "chore/symlink-check"], cwd=repo, env=wt_env)
            self.assertEqual(res_start.returncode, 0, res_start.stderr)
            wt_path = Path(res_start.stdout.strip())

            # start auto-symlinks .venv and data from primary checkout into the new worktree
            self.assertTrue((wt_path / ".venv").is_symlink())
            self.assertTrue((wt_path / "data").is_symlink())
            self.assertEqual((wt_path / ".venv").resolve(), venv_dir.resolve())
            self.assertEqual((wt_path / "data").resolve(), data_dir.resolve())

            # status reports branch, worktree path, and clean state
            res_status = _run([str(AGENT_SCRIPT), "status"], cwd=wt_path, env=wt_env)
            self.assertEqual(res_status.returncode, 0, res_status.stderr)
            self.assertIn("chore/symlink-check", res_status.stdout)
            self.assertIn(str(wt_path), res_status.stdout)

            # done removes worktree & symlinks WITHOUT deleting primary .venv or data
            res_done = _run([str(AGENT_SCRIPT), "done", "--force", "chore/symlink-check"], cwd=repo, env=wt_env)
            self.assertEqual(res_done.returncode, 0, res_done.stderr)
            self.assertFalse(wt_path.exists())
            self.assertEqual((venv_dir / "sentinel.txt").read_text(encoding="utf-8"), "keep-venv\n")
            self.assertEqual((data_dir / "sentinel.txt").read_text(encoding="utf-8"), "keep-data\n")

            # prune exits cleanly on primary repo
            res_prune = _run([str(AGENT_SCRIPT), "prune"], cwd=repo, env=wt_env)
            self.assertEqual(res_prune.returncode, 0, res_prune.stderr)

    def test_commit_msg_hook_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            msg_file = Path(tmp) / "COMMIT_EDITMSG"

            msg_file.write_text("fix(cli): handle empty input\n\nExplain why.\n", encoding="utf-8")
            ok = _run([str(COMMIT_MSG_HOOK), str(msg_file)], cwd=REPO_ROOT)
            self.assertEqual(ok.returncode, 0, ok.stderr)

            msg_file.write_text("bad commit message\n", encoding="utf-8")
            bad = _run([str(COMMIT_MSG_HOOK), str(msg_file)], cwd=REPO_ROOT)
            self.assertNotEqual(bad.returncode, 0)

            msg_file.write_text("fix: trailing period.\n", encoding="utf-8")
            period = _run([str(COMMIT_MSG_HOOK), str(msg_file)], cwd=REPO_ROOT)
            self.assertNotEqual(period.returncode, 0)

            msg_file.write_text("chore: update\n\n" + "Gener" + "ated by a" + "i\n", encoding="utf-8")
            attr = _run([str(COMMIT_MSG_HOOK), str(msg_file)], cwd=REPO_ROOT)
            self.assertNotEqual(attr.returncode, 0)


if __name__ == "__main__":
    unittest.main()
