import subprocess
import tempfile
import unittest
from pathlib import Path


class DesktopPlan(unittest.TestCase):
    def accepts(self, plan):
        script = Path(__file__).resolve().parents[1] / "upgrade-sonicde.sh"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.log"
            path.write_text(plan)
            run = subprocess.run(["bash", script, "--check-plan", path], capture_output=True)
        return run.returncode == 0

    def test_login_manager_and_empty_plans(self):
        self.assertTrue(self.accepts("[ebuild U ~] sonicde-base/sonic-login-manager-6.8.2-r1:6::sonicde\nTotal: 1 package"))
        self.assertTrue(self.accepts("Total: 0 packages, Size of downloads: 0 KiB"))

    def test_rejects_coordinated_components_including_binary_and_new_slots(self):
        for row in ("[binary U ] llvm-core/llvm-common-23.1.6::gentoo",
                    "[ebuild NS ] llvm-core/clang-23.1.6:23::gentoo",
                    "[ebuild U ] dev-db/postgresql-18.7:18::gentoo",
                    "[ebuild U ] sys-libs/musl-1.2.6-r4::gentoo",
                    "[ebuild NS ] dev-lang/rust-bin-1.99.1::gentoo"):
            with self.subTest(row=row):
                self.assertFalse(self.accepts(row + "\nTotal: 1 package"))

    def test_rejects_incomplete_or_unresolved_plans(self):
        for plan in ("", "Total: 1 package", "!!! required dependency masked\nTotal: 0 packages",
                     "[uninstall ] kde-apps/dolphin-26.08.3\nTotal: 0 packages"):
            with self.subTest(plan=plan):
                self.assertFalse(self.accepts(plan))
