"""Run the project's actual ES module client against a disposable HTTP service."""

import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from conftest import FixtureFetcher

from app.main import create_app


def main():
    root = Path(__file__).resolve().parents[1]
    client = (
        root.parent / "public/src/api/client.js"
        if len(sys.argv) < 2
        else Path(sys.argv[1])
    ).resolve(strict=True)
    with tempfile.TemporaryDirectory() as directory, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        from app.analysis import DeterministicFallbackAnalyzer

        app = create_app(
            "sqlite:///" + directory + "/check.sqlite3",
            fetch_factory=FixtureFetcher,
            model_factory=DeterministicFallbackAnalyzer,
            start_worker=False,
        )
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        process = threading.Thread(
            target=lambda: server.run(sockets=[sock]), daemon=True
        )
        process.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started:
                if time.monotonic() > deadline or not process.is_alive():
                    raise RuntimeError("测试服务未启动")
                time.sleep(0.02)
            subprocess.run(
                [
                    "node",
                    str(root / "tests/check_frontend.mjs"),
                    client.as_uri(),
                    f"http://127.0.0.1:{port}/api/v1",
                ],
                check=True,
                timeout=20,
            )
        finally:
            server.should_exit = True
            process.join(timeout=5)


if __name__ == "__main__":
    main()
