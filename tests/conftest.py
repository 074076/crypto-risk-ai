import json
from pathlib import Path

import pytest


@pytest.fixture
def provider_cases():
    path = Path(__file__).resolve().parents[1] / "docs/fixtures/provider-responses.v1.json"
    fixture = json.loads(path.read_text(encoding="utf-8"))
    assert fixture["classification"] == "synthetic-test"
    return {case["id"]: case for case in fixture["cases"]}
