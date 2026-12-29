import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _port_open(host="localhost", port=8000):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


@pytest.fixture(scope="session", autouse=True)
def server():
    """Reuse a running server on :8000, otherwise start uvicorn from the repo root."""
    if _port_open():
        yield
        return
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app:app", "--port", "8000"], cwd=ROOT
    )
    try:
        for _ in range(50):
            if _port_open():
                break
            time.sleep(0.2)
        else:
            raise RuntimeError("uvicorn did not start on port 8000")
        yield
    finally:
        proc.terminate()
        proc.wait(timeout=10)
