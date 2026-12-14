"""Build the pinned upstream tree or the FrishFish patch series."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
LOCK = json.loads((ROOT / "upstream.json").read_text(encoding="utf-8"))


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_network(target):
    name = LOCK["network"]
    mirrors = (
        f"https://media.githubusercontent.com/media/official-stockfish/networks/master/{name}",
        f"https://tests.stockfishchess.org/api/nn/{name}",
    )
    errors = []
    for url in mirrors:
        try:
            with urlopen(url, timeout=60) as response, target.open("wb") as stream:
                shutil.copyfileobj(response, stream)
            if sha256(target) == LOCK["network_sha256"]:
                return
            errors.append(f"{url}: unexpected SHA-256")
        except OSError as error:
            errors.append(f"{url}: {error}")
    raise RuntimeError("Could not retrieve pinned NNUE: " + "; ".join(errors))


def build(mode, arch, jobs, compiler, cxx):
    output = ROOT / ".build"
    output.mkdir(exist_ok=True)
    env = os.environ.copy()
    network = output / LOCK["network"]
    with tempfile.TemporaryDirectory(dir=output) as temp:
        checkout = Path(temp) / "source"
        subprocess.run(["git", "clone", "--quiet", "-c", "core.autocrlf=false", "--depth", "1",
                        "--branch", LOCK["tag"], LOCK["url"], str(checkout)], check=True)
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip()
        if sha != LOCK["commit"]:
            raise RuntimeError(f"Upstream tag moved to {sha}")
        patches = sorted((ROOT / "patches").glob("*.patch")) if mode == "enhanced" else []
        if mode == "enhanced" and not patches:
            raise RuntimeError("FrishFish patch series is missing")
        for patch in patches:
            diff = patch.read_bytes().replace(b"\r\n", b"\n")
            subprocess.run(["git", "apply", "--index", "-"], cwd=checkout, input=diff, check=True)
        if not network.exists():
            downloaded = Path(temp) / LOCK["network"]
            download_network(downloaded)
            os.replace(downloaded, network)
        if sha256(network) != LOCK["network_sha256"]:
            raise RuntimeError(f"NNUE checksum mismatch: {network}")
        src = checkout / "src"
        sources = sorted((ROOT / "cpp").iterdir()) if mode == "enhanced" else []
        for source in sources:
            shutil.copyfile(source, src / source.name)
        shutil.copyfile(network, src / network.name)
        command = ["make", f"-j{jobs}", "build", f"ARCH={arch}", f"COMP={compiler}"]
        if cxx:
            command.append(f"CXX={cxx}")
        subprocess.run(command, cwd=src, env=env, check=True)
        windows = os.name == "nt" or compiler == "mingw"
        suffix = ".exe" if windows else ""
        binary = output / (mode + suffix)
        os.replace(src / ("stockfish" + suffix), binary)
        manifest = {
            "mode": mode, "upstream": LOCK, "architecture": arch, "platform": platform.platform(),
            "make_command": command, "binary_sha256": sha256(binary),
            "patches": {p.name: sha256(p) for p in patches},
            "sources": {p.name: sha256(p) for p in sources},
        }
        (output / (binary.name + ".json")).write_text(json.dumps(manifest, indent=2) + "\n",
                                                     encoding="utf-8")
        print(binary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["classic", "enhanced"])
    parser.add_argument("--arch", default="x86-64")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--compiler", choices=["gcc", "clang", "mingw"],
                        default="mingw" if os.name == "nt" else "gcc")
    parser.add_argument("--cxx", help="Override the upstream Makefile's compiler executable")
    args = parser.parse_args()
    build(args.mode, args.arch, args.jobs, args.compiler, args.cxx)
