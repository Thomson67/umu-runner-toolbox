"""Round-trip real offline Toolbox packages between two temporary systems."""
import shutil
import subprocess
import unittest

if __package__:
    from . import test_wine_integration as fixtures
else:
    import test_wine_integration as fixtures


class ShareablePackages(unittest.TestCase):
    def setUp(self):
        # Reuse the CLI installation fixtures, with network and host UI stubbed.
        source = self.source = fixtures.WineIntegration()
        self.addCleanup(source.doCleanups)
        source.setUp()
        self.system = source.base / "receiver/system"
        self.custom = self.system / "wine/custom"
        self.umu = self.system / "umu"
        self.runtime = self.umu / "home/.local/share/umu/steamrt4"
        self.source_umu = source.root.parent

    def export(self, runner=fixtures.VANILLA, refused=None, version="1.4.4"):
        source = self.source
        script = source.script.read_text()

        def block(start, end):
            begin = script.index(start + "() {")
            return script[begin:script.index(end + "() {", begin)]

        shell = (block("root_bridge", "protect_runner") + block("wine_layout_ok", "wine_catalog")
                 + block("runner_required_appid", "verify_install")
                 + block("create_tar_xz", "delete_installed_runner") + """
set -u
UMU_DIR="$1"; UMU_RUN="$1/umu-run"; CUSTOM_DIR="$2"; CHOICE="$3"; export TEST_UMU="$4"
OVERLAY="$1/toolbox/overlay"; RUNNER_STAGING_ROOT="$1/toolbox/staging"
TOOLBOX_VERSION=test; INTEGRATION_VERSION=test
i18n() { echo "$*"; }
msg() { echo "$*"; }
yesno() { return 0; }
clear() { :; }
dialog() { echo "$CHOICE"; }
export_shareable_package
""")
        result = subprocess.run(["bash", "-c", shell, "_", self.source_umu, source.custom,
                                 runner, version], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(list((source.root / "staging").iterdir()))
        archives = list((self.source_umu / "exports").glob("*.tar.xz"))
        if refused:
            self.assertIn(refused, result.stdout)
            self.assertFalse(archives)
            return
        self.assertEqual(len(archives), 1, result.stdout + result.stderr)
        target = source.base / "unpacked"
        target.mkdir()
        subprocess.run(["tar", "-xJf", archives[0], "-C", target], check=True)
        self.package, = target.iterdir()
        subprocess.run(["sha256sum", "-c", "SHA256SUMS"], cwd=self.package, check=True,
                       stdout=subprocess.DEVNULL)
        self.install = self.package / "install.sh"
        # Run the generated installer unprivileged against a second, empty system.
        body = self.install.read_text().replace(str(source.base / "userdata/system"), str(self.system))
        self.assertIn(str(self.system), body)
        self.assertNotIn('"/userdata/', body)
        self.install.write_text(body.replace('$(id -u)', '0'))

    def receive(self, refused=None):
        result = subprocess.run(["bash", self.install], cwd=self.package,
                                capture_output=True, text=True, timeout=15)
        log = result.stdout + result.stderr
        self.assertEqual(result.returncode == 0, refused is None, log)
        if refused:
            self.assertIn(refused, log)
        self.assertFalse(list(self.system.rglob(".umu-package.*")))
        self.assertFalse(list(self.umu.glob(".umu-run.*")))

    def test_vanilla_new_then_duplicate_preserves_runner_runtime_and_umu(self):
        self.source.invoke("--install-runner", fixtures.VANILLA)
        self.export()
        self.receive()
        runner = self.custom / fixtures.VANILLA
        self.assertEqual((runner / "wine-components.json").read_bytes(),
                         (self.source.custom / fixtures.VANILLA / "wine-components.json").read_bytes())
        self.assertEqual((self.runtime / "umu").resolve(), self.runtime / "_v2-entry-point")
        self.assertEqual((self.umu / "umu_run.py").resolve(), self.umu / "umu-run")
        for path in (runner / "bin/wine", self.runtime / "VERSIONS.txt", self.umu / "umu-run"):
            path.write_text("local")
        self.receive("existe deja")
        for path in (runner / "bin/wine", self.runtime / "VERSIONS.txt", self.umu / "umu-run"):
            self.assertEqual(path.read_text(), "local")

    def test_tkg_existing_umu_version_and_complete_runtime_are_checked_before_use(self):
        self.source.invoke("--install-runner", fixtures.TKG)
        self.export(fixtures.TKG)
        self.runtime.mkdir(parents=True)
        local = self.runtime / "VERSIONS.txt"
        local.write_text("local")
        self.receive("incomplet")
        self.assertEqual(local.read_text(), "local")
        self.assertFalse((self.umu / "umu-run").exists())
        shutil.copytree(self.source.runtime, self.runtime, dirs_exist_ok=True, symlinks=True)
        local.write_text("local")
        cli = self.umu / "umu-run"
        fixtures.executable(cli, 'print("umu-launcher version 1.3.9")')
        self.receive("UMU 1.4")
        self.assertFalse((self.custom / fixtures.TKG).exists())
        self.assertIn("1.3.9", cli.read_text())
        fixtures.executable(cli, 'print("umu-launcher version 1.4.0")')
        self.receive()
        self.assertEqual(local.read_text(), "local")
        self.assertIn("1.4.0", cli.read_text())
        self.assertTrue((self.custom / fixtures.TKG / "graphics/dxvk/x32/dxgi.dll").is_file())

    def test_export_refuses_outdated_umu_modified_dll_and_short_manifest(self):
        self.source.invoke("--install-runner", fixtures.VANILLA)
        self.export(refused="wine_umu_version", version="1.3.8")
        base = self.source.custom / fixtures.VANILLA
        (base / "graphics/dxvk/x64/dxgi.dll").write_text("changed")
        self.export(refused="package_unhealthy")
        manifest = base / "umu-batocera/integrity.sha256"
        manifest.write_text(manifest.read_text().splitlines()[0] + "\n")
        self.export(refused="package_unhealthy")

    def test_destination_links_and_corrupt_payload_are_refused(self):
        self.source.invoke("--install-runner", fixtures.VANILLA)
        self.export()
        for path in (self.custom / fixtures.VANILLA, self.runtime, self.umu / "umu-run",
                     self.umu / "home/.local/share/umu"):
            with self.subTest(path=path):
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.is_dir():
                    path.rmdir()
                missing = self.source.base / "missing"
                path.symlink_to(missing)
                self.receive("ERREUR")
                self.assertTrue(path.is_symlink())
                self.assertFalse(missing.exists())
                path.unlink()
        (self.package / "payload/umu-run").write_text("corrupt")
        self.receive("SHA256")
        self.assertFalse((self.umu / "umu-run").exists())
        self.assertFalse(self.runtime.exists())

    def test_import_checks_the_inner_manifest_even_if_package_checksums_match(self):
        self.source.invoke("--install-runner", fixtures.VANILLA)
        self.export()
        payload = self.package / "payload"
        archive = fixtures.VANILLA + ".tar.xz"
        manifest = self.source.custom / fixtures.VANILLA / "umu-batocera/integrity.sha256"
        manifest.write_text(manifest.read_text().splitlines()[0] + "\n")
        subprocess.run(["tar", "-cJf", payload / archive, "-C", self.source.custom,
                        fixtures.VANILLA], check=True)
        with (payload / "SHA256SUMS").open("w") as checksums:
            subprocess.run(["sha256sum", archive, "steamrt4.tar.xz", "umu-run"], cwd=payload,
                           check=True, stdout=checksums)
        self.receive("Integrite")
        self.assertFalse((self.umu / "umu-run").exists())
        self.assertFalse(self.runtime.exists())
        self.assertFalse((self.custom / fixtures.VANILLA).exists())

    def test_proton_package_keeps_existing_older_umu(self):
        self.source.invoke("--install-runner", fixtures.VANILLA)
        proton = "GE-Proton10-1-UMU"
        base = self.source.custom / proton
        base.mkdir()
        for name in ("bin/wine", "files/bin/wine", "proton"):
            (base / name).parent.mkdir(parents=True, exist_ok=True)
            fixtures.executable(base / name, "proton")
        (base / "toolmanifest.vdf").write_text('"require_tool_appid" "4183110"')
        (base / "umu-batocera").mkdir()
        with (base / "umu-batocera/integrity.sha256").open("w") as manifest:
            subprocess.run(["sha256sum", "proton", "bin/wine", "files/bin/wine"],
                           cwd=base, check=True, stdout=manifest)
        self.export(proton, version="1.3.2")
        self.umu.mkdir(parents=True)
        fixtures.executable(self.umu / "umu-run", 'print("umu-launcher version 1.3.2")')
        self.receive()
        self.assertEqual((self.custom / proton / "proton").read_text(), "proton")
        self.assertIn("1.3.2", (self.umu / "umu-run").read_text())
