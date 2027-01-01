#!/usr/bin/env python3
"""Kron4ek x86-64 catalogue and isolated Wine / DXVK / VKD3D-Proton staging."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

WINE = "Kron4ek/Wine-Builds"
GRAPHICS = {"dxvk": "doitsujin/dxvk", "vkd3d-proton": "HansKristian-Work/vkd3d-proton"}
# Older Wine versions lack the winevulkan support needed by DXVK 3.x.
# https://github.com/doitsujin/dxvk/wiki/Driver-support
# SHA256 from Winetricks (1.10.3 and 2.6.2) and the original DXVK 2.3.1 release:
# https://github.com/Winetricks/winetricks/blob/cee3f9a8dccb085f0a432dfa27fc5a20064f2700/src/winetricks
# https://github.com/doitsujin/dxvk/releases/tag/v2.3.1
DXVK_PINS = {
    "v1.10.3": "8d1a3c912761b450c879f98478ae64f6f6639e40ce6848170a0f6b8596fd53c6",
    "v2.3.1": "3d8e73e574bc0666aa965ddb37c7e4126f831d2d82c4068740fe1463075b4c76",
    "v2.6.2": "17761876556afd55736cb895d184f5a1c55d43350f1b1e3b129f8d28706d7992",
}
FAMILIES = {"vanilla": "Vanilla", "tkg": "TKG"}
WINE_TAG = re.compile(r"[0-9]+(?:\.[0-9]+)+(?:-rc[0-9]+|-[a-f0-9]{7,40})?")
CACHE_SECONDS = 3600
CURL = ["curl", "-q", "--fail", "--location", "--proto", "=https",
        "--connect-timeout", "15", "--retry", "2", "--show-error"]


def api(repo, suffix):
    url = f"https://api.github.com/repos/{repo}/releases{suffix}"
    cmd = CURL + ["--silent", "--max-time", "50", "-H", "Accept: application/vnd.github+json", url]
    return json.loads(subprocess.check_output(cmd))


def catalogue(cache):
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / "kron4ek-x86_64.json"
    try:
        if 0 <= time.time() - path.stat().st_mtime < CACHE_SECONDS:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list) and data:
                return data
    except (OSError, ValueError):
        pass
    releases = []
    page = 1
    while True:
        batch = api(WINE, f"?per_page=100&page={page}")
        if not isinstance(batch, list):
            raise ValueError(f"{WINE}: invalid release page {page}")
        releases.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    if not releases:
        raise ValueError(f"{WINE}: empty release catalogue")
    # Do not publish a partial catalogue on network errors or concurrent refreshes.
    with tempfile.NamedTemporaryFile(mode="w", dir=cache, encoding="utf-8", delete=False) as temp:
        json.dump(releases, temp)
    os.replace(temp.name, path)
    return releases


def checksum(release, asset):
    digest = asset.get("digest")
    if digest and not re.fullmatch(r"sha256:[a-f0-9]{64}", digest, flags=re.I):
        raise ValueError(f"Unknown digest for {asset['name']}")
    expected = digest.split(":")[1].lower() if digest else ""
    pattern = r"^([a-f0-9]{64})[ \t]+\*?" + re.escape(asset["name"]) + r"[ \t\r]*$"
    for value in re.findall(pattern, release.get("body") or "", flags=re.I | re.M):
        if expected and expected != value.lower():
            raise ValueError(f"Inconsistent SHA256 for {asset['name']}")
        expected = value.lower()
    return expected


def package(repo, release, asset):
    return {"repo": repo, "tag": release["tag_name"], "name": asset["name"],
            "size": asset["size"], "sha256": checksum(release, asset)}


def wine_packages(releases, family):
    """Use WoW64 as the default. Keep the parallel amd64 build installable too."""
    found = {}
    for rel in releases:
        tag = rel.get("tag_name", "")
        if rel.get("draft") or not WINE_TAG.fullmatch(tag):
            continue
        for asset in rel.get("assets", []):
            name = asset["name"]
            if family == "vanilla":
                prefix = "wine-" + re.escape(tag)
            else:
                prefix = (r"wine-(?:" + re.escape(tag) + r"-(?:staging-)?tkg|tkg-" +
                          re.escape(tag) + r")(?P<variant>-(?:fsync|ntsync|esync))?")
            match = re.fullmatch(prefix + r"-amd64(?P<wow>-wow64)?\.tar\.xz", name)
            if not match:
                continue
            key = tag + (match.groupdict().get("variant") or "")
            item = package(WINE, rel, asset)
            if key not in found:
                found[key] = item
            elif match["wow"] and not found[key]["name"].endswith("-wow64.tar.xz"):
                found[key + "-amd64"] = found[key]
                found[key] = item
            elif not match["wow"] and found[key]["name"].endswith("-wow64.tar.xz"):
                found[key + "-amd64"] = item
    return found


def runner(family, key):
    return f"Wine-{FAMILIES[family]}-{key}-UMU"


def dxvk_version(wine_tag):
    major_minor = tuple(map(int, wine_tag.split("-")[0].split(".")[:2]))
    if major_minor < (7, 1):
        return "v1.10.3"
    if major_minor < (8, 0):
        return "v2.3.1"
    if major_minor < (10, 1):
        return "v2.6.2"
    return None  # latest stable


def graphics_package(component, pin=None):
    repo = GRAPHICS[component]
    if pin and (component != "dxvk" or pin not in DXVK_PINS):
        raise ValueError(f"No trusted pin for {component} {pin}")
    rel = api(repo, f"/tags/{pin}" if pin else "/latest")
    tag = rel["tag_name"]
    if (rel.get("draft") or rel.get("prerelease") or (pin and tag != pin)
            or not re.fullmatch(r"v?\d+(?:\.\d+)+[a-z]?", tag)):
        raise ValueError(f"Invalid stable release for {repo}")
    for ext in ("gz", "xz", "zst"):
        name = f"{component}-{tag.lstrip('v')}.tar.{ext}"
        for asset in rel["assets"]:
            if asset["name"] == name:
                item = package(repo, rel, asset)
                if pin:
                    if item["sha256"] and item["sha256"] != DXVK_PINS[pin]:
                        raise ValueError(f"Unexpected digest for {name}")
                    item["sha256"] = DXVK_PINS[pin]
                if not item["sha256"]:
                    raise ValueError(f"Missing SHA256 for {name}")
                return item
    raise ValueError(f"No x86-64 archive found for {repo} {tag}")


def download(item, path):
    # Derive URLs from a fixed upstream and validated archive names, never a cache URL.
    url = f"https://github.com/{item['repo']}/releases/download/{item['tag']}/{item['name']}"
    print(f"Downloading {item['name']}", file=sys.stderr, flush=True)
    subprocess.run(CURL + ["--progress-bar", "--max-time", "1800", "--output", str(path), url],
                   check=True)
    if not path.stat().st_size or path.stat().st_size != item["size"]:
        raise ValueError(f"Incorrect archive size for {path.name}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if item["sha256"] and digest.hexdigest() != item["sha256"]:
        raise ValueError(f"SHA256 mismatch for {path.name}")
    item["local_sha256"] = digest.hexdigest()
    print(f"SHA256 {digest.hexdigest()}  {path.name}", file=sys.stderr)


def unpack(path, directory):
    # Batocera may lack Python's _lzma and zstd modules. Stream via the system decoder.
    decoders = {".xz": ("xz",), ".gz": ("gzip",), ".zst": ("zstd", "unzstd")}
    exe = next((name for name in decoders[path.suffix] if shutil.which(name)), None)
    if not exe:
        raise ValueError(f"Missing decompressor: {decoders[path.suffix][0]}")
    if not hasattr(tarfile, "data_filter"):
        raise ValueError("Python tarfile.data_filter is required for archive extraction")
    directory.mkdir()
    top = None

    def safe_member(member, dest):
        nonlocal top
        parts = PurePosixPath(member.name).parts
        if not parts and member.isdir():
            return None
        if not parts or ".." in parts or member.name.startswith("/"):
            raise ValueError(f"Invalid archive path: {member.name}")
        if top is None:
            top = directory / parts[0]
        if parts[0] != top.name or (len(parts) == 1 and not member.isdir()):
            raise ValueError(f"Unexpected archive layout: {member.name}")
        return tarfile.data_filter(member, dest)

    with subprocess.Popen([exe, "-dc", str(path)], stdout=subprocess.PIPE) as process:
        with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
            archive.extractall(directory, filter=safe_member)
        # Read through the compressor trailer to detect damaged legacy archives.
        while process.stdout.read(1024 * 1024):
            pass
        if process.wait():
            raise ValueError(f"Decompression failed for {path.name}")
    if top is None or not top.is_dir():
        raise ValueError(f"Empty archive: {path.name}")
    # Renaming the sole root must not turn a relative link into an external reference.
    for link in top.rglob("*"):
        if link.is_symlink() and not link.resolve().is_relative_to(top.resolve()):
            raise ValueError(f"External archive link: {link}")
    return top


def install_graphics(component, root, target):
    required = ({"d3d9.dll", "d3d11.dll", "dxgi.dll"} if component == "dxvk"
                else {"d3d12.dll", "d3d12core.dll"})
    for arch in ("x64", "x32"):
        source = root / arch
        if arch == "x32" and not source.is_dir():
            source = root / "x86"
        output = target / arch
        output.mkdir(parents=True)
        for file in source.iterdir():
            if file.suffix.lower() == ".dll" and file.is_file():
                shutil.copyfile(file, output / file.name.lower())
        for name in required:
            if not (output / name).stat().st_size:
                raise ValueError(f"Empty {component} {arch}/{name}")


def stage(family, key, dest, allow_legacy=False):
    # Revalidate the chosen tag independently of potentially stale list metadata.
    tag = re.sub(r"-(?:fsync|ntsync|esync)$", "", key.removesuffix("-amd64"))
    if not WINE_TAG.fullmatch(tag):
        raise ValueError("Invalid Wine version")
    if dest.is_symlink() or (dest.exists() and any(dest.iterdir())):
        raise ValueError(f"Staging directory is not empty: {dest}")
    rel = api(WINE, f"/tags/{tag}")
    wine = wine_packages([rel], family).get(key)
    if not wine:
        raise ValueError(f"Unsupported Wine {family} release: {key}")
    if not wine["sha256"]:
        if not allow_legacy:
            raise ValueError(f"No publisher SHA256 for {wine['name']}. Explicit legacy consent required.")
        print(f"WARNING: {wine['name']} has no upstream SHA256. Size and archive checks only.",
              file=sys.stderr)
    items = {"wine": wine}
    items["dxvk"] = graphics_package("dxvk", dxvk_version(tag))
    items["vkd3d-proton"] = graphics_package("vkd3d-proton")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wine-stage-", dir=dest.parent) as tmp:
        temp = Path(tmp)
        payload = temp / "payload"
        payload.mkdir(mode=0o755)
        for name, item in items.items():
            path = temp / item["name"]
            download(item, path)
            extracted = unpack(path, temp / name)
            path.unlink()
            if name == "wine":
                binary = extracted / "bin"
                if not (binary / "wine").exists() and (binary / "wine64").is_file():
                    (binary / "wine").symlink_to("wine64")
                for command in ("wine", "wineserver"):
                    program = binary / command
                    if not program.is_file() or not program.stat().st_size or not os.access(program, os.X_OK):
                        raise ValueError(f"Invalid Wine executable: bin/{command}")
                extracted.rename(payload / "files")
            else:
                install_graphics(name, extracted, payload / "graphics" / name)
        metadata = {k: item["tag"] for k, item in items.items()}
        # VKD3D-Proton relies on DXVK's DXGI from 2.1 onwards.
        metadata.update(family=family, wine=key, runner=runner(family, key),
                        vkd3d_enabled=not metadata["dxvk"].startswith("v1."),
                        wow64=wine["name"].endswith("-wow64.tar.xz"), archives=items)
        (payload / "wine-components.json").write_text(json.dumps(metadata, indent=2) + "\n",
                                                       encoding="utf-8")
        payload.replace(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    for action in ("list", "stage"):
        sub = subs.add_parser(action)
        sub.add_argument("family", choices=FAMILIES)
        sub.add_argument("--cache", type=Path, required=action == "list")
        if action == "stage":
            sub.add_argument("tag")
            sub.add_argument("dest", type=Path)
            sub.add_argument("--allow-legacy", action="store_true")
    args = parser.parse_args()
    if args.action == "stage":
        stage(args.family, args.tag, args.dest, args.allow_legacy)
    else:
        items = wine_packages(catalogue(args.cache), args.family)
        if not items:
            raise ValueError("No compatible x86-64 releases found")
        for key, item in items.items():
            print(key, item["name"], runner(args.family, key),
                  "sha256" if item["sha256"] else "legacy", sep="\t")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, EOFError,
            tarfile.TarError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Wine: {exc}")
