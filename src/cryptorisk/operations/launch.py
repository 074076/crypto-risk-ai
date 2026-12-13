"""Launch the loopback research terminal and independent collection worker."""

import os
import subprocess
import sys

from cryptorisk.settings import Settings

from .runtime import LocalRuntime


def main():
    settings = Settings.from_env()
    runtime = LocalRuntime(settings.data_dir)
    env = {**os.environ, "CRYPTORISK_LOCAL_OPERATIONS": "1"}
    try:
        app = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", "app.py", "--server.address=127.0.0.1"],
            env=env,
        )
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
