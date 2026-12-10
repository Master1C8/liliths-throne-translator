# Archive and recovery

The accepted Windows package and the final native screenshot set are preserved
with the [v0.3.4 GitHub release](https://github.com/Master1C8/liliths-throne-translator/releases/tag/v0.3.4).
The tag points to build commit `6064fc6d370d5f95909910db639977fc2102f895`.
Use the main branch for edits and the tag to recover the source of this build.
The [archive manifest](archive-manifest.json) records exact hashes and sizes.

The Windows ZIP is byte-identical to the verified VN Revival download.
The native gallery asset preserves the final 155 PNGs for all 31 site locales.
Its index binds each original to the public image and records the outstanding
visual review. Earlier captures and generated review previews can be omitted
from a source-only checkout. The glossary’s authored data remains in the
[canonical SiteForMods project](https://github.com/Master1C8/SiteForMods/tree/main/data/games/liliths-throne).

## Restore the accepted files

Download either asset from the GitHub release and compare its SHA-256 with the
manifest. Both downloads were verified without GitHub credentials. The native
gallery ZIP includes an index with a separate SHA-256 for every original.

- [Windows installer v0.3.4](https://github.com/Master1C8/liliths-throne-translator/releases/download/v0.3.4/Liliths-Throne-Translator-Windows-0.3.4.zip)
- [Native gallery](https://github.com/Master1C8/liliths-throne-translator/releases/download/v0.3.4/Liliths-Throne-Native-Gallery-2026-12-11.zip)
- [VN Revival card](https://vnrevival.fun/ru/games/liliths-throne)

## Rebuild from the archived source

Use Python 3.11 or newer and JDK 17 or newer. The recovery check used
Python 3.12.15 and OpenJDK 17.0.20.1. Obtain the
[official v0.4.11.9 Windows EXE distribution](https://lilithsthrone.blogspot.com/2026/09/version-04118-hotfix.html)
from the developer’s [Google Drive mirror](https://drive.google.com/file/d/1CQQqDZoQdyd3Wwr9Xfpc1B0odZk5olTg/view?usp=sharing).
Use the Windows 64-bit EXE package and check its SHA-256 before extraction.

Extract `LT.exe`, `jre1.8.0_172/lib/ext/jfxrt.jar`, and
`jre1.8.0_172/lib/plugin.jar` into a temporary game folder, retaining their
relative paths. Compare the three files with the manifest. The normal build
downloads and verifies the [official embedded Python 3.11.9 ZIP](https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip).
Use `--python-zip` to supply a previously downloaded copy with the pinned hash.

```sh
git clone --branch v0.3.4 https://github.com/Master1C8/liliths-throne-translator.git liliths-throne-rebuild
cd liliths-throne-rebuild
git rev-parse HEAD
python3.12 -I -B build.py --game "/absolute/path/to/game/LT.exe" \
  --python-zip "/absolute/path/to/python-3.11.9-embed-amd64.zip" \
  --javac /absolute/path/to/jdk/bin/javac --jar /absolute/path/to/jdk/bin/jar
PYTHONPATH=src:vendor/coc2/src python3.12 -B -m unittest discover -s tests -p test_server.py
```

The rebuild writes a working ZIP under `dist/`. The recovery check compiled
the Java bridge using fresh upstream dependencies and passed all ten server
tests. Every normal ZIP entry matched the archived release contents when
ZIP and JAR container metadata were excluded. The clean release build also
matched the embedded source manifest. Use the retained release asset whenever
you need the original archive checksum. Future release builds use
`--release` from a clean checkout whose commit is on public `origin/main`.
The recovery check did not launch the game.
