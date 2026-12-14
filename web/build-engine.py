"""Build the FrishFish single-thread browser engine with the pinned WASM port."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

WEB = Path(__file__).resolve().parent
PROJECT = WEB.parent
sys.path.insert(0, str(PROJECT / "frishfish"))

from build import LOCK, sha256

PORT = "https://github.com/nmrugg/stockfish.js.git"
PORT_TAG = "v19.0.2"
PORT_COMMIT = "6ab3d63f7fe06d609b113f1caff2eac039542843"
FILES = ["src/" + f for f in ("engine.cpp", "search.cpp", "search.h", "ucioption.cpp")]
NET = "nn-61e7af4bb97d.nnue"
NET_SHA = "61e7af4bb97d51eeeb25d322916f86513b5cd3a827ce189c98c6e31946f99e5b"


def checkout(url, tag, sha, dest):
    subprocess.run(["git", "clone", "--quiet", "-c", "core.autocrlf=false", "--depth", "1",
                    "--branch", tag, url, str(dest)], check=True)
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=dest, text=True).strip()
    if actual != sha:
        raise RuntimeError(f"Unexpected commit for {tag}: {actual}")


def port_changes(upstream, port, scratch):
    for patch in sorted((PROJECT / "frishfish/patches").glob("*.patch")):
        subprocess.run(["git", "apply", "--index", "-"], cwd=upstream,
                       input=patch.read_bytes().replace(b"\r\n", b"\n"), check=True)
    base = scratch / "original.cpp"
    for filename in FILES:
        base.write_bytes(subprocess.check_output(["git", "show", f"HEAD:{filename}"], cwd=upstream))
        merged = subprocess.check_output(["git", "merge-file", "-p", str(port / filename),
                                          str(base), str(upstream / filename)])
        (port / filename).write_bytes(merged)
    search = port / "src/search.cpp"
    content = search.read_text()
    tablebase_gate = "                                 && !tbConfig.rootInTB && !limits.mate"
    if content.count(tablebase_gate) != 1:
        raise RuntimeError("Could not locate the native tablebase guard")
    search.write_text(content.replace(tablebase_gate,
                                      "#ifndef __NO_SYZYGY__\n"
                                      "                                 && !tbConfig.rootInTB\n"
                                      "#endif\n"
                                      "                                 && !limits.mate"))
    misc = port / "src/misc.cpp"
    misc.write_text(misc.read_text().replace('ss << "Stockfish "', 'ss << "FrishFish "', 1))
    for source in (PROJECT / "frishfish/cpp").iterdir():
        shutil.copyfile(source, port / "src" / source.name)


def archive_source(port, destination):
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=port).decode().split("\0")
    added = ["src/" + p.name for p in (PROJECT / "frishfish/cpp").iterdir()]
    with tarfile.open(destination, "w:gz") as archive:
        for name in sorted(set(filter(None, tracked)) | set(added) | {"src/" + NET}):
            archive.add(port / name, arcname=f"engine/{name}")
        for path in [WEB / "README.md", WEB / "build-engine.py", WEB / "build.mjs", WEB / "index.html",
                     WEB / "style.css", WEB / "app.js", WEB / "package.json", WEB / "package-lock.json",
                     WEB / "pieces", WEB / "engine-data", WEB / "tests",
                     WEB / "playwright.config.mjs", WEB / "RELEASE.md",
                     PROJECT / "frishfish/licenses",
                     PROJECT / "frishfish/patches", PROJECT / "frishfish/cpp",
                     PROJECT / "frishfish/build.py", PROJECT / "frishfish/upstream.json"]:
            archive.add(path, arcname=str(path.relative_to(PROJECT)))


def main():
    directory = WEB / ".engine"
    directory.mkdir(exist_ok=True)
    if not shutil.which("em++"):
        raise RuntimeError("Activate Emscripten 6.0.9 before building the browser engine")
    network = WEB / "engine-data" / NET
    if sha256(network) != NET_SHA:
        raise RuntimeError("Unexpected checksum for the bundled Lite NNUE")
    with TemporaryDirectory(dir=directory) as temp:
        scratch = Path(temp)
        upstream = scratch / "upstream"
        port = scratch / "port"
        checkout(LOCK["url"], LOCK["tag"], LOCK["commit"], upstream)
        checkout(PORT, PORT_TAG, PORT_COMMIT, port)
        port_changes(upstream, port, scratch)
        shutil.copyfile(network, port / "src" / NET)
        subprocess.run(["node", "build.js", "--lite", "--single-threaded", "--no-split",
                        "--no-minify", "--strict-em-check", "--basename=frishfish-web"],
                       cwd=port, check=True, env=os.environ.copy())
        for ext in (".js", ".wasm"):
            path = port / "src" / ("frishfish-web" + ext)
            shutil.copyfile(path, directory / path.name)
        archive_source(port, directory / "FrishFish-Web-source.tar.gz")


if __name__ == "__main__":
    main()
