"""Require the site-managed Discord link and reject embedded invite codes."""
from pathlib import Path
import re
import sys

DIRECT = re.compile(r"\bdiscord(?:\.gg\b|(?:app)?\.com/invite\b)", re.I)
LINK = 'class="contactIcon discord" href="https://vnrevival.fun/discord"'


def check(panel, *others):
    for path in (panel, *others):
        text = path.read_text(encoding="utf-8")
        if DIRECT.search(text.replace("\\/", "/")):
            raise ValueError(f"Direct Discord invite in {path.name}")
        if path == panel and text.count(LINK) != 1:
            raise ValueError(f"Expected one site-managed Discord link in {path.name}")
        if path.suffix == ".rpy" and text.count('("Discord", "https://vnrevival.fun/discord")') != 1:
            raise ValueError("Expected the site-managed Discord link in the native menu")


if __name__ == "__main__":
    check(*(Path(name) for name in sys.argv[1:]))
