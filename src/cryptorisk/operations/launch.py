"""Launch the loopback research terminal and independent collection worker."""

import argparse
import os
import subprocess
import sys
import webbrowser
from threading import Thread
from time import sleep
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from cryptorisk.settings import Settings

from .runtime import LocalRuntime


def _open_when_ready(app, port):
    opener = build_opener(ProxyHandler({}))
    address = f"http://127.0.0.1:{port}"
    for _ in range(60):
        if app.poll() is not None:
            return
        try:
            with opener.open(address + "/_stcore/health", timeout=0.5):
                webbrowser.open(address)
                return
        except URLError:
            sleep(0.5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open-browser", action="store_true")
    options = parser.parse_args()
    port = int(os.environ.get("STREAMLIT_SERVER_PORT", 8501))
    settings = Settings.from_env()
    runtime = LocalRuntime(settings.data_dir)
    env = {**os.environ, "CRYPTORISK_LOCAL_OPERATIONS": "1"}
    try:
        app = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", "app.py", "--server.address=127.0.0.1"],
            env=env,
        )
        if options.open_browser:
            Thread(target=_open_when_ready, args=(app, port), daemon=True).start()
        try:
            return app.wait()
        except KeyboardInterrupt:
            return 0
        finally:
            if app.poll() is None:
                app.terminate()
                try:
                    app.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    app.kill()
                    app.wait()
    finally:
        runtime.close()


if __name__ == "__main__":
    sys.exit(main())
