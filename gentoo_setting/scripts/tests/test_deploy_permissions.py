"""Public Portage paths must remain readable under a private maintenance umask."""
import importlib.util
import os
from pathlib import Path
import stat
import tempfile
import unittest


spec = importlib.util.spec_from_file_location(
    "deploy_portage", Path(__file__).resolve().parents[1] / "deploy-portage.py"
)
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


class DeploymentPermissions(unittest.TestCase):
    def test_nested_public_paths_and_private_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            previous = os.umask(0o077)
            try:
                target = base / "patches" / "media-libs" / "example"
                deploy.ensure_public_directory(target)
                for path in (target, target.parent, target.parent.parent):
                    self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o755)
                backup = base / "private-backup"
                backup.mkdir()
                self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o700)
            finally:
                os.umask(previous)

    def test_failure_restores_private_umask(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            occupied = base / "not-a-directory"
            occupied.write_text("keep")
            previous = os.umask(0o077)
            try:
                with self.assertRaises(FileExistsError):
                    deploy.ensure_public_directory(occupied)
                backup = base / "private-backup"
                backup.mkdir()
                self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o700)
                self.assertEqual(occupied.read_text(), "keep")
            finally:
                os.umask(previous)


if __name__ == "__main__":
    unittest.main()
