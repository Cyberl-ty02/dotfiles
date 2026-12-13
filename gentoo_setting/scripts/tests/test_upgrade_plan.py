import os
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


class NewsListing(unittest.TestCase):
    def run_listing(self, output, status):
        script = Path(__file__).resolve().parents[1] / "upgrade-sonicde.sh"
        definitions = script.read_text().split('case "$mode" in', 1)[0]
        command = definitions + """
eselect() { printf '%s\\n' "$NEWS_OUTPUT"; return "$NEWS_STATUS"; }
list_news
"""
        environment = dict(os.environ, NEWS_OUTPUT=output, NEWS_STATUS=str(status))
        return subprocess.run(
            ["bash", "-c", command], env=environment, capture_output=True, text=True
        )

    def test_rendered_entries_may_return_one(self):
        result = self.run_listing("News items:\n  [1]  Test news", 1)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Test news", result.stdout)
        self.assertIn("review relevant news", result.stdout)

    def test_successful_empty_listing(self):
        self.assertEqual(self.run_listing("News items:\n(none found)", 0).returncode, 0)

    def test_other_failures_remain_fatal(self):
        for output, status in (
            ("", 1), ("ERROR: unable to list repositories", 1),
            ("News items:\n  [1]  Partial result", 2),
        ):
            with self.subTest(output=output, status=status):
                self.assertEqual(self.run_listing(output, status).returncode, status)
