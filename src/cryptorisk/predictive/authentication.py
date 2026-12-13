"""Rebuild research claims from admitted sources before fitting or reviewing artifacts."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from cryptorisk.intelligence.research import Research
from cryptorisk.predictive.evaluate import fit_experiment
from cryptorisk.predictive.history import Sample, assemble, assemble_venue


@dataclass(frozen=True)
class Protocol:
    asset: str
    start: datetime
    end: datetime
    horizon: int
    fee_bps: Decimal
    rolling_days: int | None = None


def rebuild(research: Research, protocol: Protocol, *, venue=()) -> Sample:
    arguments = dict(horizon=protocol.horizon, fee_bps=protocol.fee_bps)
    if venue:
        if protocol.asset != "SOL":
            raise ValueError("SOL venue history cannot authenticate another asset")
        return assemble_venue(
            venue, research.cutoff, research.permissions, protocol.start, protocol.end, **arguments
        )
    return assemble(research, protocol.asset, protocol.start, protocol.end, **arguments)


def reconstruct_fit(research, protocol, *, venue=(), sample_claim=None, artifact_claim=None):
    sample = rebuild(research, protocol, venue=venue)
    if sample_claim is not None and sample_claim != sample:
        raise ValueError("Sample does not reconstruct from the admitted financial observations")
    result = fit_experiment(sample, rolling_days=protocol.rolling_days)
    if artifact_claim is not None and artifact_claim != result:
        raise ValueError("Model or evaluation does not reconstruct from the frozen protocol")
    return sample, result
