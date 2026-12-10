"""Bounded, declarative CSV import and spreadsheet-safe ledger export."""

import csv
from dataclasses import dataclass
from io import StringIO

from pydantic import ValidationError

from cryptorisk.quant.portfolio import Transaction

MAX_BYTES = 512 * 1024
MAX_ROWS = 1000
MAX_FIELD = 128
COLUMNS = tuple(Transaction.model_fields)
REQUIRED = frozenset(
    name for name, field in Transaction.model_fields.items() if field.is_required()
)
NUMERIC = {"quantity", "price", "fee", "ratio"}


@dataclass(frozen=True)
class Preview:
    rows: tuple[Transaction, ...]
    errors: tuple[str, ...]


def preview(raw: bytes, existing: tuple[Transaction, ...] = ()) -> Preview:
    if len(raw) > MAX_BYTES:
        return Preview((), ("File exceeds 512 KiB.",))
    rows = []
    errors = []
    seen = {row.id: row for row in existing}
    try:
        content = raw.decode("utf-8-sig", errors="strict")
        if "\x00" in content:
            return Preview((), ("CSV contains a NUL character.",))
        reader = csv.reader(StringIO(content, newline=""), strict=True)
        header = next(reader, [])
        if not REQUIRED <= set(header) <= set(COLUMNS) or len(set(header)) != len(header):
            return Preview((), ("Unexpected, missing or duplicate CSV columns.",))
        for index, fields in enumerate(reader, start=2):
            if index > MAX_ROWS + 1:
                errors.append("File exceeds 1,000 data rows.")
                break
            if len(fields) != len(header) or any(
                len(value) > MAX_FIELD or any(ord(c) < 32 for c in value) for value in fields
            ):
                errors.append(f"Row {index}: invalid field count, controls or field length.")
                continue
            data = {
                key: value.strip()
                for key, value in zip(header, fields, strict=True)
                if value.strip()
            }
            try:
                row = Transaction.model_validate(data)
                if row.id in seen:
                    kind = "duplicate" if seen[row.id] == row else "conflicting"
                    errors.append(f"Row {index}: {kind} transaction ID.")
                else:
                    seen[row.id] = row
                    rows.append(row)
            except ValidationError as exc:
                fields = ", ".join(
                    str(error["loc"][0]) if error["loc"] else "transaction fields"
                    for error in exc.errors(include_input=False)
                )
                errors.append(f"Row {index}: invalid {fields}.")
    except (UnicodeDecodeError, csv.Error):
        return Preview((), ("Invalid UTF-8 or malformed CSV.",))
    return Preview(tuple(rows), tuple(errors))


def export(rows: tuple[Transaction, ...]) -> str:
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=COLUMNS)
    writer.writeheader()
    for row in rows:
        record = row.model_dump(mode="json")
        for field, value in record.items():
            if (
                field not in NUMERIC
                and isinstance(value, str)
                and value.lstrip().startswith(("=", "+", "-", "@"))
            ):
                record[field] = "'" + value
        writer.writerow(record)
    return output.getvalue()


SAMPLE = (
    "id,timestamp,kind,account,asset,quantity,currency,price,fee_asset,fee\n"
    "001,2026-01-05T00:00:00Z,deposit,synthetic,USD,1000,,,,\n"
    "002,2026-01-05T00:00:00Z,buy,synthetic,bitcoin,1,USD,100,USD,2\n"
    "003,2026-01-06T00:00:00Z,buy,synthetic,bitcoin,1,USD,110,,\n"
    "004,2026-01-07T00:00:00Z,sell,synthetic,bitcoin,1,USD,130,USD,3\n"
)
