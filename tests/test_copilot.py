import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

import copilot  # noqa: E402


def make_args(**overrides):
    defaults = {
        "explicit_mode": None,
        "mode": "inspect",
        "apply": False,
        "approved_by": None,
        "approval_note": None,
        "board_id": None,
        "project_key": None,
        "project_keys": None,
        "sprint_id": None,
        "sprint_name": None,
        "start_date": None,
        "end_date": None,
        "issue_keys": None,
        "jql": None,
        "extra": None,
        "output_file": None,
        "team_map": None,
        "workdir": None,
        "model": None,
        "compile_only": True,
    }
    defaults.update(overrides)
    return types.SimpleNamespace(**defaults)


class CopilotTestCase(unittest.TestCase):
    def test_validation_passes(self):
        self.assertEqual(copilot.run_validation(), 0)

    def test_resolve_team_map_missing_explicit_path_raises(self):
        with self.assertRaises(FileNotFoundError):
            copilot.resolve_team_map(os.path.join(ROOT_DIR, "config", "does-not-exist.yaml"))

    def test_validate_team_map_rejects_bad_schema(self):
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as tf:
            tf.write("board: []\nteam: []\napproval: {}\n")
            path = tf.name
        try:
            ok, msg = copilot.validate_team_map_file(path)
            self.assertFalse(ok)
            self.assertIn("'board' must be a YAML dictionary", msg)
        finally:
            os.remove(path)

    def test_check_approval_authority(self):
        example_map = os.path.join(ROOT_DIR, "config", "team-map.example.yaml")
        ok, _ = copilot.check_approval_authority(example_map, "alex rivera")
        self.assertTrue(ok)
        ok_email, _ = copilot.check_approval_authority(example_map, "eng.manager@example.com")
        self.assertTrue(ok_email)
        bad, _ = copilot.check_approval_authority(example_map, "Unknown Person")
        self.assertFalse(bad)

    def test_report_only_mode_rejects_apply(self):
        args = make_args(apply=True, approved_by="Alex Rivera")
        rc = copilot.execute_mode("inspect-sprint", args)
        self.assertEqual(rc, 1)

    def test_mutation_mode_requires_valid_approved_by_on_apply(self):
        args_missing = make_args(apply=True, approved_by=None)
        self.assertEqual(copilot.execute_mode("suggest-owner", args_missing), 1)

        args_blank = make_args(apply=True, approved_by="   ")
        self.assertEqual(copilot.execute_mode("suggest-owner", args_blank), 1)

        args_unauth = make_args(apply=True, approved_by="Unauthorized User")
        self.assertEqual(copilot.execute_mode("suggest-owner", args_unauth), 1)

    def test_compile_only_creates_nested_output_dir_and_merges_project_keys(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = os.path.join(tmpdir, "nested", "report.md")
            args = make_args(
                project_key="ENG",
                project_keys="CORE,ENG,OPS",
                output_file=out_file,
                compile_only=True,
            )
            rc = copilot.execute_mode("triage-queue", args)
            self.assertEqual(rc, 0)
            self.assertTrue(os.path.isfile(out_file))
            with open(out_file, "r", encoding="utf-8") as f:
                content = f.read()
            self.assertIn("- project_keys: ENG,CORE,OPS", content)
            self.assertIn("- board_id: 1001", content)

    def test_progress_pulse_skips_compiled_prompts_for_previous_snapshot(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            compiled = os.path.join(tmpdir, "progress-pulse-20260101T000000Z.md")
            real_snap = os.path.join(tmpdir, "progress-pulse-20260102T000000Z.md")
            compiled_latest = os.path.join(tmpdir, "progress-pulse-20260103T000000Z.md")
            with open(compiled, "w", encoding="utf-8") as f:
                f.write(f"{copilot.PROMPT_PREAMBLE_MARKER}\nMode: progress-pulse\n")
            with open(real_snap, "w", encoding="utf-8") as f:
                f.write("# Sprint Snapshot Overview\nCompleted: 5/10\n")
            with open(compiled_latest, "w", encoding="utf-8") as f:
                f.write(f"{copilot.PROMPT_PREAMBLE_MARKER}\nMode: progress-pulse\n")

            with mock.patch.object(copilot, "OUTPUT_DIR", tmpdir):
                args = make_args(compile_only=True)
                prompt = copilot.assemble_prompt(
                    "progress-pulse",
                    args,
                    os.path.join(ROOT_DIR, "config", "team-map.example.yaml"),
                )
            self.assertIn("Completed: 5/10", prompt)
            self.assertEqual(prompt.count(copilot.PROMPT_PREAMBLE_MARKER), 1)

    def test_apply_with_mocked_codex_logs_started_and_completed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            team_map_path = os.path.join(tmpdir, "team-map.yaml")
            audit_rel = os.path.join(tmpdir, "audit", "approvals.log")
            with open(team_map_path, "w", encoding="utf-8") as f:
                f.write(
                    f"""board:
  id: "1001"
  project_keys: ["ENG"]
approval:
  assigning_authorities:
    - name: "Alex Rivera"
      jira_assignee: "alex.rivera@example.com"
  audit_log: "{audit_rel.replace(os.sep, "/")}"
team:
  - name: "Alex Rivera"
    jira_assignee: "alex.rivera@example.com"
"""
                )
            out_file = os.path.join(tmpdir, "out.md")
            args = make_args(
                apply=True,
                approved_by="Alex Rivera",
                issue_keys="ENG-101",
                team_map=team_map_path,
                output_file=out_file,
                compile_only=False,
            )

            def fake_run(cmd, stdin=None):
                idx = cmd.index("--output-last-message")
                with open(cmd[idx + 1], "w", encoding="utf-8") as out_f:
                    out_f.write("APPROVED: ENG-101")
                return types.SimpleNamespace(returncode=0)

            with mock.patch.object(shutil, "which", return_value="codex"), mock.patch.object(
                subprocess, "run", side_effect=fake_run
            ):
                rc = copilot.execute_mode("suggest-owner", args)

            self.assertEqual(rc, 0)
            with open(audit_rel, "r", encoding="utf-8") as f:
                log_text = f.read()
            self.assertIn("status=started", log_text)
            self.assertIn("status=completed", log_text)
            self.assertIn("approved_by=Alex Rivera", log_text)

    def test_load_dotenv_file_does_not_override_existing(self):
        with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False, encoding="utf-8") as tf:
            tf.write('DEFAULT_BOARD_ID=9999\nCODEX_MODEL="gpt-5"\n')
            env_path = tf.name
        try:
            with mock.patch.dict(os.environ, {"DEFAULT_BOARD_ID": "1234"}, clear=False):
                os.environ.pop("CODEX_MODEL", None)
                copilot.load_dotenv_file(env_path)
                self.assertEqual(os.environ["DEFAULT_BOARD_ID"], "1234")
                self.assertEqual(os.environ["CODEX_MODEL"], "gpt-5")
        finally:
            os.remove(env_path)

    def test_run_install_in_temp_codex_home(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.dict(os.environ, {"CODEX_HOME": tmpdir}):
                self.assertEqual(copilot.run_install(), 0)
                # Re-running install should cleanly replace existing link/junction
                self.assertEqual(copilot.run_install(), 0)
                installed_skill = os.path.join(tmpdir, "skills", "jira-sprint-copilot", "SKILL.md")
                self.assertTrue(os.path.isfile(installed_skill))
                link_path = os.path.join(tmpdir, "skills", "jira-sprint-copilot")
                if os.path.islink(link_path):
                    os.unlink(link_path)
                elif copilot._is_windows_reparse_point(link_path):
                    os.rmdir(link_path)

    def test_all_nine_modes_compile_cleanly(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            for mode in sorted(set(copilot.MODE_ALIASES.values())):
                out_file = os.path.join(tmpdir, f"{mode}.md")
                args = make_args(output_file=out_file, compile_only=True)
                self.assertEqual(copilot.execute_mode(mode, args), 0, f"Mode {mode} failed")
                self.assertTrue(os.path.isfile(out_file))

    def test_packaged_output_dir_and_cwd_team_map_resolution(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            local_map = os.path.join(tmpdir, "team-map.local.yaml")
            with open(local_map, "w", encoding="utf-8") as f:
                f.write("board:\n  id: '1'\napproval:\n  assigning_authorities: []\nteam:\n  - name: A\n    jira_assignee: a@x.com\n")

            orig_cwd = os.getcwd()
            try:
                os.chdir(tmpdir)
                resolved = copilot.resolve_team_map()
                self.assertEqual(os.path.abspath(resolved), os.path.abspath(local_map))
                with mock.patch.object(copilot, "IS_PACKAGED", True):
                    self.assertEqual(
                        os.path.abspath(copilot.get_output_dir()),
                        os.path.abspath(os.path.join(tmpdir, ".jira-sprint-copilot", "output")),
                    )
            finally:
                os.chdir(orig_cwd)


if __name__ == "__main__":
    unittest.main()
