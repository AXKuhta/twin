"""Unix-epoch discrete-event shop simulator with intrinsic state-vector timeline."""

from dataclasses import dataclass
from datetime import timezone, tzinfo
from fnmatch import fnmatchcase
import numpy as np

from twin.schedule import (
    FilteredTrigger,
    Trigger,
    is_holiday,
    parse_iso_duration,
    parse_iso_trigger,
    resolve_holidays,
    resolve_tz,
)


@dataclass
class Order:
    sku: str
    qty: int
    due_t: int


class ActionBuilder:
    def __init__(self, shop, name: str):
        if ":" in name:
            raise ValueError(f"Action name must not contain ':': {name!r}")
        self.shop = shop
        self.name = name
        self.cost_entries: dict[str, int] = {}
        self.sec_slot: str | None = None
        self.total_seconds: int = 0
        self.total_time_units: int = 0
        self.good_slots: tuple[str, ...] = ()
        self.bad_slots: tuple[str, ...] = ()
        self.passed: int = 1
        self.failed: int = 0
        self.deterministic_yields: dict[str, int] = {}

    @property
    def duration_sec(self) -> int:
        if self.total_time_units == 0:
            return 0
        return int(round(self.total_seconds / self.total_time_units))

    @property
    def defect_p(self) -> float:
        total = self.passed + self.failed
        return (self.failed / total) if total > 0 else 0.0

    def _estimate_implicit_sec(self, slot: str) -> int:
        n_parts = sum(v for k, v in self.cost_entries.items() if k.startswith("part:"))
        n_boards = sum(v for k, v in self.cost_entries.items() if k.startswith("board:"))
        if slot == "sec:smt":
            assert n_parts > 0, f"{self.name}: implicit 'sec:smt' requires 'part:*' costs"
            return 12 * n_parts
        if slot == "sec:tht":
            assert n_parts > 0 or n_boards > 0, f"{self.name}: implicit 'sec:tht' requires 'part:*' or 'board:*' costs"
            return (24 + 21 * n_parts) if n_parts > 0 else (120 * n_boards)
        if slot == "sec:test":
            assert n_boards > 0, f"{self.name}: implicit 'sec:test' requires 'board:*' costs"
            return 120 * n_boards
        if slot == "sec:pack":
            assert n_boards > 0, f"{self.name}: implicit 'sec:pack' requires 'board:*' costs"
            return 30 * n_boards
        raise AssertionError(f"No implicit cost rule for slot {slot!r}")

    def costs(self, qty_or_slot, slot: str | None = None):
        if slot is None:
            slot = str(qty_or_slot)
            val = self._estimate_implicit_sec(slot)
        else:
            val = int(qty_or_slot)
        if ":" not in slot:
            raise ValueError(f"Slot must use ':' notation: {slot!r}")
        if slot.startswith("sec:"):
            self.sec_slot = slot
            self.total_seconds = val
            self.total_time_units = 1
            self.shop.stations.add(slot)
        else:
            self.cost_entries[slot] = self.cost_entries.get(slot, 0) + val
        return self

    def yields(self, qty=None, slot=None, *, good=None, bad=None, passed=None, failed=None):
        if bad is None and passed is None and failed is None:
            self.deterministic_yields[slot] = self.deterministic_yields.get(slot, 0) + int(qty)
            return self
        self.good_slots = (good,) if isinstance(good, str) else tuple(good)
        self.bad_slots = (bad,) if isinstance(bad, str) else tuple(bad)
        self.passed = int(passed)
        self.failed = int(failed)
        return self


class TimetableBuilder:
    def __init__(self, shop, expr, *, mode: str = "inflow"):
        self.shop = shop
        self._mode: str = mode
        self._base: Trigger = parse_iso_trigger(expr, shop.tz, filter_mode=False)
        self._date_preds: list = []
        self._excl_triggers: list[Trigger] = []
        self._committed: bool = False

    def _ensure_not_committed(self, method: str):
        if self._committed:
            verb = "add" if self._mode == "inflow" else "zero"
            raise ValueError(f"Call .{method}(...) before .{verb}(...)")

    def sans_holidays(self, cal=None, *, subdiv: str | None = None):
        self._ensure_not_committed("sans_holidays")
        resolved = resolve_holidays(cal, subdiv=subdiv) if cal is not None else self.shop.holidays
        if resolved is None:
            raise ValueError(
                "No holiday calendar configured: pass a country code to Shop(holidays='US') or .sans_holidays('US')"
            )
        self._date_preds.append(lambda d, c=resolved: is_holiday(c, d))
        return self

    def sans_weekends(self):
        self._ensure_not_committed("sans_weekends")
        self._date_preds.append(lambda d: d.isoweekday() >= 6)
        return self

    def sans(self, expr):
        self._ensure_not_committed("sans")
        self._excl_triggers.append(parse_iso_trigger(expr, self._base.tz, filter_mode=True))
        return self

    def _build_trigger(self) -> Trigger:
        if not self._date_preds and not self._excl_triggers:
            return self._base
        return FilteredTrigger(self._base, tuple(self._date_preds), tuple(self._excl_triggers))

    def add(self, qty, slot: str):
        if self._mode != "inflow":
            raise ValueError("Call .add(...) on .inflow(...), not .expire(...)")
        if ":" not in slot:
            raise ValueError(f"Slot must use ':' notation: {slot!r}")
        trig = self._build_trigger()
        self._committed = True
        if slot.startswith("sec:"):
            parts = slot.split(":")
            if len(parts) != 3 or not parts[1] or not parts[2]:
                raise ValueError(
                    f"Worker capacity slot must name a worker ('sec:<station>:<worker>'), got: {slot!r}"
                )
            if isinstance(qty, str):
                dur = parse_iso_duration(qty)
                if dur.fixed_seconds is None:
                    raise ValueError(f"Shift duration cannot use calendar years/months: {qty!r}")
                amount = dur.fixed_seconds
            else:
                amount = int(qty)
            if amount <= 0:
                raise ValueError(f"Shift duration must be positive: {amount}")
            self.shop.stations.add(slot)
        else:
            amount = int(qty)
            if amount <= 0:
                raise ValueError(f"Quantity must be positive: {amount}")
        next_t = trig.next(self.shop.t - 1)
        self.shop._inflow_rules.append([trig, slot, amount, next_t])
        return self

    def zero(self, *patterns: str):
        if self._mode != "expire":
            raise ValueError("Call .zero(...) on .expire(...), not .inflow(...)")
        if not patterns:
            raise ValueError("zero() requires at least one slot pattern")
        trig = self._build_trigger()
        self._committed = True
        for pattern in patterns:
            if not isinstance(pattern, str) or not pattern or (
                ":" not in pattern and not any(ch in pattern for ch in "*?[")
            ):
                raise ValueError(f"Expiry pattern must use ':' notation or wildcards: {pattern!r}")
            next_t = trig.next(self.shop.t - 1)
            self.shop._expire_rules.append([trig, pattern, next_t])
        return self


class Shop:
    def __init__(self, policy: str = "pull", seed: int = 0, *, tz: str | tzinfo = timezone.utc, holidays=None):
        self.policy = policy
        self.rng = np.random.default_rng(seed)
        self.tz: tzinfo = resolve_tz(tz)
        self.holidays = resolve_holidays(holidays)
        self.action_names: list[str] = []
        self._actions: dict[str, ActionBuilder] = {}
        self.stations: set[str] = set()
        self._inflow_rules: list[list] = []                     # [trigger, slot, qty, next_t]
        self._expire_rules: list[list] = []                     # [trigger, pattern, next_t]
        self.orders: list[Order] = []

        self.t0: int = 0
        self.t: int = 0
        self.initial: dict[str, int] = {}
        self.inventory: dict[str, int] = {}
        self.active: dict[str, list] = {}                       # worker -> [action, slot, rem_sec]
        self.timeline: list[dict] = []                          # un-coalesced {"t0", "t1", "cause", "delta"}

    def action(self, name: str) -> ActionBuilder:
        if name not in self._actions:
            self.action_names.append(name)
            self._actions[name] = ActionBuilder(self, name)
        return self._actions[name]

    def inflow(self, expr) -> TimetableBuilder:
        return TimetableBuilder(self, expr, mode="inflow")

    def expire(self, expr) -> TimetableBuilder:
        return TimetableBuilder(self, expr, mode="expire")

    def reset(self, t0: int = 0, initial: dict[str, int] | None = None):
        self.t0 = int(t0)
        self.t = self.t0
        self.initial = {k: int(v) for k, v in (initial or {}).items()}
        self.inventory = dict(self.initial)
        self.active = {}
        self.timeline = []
        for rule in self._inflow_rules:
            rule[3] = rule[0].next(self.t - 1)
        for rule in self._expire_rules:
            rule[2] = rule[0].next(self.t - 1)
        return self

    def augment(self, action_name: str, *, passed: int = 0, failed: int = 0, seconds: int | None = None):
        ab = self._actions[action_name]
        ab.passed += int(passed)
        ab.failed += int(failed)
        units = int(passed) + int(failed)
        if seconds is not None and units > 0 and ab.sec_slot is not None:
            ab.total_seconds += int(seconds)
            ab.total_time_units += units
        return self

    def policy_rank(self) -> list[str]:
        stage_priority = {"pack": 0, "test": 1, "rework": 2, "tht": 3, "smt": 4}

        def stage_of(name: str) -> int:
            return stage_priority.get(name.split("_", 1)[0], 5)

        def sku_of(name: str) -> str:
            parts = name.split("_", 1)
            return parts[1] if len(parts) > 1 else ""

        if self.policy == "spt":
            return sorted(
                self.action_names,
                key=lambda n: (stage_of(n), self._actions[n].duration_sec, self.action_names.index(n)),
            )
        if self.policy == "edd" and self.orders:
            due_by_sku: dict[str, int] = {}
            for o in self.orders:
                if o.qty > 0:
                    due_by_sku[o.sku] = min(due_by_sku.get(o.sku, 10**18), o.due_t)
            return sorted(
                self.action_names,
                key=lambda n: (due_by_sku.get(sku_of(n), 10**18), stage_of(n), self.action_names.index(n)),
            )
        return sorted(self.action_names, key=lambda n: (stage_of(n), self.action_names.index(n)))

    @staticmethod
    def _matches_station(worker_slot: str, req_slot: str | None) -> bool:
        if req_slot is None:
            return False
        return worker_slot.startswith(req_slot + ":")

    @staticmethod
    def _worker_id(worker_slot: str) -> str:
        return worker_slot.split(":", 2)[2]

    @staticmethod
    def _is_worker_sec_slot(slot: str) -> bool:
        return slot.startswith("sec:") and slot.count(":") == 2

    def _active_sec_slots(self) -> set[str]:
        return {s for s, v in self.inventory.items() if v > 0 and self._is_worker_sec_slot(s)}

    def _next_rule_boundary(self) -> int | None:
        boundaries: list[int] = []
        for _, _, next_t in self._expire_rules:
            if next_t is not None and next_t > self.t:
                boundaries.append(next_t)
        for _, _, _, next_t in self._inflow_rules:
            if next_t is not None and next_t > self.t:
                boundaries.append(next_t)
        return min(boundaries) if boundaries else None

    def _record(self, t0: int, t1: int, cause: str, delta: dict[str, int]):
        nz = {slot: int(val) for slot, val in delta.items() if val}
        if nz:
            self.timeline.append({"t0": int(t0), "t1": int(t1), "cause": cause, "delta": nz})

    def _burn_worker_sec(self, worker: str, dt: int) -> dict[int, dict[str, int]]:
        by_burned: dict[int, dict[str, int]] = {}
        for slot in sorted(self.inventory.keys()):
            val = self.inventory[slot]
            if val > 0 and self._is_worker_sec_slot(slot) and self._worker_id(slot) == worker:
                burned = min(val, dt)
                self.inventory[slot] = val - burned
                if burned > 0:
                    by_burned.setdefault(burned, {})[slot] = -burned
        return by_burned

    def _can_afford(self, ab: ActionBuilder) -> bool:
        return all(self.inventory.get(slot, 0) >= cost for slot, cost in ab.cost_entries.items())

    def _consume(self, ab: ActionBuilder) -> dict[str, int]:
        delta: dict[str, int] = {}
        for slot, cost in ab.cost_entries.items():
            if cost:
                self.inventory[slot] -= cost
                delta[slot] = -cost
        return delta

    def _complete(self, action_name: str) -> dict[str, int]:
        ab = self._actions[action_name]
        delta: dict[str, int] = {}
        for slot, qty in ab.deterministic_yields.items():
            self.inventory[slot] = self.inventory.get(slot, 0) + qty
            delta[slot] = delta.get(slot, 0) + qty
        if ab.good_slots or ab.bad_slots:
            is_bad = bool(self.rng.binomial(1, ab.defect_p))
            target_slots = ab.bad_slots if is_bad else ab.good_slots
            for slot in target_slots:
                self.inventory[slot] = self.inventory.get(slot, 0) + 1
                delta[slot] = delta.get(slot, 0) + 1
        return delta

    def step(self, until: int | None = None) -> int:
        # 1. Fire any expiries due at self.t (before inflows at the same timestamp)
        for rule in self._expire_rules:
            while rule[2] is not None and rule[2] <= self.t:
                pattern = rule[1]
                expired: dict[str, int] = {}
                for slot in sorted(self.inventory.keys()):
                    val = self.inventory[slot]
                    if val > 0 and fnmatchcase(slot, pattern):
                        self.inventory[slot] = 0
                        expired[slot] = -val
                if expired:
                    self._record(self.t, self.t, "expire", expired)
                rule[2] = rule[0].next(rule[2])

        # 2. Fire any inflows due at self.t (both stock and sec:<station>:<worker>)
        for rule in self._inflow_rules:
            while rule[3] is not None and rule[3] <= self.t:
                slot, qty = rule[1], rule[2]
                self.inventory[slot] = self.inventory.get(slot, 0) + qty
                self._record(self.t, self.t, "inflow", {slot: qty})
                rule[3] = rule[0].next(rule[3])

        # 3. Dispatch highest-ranked affordable actions onto active idle workers
        active_slots = self._active_sec_slots()
        for name in self.policy_rank():
            ab = self._actions[name]
            for slot in sorted(active_slots):
                worker = self._worker_id(slot)
                if worker not in self.active and self._matches_station(slot, ab.sec_slot) and self._can_afford(ab):
                    consumed = self._consume(ab)
                    if consumed:
                        self._record(self.t, self.t, name, consumed)
                    self.active[worker] = [name, slot, ab.duration_sec]

        # 4. Find next event timestamp
        candidates = []
        t_boundary = self._next_rule_boundary()
        if t_boundary is not None:
            candidates.append(t_boundary)
        if until is not None and until > self.t:
            candidates.append(int(until))
        for _, slot, rem_sec in self.active.values():
            avail = self.inventory.get(slot, 0)
            if avail > 0:
                candidates.append(self.t + min(rem_sec, avail))

        if not candidates:
            return self.t

        t_prev = self.t
        t_next = min(candidates)
        dt = t_next - t_prev

        # 5. Burn dt seconds on active workers and complete finished jobs
        for worker in list(self.active.keys()):
            act_name, slot, _ = self.active[worker]
            if slot in active_slots:
                if dt > 0:
                    burned_by_dur = self._burn_worker_sec(worker, dt)
                    for burned, delta in sorted(burned_by_dur.items()):
                        self._record(t_prev, t_prev + burned, act_name, delta)
                self.active[worker][2] -= dt
                if self.active[worker][2] <= 0:
                    self.active.pop(worker)
                    yielded = self._complete(act_name)
                    if yielded:
                        self._record(t_next, t_next, act_name, yielded)

        self.t = t_next
        return self.t

    def run_until(self, t_end: int):
        t_end = int(t_end)
        while self.t < t_end:
            prev_t = self.t
            self.step(until=t_end)
            if self.t == prev_t:
                break
        return self
