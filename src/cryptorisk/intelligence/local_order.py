"""Optional loopback ordering of approved explanations. Free-form output is discarded."""

import json
import re
from dataclasses import replace
from time import monotonic

import httpx

from cryptorisk.intelligence.briefing import SECTIONS

LIMIT = 16_384


def reorder(report, propose):
    """Allow only a complete permutation of existing explanation identifiers."""
    if report.private_anchor is not None:
        return report
    index = SECTIONS.index("Possible explanations")
    title, claims = report.sections[index]
    if not 2 <= len(claims) <= 12 or any(claim.inputs for claim in claims):
        return report
    expected = tuple(range(len(claims)))
    try:
        result = propose(expected)
        if (
            not isinstance(result, list)
            or len(result) != len(expected)
            or any(type(item) is not int for item in result)
            or tuple(sorted(result)) != expected
        ):
            return report
    except (ValueError, OSError, httpx.HTTPError, TypeError, KeyError):
        return report
    sections = list(report.sections)
    sections[index] = title, tuple(claims[i] for i in result)
    return replace(report, sections=tuple(sections))


def ollama_order(model, choices):
    """Talk only to an explicitly configured local runtime. Send identifiers only."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}", model):
        raise ValueError("Invalid local model identifier")
    prompt = f"Return a JSON array containing each of these integer identifiers once: {choices}."
    bound = monotonic() + 5
    with httpx.Client(trust_env=False, follow_redirects=False, timeout=2) as client:
        with client.stream(
            "POST",
            "http://127.0.0.1:11434/api/generate",
            json={
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": {"num_predict": 48},
            },
        ) as response:
            response.raise_for_status()
            body = bytearray()
            for chunk in response.iter_bytes(2048):
                body.extend(chunk)
                if len(body) > LIMIT or monotonic() > bound:
                    raise ValueError("Optional inference exceeded its budget")
    return json.loads(json.loads(body)["response"])
