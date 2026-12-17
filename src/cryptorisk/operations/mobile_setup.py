"""Interactive Tailscale Serve helper for the isolated mobile companion."""

import argparse
import json
import os
import shutil
import subprocess
import sys

from .mobile import valid_origin

BACKEND = "http://127.0.0.1:8514"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("enable", "disable"))
    args = parser.parse_args()
    tailscale = shutil.which("tailscale") or shutil.which(
        os.path.join(os.environ.get("ProgramFiles", ""), "Tailscale", "tailscale.exe")
    )
    if not tailscale:
        raise SystemExit("Install Tailscale from its official Windows installer first.")

    def command(*args, capture=False):
        return subprocess.run(
            [tailscale, *args], check=True, text=True, capture_output=capture, timeout=30
        ).stdout

    settings = json.loads(command("status", "--json", capture=True))
    host = f"{settings['Self']['DNSName'].rstrip('.')}:8443"
    if settings["BackendState"] != "Running" or not valid_origin(host):
        raise SystemExit("Sign in to Tailscale and enable MagicDNS and HTTPS for this tailnet.")
    serve = json.loads(command("serve", "status", "--json", capture=True) or "{}") or {}
    configured = serve.get("Web", {}).get(host)
    ours = {"Handlers": {"/": {"Proxy": BACKEND}}}
    if args.action == "disable":
        if configured != ours:
            raise SystemExit("The CryptoRisk route is absent or was changed.")
        command("serve", "--https=8443", "off")
        print("CryptoRisk private HTTPS access disabled.")
        return
    if any(serve.get("AllowFunnel", {}).values()) or configured:
        raise SystemExit("A Funnel or existing route conflicts with the private setup.")

    operator = input("Enter the exact Tailscale login for the single operator: ").strip()
    if "@" not in operator or len(operator) > 254 or any(c.isspace() for c in operator):
        raise SystemExit("Use the login shown by Tailscale.")
    print("Apply your tailnet device and access rules before launching.")
    if input("Enable private Serve for the mobile companion? Type ENABLE: ") != "ENABLE":
        return
    env = {
        **os.environ,
        "CRYPTORISK_MOBILE_HOST": host,
        "CRYPTORISK_MOBILE_OPERATOR": operator,
    }
    app = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "src/cryptorisk/operations/mobile_app.py",
            "--server.address=127.0.0.1",
            "--server.port=8514",
            "--server.headless=true",
            "--browser.serverAddress=" + host.split(":")[0],
            "--browser.serverPort=8443",
            "--server.enableCORS=true",
            "--server.enableXsrfProtection=true",
        ],
        env=env,
    )
    served = False
    try:
        command("serve", "--bg", "--https=8443", BACKEND)
        served = True
        print(f"Open https://{host} in Safari on your authorized device.")
        app.wait()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            if served:
                current = (
                    json.loads(command("serve", "status", "--json", capture=True) or "{}") or {}
                )
                if current.get("Web", {}).get(host) == ours:
                    command("serve", "--https=8443", "off")
        finally:
            if app.poll() is None:
                app.terminate()
                app.wait(timeout=15)


if __name__ == "__main__":
    main()
