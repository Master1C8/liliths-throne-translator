"""Run the shared panel against synthetic game messages in isolated Chromium."""

import os
import subprocess
import tempfile
import threading
from pathlib import Path

from build import generate_web
from server import TranslationService, server_for

ROOT = Path(__file__).resolve().parents[1]


class OfflineService(TranslationService):
    opened = []

    def _open_external_url(self, url):
        self.opened.append(url)

    def site_translation_config(self, game_slug, locale):
        raise AssertionError("The synthetic Google test must not call a site service")

    def openai_translate(self, *args, **kwargs):
        raise AssertionError("The synthetic test must not use a real provider")


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    generate_web(root / "web")
    service = OfflineService(root / "data")
    with server_for(0, service, root / "web") as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            env = os.environ | {
                "SMOKE_URL": f"http://127.0.0.1:{server.server_address[1]}",
                "SMOKE_PANEL_TOKEN": server.auth_token,
                "SMOKE_GAME_TOKEN": server.game_token,
                "SMOKE_PROFILE": str(root / "browser"),
            }
            subprocess.run(["node", str(ROOT / "tests" / "browser-smoke.mjs")],
                           env=env, check=True, timeout=55)
            assert service.opened == ["https://vnrevival.fun/discord"], service.opened
        finally:
            server.shutdown()
            worker.join()
