from typing import Any


def normalize(value: Any) -> Any:
    """Lists of records with an `id` become dicts keyed by it, so rows diff by identity."""

    if isinstance(value, dict):
        return {k: normalize(v) for k, v in value.items()}

    if isinstance(value, list) and value and all(isinstance(v, dict) and "id" in v for v in value):
        return {str(v["id"]): normalize(v) for v in value}

    return value


def diff_state(before: Any, after: Any, path: str = "") -> list[dict[str, Any]]:
    """Changes between two state snapshots as added/removed/changed entries."""

    before, after = normalize(before), normalize(after)

    # An empty table has no records to key by, so compare it as an empty dict.
    if before == [] and isinstance(after, dict):
        before = {}
    elif after == [] and isinstance(before, dict):
        after = {}

    if isinstance(before, dict) and isinstance(after, dict):
        changes = []

        for key in sorted(before.keys() | after.keys(), key=str):
            child = f"{path}.{key}" if path else str(key)

            if key not in before:
                changes.append({"path": child, "op": "added", "after": after[key]})
            elif key not in after:
                changes.append({"path": child, "op": "removed", "before": before[key]})
            else:
                changes.extend(diff_state(before[key], after[key], child))

        return changes

    if before != after:
        return [{"path": path, "op": "changed", "before": before, "after": after}]

    return []
