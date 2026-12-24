"""Open the local inspector, reusing an existing Defect Atlas server."""

import json
import threading
import time
import urllib.request
import webbrowser

import uvicorn

URL = "http://127.0.0.1:8765/"


def running():
    try:
        with urllib.request.urlopen(URL + "api/health", timeout=1) as response:
            status = json.load(response)
            return isinstance(status.get("categories"), list) and "lab" in status
    except (OSError, ValueError, AttributeError):
        return False


def open_when_ready():
    for _ in range(60):
        if running():
            webbrowser.open(URL)
            return
        time.sleep(0.5)


if __name__ == "__main__":
    if running():
        webbrowser.open(URL)
    else:
        from live import app

        threading.Thread(target=open_when_ready, daemon=True).start()
        uvicorn.run(app, host="127.0.0.1", port=8765)
