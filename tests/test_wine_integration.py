"""Exercise the actual Toolbox install and update paths without network or mounts."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest


TOOLBOX = Path(__file__).resolve().parents[1] / "toolbox"
VANILLA = "Wine-Vanilla-11.18-UMU"
TKG = "Wine-TKG-11.18-UMU"


def executable(path, text):
    path.write_text(text)
    path.chmod(0o755)


def make_asset(store, name, files):
    path = store / name
    with tarfile.open(path, "w:" + path.suffix[1:]) as tar:
        for location in files:
            entry = tarfile.TarInfo(name.split(".tar.")[0] + "/" + location)
            data = ("fixture " + location).encode()
            entry.mode = 0o755 if location.startswith("bin/") else 0o644
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    return {"name": name, "size": path.stat().st_size,
            "digest": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()}


class WineIntegration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        userdata = self.base / "userdata"
        self.custom = userdata / "system/wine/custom"
        umu = userdata / "system/umu"
        self.root = umu / "toolbox"
        shutil.copytree(TOOLBOX, self.root,
                        ignore=shutil.ignore_patterns("artitux", "__pycache__", "staging",
                                                      "media", "scraper-assets"))
        self.script = self.root / "umu-toolbox.sh"
        self.script.write_text(self.script.read_text().replace("/userdata", str(userdata)))
        self.runtime = umu / "home/.local/share/umu/steamrt4"
        (self.runtime / "pressure-vessel").mkdir(parents=True)
        (self.runtime / "steamrt4_platform_test").mkdir()
        for filename in ("mtree.txt.gz", "VERSIONS.txt", "_v2-entry-point"):
            (self.runtime / filename).write_text("test")
        executable(umu / "umu-run", """#!/usr/bin/env python3
import os, sys
assert sys.argv[1:] == ["--version"]
print("umu-launcher version " + os.environ.get("TEST_UMU", "1.4.4") + " (3.12.0)")
""")
        # No network requests, real mounts, UI or host process detection.
        self.store = self.base / "fixtures"
        self.store.mkdir()
        for name in ("pgrep", "findmnt"):
            executable(self.store / name, "#!/bin/sh\nexit 1\n")
        executable(self.store / "dialog", '#!/bin/sh\ntouch "$FIXTURES/dialog-used"\nexit 1\n')
        executable(self.store / "curl", r"""#!/bin/bash
set -eu
url="${!#}"
echo "$url" >> "$FIXTURES/requests"
case "$url" in
    https://api.github.com/repos/Kron4ek/Wine-Builds/releases\?*) cat "$FIXTURES/catalog.json" ;;
    https://api.github.com/repos/Kron4ek/Wine-Builds/releases/tags/11.18) cat "$FIXTURES/wine.json" ;;
    https://api.github.com/repos/doitsujin/dxvk/releases/latest) cat "$FIXTURES/dxvk.json" ;;
    https://api.github.com/repos/HansKristian-Work/vkd3d-proton/releases/latest) cat "$FIXTURES/vkd3d.json" ;;
    https://github.com/*/releases/download/*)
        while [[ "$1" != --output ]]; do shift; done
        cp -- "$FIXTURES/${url##*/}" "$2" ;;
    *) echo "Unexpected request $url" >&2; exit 97 ;;
esac
""")
        wine = {"tag_name": "11.18", "assets": [
            make_asset(self.store, "wine-11.18" + suffix + "-amd64-wow64.tar.xz",
                       ["bin/wine", "bin/wineserver", "lib/wine/x86_64-windows/ntdll.dll"])
            for suffix in ("", "-staging", "-staging-tkg")]}
        (self.store / "catalog.json").write_text(json.dumps([wine]))
        (self.store / "wine.json").write_text(json.dumps(wine))
        for filename, package, names, small in (
                ("dxvk", "dxvk", ["dxgi", "d3d11", "d3d9"], "x32"),
                ("vkd3d", "vkd3d-proton", ["d3d12", "d3d12core"], "x86")):
            asset = make_asset(self.store, package + "-3.2.tar.gz",
                               [f"{abi}/{dll}.dll" for abi in ("x64", small) for dll in names])
            (self.store / (filename + ".json")).write_text(json.dumps(
                {"tag_name": "v3.2", "assets": [asset]}))

    def invoke(self, *args, status=0, **env):
        actual = subprocess.run(
            ["bash", self.script, *args], cwd=self.base, text=True, capture_output=True,
            stdin=subprocess.DEVNULL, timeout=20,
            env={"PATH": f"{self.store}:{os.environ['PATH']}", "HOME": str(self.base),
                 "FIXTURES": str(self.store), "TERM": "dumb", **env})
        self.assertEqual(actual.returncode, status, actual.stdout + actual.stderr)
        self.assertNotIn("missing translation", actual.stdout + actual.stderr)
        self.assertFalse((self.store / "dialog-used").exists())
        self.assertEqual(list((self.root / "staging").iterdir()), [])
        return actual.stdout + actual.stderr

    def test_list_install_both_families_and_reinstall_offline(self):
        self.invoke("--list-wine", "staging", status=64)
        for family, runner in (("vanilla", VANILLA), ("tkg", TKG)):
            listing = self.invoke("--list-wine", family)
            self.assertEqual(listing.strip().split("\t")[2:], [runner, "sha256"])
            self.invoke("--install-runner", runner)
            base = self.custom / runner
            info = json.loads((base / "wine-components.json").read_text())
            self.assertEqual(info["family"], family)
            self.assertFalse((base / "proton").exists())
            self.assertIn("wine-entry.py", (base / "toolmanifest.vdf").read_text())
            self.assertTrue(os.access(base / "umu-batocera/wine-entry.py", os.X_OK))
            self.assertTrue((self.runtime / ".installed.ok").exists())
            self.assertIn("SOURCE_TAG=11.18", (base / "umu-batocera/runner-info").read_text())
        self.assertEqual(len(list(self.custom.iterdir())), 2)
        requests = self.store / "requests"
        before = requests.read_text()
        self.assertIn("already-installed", self.invoke("--install-runner", VANILLA[:-4]))
        self.assertEqual(requests.read_text(), before)

    def test_initial_bootstrap_checks_the_umu_archive_before_extracting(self):
        launcher = self.root.parent / "umu-run"
        archive = self.store / "umu-launcher-1.4.4-zipapp.tar"
        with tarfile.open(archive, "w") as tar:
            tar.add(launcher, arcname="bin/umu-run")
        launcher.unlink()
        endpoint = "https://api.github.com/repos/Open-Wine-Components/umu-launcher/releases/latest"
        asset = "https://github.com/Open-Wine-Components/umu-launcher/releases/download/1.4.4/" + archive.name
        # The UMU bootstrap uses curl -o, the Wine helper uses --output.
        curl = self.store / "curl"
        curl.write_text(curl.read_text().replace('url="${!#}"', """
case "$*" in
    *" """ + endpoint + """ "*) cp "$FIXTURES/umu.json" "${!#}"; exit ;;
    *" """ + asset + """ "*) cp "$FIXTURES/umu-launcher-1.4.4-zipapp.tar" "${!#}"; exit ;;
    *" https://api.github.com/") exit 0 ;;
esac
url="${!#}"
"""))
        actual = "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest()
        for digest in (None, "sha256:" + "0" * 64, actual):
            data = {"tag_name": "1.4.4", "assets": [{"browser_download_url": asset, "digest": digest}]}
            (self.store / "umu.json").write_text(json.dumps(data))
            self.invoke("--install-runner", VANILLA, status=0 if digest == actual else 1)
            self.assertEqual(launcher.is_file(), digest == actual)
            self.assertEqual((self.custom / VANILLA).exists(), digest == actual)

    def test_classic_and_wow64_are_independent_installs(self):
        release = self.store / "wine.json"
        data = json.loads(release.read_text())
        data["assets"].append(make_asset(self.store, "wine-11.18-amd64.tar.xz",
                                         ["bin/wine", "bin/wineserver", "bin/wine64"]))
        release.write_text(json.dumps(data))
        classic = "Wine-Vanilla-11.18-amd64-UMU"
        for runner, wow in ((VANILLA, True), (classic, False)):
            self.invoke("--install-runner", runner)
            info = json.loads((self.custom / runner / "wine-components.json").read_text())
            self.assertEqual(info["wow64"], wow)
            self.assertEqual(info["runner"], runner)
        self.assertEqual(len(list(self.custom.iterdir())), 2)

    def test_old_umu_and_failed_bootstrap_do_not_publish_runners(self):
        self.invoke("--install-runner", VANILLA, TEST_UMU="1.3.0", status=1)
        self.assertFalse((self.store / "requests").exists())
        self.assertFalse((self.custom / VANILLA).exists())
        (self.runtime / "_v2-entry-point").unlink()
        self.invoke("--install-runner", TKG, status=1)
        self.assertFalse((self.custom / TKG).exists())

    def test_explicit_legacy_consent_does_not_skip_mismatched_hash(self):
        release = self.store / "wine.json"
        data = json.loads(release.read_text())
        data["assets"][0]["digest"] = "sha256:" + "0" * 64
        release.write_text(json.dumps(data))
        self.invoke("--install-runner", VANILLA, "--allow-legacy", status=1)
        self.assertFalse((self.custom / VANILLA).exists())
        data["assets"][0]["digest"] = None
        release.write_text(json.dumps(data))
        self.assertIn("legacy consent", self.invoke("--install-runner", VANILLA, status=1))
        self.assertFalse((self.custom / VANILLA).exists())
        self.assertIn("WARNING", self.invoke("--install-runner", VANILLA, "--allow-legacy"))
        self.assertTrue((self.custom / VANILLA).is_dir())

    def test_update_refreshes_only_managed_healthy_runners(self):
        for runner in (VANILLA, TKG):
            self.invoke("--install-runner", runner)
        vanilla, tkg = self.custom / VANILLA, self.custom / TKG
        component = "umu-batocera/wine-entry.py"
        manifest = "umu-batocera/integrity.sha256"
        original_hashes = (tkg / manifest).read_text()
        original = (tkg / component).read_bytes()
        revised = original + b"\n# Updated integration\n"
        (self.root / "overlay" / component).write_bytes(revised)
        dll = tkg / "graphics/vkd3d-proton/x32/d3d12core.dll"
        dll.write_bytes(b"modified")
        self.invoke("--install-runner", TKG, status=66)
        self.invoke(UMU_TOOLBOX_INSTALL_SYNC="1")
        self.assertEqual((vanilla / component).read_bytes(), revised)
        self.assertEqual((tkg / component).read_bytes(), original)
        self.assertEqual((tkg / manifest).read_text(), original_hashes)
        self.assertEqual(dll.read_bytes(), b"modified")
        self.invoke("--install-runner", TKG, status=66)
        self.assertIn("already-installed", self.invoke("--install-runner", VANILLA))
        (vanilla / "graphics/dxvk/x64/dxgi.dll").write_bytes(b"modified")
        self.invoke("--install-runner", VANILLA, status=66)


if __name__ == "__main__":
    unittest.main()
