"""Proxy contract and private desktop data handling tests."""

from pathlib import Path

import pytest

from cryptorisk.operations.desktop import backup
from cryptorisk.operations.mobile import authorized

HOST = "research.private-test.ts.net:8443"
OPERATOR = "owner@example.com"


class Headers(dict):
    def get_all(self, key):
        return self.get(key, [])


def test_mobile_requires_exact_serve_identity_and_https_origin():
    headers = Headers(
        {
            "Host": [HOST],
            "Origin": [f"https://{HOST}"],
            "Tailscale-User-Login": [OPERATOR],
        }
    )
    assert authorized(headers, OPERATOR, HOST)
    for name, replacement in (
        ("Tailscale-User-Login", []),
        ("Tailscale-User-Login", ["someone-else@example.com"]),
        ("Tailscale-User-Login", [OPERATOR, OPERATOR]),
        ("Origin", ["https://unknown.example.com"]),
        ("Origin", [f"http://{HOST}"]),
        ("Host", ["localhost:8514"]),
    ):
        assert not authorized(Headers({**headers, name: replacement}), OPERATOR, HOST)
    assert not authorized(headers, "", HOST)
    assert not authorized(headers, OPERATOR, "research.example.com:8443")


def test_backup_copies_existing_data_without_overwriting(tmp_path):
    directory = tmp_path / "records"
    directory.mkdir()
    (directory / "ledger.sqlite3").write_bytes(b"existing local evidence")
    backup(directory)
    (directory / "ledger.sqlite3").write_bytes(b"new local evidence")
    backup(directory)
    copies = {
        (path / "ledger.sqlite3").read_bytes()
        for path in tmp_path.glob("records-backup-*")
        if isinstance(path, Path)
    }
    assert copies == {b"existing local evidence", b"new local evidence"}
    assert not list(tmp_path.glob("*.partial"))


def test_non_directory_backup_contains_no_new_data(tmp_path):
    directory = tmp_path / "records"
    directory.write_bytes(b"not a data directory")
    with pytest.raises(NotADirectoryError):
        backup(directory)
