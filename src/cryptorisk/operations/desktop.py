"""Back up local data and install an explicitly selected release from main."""

import argparse
import os
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from cryptorisk.settings import Settings


def offline():
    opener = build_opener(ProxyHandler({}))
    for port in {8501, 8514, int(os.environ.get("STREAMLIT_SERVER_PORT", 8501))}:
        try:
            with opener.open(f"http://127.0.0.1:{port}/_stcore/health", timeout=1):
                raise SystemExit("Close CryptoRisk AI and the mobile helper before continuing.")
        except URLError:
            pass


def backup(directory):
    if not directory.exists():
        print("There is no local research data to copy yet.")
        return
    if directory.is_symlink() or any(path.is_symlink() for path in directory.rglob("*")):
        raise SystemExit(
            "Back up this custom linked data directory using your normal backup tools."
        )
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
    destination = directory.with_name(f"{directory.name}-backup-{stamp}")
    staging = destination.with_suffix(".partial")
    shutil.copytree(directory, staging)
    staging.rename(destination)
    print(f"Private backup saved to {destination}")


def update(directory):
    remote = "https://github.com/074076/crypto-risk-ai.git"
    sha = input("Paste the full approved release commit from GitHub: ").strip()
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise SystemExit("A full lowercase GitHub commit is required.")

    def git(*args, capture=False):
        return subprocess.run(
            ["git", *args], check=True, text=True, capture_output=capture, timeout=90
        ).stdout

    if not shutil.which("git") or not shutil.which("uv"):
        raise SystemExit("Install Git for Windows and uv before updating.")
    if git("status", "--porcelain", "--untracked-files=no", capture=True).strip():
        raise SystemExit("Keep local code edits in a separate checkout before updating.")
    backup(directory)
    prior = git("rev-parse", "HEAD", capture=True).strip()
    git("fetch", "--no-tags", remote, "refs/heads/main")
    git("merge-base", "--is-ancestor", sha, "FETCH_HEAD")
    print(f"Current commit {prior}\nSelected commit {sha}")
    if input("Install this approved commit? Type UPDATE: ") != "UPDATE":
        return
    git("switch", "--detach", sha)
    try:
        subprocess.run(["uv", "sync", "--locked", "--no-dev"], check=True, timeout=600)
    except (subprocess.SubprocessError, OSError):
        git("switch", "--detach", prior)
        raise SystemExit(
            "Dependency prep failed. Previous code restored. Relaunch to repair the environment."
        ) from None
    print("Update installed. Open start-cryptorisk.cmd to launch.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("backup", "update"))
    options = parser.parse_args()
    offline()
    directory = Path(Settings.from_env().data_dir).resolve()
    if options.action == "backup":
        backup(directory)
    else:
        update(directory)


if __name__ == "__main__":
    main()
