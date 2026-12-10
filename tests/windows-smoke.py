"""Run the packaged Java and Python bridge with a synthetic JavaFX game."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.request import Request, urlopen

args = argparse.ArgumentParser()
args.add_argument("--resources", type=Path, required=True)
args.add_argument("--java", type=Path, required=True)
args.add_argument("--fixture", type=Path, required=True)
options = args.parse_args()
resources = options.resources.resolve()
sys.path.insert(0, str(resources))
from server import PORT, TranslationService, server_for


def wait_for(deadline, condition):
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.2)
    raise AssertionError("Synthetic Windows game did not reach its expected state")


def http(server, path, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    url = f"http://127.0.0.1:{server.server_address[1]}{path}"
    with urlopen(Request(url, body, {"X-VNRevival-Token": server.auth_token}), timeout=5) as response:
        return json.load(response)


def find_node(server):
    snapshot = http(server, "/lilith/state")
    roles = {view["role"] for view in snapshot["views"] if view["groups"]}
    if roles != {"main", "attributes", "right", "left-buttons", "right-buttons"}:
        return None
    nodes = {text: node for view in snapshot["views"] for group in view["groups"]
             for node, text in group["parts"]}
    assert "Private fixture" not in nodes
    return nodes.get("Open the door.")


with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    marker = root / "fixture.log"
    with server_for(PORT, TranslationService(root / "data"), resources / "web") as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        with marker.open("wb") as log:
            process = subprocess.Popen(
                [str(options.java), "-Dprism.order=sw", "-cp",
                 os.pathsep.join((str(resources / "lilith-bridge.jar"), str(options.fixture))),
                 "lilith.Launch"],
                stdout=log, stderr=subprocess.STDOUT, cwd=root,
                env=os.environ | {"LILITH_BRIDGE_TOKEN": server.game_token},
            )
            try:
                deadline = time.monotonic() + 90
                node = wait_for(deadline, lambda: find_node(server))

                def applied():
                    http(server, "/lilith/patch", {"text": {node: "در را باز کنید."}, "language": "fa"})
                    return "APPLIED" in marker.read_text(encoding="utf-8", errors="replace")

                wait_for(deadline, applied)
                http(server, "/lilith/patch", {"text": {}})
                assert process.wait(timeout=15) == 0
                assert "RESTORED" in marker.read_text(encoding="utf-8", errors="replace")
                print("Packaged Windows bridge passed: five WebViews, private text exclusion, Persian RTL, source restoration, shutdown")
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=10)
                server.shutdown()
                worker.join()
