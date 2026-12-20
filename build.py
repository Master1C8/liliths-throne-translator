#!/usr/bin/env python3
"""Build the Windows mod using the supported game and official embedded Python."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "src"
BASE = ROOT / "vendor" / "coc2"
VERSION = "0.3.8"
PYTHON_SHA256 = "009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b"
PYTHON_URL = "https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip"
ARCHIVE = f"Liliths-Throne-Translator-Windows-{VERSION}.zip"
RELEASE_MANIFEST = "vnrevival-release.json"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def clean_commit():
    if git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("The release build requires a clean game checkout")
    return git("rev-parse", "HEAD")


def release_manifest():
    commit = clean_commit()
    origin = git("remote", "get-url", "origin")
    match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:)Master1C8/([\w.-]+)", origin)
    if not match:
        raise ValueError("The release origin must be the game's repository under github.com/Master1C8")
    repository = f"https://github.com/Master1C8/{match[1].removesuffix('.git')}"
    remote_main = git("ls-remote", "--exit-code", repository, "refs/heads/main")
    if remote_main != f"{commit}\trefs/heads/main":
        raise ValueError("The release commit must match the game's published main branch")
    return {
        "schemaVersion": 1,
        "gameSlug": "liliths-throne",
        "platform": "windows",
        "version": VERSION,
        "repositoryUrl": repository,
        "sourceCommit": commit,
        "sourceTreeClean": True,
    }


def generate_web(web):
    web.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "bootstrap.js", "mirror.js", "panel.css", "panel-proxy.js",
                 "embedded.html", "embedded.css", "embedded.js"):
        shutil.copy2(SOURCE / "web" / name, web / name)
    config = json.loads((SOURCE / "config.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as temporary:
        temporary = Path(temporary)
        languages, openai = temporary / "languages.js", temporary / "openai.js"
        for script, data, result in (
            ("generate-languages-js.py", "languages.json", languages),
            ("generate-openai-config.py", "openai-compatible.json", openai),
        ):
            subprocess.run([sys.executable, str(BASE / "scripts" / script),
                            str(BASE / "src" / data), str(result)], check=True)
        runtime = BASE / "src"
        chunks = [
            languages.read_text(encoding="utf-8"),
            openai.read_text(encoding="utf-8"),
            f"window.VNRevivalGameConfig = Object.freeze({json.dumps(config)});",
            *(path.read_text(encoding="utf-8") for path in (
                runtime / "translation-core.js", runtime / "providers.js",
                runtime / "interface-presets.js", runtime / "panel-view.js",
                SOURCE / "web" / "adapter.js", runtime / "translator-runtime.js",
            )),
        ]
        subprocess.run([sys.executable, ROOT / "check_discord.py", runtime / "panel-view.js",
                        runtime / "translator-runtime.js", runtime / "local_service.py",
                        web / "panel-proxy.js", web / "embedded.js"], check=True)
        (web / "translator.js").write_text("\n;\n".join(chunks).replace("__VERSION__", VERSION), encoding="utf-8")


def reuse_bridge(archive, output):
    """Reuse the unmodified Java component only while all its build inputs match."""
    revision = "af49af6f2ac7ed197b9a0cd978807de3832a256f"
    if digest(archive) != "03192f97894ed000e9b82ad860c9e118521f563a9ab29074fb4b698e5549c94e":
        raise ValueError("Expected the verified 0.3.5 Windows release")
    inputs = ["src/java", "src/game-dom.js", "vendor/coc2/src/languages.json"]
    if git("diff", "--name-only", revision, "--", *inputs) or git("ls-files", "--others", "--", *inputs):
        raise ValueError("Bridge inputs changed. Recompile with --game.")
    with ZipFile(archive) as package:
        output.write_bytes(package.read("Liliths Throne Translator/resources/lilith-bridge.jar"))
    if digest(output) != "e175218e21d9510cb6c6944b70d6e1172064c901e381050cc4bb47ea0b60a64a":
        raise ValueError("Unexpected Java bridge")


def package_java(game, output, javac, jar, javafx_lib=None):
    if javafx_lib is None:
        libraries = sorted(game.parent.glob("*/lib/ext/jfxrt.jar"))
        if not libraries:
            raise ValueError("Pass --javafx-lib to compile with a separate JavaFX SDK.")
        javafx_lib = libraries[0].parent.parent
    jars = sorted(javafx_lib.glob("*.jar")) + sorted((javafx_lib / "ext").glob("*.jar"))
    classpath = os.pathsep.join(map(str, (game, *jars)))
    with tempfile.TemporaryDirectory() as temporary:
        classes = Path(temporary)
        subprocess.run([javac, "--release", "8", "-classpath", classpath, "-d", str(classes),
                        *map(str, sorted((SOURCE / "java").glob("*.java")))], check=True)
        shutil.copy2(SOURCE / "game-dom.js", classes / "game-dom.js")
        shutil.copy2(SOURCE / "java" / "native-menu.css", classes / "native-menu.css")
        languages = json.loads((BASE / "src" / "languages.json").read_text(encoding="utf-8"))
        (classes / "languages.tsv").write_text(
            "".join(f"{code}\t{native}\n" for code, _, native in languages), encoding="utf-8",
        )
        subprocess.run([jar, "cf", str(output), "-C", str(classes), "."], check=True)


def python_runtime(supplied, destination, build_directory):
    if supplied is None:
        archive = build_directory / "python-3.11.9.zip"
        with urllib.request.urlopen(PYTHON_URL, timeout=45) as response, archive.open("wb") as stream:
            shutil.copyfileobj(response, stream)
    else:
        archive = supplied
    if digest(archive) != PYTHON_SHA256:
        raise ValueError("Unexpected Python embeddable archive SHA-256")
    with ZipFile(archive) as bundle:
        bundle.extractall(destination)
    search_path = destination / "python311._pth"
    paths = search_path.read_text(encoding="utf-8").splitlines()
    # Embedded Python gets its module search path from this file.
    paths.insert(paths.index(".") + 1, "..")
    search_path.write_text("\n".join(paths) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--reuse-bridge-from", type=Path, help="Verified 0.3.5 ZIP for web-only changes")
    source.add_argument("--game", type=Path, help="Path to a compatible Lilith's Throne EXE or JAR")
    parser.add_argument("--javafx-lib", type=Path, help="JavaFX SDK or Java 8 runtime lib directory")
    parser.add_argument("--python-zip", type=Path, help="Optional verified copy of the official Python ZIP")
    parser.add_argument("--javac", default="javac")
    parser.add_argument("--jar", default="jar")
    parser.add_argument("--release", action="store_true", help="Record the clean GitHub main commit for VN Revival")
    args = parser.parse_args()
    manifest = release_manifest() if args.release else None
    output = ROOT / "dist"
    output.mkdir(exist_ok=True)
    target = output / ARCHIVE
    with tempfile.TemporaryDirectory(dir=output) as temporary:
        stage = Path(temporary) / "Liliths Throne Translator"
        resources = stage / "resources"
        resources.mkdir(parents=True)
        generate_web(resources / "web")
        if args.reuse_bridge_from:
            reuse_bridge(args.reuse_bridge_from, resources / "lilith-bridge.jar")
        else:
            package_java(args.game.resolve(), resources / "lilith-bridge.jar", args.javac, args.jar, args.javafx_lib)
        python_runtime(args.python_zip, resources / "python", Path(temporary))
        for path in (SOURCE / "server.py", BASE / "src" / "local_service.py", BASE / "src" / "openai-compatible.json"):
            shutil.copy2(path, resources / path.name)
        shutil.copy2(BASE / "LICENSE", stage / "LICENSE-CoC2.txt")
        shutil.copy2(ROOT / "README.md", stage / "README.md")
        shutil.copy2(SOURCE / "Launch Liliths Throne Translator.cmd", stage)
        built = Path(temporary) / ARCHIVE
        with ZipFile(built, "w", ZIP_DEFLATED, compresslevel=9) as bundle:
            if manifest is not None:
                bundle.writestr(RELEASE_MANIFEST, json.dumps(manifest, indent=2) + "\n")
            for path in sorted(stage.rglob("*")):
                if path.is_file():
                    bundle.write(path, path.relative_to(stage.parent).as_posix())
        if built.stat().st_size > 100_000_000:
            raise ValueError("The Windows ZIP exceeds the 100 MB packaging target")
        with ZipFile(built) as bundle:
            if bundle.testzip() is not None:
                raise ValueError("The Windows ZIP failed its integrity check")
            if manifest is not None and (bundle.namelist().count(RELEASE_MANIFEST) != 1
                    or json.loads(bundle.read(RELEASE_MANIFEST)) != manifest
                    or clean_commit() != manifest["sourceCommit"]):
                raise ValueError("The release ZIP no longer matches the recorded game commit")
        os.replace(built, target)
    print(f"{digest(target)}  {target.name}  ({target.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
