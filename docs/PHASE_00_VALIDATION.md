# Phase 00 documentation validation

Run from the repository root on the Phase 00 branch. Stage new documentation before running against an uncommitted correction. Use Python 3.11+ and Git. The checker uses the initial PR head as its scope baseline and its preserved attachment hash for the product vision.

```bash
set -o pipefail
awk '/^\x60\x60\x60python$/ { capture=1; next } /^\x60\x60\x60$/ && capture { exit } capture { print }' docs/PHASE_00_VALIDATION.md | python3 -
git diff --check b5f62c6 --
git diff --check origin/main...HEAD
```

This validates planning artifacts. The Python reference examples are independent checks of documented results. No production calculation, provider adapter, application or security control is exercised.

```python
from datetime import datetime
from decimal import Decimal, ROUND_HALF_EVEN
from fractions import Fraction as F
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote

root_docs = {
    "AGENTS.md", "ARCHITECTURE.md", "CHANGELOG.md", "DATA_SOURCES.md",
    "DECISIONS.md", "KNOWN_ISSUES.md", "METHODOLOGY.md", "PRODUCT_VISION.md",
    "PROJECT_STATUS.md", "README.md", "REQUIREMENTS.md", "RESEARCH_FRAMEWORK.md",
    "ROADMAP.md", "THREAT_MODEL.md",
}
nested_docs = {
    "docs/PHASE_00_VALIDATION.md", "docs/PHASE_00_REMEDIATION.md",
    "docs/fixtures/provider-responses.v1.json",
}
texts = {name: Path(name).read_text() for name in root_docs | nested_docs}
vision = Path("PRODUCT_VISION.md").read_bytes()
assert sha256(vision).hexdigest() == "49d413cf7f7c690db3b382e110bf02f5cad03f24c9aa1d7907ce1f996ffbbf63"
assert vision == subprocess.check_output(["git", "show", "b5f62c6:PRODUCT_VISION.md"])
print(f"PASS vision preservation and {len(texts)} required planning artifacts")

roadmap = texts["ROADMAP.md"]
phases = re.findall(r"^\| \*\*(\d{2}) —", roadmap, re.M)
assert phases == [f"{n:02}" for n in range(13)]
for item in range(1, 6):
    assert f"| C{item} |" in roadmap
print("PASS 13 phases and 5 coverage gates")

nav = {
    "Global Market Overview", "Technical and Price Action Analysis", "Investor Psychology",
    "Retail versus Institutional Intelligence", "Fear and Greed Analysis",
    "Derivatives Intelligence", "Blockchain Intelligence", "Global Macroeconomics",
    "Government and Geopolitics", "Financial Crisis Laboratory", "Portfolio Risk Analytics",
    "Market Regime Analysis", "Research Indices", "Backtesting Laboratory",
    "AI Market Intelligence", "Data Sources and Methodology",
}
rows = [
    [field.strip() for field in line.strip("|").split("|")]
    for line in texts["REQUIREMENTS.md"].splitlines()
    if re.match(r"^\| [A-Z]{3,4}-\d{2} \|", line)
]
ids = {row[0]: row for row in rows}
assert len(ids) == len(rows) and all(len(row) == 11 and all(row) for row in rows)
assert nav.issubset({row[1] for row in rows})
assert {row[0] for row in rows if row[1] == "Research Indices"} == {f"IDX-{n:02}" for n in range(1, 11)}
sections = set()
requires = {}
for req, module, citations, phase, dependencies, data, method, gate, test, status, limits in rows:
    assert phase in phases and status == ("Delivered for review" if req == "GOV-01" else "Planned"), req
    for start, end in re.findall(r"(\d+)(?:–(\d+))?", citations):
        sections.update(range(int(start), int(end or start) + 1))
    requires[req] = re.findall(r"[A-Z]{3,4}-\d{2}", dependencies)
    for dependency in requires[req]:
        assert dependency in ids and ids[dependency][3] <= phase, (req, dependency)
assert sections == set(range(1, 27))
ready = set()
while len(ready) < len(rows):
    eligible = {key for key, values in requires.items() if set(values) <= ready}
    assert eligible - ready, "requirement dependency cycle"
    ready |= eligible
print(f"PASS {len(rows)} requirement rows, 26 vision sections, 16 navigation modules, 10 indices and dependency order")

links = 0
for name, content in sorted(texts.items()):
    if not name.endswith(".md"):
        continue
    for link in re.findall(r"\]\(([^)\s]+)\)", content):
        if "://" in link:
            continue
        path, _, fragment = unquote(link).partition("#")
        destination = Path(name).parent / path if path else Path(name)
        assert destination.is_file(), (name, link)
        if fragment:
            headings = re.findall(r"^#+ (.+)$", destination.read_text(), re.M)
            anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
            assert fragment in anchors, (name, link)
        links += 1
print(f"PASS {links} relative links and anchors")

architecture = texts["ARCHITECTURE.md"]
decisions = texts["DECISIONS.md"]
methodology = texts["METHODOLOGY.md"]
for phrase in (
    "single writer", "current retrieval time", "recorded-time cutoff",
    "normalized hash", "source revision", "Retraction events", "A → B → A",
):
    assert phrase.lower() in architecture.lower(), phrase
assert re.findall(r"^\| (ADR-\d{3}) \|", decisions, re.M) == [f"ADR-{n:03}" for n in range(1, 14)]
assert "version identity includes the source revision or a normalized payload fingerprint" not in architecture
assert "one approved closed BTC/USD daily feed" in roadmap and "one reviewed BTC/USD spot daily candle feed" in architecture
assert "20 effective empirical tail observations" in methodology and "stricter" in roadmap
assert len(re.findall(r"^\| [^\n]*(?:\(0[4-9]|\(10)", texts["RESEARCH_FRAMEWORK.md"], re.M)) == 11
assert len(re.findall(r"^\| [^|]+ \| (?:High|Critical)\.", texts["THREAT_MODEL.md"], re.M)) == 16
print("PASS architecture decision references, eligibility and research/security coverage")

sources = texts["DATA_SOURCES.md"]
for field in (
    "publicly_documented", "reachable", "schema_verified", "terms_reviewed",
    "storage_permitted", "display_permitted", "derived_analytics_permitted",
    "redistribution_permitted", "production_approved",
):
    assert f"`{field}`" in sources, field
fixture = json.loads(texts["docs/fixtures/provider-responses.v1.json"])
assert fixture["classification"] == "synthetic-test" and fixture["version"] == 1
cases = {case["id"]: case for case in fixture["cases"]}
assert len(cases) == 5
gap = cases["closed_gapped_with_open_bar"]
as_of = int(datetime.fromisoformat(fixture["request"]["as_of"]).timestamp())
interval = fixture["request"]["interval_seconds"]
cutoff = as_of - as_of % interval
closed = {bar[0] for bar in gap["body"] if bar[0] < cutoff}
assert closed == set(gap["expected"]["closed_starts"])
grid = set(range(min(closed), cutoff, fixture["request"]["interval_seconds"]))
assert grid - closed == set(gap["expected"]["missing_starts"])
assert {bar[0] for bar in gap["body"]} - closed == set(gap["expected"]["excluded_open_starts"])
duplicate = cases["conflicting_duplicate_and_invalid_bounds"]
quarantined = set()
seen = {}
for start, low, high, opening, close, volume in duplicate["body"]:
    values = low, high, opening, close, volume
    if not low <= min(opening, close) <= max(opening, close) <= high or (start in seen and seen[start] != values):
        quarantined.add(start)
    seen[start] = values
assert quarantined == set(duplicate["expected"]["quarantine_starts"])
assert cases["schema_drift"]["expected"]["replace_prior_coverage"] is False
assert int(cases["rate_limit"]["headers"]["Retry-After"]) == cases["rate_limit"]["expected"]["backoff_seconds"]
assert cases["read_timeout"]["expected"]["retain_last_success"] is True
print("PASS 9 provider approval fields and 5 synthetic fixture specifications")

assert F(110, 100) * F(176, 160) - 1 == F(21, 100)
assert F(11, 10) * F(9, 10) - 1 == F(-1, 100)
assert math.isclose(math.sqrt(1.21) - 1, 0.1)
wealth = [100, 120, 90, 105]
assert max(1 - F(value, max(wealth[: i + 1])) for i, value in enumerate(wealth)) == F(1, 4)
assert F(1, 10) / F(1, 4) == F(2, 5)
losses = [F(-3, 100), F(0), F(2, 100), F(7, 100)]
assert losses[math.ceil(len(losses) * F(5, 8)) - 1] == F(2, 100)
assert (losses[-1] / 4 + losses[-2] / 8) / F(3, 8) == F(4, 75)
assert F(399, 20) < 20 <= F(400, 20) and F(2000, 100) == 20
for root in (F(1, 10), F(2, 10)):
    assert -100 + 230 / (1 + root) - 132 / (1 + root) ** 2 == 0
lots = [100 + 2, 110]
assert (130 - 3) - lots.pop(0) == 25 and lots == [110]
assert 100 * F(88, 100) == 88 and 100 - 88 == 12
assert 2 * 50 == 20 * 5 == 100
assert 100 - (-20) == 120
assert 10 * 100 * (1 + F(50, 10000)) + 2 == 1007
assert Decimal("0.10") + Decimal("0.20") == Decimal("0.30")
assert Decimal("1.005").quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN) == Decimal("1.00")
linked = (F(6, 100) + F(110, 100) * F(-4, 100), F(4, 100) + F(110, 100) * F(-6, 100))
assert linked == (F(16, 1000), F(-26, 1000)) and sum(linked) == F(-1, 100)
r = [F(-1, 100), F(0), F(1, 100)]
assert sum(r) == 0 and sum(value**2 for value in r) / 2 == F(1, 10000)
assert sum(min(F(0), value)**2 for value in r) / len(r) == F(1, 30000)
assert sum(value * (2 * value) for value in r) / sum(value**2 for value in r) == 2
assert math.isclose(math.sqrt(2 * (0.5 * 0.1) ** 2), 0.07071067811865477)
assert 2 * F(1, 2)**2 == F(1, 2) and F(2, 5) * F(1, 10) == F(1, 25)
print("PASS financial reference examples and eligibility boundaries")

baseline = "b5f62c6"
changed = set(subprocess.check_output(["git", "diff", "--name-only", baseline, "--"], text=True).splitlines())
branch = subprocess.check_output(["git", "branch", "--show-current"], text=True).strip()
assert branch == "phase-00/architecture-and-planning"
assert changed == (root_docs | nested_docs) - {"PRODUCT_VISION.md"}, sorted(changed)
subprocess.run(["git", "diff", "--check", baseline, "--"], check=True)
print(f"PASS {len(changed)} review files limited to documentation and its synthetic fixture, with clean diff hygiene")

credential_markers = (
    r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----",
    r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b",
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    r"://[^\s/:]+:[^\s/@]+@",
    r"(?i:\b(?:api[_-]?key|secret|token|password)\s*[=:]\s*['\"]?[A-Za-z0-9_./=-]{20,})\b",
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
)
for name in sorted(changed):
    assert all(not re.search(pattern, texts[name]) for pattern in credential_markers), f"sensitive-pattern hit in {name}"
print("PASS scoped credential and sensitive-pattern scan; also review content manually")
print("SKIPPED application launch, financial engine, adapter and runtime security tests: implementation pending")
print("BLOCKED live provider verification: earlier Cloud CONNECT 403; no production feed approved")
```

## Recorded outcome

Ran the procedure against the staged corrections on 2026-12-10 with Python 3.12.14. Both diff checks and a separate byte-for-byte comparison with the original attachment exited successfully. Earlier runs identified a requirement ID-width check and a phase dependency that needed correction. The final output was:

```text
PASS vision preservation and 17 required planning artifacts
PASS 13 phases and 5 coverage gates
PASS 65 requirement rows, 26 vision sections, 16 navigation modules, 10 indices and dependency order
PASS 89 relative links and anchors
PASS architecture decision references, eligibility and research/security coverage
PASS 9 provider approval fields and 5 synthetic fixture specifications
PASS financial reference examples and eligibility boundaries
PASS 16 review files limited to documentation and its synthetic fixture, with clean diff hygiene
PASS scoped credential and sensitive-pattern scan; also review content manually
SKIPPED application launch, financial engine, adapter and runtime security tests: implementation pending
BLOCKED live provider verification: earlier Cloud CONNECT 403; no production feed approved
```
