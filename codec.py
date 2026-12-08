"""Plain-dict JSON serialization and deserialization for Shop traces (no typed schemas)."""

from datetime import timezone
import json
from pathlib import Path

from twin.sim import Shop


def tz_name(tz) -> str:
    if tz is None or tz == timezone.utc:
        return "UTC"
    key = getattr(tz, "key", None)
    return key if isinstance(key, str) else str(tz)


def shop_to_dict(shop: Shop, *, name: str | None = None) -> dict:
    payload: dict = {
        "version": 1,
        "tz": tz_name(shop.tz),
        "t0": int(shop.t0),
        "t1": int(shop.t),
        "initial": {k: int(v) for k, v in sorted(shop.initial.items())},
        "final": {k: int(v) for k, v in sorted(shop.inventory.items())},
        "active": {
            worker: {"action": str(act), "slot": str(slot), "rem_sec": int(rem)}
            for worker, (act, slot, rem) in sorted(shop.active.items())
        },
        "timeline": [
            {
                "t0": int(entry["t0"]),
                "t1": int(entry["t1"]),
                "cause": str(entry["cause"]),
                "delta": {k: int(v) for k, v in sorted(entry["delta"].items())},
            }
            for entry in shop.timeline
        ],
    }
    if name is not None:
        payload["name"] = str(name)
    return payload


def _as_dict(shop_or_dict: Shop | dict, *, name: str | None = None) -> dict:
    if isinstance(shop_or_dict, Shop):
        return shop_to_dict(shop_or_dict, name=name)
    if name is not None and "name" not in shop_or_dict:
        return {**shop_or_dict, "name": str(name)}
    return shop_or_dict


def dumps_trace(shop_or_dict: Shop | dict, *, name: str | None = None, indent: int | None = None) -> str:
    return json.dumps(_as_dict(shop_or_dict, name=name), indent=indent)


def loads_trace(raw: str | bytes) -> dict:
    data = json.loads(raw)
    if not isinstance(data, dict) or "timeline" not in data or "initial" not in data:
        raise ValueError("Expected plain-dict trace with 'initial' and 'timeline' keys")
    return data


def dump_trace(shop_or_dict: Shop | dict, path: str | Path, *, name: str | None = None, indent: int | None = None):
    Path(path).write_text(dumps_trace(shop_or_dict, name=name, indent=indent), encoding="utf-8")


def load_trace(path: str | Path) -> dict:
    return loads_trace(Path(path).read_text(encoding="utf-8"))


def replay_balance(trace: dict) -> dict[str, int]:
    """Fold initial state + raw timeline deltas into end-of-trace slot balances."""
    balance = {k: int(v) for k, v in trace.get("initial", {}).items()}
    for entry in trace.get("timeline", ()):
        for slot, dv in entry["delta"].items():
            balance[slot] = balance.get(slot, 0) + int(dv)
    return dict(sorted(balance.items()))
