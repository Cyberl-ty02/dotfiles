"""Check the musl deployment linker selection and fallback configuration."""
import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "deploy_portage", Path(__file__).resolve().parents[1] / "deploy-portage.py"
)
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


class DeploymentToolchain(unittest.TestCase):
    @patch.object(deploy, "probe_linker")
    @patch.object(deploy.subprocess, "run")
    @patch.object(deploy.subprocess, "check_output", return_value="22.1.8\n")
    @patch.object(deploy.shutil, "which", side_effect=lambda command: command)
    def test_matching_mold_is_preferred(self, which, version, run, probe):
        run.return_value.returncode = 0
        self.assertEqual(deploy.verify_toolchain("musl"), "mold")
        run.assert_called_once_with(["portageq", "has_version", "/", "=llvm-core/llvmgold-22"])
        probe.assert_called_once_with("musl", "mold")

    @patch.object(deploy, "probe_linker")
    @patch.object(deploy.subprocess, "run")
    @patch.object(deploy.subprocess, "check_output", return_value="22.1.8\n")
    @patch.object(deploy.shutil, "which", side_effect=lambda command: command)
    def test_wrong_llvmgold_uses_lld(self, which, version, run, probe):
        run.return_value.returncode = 1
        self.assertEqual(deploy.verify_toolchain("musl"), "lld")
        probe.assert_called_once_with("musl", "lld")

    @patch.object(deploy, "probe_linker")
    @patch.object(deploy.subprocess, "run")
    @patch.object(deploy.subprocess, "check_output", return_value="22.1.8\n")
    @patch.object(deploy.shutil, "which", side_effect=lambda command: None if command == "ld.mold" else command)
    def test_missing_mold_uses_lld(self, which, version, run, probe):
        self.assertEqual(deploy.verify_toolchain("musl"), "lld")
        run.assert_not_called()
        probe.assert_called_once_with("musl", "lld")

    @patch.object(deploy, "probe_linker", side_effect=[subprocess.CalledProcessError(1, "clang"), None])
    @patch.object(deploy.subprocess, "run")
    @patch.object(deploy.subprocess, "check_output", return_value="22.1.8\n")
    @patch.object(deploy.shutil, "which", side_effect=lambda command: command)
    def test_broken_mold_uses_lld(self, which, version, run, probe):
        run.return_value.returncode = 0
        self.assertEqual(deploy.verify_toolchain("musl"), "lld")
        self.assertEqual([call.args for call in probe.call_args_list], [("musl", "mold"), ("musl", "lld")])

    def test_fallback_changes_only_default_linker(self):
        source = deploy.SETTINGS / "pc/portage"
        original = deploy.config_plan(source, "musl", "mold")
        fallback = deploy.config_plan(source, "musl", "lld")
        make_conf = deploy.PORTAGE / "make.conf"
        original[make_conf] = original[make_conf].replace(
            b'DEFAULT_LINKER="mold"', b'DEFAULT_LINKER="lld"'
        )
        self.assertEqual(fallback, original)


if __name__ == "__main__":
    unittest.main()
