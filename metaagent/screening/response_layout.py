"""Decode explicit model choices without judging source evidence or scores."""
from dataclasses import dataclass, replace
import re
from typing import Any


_TIER_ENCODINGS = {
    "s": "S", "p": "P", "u": "U",
    "retain_supported": "S", "retain_uncertain": "P", "exclude": "U",
}
_ID_FIELDS = ("paper_id", "record_id", "id", "PMID", "pmid")
_COLLECTIONS = ("papers", "records", "results", "decisions")


class ScreeningJSONObject(dict):
    """Keep model-emitted key pairs that ordinary JSON decoding overwrites."""

    def __init__(self, pairs):
        super().__init__(pairs)
        self.json_pairs = pairs


def _pairs(value):
    return getattr(value, "json_pairs", list(value.items()))


def _root_records(data):
    groups, current = [], []
    for key, value in _pairs(data):
        if key in _COLLECTIONS:
            continue
        # A repeated record identifier following a decision starts another
        # explicit record, as in the observed A3/decision, A4/decision stream.
        if key in _ID_FIELDS and any(k == key for k, _ in current) and any(k in ("decision", "tier") for k, _ in current):
            groups.append(ScreeningJSONObject(current))
            current = []
        current.append((key, value))
    if any(k in _ID_FIELDS for k, _ in current):
        groups.append(ScreeningJSONObject(current))
    return groups


class ConflictingScreeningChoices(ValueError):
    """One record has more than one distinct explicit class."""


@dataclass(frozen=True)
class ExplicitScreeningChoice:
    tier: str
    payload: dict[str, Any]
    model_choice: str
    location: str
    flags: tuple[str, ...] = ()


def _tier(value: Any) -> str | None:
    return _TIER_ENCODINGS.get(value.strip().casefold()) if isinstance(value, str) else None


def decode_explicit_choice(item: Any) -> ExplicitScreeningChoice:
    """Accept nested, sibling or flat tier fields; reject conflicting classes."""
    if not isinstance(item, dict):
        raise ValueError("Screening response must be an object")
    decisions = [value for key, value in _pairs(item) if key == "decision" and isinstance(value, dict)]
    nested = bool(decisions)
    candidates = []
    for source in decisions or [item]:
        for key, value in _pairs(source):
            if key == "tier" and _tier(value):
                candidates.append(("decision" if nested else "flat", value, _tier(value), source))
    if nested:
        for key, value in _pairs(item):
            if key == "tier" and _tier(value):
                candidates.append(("item", value, _tier(value), decisions[0]))
    # Some otherwise valid answers put the literal final label at the end of
    # their justification. Read that label without inferring it from evidence.
    # Conflicting prose labels must not silently override a structured label.
    embedded = []
    for source in decisions or [item]:
        for key, value in _pairs(source):
            if key != "overall_justification" or not isinstance(value, str):
                continue
            labels = re.findall(r"\bTier:\s*([SPU])\b", value)
            # These are literal class declarations, not interpretations of
            # phrases such as "needs full text" or an uncertain score.
            retain = r"(?:^|[.!?]\s+)Retain as (?:([SP])|unresolved\s+\((P)\))"
            for match in re.finditer(retain + r"(?=[.!?]|\s*$)", value):
                labels.append(match[1] or match[2])
            labels.extend(re.findall(r"\bDecision:\s*([SPU])\b", value))
            labels.extend(re.findall(r"\bTier\s+([SPU])\s+due to\b", value))
            terminal = re.search(r"(?:^|\s)Tier:\s*([SPU])[.]?\s*$", value)
            retained = re.search(retain + r"[.]?\s*$", value)
            decided = re.search(r"(?:^|[.!?]\s+)Decision:\s*([SPU])[.]?\s*$", value)
            explained = re.search(r"(?:^|[.!?]\s+)Tier\s+([SPU])\s+due to\b[^.!?]*[.]?\s*$", value)
            final = (terminal[1] if terminal else (retained[1] or retained[2]) if retained else
                     decided[1] if decided else explained[1] if explained else None)
            if final:
                if set(labels) != {final}:
                    raise ConflictingScreeningChoices("Conflicting explicit prose screening tiers")
                embedded.append(("decision.overall_justification" if nested else "overall_justification",
                                 final, final, source))
    candidates.extend(embedded)
    if not candidates:
        raise ValueError("No explicit valid screening tier")
    if len({value for _, _, value, _ in candidates}) != 1:
        raise ConflictingScreeningChoices("Conflicting explicit screening tiers")
    location, original, normalized, source = candidates[0]
    payload = dict(source)
    payload["tier"] = normalized
    keys = [key for key, _ in _pairs(source)]
    flags = ("duplicate_json_fields",) if len(keys) != len(set(keys)) else ()
    if embedded and location.endswith("overall_justification"):
        flags = (*flags, "tier_embedded_in_reason")
    return ExplicitScreeningChoice(normalized, payload, original, location, flags)


def decode_batch_choices(data: Any, expected_ids: list[str]) -> dict[str, ExplicitScreeningChoice]:
    """Keep identifiable choices; missing or conflicting IDs require recovery."""
    if not isinstance(data, dict):
        raise ValueError("Batch response must be an object")
    expected = set(expected_ids)
    items = []
    collection_present = False
    for key, value in _pairs(data):
        if key not in _COLLECTIONS:
            continue
        collection_present = True
        if isinstance(value, list):
            items.extend(value)
        elif isinstance(value, dict):
            items.extend(ScreeningJSONObject([*_pairs(row), ("paper_id", alias)]) for alias, row in _pairs(value) if isinstance(row, dict))
    root_items = [row for row in _root_records(data) if any(str(value) in expected for key, value in _pairs(row) if key in _ID_FIELDS)]
    if not collection_present and not root_items:
        raise ValueError("Batch response must contain a papers array")
    items.extend(root_items)
    root_objects = {id(row) for row in root_items}
    expanded = []
    merged_objects = set()
    for item in items:
        segments = _root_records(item) if isinstance(item, dict) else []
        if len(segments) > 1:
            expanded.extend(segments)
            merged_objects.update(id(row) for row in segments)
        else:
            expanded.append(item)
    items = expanded
    choices: dict[str, ExplicitScreeningChoice] = {}
    conflicting = set()
    extra_ids = False
    for item in items:
        if not isinstance(item, dict):
            continue
        identities = {str(value) for key, value in _pairs(item) if key in _ID_FIELDS and value}
        matches = identities & expected
        if len(matches) > 1:
            continue  # This item cannot be assigned to a unique supplied record.
        if not matches:
            extra_ids = True
            continue
        identity = next(iter(matches))
        try:
            choice = decode_explicit_choice(item)
            if id(item) in root_objects:
                choice = replace(choice, flags=(*choice.flags, "top_level_record"))
            if id(item) in merged_objects:
                choice = replace(choice, flags=(*choice.flags, "merged_record_objects"))
            if identities - expected:
                choice = replace(choice, flags=(*choice.flags, "unrecognized_alternate_identifier"))
        except ConflictingScreeningChoices:
            conflicting.add(identity)
            choices.pop(identity, None)
            continue
        except ValueError:
            continue
        if identity in conflicting:
            continue
        previous = choices.get(identity)
        if previous is not None:
            if previous.tier != choice.tier:
                conflicting.add(identity)
                choices.pop(identity)
            else:
                choices[identity] = replace(previous, flags=(*previous.flags, "duplicate_same_class"))
        else:
            choices[identity] = choice
    if extra_ids:
        choices = {key: replace(value, flags=(*value.flags, "unrequested_ids_ignored")) for key, value in choices.items()}
    return choices
