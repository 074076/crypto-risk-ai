"""Daily ledger reconstruction and attribution on eligible closing marks."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time
from decimal import Decimal, localcontext

from cryptorisk.quant.analytics import (
    DAY,
    Evidence,
    Returns,
    cagr,
    compound,
    drawdown,
    irr,
    linked_attribution,
    twr,
)
from cryptorisk.quant.portfolio import (
    ACCOUNTING_PRECISION,
    FIAT,
    FinanceError,
    Ledger,
    MarkBook,
    Transaction,
    mark_value,
    ordered_transactions,
    value_portfolio,
)


@dataclass(frozen=True)
class Track:
    series: Returns
    nav: tuple[Decimal, ...]
    wealth: tuple[Decimal, ...]
    flows: Decimal
    contribution: dict[str, Decimal]
    investor_flows: tuple[tuple[datetime, Decimal], ...]
    fee_attribution: dict[str, Decimal]
    end_reason: str | None

    def money_weighted(self) -> float:
        return irr(self.investor_flows)

    def growth_rate(self) -> float:
        return cagr(self.wealth[-1], len(self.series.grid) / 365)

    def absolute_drawdown(self):
        return drawdown(self.wealth)


def _anchor(day: date) -> datetime:
    return datetime.combine(day, time.min, UTC)


def track_ledger(
    rows: tuple[Transaction, ...],
    evidence: Evidence,
    books: dict[date, MarkBook],
    transaction_marks: Callable[[datetime], MarkBook] | None = None,
) -> Track:
    """Execute transactions at the UTC closes. Require all valuation/flow anchors."""
    if evidence.origin != "observed" or not evidence.permitted:
        raise FinanceError(
            "Actual ledger history requires eligible observed prices and research permission"
        )
    order = ordered_transactions(rows)
    first_day = evidence.start - DAY
    last_day = evidence.end
    if not order or not 1 <= (last_day - first_day).days <= 10_000:
        raise FinanceError("Ledger needs funding and an eligible bounded observation window")
    ledger = Ledger(evidence.currency)
    grouped: dict[date, list[Transaction]] = {}
    for txn in order:
        utc = txn.timestamp.astimezone(UTC)
        if utc > _anchor(last_day):
            continue
        if utc != _anchor(utc.date()):
            raise FinanceError(
                "Daily close history cannot verify intraday ledger transactions or flows"
            )
        grouped.setdefault(utc.date(), []).append(txn)
    raw = []
    nav = []
    investor = []
    links = []
    fee_details = []
    end_reason = None
    grid = tuple(evidence.start + n * DAY for n in range((last_day - first_day).days))

    def report(book: MarkBook, anchor: datetime):
        value = value_portfolio(ledger.holdings(), ledger.cash, evidence.currency, anchor, book)
        if value.nav is None:
            raise FinanceError(f"Missing eligible NAV components at {anchor.date()}")
        return value

    def execute(txn, book):
        ledger.apply(txn, transaction_marks(txn.timestamp) if transaction_marks else book)

    with localcontext() as ctx:
        ctx.prec = ACCOUNTING_PRECISION
        for day in sorted(grouped):
            if day >= first_day:
                break
            for txn in grouped[day]:
                execute(txn, books.get(day, MarkBook({})))
        if first_day not in books:
            raise FinanceError("No opening valuation anchor")
        for txn in grouped.get(first_day, ()):
            execute(txn, books[first_day])
        opening = report(books[first_day], _anchor(first_day))
        if not opening.nav:
            raise FinanceError("Opening NAV must be positive")
        nav.append(opening.nav)
        investor.append((_anchor(first_day), -opening.nav))
        external = Decimal(0)
        for day in grid:
            if day not in books or day - DAY not in books:
                raise FinanceError("A daily valuation or flow anchor is missing")
            anchor, book = _anchor(day), books[day]
            before = report(book, anchor)
            prior_map = {
                (item.holding.account, item.holding.asset): item for item in opening.positions
            }
            parts: dict[str, Decimal] = {}
            for item in before.positions:
                asset = item.holding.asset
                earlier = prior_map[item.holding.account, asset].value
                delta = item.value - earlier
                if item.mark is None:
                    label = "Cash FX"
                else:
                    label = asset
                    if item.mark.currency != evidence.currency:
                        prior_rate = books[day - DAY].rate(
                            item.mark.currency, evidence.currency, _anchor(day - DAY)
                        )
                        latest_rate = book.rate(item.mark.currency, evidence.currency, anchor)
                        fx_effect = (
                            item.holding.quantity * item.mark.price * (latest_rate - prior_rate)
                        )
                        parts["Asset FX"] = parts.get("Asset FX", Decimal(0)) + fx_effect
                        delta -= fx_effect
                parts[label] = parts.get(label, Decimal(0)) + delta
            # Chain each flow-separated subperiod and link its contributions within the day.
            subperiods = []
            previous = opening.nav
            closing = before.nav
            subperiods.append((previous, closing))
            local = [
                (
                    closing / previous - 1,
                    {asset: delta / previous for asset, delta in parts.items()}
                    or {"Cash": Decimal(0)},
                )
            ]
            detailed = list(local)
            terminal_withdrawal = False
            for txn in grouped.get(day, ()):
                old = closing
                if old <= 0:
                    raise FinanceError("Cannot compound a ledger after zero NAV")
                flow_count = len(ledger.flows)
                execute(txn, book)
                closing = report(book, anchor).nav
                if len(ledger.flows) != flow_count:
                    flow = ledger.flows[-1][1]
                    if abs(closing - old - flow) > Decimal("1e-18"):
                        raise FinanceError("External flow failed NAV reconciliation")
                    external += flow
                    investor.append((anchor, -flow))
                    terminal_withdrawal = closing == 0 and txn.kind == "withdrawal"
                    continue
                subperiods.append((old, closing))
                effect = ledger.fee_effects.get(txn.id)
                fee = effect.amount if effect else Decimal(0)
                fee_part = -fee / old
                residual = (closing - old + fee) / old
                daily_return = closing / old - 1
                local.append((daily_return, {"Fees": fee_part, "Execution / lifecycle": residual}))
                fee_label, execution_label = {
                    "buy": ("Acquisition fees", "Purchase execution"),
                    "sell": ("Disposal fees", "Sale execution"),
                    "fee": ("Standalone fees", "Network / standalone residual"),
                }.get(txn.kind, ("Fees", "Transfer / lifecycle valuation"))
                marked_fee = fee
                if effect:
                    fee_asset = txn.asset if txn.kind == "fee" else txn.fee_asset
                    units = txn.quantity if txn.kind == "fee" else txn.fee
                    try:
                        fee_mark = (
                            book.rate(fee_asset, evidence.currency, anchor)
                            if fee_asset in FIAT
                            else mark_value(fee_asset, evidence.currency, anchor, book)
                        )
                        marked_fee = units * fee_mark
                    except FinanceError:
                        # The execution fee is still known. A mark-vs-execution
                        # split requires a separate eligible valuation mark.
                        execution_label += " (includes unidentified fee mark effect)"
                detailed.append(
                    (
                        daily_return,
                        {
                            fee_label: fee_part,
                            "Fee-asset mark vs execution": (fee - marked_fee) / old,
                            execution_label: (closing - old + marked_fee) / old,
                        },
                    )
                )
            period = twr(tuple(subperiods))
            links.append((period, linked_attribution(tuple(local))))
            fee_details.append((period, linked_attribution(tuple(detailed))))
            raw.append(period)
            nav.append(closing)
            if closing <= 0:
                if any(later > day for later in grouped):
                    raise FinanceError(
                        "A closed or insolvent portfolio cannot be restarted in one return series"
                    )
                end_reason = "Full withdrawal" if terminal_withdrawal else "Investment depletion"
                grid = grid[: len(raw)]
                evidence = replace(evidence, end=day)
                break
            opening = report(book, anchor)
        investor.append((_anchor(grid[-1]), nav[-1]))
        index = [Decimal(1)]
        for period in raw:
            index.append(index[-1] * (1 + period))
        if abs(compound(raw) - (index[-1] - 1)) > Decimal("1e-18"):
            raise FinanceError("Wealth reconciliation failed")
        return Track(
            Returns(grid, dict(zip(grid, raw, strict=True)), evidence),
            tuple(nav),
            tuple(index),
            external,
            linked_attribution(tuple(links)),
            tuple(investor),
            linked_attribution(tuple(fee_details)),
            end_reason,
        )
