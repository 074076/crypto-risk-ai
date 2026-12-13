"""Versioned dependency evidence for existing index, feature and regime methods."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from hashlib import sha256

from cryptorisk.intelligence.indices import METHODS
from cryptorisk.intelligence.regimes import RULES
from cryptorisk.intelligence.research import Snapshot
from cryptorisk.intelligence.universe import Cutoff, Witness

VERSION = "research-dependencies-v1"


@dataclass(frozen=True)
class Node:
    key: str
    parents: tuple[str, ...]
    state: str
    witness: Witness | None = None


@dataclass(frozen=True)
class EvidencePacket:
    version: str
    snapshot: str
    instrument: str
    cutoff: Cutoff
    nodes: tuple[Node, ...]
    scores: tuple[tuple[str, Decimal | None, Decimal, tuple[str, ...]], ...]
    regimes: tuple[tuple[str, tuple[str, ...], tuple[str, ...], tuple[str, ...]], ...]
    available: tuple[tuple[str, str, Decimal, str, datetime, int, int], ...]

    def affected(self, changed: frozenset[str]) -> frozenset[str]:
        """Follow edges from altered inputs without traversing unrelated components."""
        affected = set(changed)
        for node in self.nodes:
            if any(dependency in affected for dependency in node.parents):
                affected.add(node.key)
        return frozenset(affected)

    def denied(self, allowed: frozenset[str], cutoff: Cutoff) -> frozenset[str]:
        return self.affected(
            frozenset(
                node.key
                for node in self.nodes
                if node.witness is not None and not node.witness.visible(cutoff, allowed)
            )
        )


def evidence_packet(snapshot: Snapshot) -> EvidencePacket:
    """Project an admitted research snapshot. Every feature edge includes its calibration."""
    sources = {}
    features = []
    available = []
    normalized = dict(snapshot.features)
    for name, method in METHODS.items():
        entry = normalized.get(name)
        parents = {}
        if entry is not None:
            for feature in (entry.feature, *entry.calibration):
                for witness in feature.witnesses:
                    if witness not in sources:
                        digest = sha256(repr(witness).encode()).hexdigest()
                        key = "witness:" + digest
                        sources[witness] = Node(key, (), "Observed input", witness)
                    parents[sources[witness].key] = None
            available.append(
                (
                    name,
                    method.family,
                    entry.feature.value,
                    entry.feature.unit,
                    entry.feature.end,
                    len(entry.calibration),
                    entry.expected,
                )
            )
        features.append(
            Node(
                "feature:" + name,
                tuple(parents),
                "Calibrated" if entry else "Missing eligible evidence",
            )
        )
    indices = tuple(
        Node(
            score.definition.code,
            tuple("feature:" + item.name for item in score.inputs if item.original_weight),
            "Descriptive score" if score.value is not None else "Unavailable",
        )
        for score in snapshot.scores
    )
    regimes = tuple(
        Node(
            "regime:" + regime.name,
            tuple(dict.fromkeys("feature:" + test.feature for test in RULES[regime.name])),
            regime.state,
        )
        for regime in snapshot.regimes
    )
    return EvidencePacket(
        VERSION,
        snapshot.identity,
        snapshot.instrument,
        snapshot.cutoff,
        (*sources.values(), *features, *indices, *regimes),
        tuple((s.definition.code, s.value, s.coverage, s.missing) for s in snapshot.scores),
        tuple(
            (
                regime.name,
                tuple(test.feature for test in regime.supporting),
                tuple(test.feature for test in regime.contradictory),
                tuple(test.feature for test in regime.missing),
            )
            for regime in snapshot.regimes
        ),
        tuple(available),
    )
