"""Causal, event-sourced chart geometry and price-action candidates."""

from bisect import bisect_left, bisect_right
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from hashlib import sha256
from json import dumps
from math import isfinite
from operator import attrgetter, itemgetter
from statistics import quantiles

from cryptorisk.technical import VERSION
from cryptorisk.technical.indicators import Study


@dataclass(frozen=True)
class Rules:
    left: int = 2
    right: int = 2
    spacing: int = 2
    tolerance: float = 0.005
    atr_tolerance: float = 0.0
    swing_prominence_atr: float = 0.0
    touches: int = 2
    recency: int = 80
    retest: int = 8
    displacement: float = 1.0
    gap_atr: float = 0.1
    volume_ratio: float = 0.0
    compression: int = 12
    oversold: int = 30
    overbought: int = 70
    divergence_distance: int = 2
    retracements: tuple[float, ...] = (0, 0.236, 0.382, 0.5, 0.618, 0.786, 1)
    extensions: tuple[float, ...] = (1.272, 1.618, 2, 2.618)

    def __post_init__(self):
        if (
            any(
                type(n) is not int or not 1 <= n <= 250
                for n in (
                    self.left,
                    self.right,
                    self.spacing,
                    self.touches,
                    self.recency,
                    self.retest,
                    self.compression,
                    self.divergence_distance,
                )
            )
            or self.touches < 2
            or self.compression < 4
            or not 0 <= self.oversold < 50 < self.overbought <= 100
            or not 0 <= self.tolerance <= 0.25
            or any(
                not isfinite(n) or not 0 <= n <= 25
                for n in (
                    self.atr_tolerance,
                    self.swing_prominence_atr,
                    self.displacement,
                    self.gap_atr,
                    self.volume_ratio,
                )
            )
            or not self.displacement
            or not 1 <= len(self.retracements) <= 16
            or len(self.extensions) > 16
            or any(not 0 <= n <= 1 for n in self.retracements)
            or any(not 1 < n <= 10 for n in self.extensions)
        ):
            raise ValueError("Invalid market-structure parameters")


@dataclass(frozen=True)
class Event:
    id: str
    kind: str
    asset: str
    interval: int
    observed: datetime
    confirmed: datetime
    available: datetime
    acquired: datetime
    price: tuple[float, ...]
    references: tuple[str, ...]
    prefix: str
    parent: str | None
    evidence: str
    state: str
    configuration: str
    version: str = VERSION


@dataclass(frozen=True)
class Pivot:
    index: int
    confirmation: int
    value: float
    direction: int
    event: Event


@dataclass(frozen=True)
class Zone:
    event: Event
    start: int
    direction: int
    low: float
    high: float
    kind: str
    touched: bool = False


@dataclass(frozen=True)
class Watch:
    event: Event
    start: int
    direction: int
    level: float
    tolerance: float
    range_context: bool
    defended: bool = False


def pivots_at(values, i, left, right):
    """Only strict extrema. Plateaus and any missing member are ineligible."""
    j = i - right
    if j < left:
        return ()
    sample = values[j - left : i + 1]
    if None in sample:
        return ()
    current = values[j]
    others = sample[:left] + sample[left + 1 :]
    return tuple(
        direction
        for direction in (1, -1)
        if all(direction * current > direction * value for value in others)
    )


def analyze(study: Study, rules: Rules = Rules()) -> tuple[Event, ...]:
    if study.unavailable or study.source.eligibility():
        return ()
    offset = 0
    events = []
    for bars in study.source.segments():
        end = offset + len(bars)
        values = {name: result.values[offset:end] for name, result in study.indicators.items()}
        events.extend(_segment(study, bars, values, rules))
        offset = end
    return tuple(events)


def _segment(study, bars, values, rules):
    events = []
    config = dumps(
        {"indicators": asdict(study.parameters), "structure": asdict(rules)}, sort_keys=True
    )
    scope = study.source.scope
    close = [float(bar.candle.close) for bar in bars]
    high = [float(bar.candle.high) for bar in bars]
    low = [float(bar.candle.low) for bar in bars]
    opened = [float(bar.candle.open) for bar in bars]
    seen = sha256()
    pivots = {1: [], -1: []}
    indicator_pivots = {
        name: {1: [], -1: []} for name in ("RSI", "MACD", "Relative volume") if name in values
    }
    divergence_pairs = set()
    classifications = {1: None, -1: None}
    structure = "Insufficient evidence"
    zones, reactions, monitored, trendlines = [], {}, {}, {}
    broken, penetrated = set(), set()
    compression_start = None
    volatility_state = None
    average_state = None
    band_state = None
    momentum_state = None
    atr_state = None
    range_bounds = None
    range_side = None
    relative_volume = values.get("Relative volume")
    prior_relation = {}
    available, acquired = bars[0].available, bars[0].retrieved

    def emit(kind, j, i, price=(), *, parent=None, evidence="", state="confirmed", indices=()):
        refs = tuple(dict.fromkeys(ref for k in (*indices, j, i) for ref in bars[k].refs))
        key = repr(
            (
                "technical-v1",  # Keep the stable ID namespace for unchanged events.
                scope.dataset,
                scope.interval,
                kind,
                bars[j].start,
                bars[i].end,
                price,
                parent,
                seen.hexdigest(),
                config,
                refs,
            )
        )
        event = Event(
            sha256(key.encode()).hexdigest()[:24],
            kind,
            scope.asset,
            scope.interval,
            bars[j].start,
            bars[i].end,
            max(available, acquired),
            acquired,
            tuple(price),
            refs,
            seen.hexdigest(),
            parent,
            evidence,
            state,
            config,
        )
        events.append(event)
        return event

    def width(price, i):
        if not rules.atr_tolerance:
            return price * rules.tolerance
        atr = values["ATR"][i]
        return None if atr is None else max(price * rules.tolerance, atr * rules.atr_tolerance)

    def invalidate_level(level_id, i):
        watch = monitored.get(level_id)
        if watch and watch.event.state == "provisional":
            emit(
                "Penetration level invalidated",
                i,
                i,
                (watch.level,),
                parent=watch.event.id,
                state="invalidated",
            )
            del monitored[level_id]

    def range_reentry(watch, parent, i):
        emit(
            "Wyckoff-inspired upthrust" if watch.direction > 0 else "Wyckoff-inspired spring",
            watch.start,
            i,
            (watch.level,),
            parent=parent.id,
            evidence="Range context and closing re-entry.",
        )

    def sweep_candidate(watch, i, classified):
        key = ("sweep", watch.direction, watch.level)
        if key in classified:
            emit(
                "Penetration resolved by equivalent sweep",
                i,
                i,
                (watch.level,),
                parent=watch.event.id,
                state="superseded",
            )
            return
        classified.add(key)
        sweep = emit(
            "High-side sweep candidate" if watch.direction > 0 else "Low-side sweep candidate",
            watch.start,
            i,
            (watch.level,),
            parent=watch.event.id,
            evidence="Wick penetration and volume-eligible closing re-entry.",
        )
        if watch.range_context:
            range_reentry(watch, sweep, i)

    for i, bar in enumerate(bars):
        available, acquired = max(available, bar.available), max(acquired, bar.retrieved)
        for ref in bar.refs:
            seen.update(dumps(ref).encode())
        atr = values["ATR"][i]
        rv = relative_volume[i] if relative_volume else None
        volume_ok = not rules.volume_ratio or (rv is not None and rv >= rules.volume_ratio)
        active = []
        for zone in zones:
            parent = zone.event.id
            direction = zone.direction
            if i - zone.start > rules.recency:
                emit(
                    f"{zone.kind} expired",
                    i,
                    i,
                    (zone.low, zone.high),
                    parent=parent,
                    state="expired",
                )
                continue
            if i == zone.start:
                active.append(zone)
                continue
            hit = low[i] <= zone.high and high[i] >= zone.low
            far_edge = zone.low if direction > 0 else zone.high
            invalid = close[i] < far_edge if direction > 0 else close[i] > far_edge
            full = low[i] <= far_edge if direction > 0 else high[i] >= far_edge
            if invalid:
                emit(
                    f"{zone.kind} invalidated",
                    i,
                    i,
                    (zone.low, zone.high),
                    parent=parent,
                    state="invalidated",
                )
            elif zone.kind == "Fair value gap" and full and hit:
                emit(
                    "Fair value gap fully revisited",
                    i,
                    i,
                    (zone.low, zone.high),
                    parent=parent,
                    state="filled",
                )
            elif hit and not zone.touched:
                label = (
                    "Fair value gap partially revisited"
                    if zone.kind == "Fair value gap"
                    else f"{zone.kind} retest"
                )
                emit(label, i, i, (zone.low, zone.high), parent=parent, state="revisited")
                active.append(
                    Zone(zone.event, zone.start, direction, zone.low, zone.high, zone.kind, True)
                )
            else:
                active.append(zone)
        zones = active

        for direction, line in list(trendlines.items()):
            event, x, y, slope = line
            level = y + (i - x) * slope
            tolerance = width(abs(level), i)
            if tolerance is not None and direction * (close[i] - level) > tolerance:
                emit("Trendline invalidated", i, i, (level,), parent=event.id, state="invalidated")
                del trendlines[direction]

        # A single watch owns each level. Resolve it once before considering a new
        # excursion. A successful defense keeps the confirmed watch open for failure.
        classified = set()
        for level_id, watch in list(monitored.items()):
            event, level, direction = watch.event, watch.level, watch.direction
            label = "breakout" if direction > 0 else "breakdown"
            provisional = event.state == "provisional"
            if i - watch.start > rules.retest:
                emit(
                    "Penetration monitoring expired"
                    if provisional
                    else "Breakout monitoring expired"
                    if watch.defended
                    else "Retest window expired",
                    i,
                    i,
                    (level,),
                    parent=event.id,
                    state="expired",
                )
                del monitored[level_id]
            elif direction * (close[i] - level) < 0:
                if provisional and not volume_ok:
                    emit(
                        "Penetration re-entry unconfirmed",
                        i,
                        i,
                        (level,),
                        parent=event.id,
                        state="invalidated",
                        evidence="Relative volume did not confirm the re-entry.",
                    )
                elif provisional:
                    sweep_candidate(watch, i, classified)
                else:
                    failure = emit(
                        f"Failed {label}", i, i, (level,), parent=event.id, state="invalidated"
                    )
                    key = ("failure", direction, level)
                    if volume_ok and key not in classified:
                        classified.add(key)
                        emit(
                            "Potential bull trap" if direction > 0 else "Potential bear trap",
                            i,
                            i,
                            (level,),
                            parent=failure.id,
                            evidence="Close re-entered the prior range.",
                        )
                        if watch.range_context:
                            range_reentry(watch, failure, i)
                del monitored[level_id]
            elif not provisional and not watch.defended:
                edge = low[i] if direction > 0 else high[i]
                if abs(edge - level) <= watch.tolerance:
                    emit(
                        f"{label.capitalize()} retest and defense candidate",
                        i,
                        i,
                        (level,),
                        parent=event.id,
                        state="confirmed",
                    )
                    monitored[level_id] = replace(watch, defended=True)

        range_context = structure == "Range-bound structure" or volatility_state in {
            "Compression",
            "Consolidation",
        }
        for direction in (1, -1):
            prior = pivots[direction][-1] if pivots[direction] else None
            level_reaction = reactions.get(direction)
            levels = []
            if prior and i - prior.confirmation <= rules.recency:
                levels.append((prior.event, prior.value, True, prior.index))
            if level_reaction and i - level_reaction.start <= rules.recency:
                boundary = level_reaction.high if direction > 0 else level_reaction.low
                levels.append((level_reaction.event, boundary, False, level_reaction.start))
            for level_event, level, structural, source_index in levels:
                if level_event.id in broken:
                    continue
                tolerance = width(level, i)
                if tolerance is None:
                    continue
                extreme = high[i] if direction > 0 else low[i]
                if direction * (close[i] - level) > tolerance and volume_ok:
                    pending = monitored.get(level_event.id)
                    if pending and pending.event.state == "provisional":
                        emit(
                            "Penetration superseded by closing break",
                            i,
                            i,
                            (level,),
                            parent=pending.event.id,
                            state="superseded",
                        )
                    broken.add(level_event.id)
                    event = emit(
                        "Resistance breakout" if direction > 0 else "Support breakdown",
                        i,
                        i,
                        (level, tolerance),
                        parent=level_event.id,
                        indices=(source_index,),
                        evidence=f"Closed beyond the established level. Prior structure: {structure}.",
                    )
                    monitored[level_event.id] = Watch(
                        event, i, direction, level, tolerance, range_context
                    )
                    if structural:
                        emit(
                            "Bullish BOS candidate" if direction > 0 else "Bearish BOS candidate",
                            i,
                            i,
                            (level, tolerance),
                            parent=level_event.id,
                            indices=(source_index,),
                            evidence=f"Swing confirmed {prior.event.confirmed.isoformat()}. Prior structure: {structure}.",
                        )
                        if (
                            direction > 0
                            and structure == "Potential bearish structure"
                            or direction < 0
                            and structure == "Potential bullish structure"
                        ):
                            emit(
                                "Bullish CHoCH candidate"
                                if direction > 0
                                else "Bearish CHoCH candidate",
                                i,
                                i,
                                (level, tolerance),
                                parent=level_event.id,
                                indices=(source_index,),
                                evidence=f"Opposing break of {structure}.",
                            )
                        if (
                            atr is not None
                            and direction * (close[i] - opened[i]) > 0
                            and direction * (close[i] - opened[i]) >= atr * rules.displacement
                        ):
                            opposing = next(
                                (
                                    j
                                    for j in range(
                                        i - 1, max(-1, i - rules.left - rules.retest - 1), -1
                                    )
                                    if direction * (close[j] - opened[j]) < 0
                                ),
                                None,
                            )
                            if opposing is not None:
                                order = emit(
                                    "Order block candidate",
                                    opposing,
                                    i,
                                    (low[opposing], high[opposing]),
                                    parent=event.id,
                                    evidence="Latest opposing candle before confirmed displacement.",
                                    state="untouched",
                                )
                                zones.append(
                                    Zone(
                                        order,
                                        i,
                                        direction,
                                        low[opposing],
                                        high[opposing],
                                        "Order block",
                                    )
                                )
                            if range_context and i:
                                area = emit(
                                    "Demand reaction zone"
                                    if direction > 0
                                    else "Supply reaction zone",
                                    i - 1,
                                    i,
                                    (low[i - 1], high[i - 1]),
                                    parent=event.id,
                                    evidence="Prior candle before range displacement.",
                                )
                                zones.append(
                                    Zone(
                                        area,
                                        i,
                                        direction,
                                        low[i - 1],
                                        high[i - 1],
                                        "Supply/demand zone",
                                    )
                                )
                elif direction * (extreme - level) > tolerance and level_event.id not in penetrated:
                    penetrated.add(level_event.id)
                    event = emit(
                        "Wick-only structural breach"
                        if structural and direction * (close[i] - level) <= 0
                        else "Unconfirmed penetration",
                        i,
                        i,
                        (level, tolerance),
                        parent=level_event.id,
                        evidence="Extreme crossed the boundary. Close or volume did not confirm a break.",
                        state="provisional",
                    )
                    watch = Watch(event, i, direction, level, tolerance, range_context)
                    if direction * (close[i] - level) < 0:
                        if volume_ok:
                            sweep_candidate(watch, i, classified)
                        else:
                            emit(
                                "Penetration re-entry unconfirmed",
                                i,
                                i,
                                (level,),
                                parent=event.id,
                                state="invalidated",
                                evidence="Relative volume did not confirm the re-entry.",
                            )
                    else:
                        monitored[level_event.id] = watch

        for direction, zone in list(reactions.items()):
            boundary = zone.high if direction > 0 else zone.low
            if i - zone.start > rules.recency:
                emit(
                    f"{zone.kind} expired",
                    i,
                    i,
                    (zone.low, zone.high),
                    parent=zone.event.id,
                    state="expired",
                )
                invalidate_level(zone.event.id, i)
                del reactions[direction]
            elif (tolerance := width(boundary, i)) is not None and direction * (
                close[i] - boundary
            ) > tolerance:
                emit(
                    f"{zone.kind} invalidated",
                    i,
                    i,
                    (zone.low, zone.high),
                    parent=zone.event.id,
                    state="invalidated",
                )
                invalidate_level(zone.event.id, i)
                del reactions[direction]

        for direction, prices in ((1, high), (-1, low)):
            j = i - rules.right
            if direction not in pivots_at(prices, i, rules.left, rules.right):
                continue
            earlier = pivots[direction]
            previous = earlier[-1] if earlier else None
            if previous and j - previous.index < rules.spacing:
                continue
            price = prices[j]
            if rules.swing_prominence_atr:
                recent_atr = values["ATR"][j]
                neighbours = prices[j - rules.left : j] + prices[j + 1 : i + 1]
                if (
                    recent_atr is None
                    or min(direction * (price - v) for v in neighbours)
                    < recent_atr * rules.swing_prominence_atr
                ):
                    continue
            tolerance = width(price, i)
            if tolerance is None:
                continue
            side = "high" if direction > 0 else "low"
            relation = None
            if previous:
                delta = price - previous.value
                relation = 0 if abs(delta) <= tolerance else (1 if delta > 0 else -1)
                classifications[direction] = relation
            label = {None: "Swing", 0: "Equal", 1: "Higher", -1: "Lower"}[relation]
            event = emit(
                f"{label} {side}",
                j,
                i,
                (price,),
                indices=range(j - rules.left, i + 1),
                evidence=f"Strict {rules.left} left / {rules.right} right confirmation.",
            )
            pivot = Pivot(j, i, price, direction, event)
            earlier.append(pivot)
            if previous:
                invalidate_level(previous.event.id, i)
            first = bisect_left(earlier, j - rules.recency, key=attrgetter("index"))
            recent = [p for p in earlier[first:] if abs(p.value - price) <= tolerance]
            if len(recent) >= rules.touches:
                lo, hi = (
                    min(p.value for p in recent) - tolerance,
                    max(p.value for p in recent) + tolerance,
                )
                parent = reactions[direction].event.id if direction in reactions else None
                name = "Resistance zone" if direction > 0 else "Support zone"
                reaction = emit(
                    name,
                    recent[0].index,
                    i,
                    (lo, hi),
                    parent=parent,
                    evidence=f"{len(recent)} confirmed touches. Closing through the outer edge invalidates.",
                    indices=tuple(p.index for p in recent),
                )
                if parent:
                    invalidate_level(parent, i)
                reactions[direction] = Zone(reaction, i, -direction, lo, hi, name)
            if (
                previous
                and direction * (price - previous.value) < 0
                and j - previous.index >= rules.spacing
            ):
                slope = (price - previous.value) / (j - previous.index)
                prior = earlier[-3] if len(earlier) >= 3 else None
                residual = abs(prior.value - (price + (prior.index - j) * slope)) if prior else 0
                if residual <= tolerance and all(
                    direction * (prices[k] - (price + (k - j) * slope)) <= tolerance
                    for k in range(previous.index, i + 1)
                ):
                    old = trendlines.get(direction)
                    line = emit(
                        "Descending resistance line" if direction > 0 else "Ascending support line",
                        previous.index,
                        i,
                        (previous.value, price, slope, float(j - previous.index), float(i - j)),
                        parent=old[0].id if old else None,
                        indices=(j,),
                        evidence=f"Projected close violation invalidates. Third-pivot residual {residual:.4g}.",
                    )
                    trendlines[direction] = (line, j, price, slope)
                    opposite = trendlines.get(-direction)
                    if opposite and abs(opposite[3] - slope) * rules.spacing <= tolerance:
                        emit(
                            "Potential price channel",
                            j,
                            i,
                            (price,),
                            parent=line.id,
                            evidence="Near-parallel eligible lines.",
                        )
            opposite = pivots[-direction][-1] if pivots[-direction] else None
            if opposite and opposite.index < j and direction * (price - opposite.value) > 0:
                length = price - opposite.value
                geometry = tuple(price - n * length for n in rules.retracements)
                ext = tuple(opposite.value + n * length for n in rules.extensions)
                range_event = emit(
                    "Fibonacci and range references",
                    opposite.index,
                    i,
                    geometry + ext,
                    parent=range_bounds[2].id if range_bounds else event.id,
                    indices=(j,),
                    evidence=f"Start {opposite.value:.6g}, end {price:.6g}, midpoint {(price + opposite.value) / 2:.6g}.",
                )

                range_bounds = (min(price, opposite.value), max(price, opposite.value), range_event)
                range_side = None

        for name, directions in indicator_pivots.items():
            indicator = values[name]
            j = i - rules.right
            if j < rules.left:
                continue
            for direction in pivots_at(indicator, i, rules.left, rules.right):
                directions[direction].append((j, indicator[j]))
            for direction, paired in directions.items():
                prices = pivots[direction][-2:]
                if len(prices) < 2:
                    continue
                matched = []
                for pivot in prices:
                    left = bisect_left(
                        paired, pivot.index - rules.divergence_distance, key=itemgetter(0)
                    )
                    right = bisect_right(
                        paired, pivot.index + rules.divergence_distance, key=itemgetter(0)
                    )
                    nearest = min(
                        paired[left:right],
                        key=lambda item: (abs(pivot.index - item[0]), item[0]),
                        default=None,
                    )
                    if nearest is not None:
                        matched.append(nearest)
                if len(matched) != 2 or matched[0][0] >= matched[1][0]:
                    continue
                old, new = prices
                (a, x), (b, y) = matched
                key = (name, old.event.id, new.event.id)
                if (
                    key not in divergence_pairs
                    and direction * (new.value - old.value) > 0
                    and direction * (y - x) < 0
                ):
                    divergence_pairs.add(key)
                    emit(
                        f"{name} {'bearish' if direction > 0 else 'bullish'} divergence candidate",
                        new.index,
                        i,
                        (old.value, new.value),
                        parent=new.event.id,
                        indices=(old.index, a, b),
                        evidence=f"Matched confirmed indicator extrema {x:.4g}, {y:.4g}.",
                    )

        up, down = classifications[1], classifications[-1]
        new_state = {
            (1, 1): "Potential bullish structure",
            (-1, -1): "Potential bearish structure",
            (0, 0): "Range-bound structure",
            (1, -1): "Ambiguous structure",
            (-1, 1): "Range-bound structure",
        }.get(
            (up, down), "Insufficient evidence" if None in (up, down) else "Transitional structure"
        )
        if new_state != structure:
            structure = new_state
            emit(
                structure,
                i,
                i,
                evidence=f"Confirmed high classification {up}; confirmed low classification {down}.",
                indices=tuple(p.index for group in pivots.values() for p in group[-2:]),
            )

        if i >= 2:
            for direction, bottom, top in ((1, high[i - 2], low[i]), (-1, high[i], low[i - 2])):
                if top > bottom and (
                    not rules.gap_atr or atr is not None and top - bottom >= atr * rules.gap_atr
                ):
                    gap = emit(
                        "Bullish FVG candidate" if direction > 0 else "Bearish FVG candidate",
                        i - 2,
                        i,
                        (bottom, top),
                        state="untouched",
                        indices=(i - 1,),
                        evidence="Third-candle confirmation of three-bar price geometry.",
                    )
                    zones.append(Zone(gap, i, direction, bottom, top, "Fair value gap"))
        bands = values["Bandwidth"]
        if i >= rules.compression:
            sample = bands[i - rules.compression : i]
            if None not in sample and bands[i] is not None:
                low_band, _, high_band = quantiles(sample, n=4, method="inclusive")
                state = (
                    "Compression"
                    if bands[i] < low_band
                    else "Expansion"
                    if bands[i] > high_band
                    else "Consolidation"
                    if range_context
                    else "Unresolved volatility transition"
                )
                if state == "Compression":
                    compression_start = i if compression_start is None else compression_start
                    if i - compression_start < 2:
                        continue_volatility = False
                    else:
                        continue_volatility = True
                else:
                    compression_start = None
                    continue_volatility = True
                if continue_volatility and state != volatility_state:
                    volatility_state = state
                    emit(
                        state,
                        i,
                        i,
                        (bands[i],),
                        indices=range(i - rules.compression, i),
                        evidence="Bollinger bandwidth versus past-only quartiles.",
                    )
        b_low, b_high = values["Bollinger lower"][i], values["Bollinger upper"][i]
        if b_low is not None:
            current_band = (
                "Upper band interaction"
                if high[i] >= b_high
                else "Lower band interaction"
                if low[i] <= b_low
                else None
            )
            if current_band and current_band != band_state:
                emit(current_band, i, i, (b_low, b_high))
            band_state = current_band
        average_values = [
            values[f"EMA {period}"][i] for period in sorted(study.parameters.averages)
        ]
        if len(average_values) > 1 and None not in average_values:
            aligned = (
                "Bullish EMA alignment"
                if all(a > b for a, b in zip(average_values[:-1], average_values[1:], strict=True))
                else (
                    "Bearish EMA alignment"
                    if all(
                        a < b for a, b in zip(average_values[:-1], average_values[1:], strict=True)
                    )
                    else "Mixed EMA alignment"
                )
            )
            if aligned != average_state:
                emit(aligned, i, i, tuple(average_values))
                if aligned == "Mixed EMA alignment" and average_state:
                    emit(
                        "Potential trend weakening",
                        i,
                        i,
                        evidence=f"Previous alignment: {average_state}.",
                    )
                average_state = aligned

        fast, slow = min(study.parameters.averages), max(study.parameters.averages)
        if range_bounds:
            floor, ceiling, range_event = range_bounds
            midpoint = (floor + ceiling) / 2
            side = (
                "Outside confirmed range"
                if not floor <= close[i] <= ceiling
                else "Premium area"
                if close[i] > midpoint
                else "Discount area"
                if close[i] < midpoint
                else "Range equilibrium"
            )
            if side != range_side:
                emit(
                    side,
                    i,
                    i,
                    (floor, midpoint, ceiling),
                    parent=range_event.id,
                    evidence="Geometric location relative to the last confirmed swing pair.",
                )
                range_side = side
        relative_atr = values["ATR relative"][i]
        if relative_atr is not None:
            current_atr = (
                "ATR expansion"
                if relative_atr >= 1.25
                else ("ATR contraction" if relative_atr <= 0.75 else None)
            )
            if current_atr and current_atr != atr_state:
                emit(
                    current_atr, i, i, (relative_atr,), evidence="ATR versus its preceding average."
                )
            atr_state = current_atr
        histogram = values["MACD histogram"]
        if i and histogram[i] is not None and histogram[i - 1] is not None:
            delta = abs(histogram[i]) - abs(histogram[i - 1])
            mode = (
                "MACD histogram expansion"
                if delta > 0
                else "MACD histogram contraction"
                if delta < 0
                else None
            )
            if mode and mode != momentum_state:
                emit(mode, i, i, (histogram[i],), indices=(i - 1,))
            momentum_state = mode
        if rv is not None and rv >= max(1.5, rules.volume_ratio):
            emit(
                "Unusual reported volume",
                i,
                i,
                (rv,),
                evidence="Compared with the preceding mean in the same volume unit.",
            )

        comparisons = (
            ("EMA", values[f"EMA {fast}"][i], values[f"EMA {slow}"][i]),
            ("MACD signal", values["MACD"][i], values["MACD signal"][i]),
            ("MACD zero", values["MACD"][i], 0),
            ("RSI oversold", values["RSI"][i], rules.oversold),
            ("RSI overbought", values["RSI"][i], rules.overbought),
        )
        for name, a, b in comparisons:
            if a is None or b is None:
                continue
            sign = (a > b) - (a < b)
            if sign and name in prior_relation and sign != prior_relation[name]:
                emit(f"{name} {'upward' if sign > 0 else 'downward'} crossover", i, i, (a, b))
            if sign:
                prior_relation[name] = sign
    return events
