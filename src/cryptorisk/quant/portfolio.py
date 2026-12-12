"""Validated long-only ledger, FIFO cost basis and timestamped valuation."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

ZERO = Decimal(0)
ONE = Decimal(1)
ACCOUNTING_PRECISION = 192
BASIS_PLACES = 60
FIAT = frozenset({"USD", "INR", "EUR", "GBP"})
Code = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")]
Amount = Annotated[Decimal, Field(gt=0, max_digits=30, decimal_places=18)]
TransactionType = Literal["buy", "sell", "deposit", "withdrawal", "transfer", "fee", "migration"]
Origin = Literal["observed", "user-entered", "synthetic", "hypothetical"]


class FinanceError(ValueError):
    """An accounting, input or analytical eligibility condition failed."""


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Transaction(Input):
    id: Code
    timestamp: AwareDatetime
    kind: TransactionType
    account: Code
    asset: Code
    quantity: Amount
    currency: Code | None = None
    price: Amount | None = None
    fee_asset: Code | None = None
    fee: Amount | None = None
    destination: Code | None = None
    target_asset: Code | None = None
    ratio: Amount | None = None

    @field_validator("timestamp", mode="before")
    @classmethod
    def parse_timestamp(cls, value):
        if isinstance(value, str):
            return datetime.fromisoformat(value)
        if not isinstance(value, datetime):
            raise ValueError("Use an ISO 8601 timestamp with an explicit timezone")
        return value

    @model_validator(mode="after")
    def check_fields(self):
        trade = self.kind in ("buy", "sell")
        if trade:
            if self.currency not in FIAT or self.price is None or self.asset in FIAT:
                raise ValueError(
                    "A trade requires a crypto asset, a supported fiat currency and a price"
                )
        elif any(v is not None for v in (self.currency, self.price, self.fee, self.fee_asset)):
            raise ValueError("Trade fields are only supported on buys and sells")
        if (self.fee_asset is None) != (self.fee is None):
            raise ValueError("Supply both fee asset and fee amount")
        if self.kind in ("deposit", "withdrawal") and self.asset not in FIAT:
            raise ValueError(
                "External flows must be cash; acquisition history is required for crypto"
            )
        if self.kind == "transfer":
            if self.destination in (None, self.account):
                raise ValueError("A transfer needs a distinct matched destination account")
        elif self.destination is not None:
            raise ValueError("Destination is only used for a transfer")
        if self.kind == "migration":
            if (
                self.asset in FIAT
                or self.target_asset in (None, self.asset, *FIAT)
                or self.ratio is None
            ):
                raise ValueError(
                    "A migration needs distinct crypto identities and a positive ratio"
                )
        elif self.ratio is not None or self.target_asset is not None:
            raise ValueError("Target and ratio are only used for a migration")
        return self


class Holding(Input):
    account: Code
    asset: Code
    quantity: Amount
    basis: Annotated[Decimal, Field(ge=0, max_digits=30, decimal_places=18)] | None = None
    acquired: AwareDatetime | None = None


class Mark(Input):
    asset: Code
    currency: Code
    price: Annotated[Decimal, Field(ge=0, max_digits=30, decimal_places=18)]
    timestamp: AwareDatetime
    source: str = Field(min_length=1, max_length=120)
    basis: Literal["spot", "reference", "historical close", "user mark", "scenario", "FX"]
    origin: Origin
    available_at: AwareDatetime | None = None
    provenance: str = Field(default="", max_length=256)
    retrieved_at: AwareDatetime | None = None
    dataset: str = Field(default="", max_length=256)
    instrument: str = Field(default="", max_length=120)
    failure_evidence: str | None = Field(default=None, min_length=1, max_length=256)

    @model_validator(mode="after")
    def verify_mark(self):
        if self.price == 0 and not self.failure_evidence:
            raise ValueError("Zero requires documented terminal failure evidence")
        if self.available_at is not None and self.available_at < self.timestamp:
            raise ValueError("Availability cannot precede the observation")
        return self


@dataclass
class MarkBook:
    marks: dict[str, Mark]
    fx: dict[tuple[str, str], Mark] = field(default_factory=dict)
    max_age: timedelta = timedelta(hours=30)
    retrospective_cutoff: datetime | None = None

    def valid(self, mark: Mark, anchor: datetime) -> bool:
        cutoff = anchor
        if self.retrospective_cutoff is not None and mark.basis in ("historical close", "FX"):
            cutoff = self.retrospective_cutoff
        return timedelta(0) <= anchor - mark.timestamp <= self.max_age and all(
            stamp is None or stamp <= cutoff for stamp in (mark.available_at, mark.retrieved_at)
        )

    def rate(self, currency: str, base: str, anchor: datetime) -> Decimal:
        if currency == base:
            return ONE
        mark = self.fx.get((currency, base))
        if (
            not mark
            or (mark.asset, mark.currency) != (currency, base)
            or not self.valid(mark, anchor)
            or mark.price <= 0
            or mark.basis != "FX"
            or mark.origin not in ("observed", "user-entered")
        ):
            raise FinanceError(f"Eligible {currency}/{base} FX is unavailable")
        return mark.price


@dataclass(frozen=True)
class Lot:
    quantity: Decimal
    basis: Decimal
    acquired: datetime
    id: str


@dataclass(frozen=True)
class FeeEffect:
    amount: Decimal = ZERO
    disposal_pnl: Decimal = ZERO
    capitalized: bool = False


@dataclass
class Ledger:
    base: str
    cash: dict[tuple[str, str], Decimal] = field(default_factory=dict)
    lots: dict[tuple[str, str], list[Lot]] = field(default_factory=dict)
    realized: Decimal = ZERO
    flows: list[tuple[datetime, Decimal]] = field(default_factory=list)
    fee_effects: dict[str, FeeEffect] = field(default_factory=dict)

    def _cash(self, account: str, asset: str, delta: Decimal):
        key = (account, asset)
        balance = self.cash.get(key, ZERO) + delta
        if balance < ZERO:
            raise FinanceError(f"Insufficient {asset} cash")
        self.cash[key] = balance

    def _take(self, account: str, asset: str, quantity: Decimal) -> list[Lot]:
        key = (account, asset)
        lots = self.lots.get(key, [])
        if sum((lot.quantity for lot in lots), ZERO) < quantity:
            raise FinanceError(f"Insufficient {asset} holdings or opening lots")
        removed = []
        kept = []
        remaining = quantity
        for lot in lots:
            if not remaining:
                kept.append(lot)
                continue
            units = min(remaining, lot.quantity)
            basis = lot.basis
            if units < lot.quantity:
                apportioned = Fraction(lot.basis) * Fraction(units) / Fraction(lot.quantity)
                basis = Decimal(round(apportioned * 10**BASIS_PLACES)).scaleb(-BASIS_PLACES)
            removed.append(Lot(units, basis, lot.acquired, lot.id))
            if units < lot.quantity:
                kept.append(Lot(lot.quantity - units, lot.basis - basis, lot.acquired, lot.id))
            remaining -= units
        self.lots[key] = kept
        return removed

    def _add(self, account: str, asset: str, incoming: list[Lot]):
        lots = self.lots.setdefault((account, asset), [])
        lots.extend(incoming)
        lots.sort(key=lambda lot: (lot.acquired, lot.id))

    def _expense(self, account: str, asset: str, quantity: Decimal, value: Decimal) -> Decimal:
        if asset in FIAT:
            self._cash(account, asset, -quantity)
            return value
        return sum((lot.basis for lot in self._take(account, asset, quantity)), ZERO)

    def apply(self, row: Transaction, marks: MarkBook):
        with localcontext() as context:
            context.prec = ACCOUNTING_PRECISION
            self._apply(row, marks)

    def _apply(self, row: Transaction, marks: MarkBook):
        asset, account, quantity = row.asset, row.account, row.quantity
        if row.kind in ("deposit", "withdrawal"):
            delta = quantity if row.kind == "deposit" else -quantity
            value = delta * marks.rate(asset, self.base, row.timestamp)
            self._cash(account, asset, delta)
            self.flows.append((row.timestamp, value))
        elif row.kind == "transfer":
            assert row.destination is not None
            if asset in FIAT:
                self._cash(account, asset, -quantity)
                self._cash(row.destination, asset, quantity)
            else:
                self._add(row.destination, asset, self._take(account, asset, quantity))
        elif row.kind == "migration":
            assert row.target_asset is not None and row.ratio is not None
            migrated = []
            for lot in self._take(account, asset, quantity):
                units = lot.quantity * row.ratio
                if units.adjusted() >= 60 or units != units.quantize(Decimal("1e-60")):
                    raise FinanceError("Migration would exceed the supported quantity precision")
                migrated.append(Lot(units, lot.basis, lot.acquired, lot.id))
            self._add(account, row.target_asset, migrated)
        elif row.kind == "fee":
            value = quantity * (
                marks.rate(asset, self.base, row.timestamp)
                if asset in FIAT
                else mark_value(asset, self.base, row.timestamp, marks)
            )
            removed_basis = self._expense(account, asset, quantity, value)
            self.fee_effects[row.id] = FeeEffect(value, value - removed_basis)
            self.realized += (value - removed_basis) - value
        else:
            assert row.currency is not None and row.price is not None
            trade = row.price * quantity
            exchange_rate = marks.rate(row.currency, self.base, row.timestamp)
            value = trade * exchange_rate
            # Settle first so same-currency sale fees can be paid from the proceeds.
            if row.kind == "buy":
                self._cash(account, row.currency, -trade)
            else:
                self._cash(account, row.currency, trade)
                self.realized += value - sum(
                    (lot.basis for lot in self._take(account, asset, quantity)), ZERO
                )
            fee_value = ZERO
            if row.fee is not None:
                assert row.fee_asset is not None
                if row.fee_asset in FIAT:
                    fee_value = row.fee * marks.rate(row.fee_asset, self.base, row.timestamp)
                elif row.fee_asset == asset:
                    fee_value = row.fee * row.price * exchange_rate
                else:
                    fee_value = row.fee * mark_value(row.fee_asset, self.base, row.timestamp, marks)
                if row.kind == "buy" and row.fee_asset == asset:
                    if row.fee >= quantity:
                        raise FinanceError("Acquisition fee consumes the purchase")
                    quantity -= row.fee
                    self.fee_effects[row.id] = FeeEffect(fee_value, capitalized=True)
                    # Gross payment already includes the fee withheld in the purchased asset.
                    fee_value = ZERO
                else:
                    removed_basis = self._expense(account, row.fee_asset, row.fee, fee_value)
                    disposal = fee_value - removed_basis
                    self.fee_effects[row.id] = FeeEffect(fee_value, disposal, row.kind == "buy")
                    self.realized += disposal
            if row.kind == "buy":
                self._add(account, asset, [Lot(quantity, value + fee_value, row.timestamp, row.id)])
            else:
                self.realized -= fee_value

    def holdings(self) -> tuple[Holding, ...]:
        with localcontext() as context:
            context.prec = ACCOUNTING_PRECISION
            return self._holdings()

    def _holdings(self) -> tuple[Holding, ...]:
        return tuple(
            Holding.model_construct(
                account=account,
                asset=asset,
                quantity=sum((lot.quantity for lot in lots), ZERO),
                basis=sum((lot.basis for lot in lots), ZERO),
                acquired=min(lot.acquired for lot in lots),
            )
            for (account, asset), lots in sorted(self.lots.items())
            if lots
        )


def ordered_transactions(rows: tuple[Transaction, ...]) -> tuple[Transaction, ...]:
    seen: dict[str, Transaction] = {}
    for row in rows:
        if row.id in seen:
            message = (
                "Duplicate transaction ID" if seen[row.id] == row else "Conflicting transaction ID"
            )
            raise FinanceError(message)
        seen[row.id] = row
    return tuple(sorted(rows, key=lambda row: (row.timestamp, row.id)))


def reconcile(
    rows: tuple[Transaction, ...],
    base: str = "USD",
    marks_at=None,
    *,
    asset_ids: frozenset[str] | None = None,
) -> Ledger:
    if base not in FIAT:
        raise FinanceError("Unsupported base currency")
    result = Ledger(base)
    with localcontext() as context:
        context.prec = ACCOUNTING_PRECISION
        for row in ordered_transactions(rows):
            if asset_ids is not None and any(
                symbol not in FIAT | asset_ids
                for symbol in (row.asset, row.fee_asset, row.target_asset)
                if symbol
            ):
                raise FinanceError("Unsupported asset identity")
            try:
                result.apply(row, marks_at(row.timestamp) if marks_at else MarkBook({}))
            except FinanceError as exc:
                raise FinanceError(f"Transaction {row.id}: {exc}") from exc
    return result


def mark_value(asset: str, base: str, anchor: datetime, book: MarkBook) -> Decimal:
    mark = book.marks.get(asset)
    if mark is None or mark.asset != asset or not book.valid(mark, anchor):
        raise FinanceError(f"Eligible mark unavailable or stale for {asset}")
    with localcontext() as context:
        context.prec = ACCOUNTING_PRECISION
        return mark.price * book.rate(mark.currency, base, anchor)


@dataclass(frozen=True)
class Position:
    holding: Holding
    mark: Mark | None
    value: Decimal | None
    unrealized: Decimal | None
    reason: str | None


@dataclass(frozen=True)
class Valuation:
    anchor: datetime
    currency: str
    positions: tuple[Position, ...]
    subtotal: Decimal
    nav: Decimal | None
    weights: tuple[Decimal, ...] | None
    fx_witnesses: tuple[Mark, ...] = ()
    mark_max_age: timedelta = timedelta(hours=30)


def value_portfolio(
    holdings: tuple[Holding, ...],
    cash: dict[tuple[str, str], Decimal],
    base: str,
    anchor: datetime,
    book: MarkBook,
) -> Valuation:
    if anchor.utcoffset() is None or base not in FIAT:
        raise FinanceError("Valuation requires a timezone-aware anchor and supported base currency")
    bases = {
        (mark.basis, mark.origin)
        for row in holdings
        if (mark := book.marks.get(row.asset)) and book.valid(mark, anchor)
    }
    rows = []
    with localcontext() as context:
        context.prec = ACCOUNTING_PRECISION
        for row in holdings:
            mark = book.marks.get(row.asset)
            try:
                if len(bases) > 1:
                    raise FinanceError("Inconsistent price bases or data origins")
                if row.acquired and row.acquired > anchor:
                    raise FinanceError("Holding was acquired after the valuation anchor")
                value = row.quantity * mark_value(row.asset, base, anchor, book)
                profit = value - row.basis if row.basis is not None else None
                rows.append(Position(row, mark, value, profit, None))
            except FinanceError as exc:
                rows.append(Position(row, mark, None, None, str(exc)))
        for (account, currency), quantity in sorted(cash.items()):
            if not quantity:
                continue
            if quantity < ZERO or currency not in FIAT:
                raise FinanceError("Cash must be a supported nonnegative fiat balance")
            row = Holding.model_construct(
                account=account, asset=currency, quantity=quantity, basis=None, acquired=None
            )
            try:
                rate = book.rate(currency, base, anchor)
                rows.append(Position(row, None, quantity * rate, None, None))
            except FinanceError as exc:
                rows.append(Position(row, None, None, None, str(exc)))
        subtotal = sum((row.value for row in rows if row.value is not None), ZERO)
        nav = subtotal if all(row.value is not None for row in rows) else None
        weights = tuple(row.value / nav for row in rows) if nav is not None and nav > 0 else None
        frozen_fx = tuple(
            mark
            for (currency, target), mark in sorted(book.fx.items())
            if target == base
            and (mark.asset, mark.currency) == (currency, target)
            and mark.basis == "FX"
            and mark.origin in ("observed", "user-entered")
            and book.valid(mark, anchor)
        )
        return Valuation(
            anchor.astimezone(UTC),
            base,
            tuple(rows),
            subtotal,
            nav,
            weights,
            frozen_fx,
            book.max_age,
        )
