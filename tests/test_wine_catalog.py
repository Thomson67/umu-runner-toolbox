"""Offline release and transactional staging tests for the Wine provider."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("catalog", ROOT / "toolbox/helpers/wine-catalog.py")
catalog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(catalog)


def release(tag, *names):
    return {"tag_name": tag, "assets": [{"name": n, "size": 1} for n in names]}


def archive(name, files):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        for location, data in files.items():
            entry = tarfile.TarInfo(name.split(".tar.")[0] + "/" + location)
            entry.mode = 0o755
            if isinstance(data, str):
                entry.type = tarfile.SYMTYPE
                entry.linkname = data
            else:
                entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data) if entry.isfile() else None)
    encoder = {"xz": "xz", "gz": "gzip", "zst": "zstd"}[name.split(".")[-1]]
    return subprocess.check_output([encoder, "-c"], input=raw.getvalue())


class Catalogue(unittest.TestCase):
    def test_only_exact_x86_64_variants(self):
        rows = [release("11.18", "wine-11.18-amd64-wow64.tar.xz", "wine-11.18-amd64.tar.xz",
                        "wine-11.18-staging-amd64-wow64.tar.xz",
                        "wine-11.18-staging-tkg-amd64.tar.xz"),
                release("10.17", "wine-10.17-staging-tkg-amd64-wow64.tar.xz",
                        "wine-10.17-staging-tkg-fsync-amd64-wow64.tar.xz",
                        "wine-10.17-staging-tkg-ntsync-amd64.tar.xz"),
                release("12.0-rc2", "wine-12.0-rc2-amd64.tar.xz"),
                release("6.12.1-092f3b1", "wine-6.12.1-092f3b1-staging-tkg-amd64.tar.xz"),
                release("5.20-wayland", "wine-5.20-wayland-amd64.tar.xz"),
                release("9.1", "wine-tkg-9.1-amd64.tar.xz", "wine-9.1-x86.tar.xz"),
                release("7.0", "wine-7.0-staging-amd64.tar.xz"),
                release("proton-11.0", "wine-proton-11.0-amd64.tar.xz"),
                dict(release("8.0", "wine-8.0-amd64.tar.xz"), draft=True)]
        vanilla = catalog.wine_packages(rows, "vanilla")
        tkg = catalog.wine_packages(rows, "tkg")
        self.assertEqual(list(vanilla), ["11.18", "11.18-amd64", "12.0-rc2"])
        self.assertEqual(vanilla["11.18"]["name"], "wine-11.18-amd64-wow64.tar.xz")
        self.assertEqual(vanilla["11.18-amd64"]["name"], "wine-11.18-amd64.tar.xz")
        rows[0]["assets"].reverse()
        self.assertEqual(catalog.wine_packages(rows, "vanilla"), vanilla)
        self.assertEqual(set(tkg), {"11.18", "10.17", "10.17-fsync", "10.17-ntsync",
                                    "6.12.1-092f3b1", "9.1"})
        self.assertEqual(catalog.runner("tkg", "10.17-fsync"), "Wine-TKG-10.17-fsync-UMU")

    def test_pagination_and_incomplete_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            batches = [[release(str(i)) for i in range(100)], [release("5.5")]]
            with patch.object(catalog, "api", side_effect=[batches[0], ValueError()]):
                with self.assertRaises(ValueError):
                    catalog.catalogue(cache)
                self.assertFalse(list(cache.glob("*.json")))
            with patch.object(catalog, "api", side_effect=batches) as api:
                self.assertEqual(len(catalog.catalogue(cache)), 101)
                self.assertEqual(catalog.catalogue(cache)[-1]["tag_name"], "5.5")
                self.assertEqual(api.call_count, 2)
                self.assertIn("page=2", api.call_args.args[1])

    def test_publisher_digest_sources(self):
        source = release("8.10", "wine-8.10-amd64.tar.xz")
        source["body"] = 'a' * 64 + "  wine-8.10-amd64.tar.xz\r\n"
        self.assertEqual(catalog.wine_packages([source], "vanilla")["8.10"]["sha256"], 'a' * 64)
        source["assets"][0]["digest"] = "sha256:" + 'b' * 64
        with self.assertRaisesRegex(ValueError, "Inconsistent SHA256"):
            catalog.wine_packages([source], "vanilla")
        with patch.object(catalog, "api", return_value=release("v3.2.1", "dxvk-3.2.1.tar.gz")):
            with self.assertRaisesRegex(ValueError, "Missing SHA256"):
                catalog.graphics_package("dxvk")

    def test_legacy_requires_explicit_consent(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "runner"
            old = release("6.8", "wine-6.8-amd64.tar.xz")
            with patch.object(catalog, "api", return_value=old) as api:
                with self.assertRaisesRegex(ValueError, "consent"):
                    catalog.stage("vanilla", "6.8", dest)
                with self.assertRaisesRegex(ValueError, "Invalid Wine"):
                    catalog.stage("vanilla", "../../other", dest)
                api.assert_called_once_with(catalog.WINE, "/tags/6.8")
            self.assertFalse(dest.exists())

    def test_graphics_compatibility_and_pinned_hash(self):
        for tag, expected in (("6.12.1-092f3b1", "v1.10.3"), ("7.0", "v1.10.3"),
                              ("7.1", "v2.3.1"), ("8.0-rc3", "v2.6.2"),
                              ("10.0", "v2.6.2"), ("10.1", None), ("11.18", None)):
            self.assertEqual(catalog.dxvk_version(tag), expected)
        old = release("v1.10.3", "dxvk-1.10.3.tar.gz")
        with patch.object(catalog, "api", return_value=old) as api:
            item = catalog.graphics_package("dxvk", "v1.10.3")
            api.assert_called_once_with(catalog.GRAPHICS["dxvk"], "/tags/v1.10.3")
            self.assertEqual(item["sha256"], catalog.DXVK_PINS["v1.10.3"])
            old["assets"][0]["digest"] = "sha256:" + "0" * 64
            with self.assertRaisesRegex(ValueError, "Unexpected digest"):
                catalog.graphics_package("dxvk", "v1.10.3")

    def test_rejects_archive_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            path = base / "wine.tar.xz"
            for index, files in enumerate(({"../outside": b"data"},
                                           {"bin/wine": "../../../outside"},
                                           {"bin/wine": "../../outside"})):
                path.write_bytes(archive(path.name, files))
                with self.assertRaises((ValueError, tarfile.TarError)):
                    catalog.unpack(path, base / str(index))
                self.assertFalse((base / "outside").exists())

    @unittest.skipUnless(shutil.which("zstd"), "requires zstd")
    def test_stage_real_archive_formats_and_rollback(self):
        wine = release("11.18", "wine-11.18-amd64-wow64.tar.xz")
        dxvk = release("v3.2.1", "dxvk-3.2.1.tar.gz")
        vkd3d = release("v3.2", "vkd3d-proton-3.2.tar.zst")
        files = [{"bin/wine64": b"wine", "bin/wineserver": b"server", "bin/link": "wine64"},
                 {f"{arch}/{dll}.dll": b"dxvk" for arch in ("x32", "x64")
                  for dll in ("d3d9", "d3d11", "dxgi")},
                 {f"{arch}/{dll}.dll": b"d3d12" for arch in ("x86", "x64")
                  for dll in ("d3d12", "d3d12core")}]
        contents = {}
        for rel, tree in zip((wine, dxvk, vkd3d), files):
            asset = rel["assets"][0]
            raw = archive(asset["name"], tree)
            contents[asset["name"]] = raw
            asset.update(size=len(raw), digest="sha256:" + hashlib.sha256(raw).hexdigest())
        # Keep decompression real. Intercept only curl's file download.
        def fetch(cmd, check):
            self.assertEqual(cmd[0], "curl")
            destination = Path(cmd[cmd.index("--output") + 1])
            destination.write_bytes(contents[destination.name])
        with tempfile.TemporaryDirectory() as tmp, patch.object(catalog, "api", side_effect=[
                wine, dxvk, vkd3d, wine, dxvk, vkd3d]), patch.object(subprocess, "run", fetch):
            dest = Path(tmp) / "candidate"
            dest.mkdir()
            vkd3d["assets"][0]["digest"] = "sha256:" + "0" * 64
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                catalog.stage("vanilla", "11.18", dest)
            self.assertEqual(list(dest.iterdir()), [])
            self.assertEqual(list(Path(tmp).iterdir()), [dest])
            raw = contents[vkd3d["assets"][0]["name"]]
            vkd3d["assets"][0]["digest"] = "sha256:" + hashlib.sha256(raw).hexdigest()
            catalog.stage("vanilla", "11.18", dest)
            self.assertEqual((dest / "files/bin/wine").read_bytes(), b"wine")
            self.assertEqual((dest / "graphics/dxvk/x64/dxgi.dll").read_bytes(), b"dxvk")
            self.assertEqual((dest / "graphics/vkd3d-proton/x32/d3d12core.dll").read_bytes(), b"d3d12")
            info = json.loads((dest / "wine-components.json").read_text())
            self.assertEqual(info["runner"], "Wine-Vanilla-11.18-UMU")
            self.assertTrue(info["wow64"])
            self.assertTrue(info["vkd3d_enabled"])
            self.assertEqual(info["dxvk"], "v3.2.1")
            with self.assertRaisesRegex(ValueError, "not empty"):
                catalog.stage("vanilla", "11.18", dest)


if __name__ == "__main__":
    unittest.main()
