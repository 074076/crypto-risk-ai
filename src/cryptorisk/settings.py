"""Operator configuration. Live access is off until an approval record passes validation."""

import os
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, ValidationError

from cryptorisk.models import FrozenModel, Identifier, Origin
from cryptorisk.providers import REGISTRY, ProviderName

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=350)]


class Approval(FrozenModel):
    scope: Literal["local_smoke", "production"]
    review_id: Identifier
    provider: ProviderName
    endpoint: Text
    region: Text
    reviewer: Text
    terms_reference: Text
    reviewed_on: date
    expires_on: date
    attribution: Text
    reachable: bool
    schema_verified: bool
    terms_reviewed: bool
    storage_permitted: bool
    display_permitted: bool
    derived_analytics_permitted: bool
    redistribution_permitted: bool
    production_approved: bool
    requests_per_second: Annotated[float, Field(gt=0, le=3, allow_inf_nan=False)]

    def permits(self, name: ProviderName, now: datetime) -> bool:
        return (
            self.provider == name
            and self.endpoint == REGISTRY[name].endpoint
            and self.reviewed_on <= now.date() <= self.expires_on
            and self.terms_reviewed
            and self.storage_permitted
            and self.display_permitted
            and self.derived_analytics_permitted
            and (
                (self.scope == "local_smoke" and not self.production_approved)
                or (
                    self.scope == "production"
                    and self.production_approved
                    and self.reachable
                    and self.schema_verified
                )
            )
        )


class Settings(FrozenModel):
    provider: ProviderName = "coinbase"
    data_dir: Path = Path(".cryptorisk")
    approval_file: Path | None = None

    @classmethod
    def from_env(cls):
        return cls(
            provider=os.environ.get("CRYPTORISK_PROVIDER", "coinbase"),
            data_dir=Path(os.environ.get("CRYPTORISK_DATA_DIR", ".cryptorisk")),
            approval_file=os.environ.get("CRYPTORISK_APPROVAL_FILE") or None,
        )

    def database(self, origin: Origin, approval: Approval | None = None) -> Path:
        if origin == Origin.SYNTHETIC:
            return self.data_dir / "demo.duckdb"
        if approval is not None and approval.scope == "local_smoke":
            return self.data_dir / f"local-smoke-{approval.review_id}.duckdb"
        return self.data_dir / "market.duckdb"

    def approval(self, now: datetime) -> Approval | None:
        if self.approval_file is None:
            return None
        try:
            with self.approval_file.open("rb") as handle:
                raw = handle.read(8193)
            approval = Approval.model_validate_json(raw) if len(raw) <= 8192 else None
        except (OSError, ValidationError):
            return None
        return approval if approval and approval.permits(self.provider, now) else None
