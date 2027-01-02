"""Unit tests for linker policy rendering, probing and transactional writes."""
import importlib.util
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest


MODULE_PATH = Path(__file__).resolve().parents[1] / "linker_policy.py"
spec = importlib.util.spec_from_file_location("linker_policy", MODULE_PATH)
policy = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = policy
spec.loader.exec_module(policy)


def completed(command, returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(command, returncode, stdout, stderr)


class MakeConfRendering(unittest.TestCase):
    def test_all_linkers_render_consistent_triples(self):
        template = (
            Path(__file__).resolve().parents[2]
            / "pc/portage/make.conf"
        ).read_text()
        for linker in policy.LINKERS:
            with self.subTest(linker=linker):
                rendered = policy.render_make_conf(template, linker)
                assignments = policy._parse_assignments(rendered)
                self.assertEqual(assignments["DEFAULT_LINKER"], linker)
                self.assertEqual(assignments["LD"], f"ld.{linker}")
                self.assertTrue(
                    assignments["LDFLAGS"].startswith(f"-fuse-ld={linker} ")
                )
                self.assertIn("${CLANG_LTO_FLAGS}", assignments["LDFLAGS"])
                self.assertIn("${CLANG_LTO_LINK_FLAGS}", assignments["LDFLAGS"])
                for flag in policy.LINKER_SPECS[linker].tail_flags:
                    self.assertIn(flag, assignments["LDFLAGS"])
                if linker != "mold":
                    self.assertNotIn("-fuse-ld=mold", assignments["LDFLAGS"])

    def test_wsl_template_renders_without_mold_default(self):
        template = (
            Path(__file__).resolve().parents[2]
            / "wsl/portage/make.conf"
        ).read_text()
        self.assertEqual(policy.managed_make_conf_linker(template, template), "wild")
        for linker in policy.FORMAL_POLICIES[1:]:
            with self.subTest(linker=linker):
                rendered = policy.render_make_conf(template, linker)
                assignments = policy._parse_assignments(rendered)
                self.assertEqual(assignments["DEFAULT_LINKER"], linker)
                self.assertEqual(assignments["LD"], f"ld.{linker}")
                self.assertIn("${CLANG_LTO_LINK_FLAGS}", assignments["LDFLAGS"])
                self.assertNotIn("-fuse-ld=mold", assignments["LDFLAGS"])

    def test_legacy_formula_is_recognized_and_comments_survive(self):
        template = (
            Path(__file__).resolve().parents[2]
            / "pc/portage/make.conf"
        ).read_text()
        legacy = template.replace('DEFAULT_LINKER="wild"', 'DEFAULT_LINKER="mold"')
        legacy = legacy.replace('LD="ld.wild"', 'LD="ld.${DEFAULT_LINKER}"')
        legacy = legacy.replace(
            "-fuse-ld=wild ${CLANG_LTO_FLAGS}",
            "-fuse-ld=${DEFAULT_LINKER} ${CLANG_LTO_FLAGS}",
        )
        legacy += "# local operational note\n"
        self.assertEqual(policy.managed_make_conf_linker(legacy, template), "mold")
        updated = policy.update_make_conf(legacy, template, "wild")
        self.assertIn("# local operational note", updated)
        self.assertEqual(policy.managed_make_conf_linker(updated, template), "wild")

    def test_local_make_conf_changes_stop_the_update(self):
        template = (
            Path(__file__).resolve().parents[2]
            / "pc/portage/make.conf"
        ).read_text()
        changed = template.replace('MAKEOPTS="-j13 -l13"', 'MAKEOPTS="-j2"')
        with self.assertRaisesRegex(ValueError, "local modifications"):
            policy.update_make_conf(changed, template, "lld")
        invalid = template.replace('DEFAULT_LINKER="wild"', 'DEFAULT_LINKER="gold"')
        with self.assertRaisesRegex(ValueError, "local modifications"):
            policy.update_make_conf(invalid, template, "lld")
        duplicate = template + '\nDEFAULT_LINKER="lld"\n'
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            policy._parse_assignments(duplicate)


class ClangConfigRendering(unittest.TestCase):
    def test_slots_render_the_same_linker_and_preserve_comments(self):
        repo = Path(__file__).resolve().parents[2]
        for role in ("pc", "wsl"):
            first = (repo / f"{role}/clang/22/gentoo-linker.cfg").read_text()
            second = (repo / f"{role}/clang/23/gentoo-linker.cfg").read_text()
            for linker in policy.LINKERS:
                with self.subTest(role=role, linker=linker):
                    rendered_first = policy.render_clang_config(first, linker)
                    rendered_second = policy.render_clang_config(second, linker)
                    self.assertEqual(rendered_first, rendered_second)
                    self.assertEqual(policy.active_clang_linker(rendered_first), linker)
                    self.assertIn("clang-linker-config", rendered_first)

    def test_managed_clang_config_rejects_extra_or_unknown_options(self):
        base = policy.DEFAULT_CLANG_CONFIG.replace("-fuse-ld=wild", "-fuse-ld=lld")
        updated = policy.update_clang_config(base, "wild")
        self.assertEqual(policy.active_clang_linker(updated), "wild")
        with self.assertRaisesRegex(ValueError, "Unrecognized"):
            policy.update_clang_config(
                policy.DEFAULT_CLANG_CONFIG.replace(
                    "-fuse-ld=wild", "-fuse-ld=gold"
                ),
                "wild",
            )
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            policy.render_clang_config(
                policy.DEFAULT_CLANG_CONFIG + "-Wl,-z,now\n", "wild"
            )


class PluginValidation(unittest.TestCase):
    def test_driver_output_parsing_and_slot_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for major in ("22", "23"):
                (root / f"llvm/{major}/bin").mkdir(parents=True)
                (root / f"llvm/{major}/lib").mkdir(parents=True)
                (root / f"llvm/{major}/lib/plugin.so").write_text("fake")
            installed = root / "llvm/23/bin"
            plugin = root / "llvm/23/lib/plugin.so"
            output = (
                f"InstalledDir: {installed}\n"
                f' "/usr/bin/ld.wild" "-plugin" "{plugin}"\n'
            )
            parsed_plugin, parsed_dir = policy.parse_clang_driver_output(output)
            self.assertEqual(parsed_dir, str(installed))
            self.assertEqual(
                policy.validate_plugin_path(parsed_plugin, parsed_dir, "23"),
                plugin.resolve(),
            )
            other_slot = root / "llvm/22/lib/plugin.so"
            with self.assertRaisesRegex(policy.LinkerUnavailable, "outside slot 23"):
                policy.validate_plugin_path(str(other_slot), str(installed), "23")
            with self.assertRaisesRegex(policy.LinkerUnavailable, "missing"):
                policy.validate_plugin_path(
                    str(root / "llvm/23/lib/missing.so"), str(installed), "23"
                )
            with self.assertRaisesRegex(policy.LinkerUnavailable, "did not pass"):
                policy.validate_plugin_path(None, str(installed), "23")

    def test_verify_clang_driver_uses_plugin_output_for_wild(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "llvm/23/bin").mkdir(parents=True)
            (root / "llvm/23/lib").mkdir(parents=True)
            plugin = root / "llvm/23/lib/plugin.so"
            plugin.write_text("fake")
            output = (
                f"InstalledDir: {root / 'llvm/23/bin'}\n"
                f'"/usr/bin/ld.wild" "-plugin" "{plugin}"\n'
            )
            tool = policy.ClangTool("23", "fake-clang")
            path = policy.verify_clang_driver(
                tool,
                "wild",
                runner=lambda *args, **kwargs: completed(args[0], stdout=output),
            )
            self.assertEqual(path, plugin.resolve())

    def test_lld_driver_uses_native_lto_and_slot_binary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            installed = root / "llvm/23/bin"
            installed.mkdir(parents=True)
            lld = installed / "ld.lld"
            lld.write_text("fake")
            output = (
                f"InstalledDir: {installed}\n"
                f'"{installed / "clang-23"}" "-cc1" "-flto=thin"\n'
                f'"{lld}" "-plugin-opt=thinlto" "-o" "a.out"\n'
            )
            tool = policy.ClangTool("23", "fake-clang")
            path = policy.verify_clang_driver(
                tool,
                "lld",
                runner=lambda *args, **kwargs: completed(args[0], stdout=output),
            )
            self.assertEqual(path, lld.resolve())
            other = root / "llvm/22/bin/ld.lld"
            other.parent.mkdir(parents=True)
            other.write_text("fake")
            wrong = (
                f"InstalledDir: {installed}\n"
                f'"{other}" "-plugin-opt=thinlto"\n'
            )
            with self.assertRaisesRegex(policy.LinkerUnavailable, "outside its slot"):
                policy.verify_clang_driver(
                    tool,
                    "lld",
                    runner=lambda *args, **kwargs: completed(args[0], stdout=wrong),
                )

    def test_discovery_reads_installed_slots_without_host_commands(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for major in ("22", "23"):
                binary = root / f"usr/lib/llvm/{major}/bin/clang"
                binary.parent.mkdir(parents=True)
                binary.write_text("fake")
                cfg = root / f"etc/clang/{major}/gentoo-linker.cfg"
                cfg.parent.mkdir(parents=True)
                cfg.write_text(policy.DEFAULT_CLANG_CONFIG)
            self.assertEqual(policy.discover_clang_majors(root), ["22", "23"])
            tools = policy.discover_clang_tools(
                root, which=lambda command: None, runner=lambda *a, **k: completed(a[0])
            )
            self.assertEqual([tool.major for tool in tools], ["22", "23"])


class LinkerSelection(unittest.TestCase):
    def test_verify_userland_linker_checks_every_clang_slot(self):
        calls = []
        tools = [policy.ClangTool("22", "clang-22"), policy.ClangTool("23", "clang-23")]
        result = policy.verify_userland_linker(
            "wild",
            clang_tools=tools,
            which=lambda command: command,
            verifier=lambda tool, linker: calls.append(("verify", tool.major)) or Path("plugin"),
            probe=lambda linker, binary: calls.append(("probe", linker, binary)),
        )
        self.assertEqual(result, "wild")
        self.assertEqual(
            calls,
            [
                ("verify", "22"),
                ("probe", "wild", "clang-22"),
                ("verify", "23"),
                ("probe", "wild", "clang-23"),
            ],
        )

    def test_verify_userland_linker_reports_missing_linker_or_probe_failure(self):
        with self.assertRaisesRegex(policy.LinkerUnavailable, "Install ld.wild"):
            policy.verify_userland_linker(
                "wild",
                clang_tools=[policy.ClangTool("23", "clang")],
                which=lambda command: None if command == "ld.wild" else command,
                verifier=lambda tool, linker: Path("plugin"),
                probe=lambda linker, binary: None,
            )
        with self.assertRaisesRegex(policy.LinkerUnavailable, "verification failed"):
            policy.verify_userland_linker(
                "wild",
                clang_tools=[policy.ClangTool("23", "clang")],
                which=lambda command: command,
                verifier=lambda tool, linker: (_ for _ in ()).throw(
                    policy.LinkerUnavailable("plugin missing")
                ),
                probe=lambda linker, binary: None,
            )

    def test_auto_prefers_wild_and_falls_back_to_lld_only(self):
        calls = []

        def wild_ok(linker):
            calls.append(linker)
            return linker

        self.assertEqual(
            policy.select_userland_linker("auto", verifier=wild_ok, echo=lambda text: None),
            "wild",
        )
        self.assertEqual(calls, ["wild"])

        calls.clear()
        messages = []

        def wild_fails(linker):
            calls.append(linker)
            if linker == "wild":
                raise policy.LinkerUnavailable("ThinLTO probe failed")
            return linker

        self.assertEqual(
            policy.select_userland_linker(
                "auto", verifier=wild_fails, echo=messages.append
            ),
            "lld",
        )
        self.assertEqual(calls, ["wild", "lld"])
        self.assertIn("wild unavailable", messages[0])

    def test_auto_falls_back_for_wild_plugin_or_slot_failure(self):
        for failure in (
            "LLVM LTO plugin is missing for Clang 23",
            "LLVM LTO plugin for Clang 23 points outside slot 23",
        ):
            calls = []

            def verifier(linker):
                calls.append(linker)
                if linker == "wild":
                    raise policy.LinkerUnavailable(failure)
                return linker

            with self.subTest(failure=failure):
                self.assertEqual(
                    policy.select_userland_linker(
                        "auto", verifier=verifier, echo=lambda text: None
                    ),
                    "lld",
                )
                self.assertEqual(calls, ["wild", "lld"])
                with self.assertRaisesRegex(policy.LinkerUnavailable, failure):
                    policy.select_userland_linker(
                        "wild", verifier=verifier, echo=lambda text: None
                    )

    def test_auto_failure_and_explicit_policies_never_silently_fallback(self):
        calls = []

        def fail_all(linker):
            calls.append(linker)
            raise policy.LinkerUnavailable(f"{linker} failed")

        with self.assertRaisesRegex(policy.LinkerUnavailable, "Neither Wild nor LLD"):
            policy.select_userland_linker(
                "auto", verifier=fail_all, echo=lambda text: None
            )
        self.assertEqual(calls, ["wild", "lld"])
        for selected in ("wild", "lld", "mold"):
            calls.clear()
            with self.assertRaises(policy.LinkerUnavailable):
                policy.select_userland_linker(
                    selected, verifier=fail_all, echo=lambda text: None
                )
            self.assertEqual(calls, [selected])
        calls.clear()
        self.assertEqual(
            policy.select_userland_linker(
                "mold", verifier=lambda linker: calls.append(linker) or linker
            ),
            "mold",
        )
        self.assertEqual(calls, ["mold"])
        self.assertIs(policy.select_musl_linker, policy.select_userland_linker)


class ProbeBehaviour(unittest.TestCase):
    def test_wild_probe_runs_default_and_no_fork_and_checks_marker(self):
        commands = []

        def runner(command, **kwargs):
            commands.append(command)
            return completed(command)

        comments = {
            "probe-default": "Linker: Wild 0.11.0",
            "probe-no-fork": "Linker: Wild 0.11.0",
        }
        policy.probe_linker(
            "wild",
            "clang",
            runner=runner,
            read_comment=lambda path: comments[path.name],
        )
        builds = [
            command for command in commands if any(arg.endswith("main.c") for arg in command)
        ]
        self.assertEqual(len(builds), 2)
        self.assertTrue(any("-Wl,--no-fork" in command for command in builds))
        for command in builds:
            self.assertIn("-flto=thin", command)
            self.assertIn("-fuse-ld=wild", command)
            self.assertIn("-Wl,--plugin-opt=jobs=2", command)

    def test_probe_rejects_wrong_linker_marker_and_compile_failure(self):
        def runner(command, **kwargs):
            if command and command[0] == "clang":
                return completed(command, returncode=1, stderr="link failed")
            return completed(command)

        with self.assertRaisesRegex(policy.LinkerUnavailable, "build failed"):
            policy.probe_linker(
                "lld",
                "clang",
                runner=runner,
                read_comment=lambda path: "Linker: LLD",
            )
        with self.assertRaisesRegex(policy.LinkerUnavailable, "does not report"):
            policy.probe_linker(
                "lld",
                "clang",
                runner=lambda command, **kwargs: completed(command),
                read_comment=lambda path: "mold 2.42.1",
            )

    def test_config_probe_uses_config_file_without_direct_fuse_flag(self):
        commands = []

        def runner(command, **kwargs):
            commands.append(command)
            return completed(command)

        config = Path("/tmp/example-gentoo-linker.cfg")
        policy.probe_config_file(
            "clang",
            config,
            "wild",
            runner=runner,
            read_comment=lambda path: "Linker: Wild 0.11.0",
        )
        builds = [
            command for command in commands if any(arg.endswith("main.c") for arg in command)
        ]
        self.assertEqual(len(builds), 2)
        for command in builds:
            self.assertIn(f"--config={config}", command)
            self.assertFalse(any(part.startswith("-fuse-ld=") for part in command))


class TransactionalWrites(unittest.TestCase):
    def test_apply_readback_backup_and_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            anchor = Path(directory)
            existing = anchor / "etc/portage/make.conf"
            existing.parent.mkdir(parents=True)
            existing.write_text("old")
            existing.chmod(0o600)
            created = anchor / "etc/clang/23/gentoo-linker.cfg"
            backup = anchor / "backup"
            policy.apply_changes(
                {existing: b"new", created: b"cfg"},
                backup_directory=backup,
                backup_anchor=anchor,
            )
            self.assertEqual(existing.read_text(), "new")
            self.assertEqual(created.read_text(), "cfg")
            self.assertEqual(stat.S_IMODE(existing.stat().st_mode), 0o600)
            self.assertTrue((backup / "manifest.json").is_file())
            self.assertEqual((backup / "etc/portage/make.conf").read_text(), "old")
            count = policy.restore_backup(backup, anchor)
            self.assertEqual(count, 2)
            self.assertEqual(existing.read_text(), "old")
            self.assertFalse(created.exists())
            self.assertEqual(stat.S_IMODE(existing.stat().st_mode), 0o600)

    def test_mid_write_failure_restores_every_path(self):
        with tempfile.TemporaryDirectory() as directory:
            anchor = Path(directory)
            first = anchor / "a"
            first.write_text("original")
            failing = anchor / "b"
            third = anchor / "c"

            def writer(path, content, mode):
                if path == failing:
                    raise OSError("injected write failure")
                policy._write_atomic(path, content, mode)

            with self.assertRaisesRegex(OSError, "injected"):
                policy.apply_changes(
                    {first: b"changed", failing: b"new", third: b"new"},
                    backup_directory=anchor / "backup",
                    backup_anchor=anchor,
                    writer=writer,
                )
            self.assertEqual(first.read_text(), "original")
            self.assertFalse(failing.exists())
            self.assertFalse(third.exists())
            self.assertTrue((anchor / "backup/manifest.json").is_file())

    def test_verifier_failure_rolls_back_and_readback_mismatch_rolls_back(self):
        with tempfile.TemporaryDirectory() as directory:
            anchor = Path(directory)
            first = anchor / "first"
            second = anchor / "second"
            first.write_text("one")
            second.write_text("two")

            def broken_verifier():
                raise RuntimeError("post-write verification failed")

            with self.assertRaisesRegex(RuntimeError, "post-write"):
                policy.apply_changes(
                    {first: b"changed-one", second: b"changed-two"},
                    verifier=broken_verifier,
                )
            self.assertEqual(first.read_text(), "one")
            self.assertEqual(second.read_text(), "two")

            def corrupt_writer(path, content, mode):
                if path == second:
                    policy._write_atomic(path, b"corrupt", mode)
                else:
                    policy._write_atomic(path, content, mode)

            with self.assertRaisesRegex(OSError, "Read-back"):
                policy.apply_changes(
                    {first: b"changed-one", second: b"changed-two"},
                    writer=corrupt_writer,
                )
            self.assertEqual(first.read_text(), "one")
            self.assertEqual(second.read_text(), "two")

    def test_public_directories_and_private_backup_under_private_umask(self):
        with tempfile.TemporaryDirectory() as directory:
            anchor = Path(directory)
            target = anchor / "etc/clang/24/gentoo-linker.cfg"
            previous = os.umask(0o077)
            try:
                policy.apply_changes(
                    {target: b"-fuse-ld=wild\n"},
                    backup_directory=anchor / "backup",
                    backup_anchor=anchor,
                )
            finally:
                os.umask(previous)
            for parent in (target.parent, target.parent.parent, target.parent.parent.parent):
                self.assertEqual(stat.S_IMODE(parent.stat().st_mode), 0o755)
            self.assertEqual(stat.S_IMODE((anchor / "backup").stat().st_mode), 0o700)


if __name__ == "__main__":
    unittest.main()
