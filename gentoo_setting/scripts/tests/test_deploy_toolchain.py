"""Check linker policy deployment, local-change protection and rollback."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "deploy_portage", Path(__file__).resolve().parents[1] / "deploy-portage.py"
)
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


class DeploymentToolchain(unittest.TestCase):
    @patch.object(deploy.linker_policy, "select_userland_linker", return_value="wild")
    @patch.object(deploy.shutil, "which", side_effect=lambda command: command)
    def test_musl_policies_delegate_to_shared_selector(self, which, select):
        for policy, expected in (
            ("auto", "wild"),
            ("wild", "wild"),
            ("lld", "lld"),
            ("mold", "mold"),
        ):
            select.return_value = expected
            with self.subTest(policy=policy):
                self.assertEqual(deploy.verify_toolchain("musl", policy), expected)
                select.assert_called_with(policy)

    @patch.object(deploy.shutil, "which", side_effect=lambda command: None if command == "ld.lld" else command)
    def test_missing_lld_stops_before_selection(self, which):
        with self.assertRaisesRegex(ValueError, "ld.lld"):
            deploy.verify_toolchain("musl", "wild")

    @patch.object(deploy.linker_policy, "select_userland_linker", return_value="wild")
    @patch.object(deploy.shutil, "which", side_effect=lambda command: command)
    def test_wsl_policies_delegate_to_shared_selector(self, which, select):
        for policy, expected in (
            (None, "wild"),
            ("auto", "wild"),
            ("wild", "wild"),
            ("lld", "lld"),
        ):
            select.return_value = expected
            with self.subTest(policy=policy):
                self.assertEqual(deploy.verify_toolchain("wsl", policy), expected)
                select.assert_called_with(policy or "auto")

    @patch.object(deploy.shutil, "which", side_effect=lambda command: None if command == "ld.lld" else command)
    def test_wsl_missing_lld_stops_before_selection(self, which):
        with self.assertRaisesRegex(ValueError, "ld.lld"):
            deploy.verify_toolchain("wsl", "auto")


class ConfigPlanTests(unittest.TestCase):
    def make_legacy_make_conf(self, template):
        legacy = template.replace('DEFAULT_LINKER="wild"', 'DEFAULT_LINKER="mold"')
        legacy = legacy.replace('LD="ld.wild"', 'LD="ld.${DEFAULT_LINKER}"')
        return legacy.replace(
            "-fuse-ld=wild ${CLANG_LTO_FLAGS}",
            "-fuse-ld=${DEFAULT_LINKER} ${CLANG_LTO_FLAGS}",
        ) + "# keep this local comment\n"

    def test_plan_renders_make_conf_and_all_clang_slots_consistently(self):
        source = deploy.SETTINGS / "pc/portage"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = deploy.build_config_plan(
                source,
                "musl",
                "lld",
                target_root=root,
                portage_root=root / "etc/portage",
                clang_majors=["22", "23"],
            )
            make_conf = plan.files[root / "etc/portage/make.conf"].decode()
            assignments = deploy.linker_policy._parse_assignments(make_conf)
            self.assertEqual(assignments["DEFAULT_LINKER"], "lld")
            self.assertEqual(assignments["LD"], "ld.lld")
            self.assertIn("-fuse-ld=lld ${CLANG_LTO_FLAGS}", assignments["LDFLAGS"])
            self.assertIn(
                root / "etc/portage/env/linker-lld-thin", plan.files
            )
            for major in ("22", "23"):
                config = plan.files[
                    root / "etc/clang" / major / "gentoo-linker.cfg"
                ].decode()
                self.assertEqual(
                    deploy.linker_policy.active_clang_linker(config), "lld"
                )
            wild_plan = deploy.build_config_plan(
                source,
                "musl",
                "wild",
                target_root=root,
                portage_root=root / "etc/portage",
                clang_majors=["22", "23"],
            )
            for major in ("22", "23"):
                config = wild_plan.files[
                    root / "etc/clang" / major / "gentoo-linker.cfg"
                ].decode()
                self.assertEqual(
                    deploy.linker_policy.active_clang_linker(config), "wild"
                )

    def test_legacy_target_updates_are_allowed_and_comments_are_preserved(self):
        source = deploy.SETTINGS / "pc/portage"
        template = (source / "make.conf").read_text()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            portage_root = root / "etc/portage"
            make = portage_root / "make.conf"
            make.parent.mkdir(parents=True)
            make.write_text(self.make_legacy_make_conf(template))
            for major, linker in (("22", "mold"), ("23", "lld")):
                cfg = root / "etc/clang" / major / "gentoo-linker.cfg"
                cfg.parent.mkdir(parents=True, exist_ok=True)
                cfg.write_text(
                    deploy.linker_policy.DEFAULT_CLANG_CONFIG.replace(
                        "-fuse-ld=wild", f"-fuse-ld={linker}"
                    )
                )
            plan = deploy.build_config_plan(
                source,
                "musl",
                "wild",
                target_root=root,
                portage_root=portage_root,
                clang_majors=["22", "23"],
            )
            desired_make = plan.files[make].decode()
            self.assertIn("# keep this local comment", desired_make)
            self.assertEqual(
                deploy.linker_policy.active_clang_linker(
                    plan.files[root / "etc/clang/22/gentoo-linker.cfg"].decode()
                ),
                "wild",
            )
            changes = deploy.review(
                plan.files,
                "config",
                portage_root=portage_root,
                replaceable=plan.replaceable,
            )
            self.assertIn(make, changes)
            self.assertIn(root / "etc/clang/22/gentoo-linker.cfg", changes)
            self.assertIn(root / "etc/clang/23/gentoo-linker.cfg", changes)

    def test_local_make_conf_and_unmanaged_file_changes_stop(self):
        source = deploy.SETTINGS / "pc/portage"
        template = (source / "make.conf").read_text()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            portage_root = root / "etc/portage"
            make = portage_root / "make.conf"
            make.parent.mkdir(parents=True)
            make.write_text(template.replace('MAKEOPTS="-j13 -l13"', 'MAKEOPTS="-j1"'))
            with self.assertRaisesRegex(ValueError, "local modifications"):
                deploy.build_config_plan(
                    source,
                    "musl",
                    "wild",
                    target_root=root,
                    portage_root=portage_root,
                    clang_majors=["23"],
                )
            make.write_text(template)
            managed = portage_root / "env/linker-lld"
            managed.parent.mkdir(parents=True)
            managed.write_text("# local override\n")
            plan = deploy.build_config_plan(
                source,
                "musl",
                "wild",
                target_root=root,
                portage_root=portage_root,
                clang_majors=["23"],
            )
            with self.assertRaisesRegex(ValueError, "local modification"):
                deploy.review(
                    plan.files,
                    "config",
                    portage_root=portage_root,
                    replaceable=plan.replaceable,
                )

    def test_llvm_major_update_creates_the_new_slot_configuration(self):
        source = deploy.SETTINGS / "pc/portage"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = deploy.build_config_plan(
                source,
                "musl",
                "wild",
                target_root=root,
                portage_root=root / "etc/portage",
                clang_majors=["24"],
            )
            config = plan.files[
                root / "etc/clang/24/gentoo-linker.cfg"
            ].decode()
            self.assertEqual(
                deploy.linker_policy.active_clang_linker(config), "wild"
            )
            self.assertIn("clang-linker-config", config)

    def test_wsl_plan_renders_make_conf_and_clang_slots_without_pc_patches(self):
        source = deploy.SETTINGS / "wsl/portage"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = deploy.build_config_plan(
                source,
                "wsl",
                "wild",
                target_root=root,
                portage_root=root / "etc/portage",
                clang_majors=["22", "23"],
            )
            make_conf = plan.files[root / "etc/portage/make.conf"].decode()
            assignments = deploy.linker_policy._parse_assignments(make_conf)
            self.assertEqual(assignments["DEFAULT_LINKER"], "wild")
            self.assertEqual(assignments["LD"], "ld.wild")
            self.assertIn("-fuse-ld=wild ${CLANG_LTO_FLAGS}", assignments["LDFLAGS"])
            self.assertIn("${CLANG_LTO_LINK_FLAGS}", assignments["LDFLAGS"])
            for major in ("22", "23"):
                config = plan.files[
                    root / "etc/clang" / major / "gentoo-linker.cfg"
                ].decode()
                self.assertEqual(
                    deploy.linker_policy.active_clang_linker(config), "wild"
                )
            self.assertFalse(
                any("patches" in path.parts for path in plan.files)
            )
            lld_plan = deploy.build_config_plan(
                source,
                "wsl",
                "lld",
                target_root=root,
                portage_root=root / "etc/portage",
                clang_majors=["22", "23"],
            )
            assignments = deploy.linker_policy._parse_assignments(
                lld_plan.files[root / "etc/portage/make.conf"].decode()
            )
            self.assertEqual(assignments["DEFAULT_LINKER"], "lld")
            self.assertEqual(assignments["LD"], "ld.lld")
            self.assertTrue(
                assignments["LDFLAGS"].startswith(
                    "-fuse-ld=lld ${CLANG_LTO_FLAGS} ${CLANG_LTO_LINK_FLAGS} "
                )
            )

    def test_wsl_local_make_conf_change_stops_and_rolls_back(self):
        source = deploy.SETTINGS / "wsl/portage"
        template = (source / "make.conf").read_text()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            portage_root = root / "etc/portage"
            make = portage_root / "make.conf"
            make.parent.mkdir(parents=True)
            make.write_text(
                template.replace('MAKEOPTS="-j10 -l10"', 'MAKEOPTS="-j2 -l2"')
            )
            with self.assertRaisesRegex(ValueError, "local modifications"):
                deploy.build_config_plan(
                    source,
                    "wsl",
                    "wild",
                    target_root=root,
                    portage_root=portage_root,
                    clang_majors=["23"],
                )
            make.write_text(template)
            original = make.read_bytes()
            plan = deploy.build_config_plan(
                source,
                "wsl",
                "lld",
                target_root=root,
                portage_root=portage_root,
                clang_majors=["23"],
            )
            changes = deploy.review(
                plan.files,
                "config",
                portage_root=portage_root,
                replaceable=plan.replaceable,
            )
            calls = []

            def failing_writer(path, content, mode):
                calls.append(path)
                if len(calls) == 2:
                    raise OSError("injected WSL write failure")
                deploy.linker_policy._write_atomic(path, content, mode)

            with self.assertRaisesRegex(OSError, "injected"):
                deploy.apply_plan(
                    changes,
                    portage_root=portage_root,
                    backup_parent=root,
                    writer=failing_writer,
                )
            self.assertEqual(make.read_bytes(), original)
            self.assertFalse((root / "etc/clang/23/gentoo-linker.cfg").exists())

    def test_written_config_verification_probes_every_slot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / "etc/clang/23/gentoo-linker.cfg"
            plan = {config: b"-fuse-ld=wild\n"}
            with patch.object(
                deploy.linker_policy, "clang_binary_for_major", return_value="/usr/bin/clang"
            ), patch.object(deploy.linker_policy, "probe_config_file") as probe:
                deploy.verify_written_configs(plan, "wild", ["23"], target_root=root)
            probe.assert_called_once_with("/usr/bin/clang", config, "wild")

    def test_transactional_deploy_rolls_back_when_a_write_fails(self):
        source = deploy.SETTINGS / "pc/portage"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            portage_root = root / "etc/portage"
            portage_root.mkdir(parents=True)
            make = portage_root / "make.conf"
            original = self.make_legacy_make_conf((source / "make.conf").read_text())
            make.write_text(original)
            plan = deploy.build_config_plan(
                source,
                "musl",
                "wild",
                target_root=root,
                portage_root=portage_root,
                clang_majors=["23"],
            )
            changes = deploy.review(
                plan.files,
                "config",
                portage_root=portage_root,
                replaceable=plan.replaceable,
            )
            calls = []

            def failing_writer(path, content, mode):
                calls.append(path)
                if len(calls) == 2:
                    raise OSError("injected mid-deploy failure")
                deploy.linker_policy._write_atomic(path, content, mode)

            with self.assertRaisesRegex(OSError, "injected"):
                deploy.apply_plan(
                    changes,
                    portage_root=portage_root,
                    backup_parent=root,
                    writer=failing_writer,
                )
            self.assertEqual(make.read_text(), original)
            self.assertFalse((root / "etc/clang/23/gentoo-linker.cfg").exists())
            self.assertFalse((portage_root / "env/linker-lld-thin").exists())
            self.assertFalse(calls[0].exists())


if __name__ == "__main__":
    unittest.main()
