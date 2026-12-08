"""Full wildcarded ISO 8601 timetable triggers, durations, and holiday helpers."""

from bisect import bisect_left, bisect_right
import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone, tzinfo
import re
from zoneinfo import ZoneInfo
import holidays as holidays_pkg

_WILDCARD_CHARS = frozenset("*?X")
_MAX_FILTER_HOPS = 4000
_MAX_FILTER_YEARS = 100

_DUR_RE = re.compile(
    r"^[Pp](?:(?P<Y>\d+)[Yy])?(?:(?P<Mo>\d+)[Mm])?(?:(?P<W>\d+)[Ww])?(?:(?P<D>\d+)[Dd])?"
    r"(?:[Tt](?:(?P<H>\d+)[Hh])?(?:(?P<Mi>\d+)[Mm])?(?:(?P<S>\d+)[Ss])?)?$"
)


def resolve_tz(tz: str | tzinfo | None) -> tzinfo:
    if tz is None:
        return timezone.utc
    if isinstance(tz, tzinfo):
        return tz
    s = tz.strip()
    if s.upper() in ("UTC", "Z"):
        return timezone.utc
    m = re.fullmatch(r"([+-])(\d{2})(?::?(\d{2}))?", s)
    if m:
        sign = 1 if m.group(1) == "+" else -1
        oh, om = int(m.group(2)), int(m.group(3) or 0)
        if oh > 23 or om > 59:
            raise ValueError(f"Invalid UTC offset: {tz!r}")
        return timezone(timedelta(minutes=sign * (oh * 60 + om)))
    return ZoneInfo(s)


def resolve_holidays(cal, *, subdiv: str | None = None):
    if cal is None:
        return None
    if isinstance(cal, str):
        country = cal.strip()
        if subdiv is None and "-" in country:
            country, subdiv = country.split("-", 1)
        return holidays_pkg.country_holidays(country, subdiv=subdiv)
    if isinstance(cal, tuple) and len(cal) == 2 and all(isinstance(x, str) for x in cal):
        return holidays_pkg.country_holidays(cal[0], subdiv=cal[1])
    if callable(cal) or hasattr(cal, "__contains__"):
        return cal
    raise TypeError(f"Unsupported holidays specifier: {cal!r}")


def is_holiday(cal, d: date) -> bool:
    return bool(cal(d)) if callable(cal) else (d in cal)



def _is_all_wildcards(tok: str) -> bool:
    return bool(tok) and all(ch in _WILDCARD_CHARS for ch in tok)


class _FieldMatcher:
    """Sorted integer matcher for a concrete value, wildcard (*, ?, X), or fixed-width digit mask."""

    def __init__(self, lo: int, hi: int, *, values: tuple[int, ...] | None = None):
        self.lo = lo
        self.hi = hi
        self.values = values  # None => full [lo, hi]
        self._set = frozenset(values) if values is not None else None
        if values is not None and not values:
            raise ValueError(f"Empty field match within [{lo}, {hi}]")

    @property
    def is_full(self) -> bool:
        return self.values is None or len(self.values) == (self.hi - self.lo + 1)

    def contains(self, v: int) -> bool:
        if v < self.lo or v > self.hi:
            return False
        return True if self.values is None else (v in self._set)

    def ge(self, v: int, *, max_hi: int | None = None) -> int | None:
        hi = self.hi if max_hi is None else min(self.hi, max_hi)
        if v > hi:
            return None
        if self.values is None:
            return max(v, self.lo) if self.lo <= hi else None
        idx = bisect_left(self.values, v)
        return self.values[idx] if idx < len(self.values) and self.values[idx] <= hi else None

    def le(self, v: int, *, max_hi: int | None = None) -> int | None:
        bound = min(v, self.hi if max_hi is None else min(self.hi, max_hi))
        if bound < self.lo:
            return None
        if self.values is None:
            return bound
        idx = bisect_right(self.values, bound) - 1
        return self.values[idx] if idx >= 0 else None


def _parse_field(expr: str, lo: int, hi: int, width: int) -> _FieldMatcher:
    expr = expr.strip()
    if not expr:
        raise ValueError("Empty ISO 8601 field")
    if _is_all_wildcards(expr):
        return _FieldMatcher(lo, hi)
    if expr.isdigit():
        v = int(expr)
        if v < lo or v > hi:
            raise ValueError(f"Value {v} out of [{lo}, {hi}] in {expr!r}")
        return _FieldMatcher(lo, hi, values=(v,))
    if len(expr) == width and all(ch.isdigit() or ch in _WILDCARD_CHARS for ch in expr):
        rx = re.compile("^" + "".join(r"\d" if ch in _WILDCARD_CHARS else ch for ch in expr) + "$")
        vals = tuple(v for v in range(lo, hi + 1) if rx.match(f"{v:0{width}d}"))
        if not vals:
            raise ValueError(f"Wildcard {expr!r} matches nothing in [{lo}, {hi}]")
        return _FieldMatcher(lo, hi, values=vals)
    raise ValueError(f"Invalid ISO 8601 field {expr!r}")

@dataclass(frozen=True)
class IsoDuration:
    years: int = 0
    months: int = 0
    weeks: int = 0
    days: int = 0
    hours: int = 0
    minutes: int = 0
    seconds: int = 0

    @property
    def fixed_seconds(self) -> int | None:
        if self.years or self.months:
            return None
        return (self.weeks * 7 + self.days) * 86400 + self.hours * 3600 + self.minutes * 60 + self.seconds

    @property
    def is_zero(self) -> bool:
        return not any((self.years, self.months, self.weeks, self.days, self.hours, self.minutes, self.seconds))

    def add_to(self, dt: datetime, k: int = 1) -> datetime:
        if self.years or self.months:
            total_m = (dt.year * 12 + (dt.month - 1)) + k * (self.years * 12 + self.months)
            y, m0 = divmod(total_m, 12)
            if y < 1 or y > 9999:
                raise OverflowError("Year out of range")
            d = min(dt.day, calendar.monthrange(y, m0 + 1)[1])
            dt = dt.replace(year=y, month=m0 + 1, day=d)
        if self.weeks or self.days:
            nd = dt.date() + timedelta(days=k * (self.weeks * 7 + self.days))
            dt = datetime(nd.year, nd.month, nd.day, dt.hour, dt.minute, dt.second, tzinfo=dt.tzinfo)
        sec_delta = k * (self.hours * 3600 + self.minutes * 60 + self.seconds)
        if sec_delta:
            dt = datetime.fromtimestamp(int(dt.timestamp()) + sec_delta, tz=dt.tzinfo)
        return dt


def parse_iso_duration(s: str) -> IsoDuration:
    s = s.strip()
    m = _DUR_RE.fullmatch(s)
    if not m or s.upper() in ("P", "PT"):
        raise ValueError(f"Invalid ISO 8601 duration: {s!r}")
    dur = IsoDuration(
        years=int(m.group("Y") or 0),
        months=int(m.group("Mo") or 0),
        weeks=int(m.group("W") or 0),
        days=int(m.group("D") or 0),
        hours=int(m.group("H") or 0),
        minutes=int(m.group("Mi") or 0),
        seconds=int(m.group("S") or 0),
    )
    if dur.is_zero:
        raise ValueError(f"ISO 8601 duration must be positive: {s!r}")
    return dur


def _step_coords(
    matchers: tuple[_FieldMatcher, ...],
    cur: tuple[int, ...],
    hi_fn,
    forward: bool,
) -> tuple[int, ...] | None:
    """Lexicographic jump to smallest valid tuple >= cur (forward) or largest <= cur (backward)."""
    k = len(matchers)
    vals = list(cur)
    i = 0
    while 0 <= i < k:
        hi = hi_fn(i, vals)
        v = matchers[i].ge(vals[i], max_hi=hi) if forward else matchers[i].le(vals[i], max_hi=hi)
        if v is None:
            i -= 1
            if i >= 0:
                vals[i] += 1 if forward else -1
                for j in range(i + 1, k):
                    vals[j] = matchers[j].lo if forward else matchers[j].hi
        else:
            if v != vals[i]:
                vals[i] = v
                for j in range(i + 1, k):
                    vals[j] = matchers[j].lo if forward else matchers[j].hi
            i += 1
    return tuple(vals) if i == k else None


class Trigger:
    tz: tzinfo = timezone.utc

    def prev(self, t: int) -> int | None:
        raise NotImplementedError

    def next(self, t: int) -> int | None:
        raise NotImplementedError

    def matches(self, t: int, dt: datetime | None = None) -> bool:
        return self.prev(t) == t

    def matches_date_all_day(self, d: date, tz: tzinfo) -> bool:
        return False


class _EpochTrigger(Trigger):
    def __init__(self, t_epoch: int, tz: tzinfo = timezone.utc):
        self.t_epoch = int(t_epoch)
        self.tz = tz

    def prev(self, t: int) -> int | None:
        return self.t_epoch if self.t_epoch <= t else None

    def next(self, t: int) -> int | None:
        return self.t_epoch if self.t_epoch > t else None

    def matches(self, t: int, dt: datetime | None = None) -> bool:
        return t == self.t_epoch


class _IntervalFilter(Trigger):
    """ISO 8601 time interval <start>/<end> or <start>/<duration> for .sans(...) exclusions."""

    def __init__(self, start_t: int, end_t: int, tz: tzinfo = timezone.utc):
        if end_t <= start_t:
            raise ValueError("ISO 8601 interval end must be after start")
        self.start_t = start_t
        self.end_t = end_t
        self.tz = tz

    def matches(self, t: int, dt: datetime | None = None) -> bool:
        return self.start_t <= t < self.end_t

    def matches_date_all_day(self, d: date, tz: tzinfo) -> bool:
        day_start = int(datetime(d.year, d.month, d.day, tzinfo=tz).timestamp())
        nd = d + timedelta(days=1)
        day_end = int(datetime(nd.year, nd.month, nd.day, tzinfo=tz).timestamp())
        return self.start_t <= day_start and day_end <= self.end_t


class _RepeatTrigger(Trigger):
    """ISO 8601 repeating interval R[n]/<start>/<duration> or R[n]/<duration>/<end>."""

    def __init__(self, anchor: datetime, dur: IsoDuration, count: int | None, *, reverse: bool = False):
        self.anchor = anchor
        self.dur = dur
        self.count = count
        self.reverse = reverse
        self.tz = anchor.tzinfo or timezone.utc
        self._fixed_sec = dur.fixed_seconds if isinstance(self.tz, timezone) else None
        self._anchor_t = int(anchor.timestamp())
        if reverse and count is not None:
            if count > 0:
                self.anchor = dur.add_to(anchor, -(count - 1))
                self._anchor_t = int(self.anchor.timestamp())
            self.reverse = False

    def _at(self, k: int) -> int | None:
        if self.count is not None and (k < 0 or k >= self.count):
            return None
        if (not self.reverse and k < 0) or (self.reverse and k > 0):
            return None
        if self._fixed_sec is not None:
            return self._anchor_t + k * self._fixed_sec
        try:
            return int(self.dur.add_to(self.anchor, k).timestamp())
        except OverflowError:
            return None

    def _locate(self, t: int) -> int:
        if self._fixed_sec is not None:
            return (t - self._anchor_t) // self._fixed_sec
        approx = max(
            1,
            self.dur.years * 365 * 86400
            + self.dur.months * 30 * 86400
            + (self.dur.weeks * 7 + self.dur.days) * 86400
            + self.dur.hours * 3600
            + self.dur.minutes * 60
            + self.dur.seconds,
        )
        est = (t - self._anchor_t) // approx
        lo = est
        while True:
            try:
                if int(self.dur.add_to(self.anchor, lo).timestamp()) <= t:
                    break
            except OverflowError:
                lo += 1
                break
            lo -= max(1, abs(est - lo) + 1)
        hi = lo + 1
        while True:
            try:
                if int(self.dur.add_to(self.anchor, hi).timestamp()) > t:
                    break
            except OverflowError:
                break
            lo, hi = hi, hi + max(1, hi - est)
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            try:
                ok = int(self.dur.add_to(self.anchor, mid).timestamp()) <= t
            except OverflowError:
                ok = False
            if ok:
                lo = mid
            else:
                hi = mid
        return lo

    def prev(self, t: int) -> int | None:
        if self.count == 0:
            return None
        k = self._locate(t)
        if self.reverse:
            k = min(k, 0)
        elif k < 0:
            return None
        elif self.count is not None:
            k = min(k, self.count - 1)
        return self._at(k)

    def next(self, t: int) -> int | None:
        if self.count == 0:
            return None
        k = self._locate(t) + 1
        if self.reverse:
            return None if k > 0 else self._at(k)
        return self._at(max(0, k))


class _PatternTrigger(Trigger):
    """Wildcarded ISO 8601 calendar (YYYY-MM-DD), week (YYYY-Www-D), or ordinal (YYYY-DDD) pattern."""

    def __init__(self, kind: str, date_matchers: tuple[_FieldMatcher, ...], time_matchers: tuple[_FieldMatcher, ...], tz: tzinfo):
        self.kind = kind
        self.date_matchers = date_matchers
        self.time_matchers = time_matchers
        self.matchers = date_matchers + time_matchers
        self.tz = tz
        self._all_day_time = all(m.is_full for m in time_matchers)

        if kind == "cal":
            y_m, m_m, d_m = date_matchers
            min_d = d_m.ge(1)
            max_possible = max(
                29 if m == 2 else (30 if m in (4, 6, 9, 11) else 31)
                for m in range(1, 13)
                if m_m.contains(m)
            )
            if min_d is None or min_d > max_possible:
                raise ValueError("Impossible ISO 8601 calendar date pattern")
            if min_d == 29 and max_possible == 29 and y_m.values is not None:
                if not any(calendar.isleap(y) for y in y_m.values):
                    raise ValueError("Feb 29 never occurs in matched years")

    def _hi_fn(self, i: int, vals: list[int]) -> int:
        nd = len(self.date_matchers)
        if i >= nd:
            return self.matchers[i].hi
        if self.kind == "cal":
            return 9999 if i == 0 else (12 if i == 1 else calendar.monthrange(vals[0], vals[1])[1])
        if self.kind == "week":
            if i == 0:
                return 9999
            if i == 1:
                return date(vals[0], 12, 28).isocalendar().week
            return 5 if (vals[0] == 9999 and vals[1] == 52) else 7
        return 9999 if i == 0 else (366 if calendar.isleap(vals[0]) else 365)

    def _to_coords(self, dt: datetime) -> tuple[int, ...]:
        d = dt.date()
        if self.kind == "cal":
            dc = (d.year, d.month, d.day)
        elif self.kind == "week":
            dc = tuple(d.isocalendar())
        else:
            dc = (d.year, d.timetuple().tm_yday)
        return dc + (dt.hour, dt.minute, dt.second)

    def _from_coords(self, coords: tuple[int, ...]) -> tuple[date, int, int, int]:
        if self.kind == "cal":
            y, m, day, h, mi, s = coords
            return date(y, m, day), h, mi, s
        if self.kind == "week":
            iy, iw, iday, h, mi, s = coords
            return date.fromisocalendar(iy, iw, iday), h, mi, s
        y, doy, h, mi, s = coords
        return date(y, 1, 1) + timedelta(days=doy - 1), h, mi, s

    def _matches_date(self, d: date) -> bool:
        if self.kind == "cal":
            dc = (d.year, d.month, d.day)
        elif self.kind == "week":
            dc = tuple(d.isocalendar())
        else:
            dc = (d.year, d.timetuple().tm_yday)
        return all(m.contains(v) for m, v in zip(self.date_matchers, dc))

    def matches(self, t: int, dt: datetime | None = None) -> bool:
        local = datetime.fromtimestamp(t, tz=self.tz) if dt is None else dt.astimezone(self.tz)
        return self._matches_date(local.date()) and all(
            m.contains(v) for m, v in zip(self.time_matchers, (local.hour, local.minute, local.second))
        )

    def matches_date_all_day(self, d: date, tz: tzinfo) -> bool:
        return self._all_day_time and tz == self.tz and self._matches_date(d)

    def _valid_local_epoch(self, d1: date, h1: int, m1: int, s1: int) -> int | None:
        cand = int(datetime(d1.year, d1.month, d1.day, h1, m1, s1, tzinfo=self.tz).timestamp())
        if not isinstance(self.tz, timezone):
            rt = datetime.fromtimestamp(cand, tz=self.tz)
            if (rt.date(), rt.hour, rt.minute, rt.second) != (d1, h1, m1, s1):
                return None  # Nonexistent wall-clock time inside DST spring-forward gap
        return cand

    def next(self, t: int) -> int | None:
        dt = datetime.fromtimestamp(t, tz=self.tz)
        cur = datetime(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second) + timedelta(seconds=1)
        while True:
            coords = _step_coords(self.matchers, self._to_coords(cur), self._hi_fn, forward=True)
            if coords is None:
                return None
            d1, h1, m1, s1 = self._from_coords(coords)
            cand = self._valid_local_epoch(d1, h1, m1, s1)
            if cand is not None and cand > t:
                return cand
            cur = datetime(d1.year, d1.month, d1.day, h1, m1, s1) + timedelta(seconds=1)

    def prev(self, t: int) -> int | None:
        dt = datetime.fromtimestamp(t, tz=self.tz)
        cur = datetime(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)
        if dt.fold == 1:
            off0 = dt.replace(fold=0).utcoffset()
            off1 = dt.utcoffset()
            if off0 is not None and off1 is not None and off0 > off1:
                cur += off0 - off1
        while True:
            coords = _step_coords(self.matchers, self._to_coords(cur), self._hi_fn, forward=False)
            if coords is None:
                return None
            d1, h1, m1, s1 = self._from_coords(coords)
            cand = self._valid_local_epoch(d1, h1, m1, s1)
            if cand is not None and cand <= t:
                return cand
            cur = datetime(d1.year, d1.month, d1.day, h1, m1, s1) - timedelta(seconds=1)

class FilteredTrigger(Trigger):
    """Wraps any trigger with date/instant exclusions (.sans_holidays, .sans_weekends, .sans)."""

    def __init__(self, base: Trigger, date_preds: tuple = (), excl_triggers: tuple[Trigger, ...] = ()):
        self.base = base
        self.tz = base.tz
        self.date_preds = date_preds
        self.excl_triggers = excl_triggers

    def _date_excluded(self, d: date) -> bool:
        return any(pred(d) for pred in self.date_preds) or any(
            ex.matches_date_all_day(d, self.tz) for ex in self.excl_triggers
        )

    def _instant_excluded(self, t: int, dt: datetime) -> bool:
        return any(ex.matches(t, dt) for ex in self.excl_triggers)

    def next(self, t: int) -> int | None:
        start_year = datetime.fromtimestamp(t, tz=self.tz).year
        cand, hops = self.base.next(t), 0
        while cand is not None:
            dt = datetime.fromtimestamp(cand, tz=self.tz)
            if dt.year - start_year > _MAX_FILTER_YEARS or hops >= _MAX_FILTER_HOPS:
                return None
            if self._date_excluded(dt.date()):
                if dt.date() == date.max:
                    return None
                nd = dt.date() + timedelta(days=1)
                jump = int(datetime(nd.year, nd.month, nd.day, tzinfo=self.tz).timestamp()) - 1
                cand = self.base.next(max(cand, jump))
                hops += 1
            elif self._instant_excluded(cand, dt):
                cand = self.base.next(cand)
                hops += 1
            else:
                return cand
        return None

    def prev(self, t: int) -> int | None:
        start_year = datetime.fromtimestamp(t, tz=self.tz).year
        cand, hops = self.base.prev(t), 0
        while cand is not None:
            dt = datetime.fromtimestamp(cand, tz=self.tz)
            if start_year - dt.year > _MAX_FILTER_YEARS or hops >= _MAX_FILTER_HOPS:
                return None
            if self._date_excluded(dt.date()):
                if dt.date() == date.min:
                    return None
                cd = dt.date()
                jump = int(datetime(cd.year, cd.month, cd.day, tzinfo=self.tz).timestamp()) - 1
                cand = self.base.prev(min(cand - 1, jump))
                hops += 1
            elif self._instant_excluded(cand, dt):
                cand = self.base.prev(cand - 1)
                hops += 1
            else:
                return cand
        return None


def _is_ordinal_field(token: str) -> bool:
    return (
        (len(token) == 3 and all(ch.isdigit() or ch in _WILDCARD_CHARS for ch in token))
        or (token.isdigit() and int(token) > 12)
    )


def _extract_tz(time_str: str, default_tz: tzinfo) -> tuple[str, tzinfo]:
    if not time_str:
        return time_str, default_tz
    if time_str[-1] in ("Z", "z"):
        return time_str[:-1], timezone.utc
    m = re.search(r"([+-])(\d{2})(?::?(\d{2}))?$", time_str)
    if m and m.start() > 0:
        oh, om = int(m.group(2)), int(m.group(3) or 0)
        if oh > 23 or om > 59:
            raise ValueError(f"Invalid timezone offset in {time_str!r}")
        sign = 1 if m.group(1) == "+" else -1
        return time_str[: m.start()], timezone(timedelta(minutes=sign * (oh * 60 + om)))
    return time_str, default_tz

def _parse_iso_pattern(expr: str, default_tz: tzinfo, *, filter_mode: bool = False) -> _PatternTrigger:
    s = expr.strip()
    if not s:
        raise ValueError("Empty ISO 8601 expression")

    ws = re.split(r"\s+", s, maxsplit=1)
    if len(ws) == 2:
        date_str, time_str = ws[0], ws[1][1:] if ws[1][:1] in ("T", "t") else ws[1]
    elif s[0] in ("T", "t"):
        date_str, time_str = None, s[1:]
    else:
        t_idx = next((i for i, ch in enumerate(s) if ch in ("T", "t")), -1)
        if t_idx >= 0:
            date_str, time_str = s[:t_idx], s[t_idx + 1 :]
        elif ":" in s:
            date_str, time_str = None, s
        else:
            date_str, time_str = s, None

    def _tail(lo: int, hi: int) -> _FieldMatcher:
        return _FieldMatcher(lo, hi) if filter_mode else _FieldMatcher(lo, hi, values=(lo,))

    tz = default_tz
    if time_str is None:
        time_matchers = (_tail(0, 23), _tail(0, 59), _tail(0, 59))
    else:
        core, tz = _extract_tz(time_str, default_tz)
        if not core:
            raise ValueError(f"Missing time before timezone in {expr!r}")
        if ":" in core:
            tp = core.split(":")
            if len(tp) not in (2, 3):
                raise ValueError(f"Invalid ISO 8601 time {time_str!r}")
            time_matchers = (
                _parse_field(tp[0], 0, 23, 2),
                _parse_field(tp[1], 0, 59, 2),
                _parse_field(tp[2], 0, 59, 2) if len(tp) == 3 else _tail(0, 59),
            )
        elif re.fullmatch(r"[0-9*?X]{6}", core):
            time_matchers = (_parse_field(core[0:2], 0, 23, 2), _parse_field(core[2:4], 0, 59, 2), _parse_field(core[4:6], 0, 59, 2))
        elif re.fullmatch(r"[0-9*?X]{4}", core):
            time_matchers = (_parse_field(core[0:2], 0, 23, 2), _parse_field(core[2:4], 0, 59, 2), _tail(0, 59))
        else:
            time_matchers = (_parse_field(core, 0, 23, 2), _tail(0, 59), _tail(0, 59))

    if date_str is None:
        return _PatternTrigger("cal", (_FieldMatcher(1, 9999), _FieldMatcher(1, 12), _FieldMatcher(1, 31)), time_matchers, tz)

    dp = date_str.split("-")
    if len(dp) > 1:
        if dp[0] == "" and dp[1][:1] in ("W", "w") and len(dp) in (2, 3):
            kind = "week"
            dm = (_FieldMatcher(1, 9999), _parse_field(dp[1][1:] or "*", 1, 53, 2), _parse_field(dp[2], 1, 7, 1) if len(dp) == 3 else _tail(1, 7))
        elif len(dp) == 4 and dp[:3] == ["", "", ""]:
            kind, dm = "cal", (_FieldMatcher(1, 9999), _FieldMatcher(1, 12), _parse_field(dp[3], 1, 31, 2))
        elif len(dp) in (3, 4) and dp[:2] == ["", ""]:
            kind = "cal"
            dm = (_FieldMatcher(1, 9999), _parse_field(dp[2], 1, 12, 2), _parse_field(dp[3], 1, 31, 2) if len(dp) == 4 else _tail(1, 31))
        elif len(dp) == 2 and dp[0][:1] in ("W", "w"):
            kind, dm = "week", (_FieldMatcher(1, 9999), _parse_field(dp[0][1:] or "*", 1, 53, 2), _parse_field(dp[1], 1, 7, 1))
        elif len(dp) in (2, 3) and dp[1][:1] in ("W", "w"):
            kind = "week"
            dm = (_parse_field(dp[0], 1, 9999, 4), _parse_field(dp[1][1:] or "*", 1, 53, 2), _parse_field(dp[2], 1, 7, 1) if len(dp) == 3 else _tail(1, 7))
        elif len(dp) == 3:
            kind, dm = "cal", (_parse_field(dp[0], 1, 9999, 4), _parse_field(dp[1], 1, 12, 2), _parse_field(dp[2], 1, 31, 2))
        elif len(dp) == 2:
            y_m = _parse_field(dp[0], 1, 9999, 4)
            if _is_ordinal_field(dp[1]):
                kind, dm = "ord", (y_m, _parse_field(dp[1], 1, 366, 3))
            else:
                kind, dm = "cal", (y_m, _parse_field(dp[1], 1, 12, 2), _tail(1, 31))
        else:
            raise ValueError(f"Invalid ISO 8601 date {date_str!r}")
    else:
        mw = re.fullmatch(r"([0-9*?X]{4})[Ww]([0-9*?X]{2})([0-9*?X])?", date_str)
        mws = re.fullmatch(r"[Ww]([0-9*?X]{2})([0-9*?X])?", date_str)
        if mw:
            kind = "week"
            dm = (_parse_field(mw.group(1), 1, 9999, 4), _parse_field(mw.group(2), 1, 53, 2), _parse_field(mw.group(3), 1, 7, 1) if mw.group(3) else _tail(1, 7))
        elif mws:
            kind = "week"
            dm = (_FieldMatcher(1, 9999), _parse_field(mws.group(1), 1, 53, 2), _parse_field(mws.group(2), 1, 7, 1) if mws.group(2) else _tail(1, 7))
        elif re.fullmatch(r"[0-9*?X]{8}", date_str):
            kind, dm = "cal", (_parse_field(date_str[0:4], 1, 9999, 4), _parse_field(date_str[4:6], 1, 12, 2), _parse_field(date_str[6:8], 1, 31, 2))
        elif re.fullmatch(r"[0-9*?X]{7}", date_str):
            kind, dm = "ord", (_parse_field(date_str[0:4], 1, 9999, 4), _parse_field(date_str[4:7], 1, 366, 3))
        else:
            kind, dm = "cal", (_parse_field(date_str, 1, 9999, 4), _tail(1, 12), _tail(1, 31))

    return _PatternTrigger(kind, dm, time_matchers, tz)


def _parse_exact_iso_dt(s: str, default_tz: tzinfo) -> tuple[datetime, bool]:
    trig = _parse_iso_pattern(s, default_tz, filter_mode=False)
    lo_c = tuple(m.lo for m in trig.matchers)
    hi_c = tuple(m.hi for m in trig.matchers)
    first = _step_coords(trig.matchers, lo_c, trig._hi_fn, forward=True)
    last = _step_coords(trig.matchers, hi_c, trig._hi_fn, forward=False)
    if first is None or first != last:
        raise ValueError(f"Expected concrete ISO 8601 timestamp (no wildcards): {s!r}")
    d, h, mi, sec = trig._from_coords(first)
    is_date_only = (":" not in s and "T" not in s and "t" not in s and " " not in s.strip())
    return datetime(d.year, d.month, d.day, h, mi, sec, tzinfo=trig.tz), is_date_only


def parse_iso_trigger(expr, default_tz: tzinfo = timezone.utc, *, filter_mode: bool = False) -> Trigger:
    if isinstance(expr, bool):
        raise TypeError("Trigger expression cannot be a bool")
    if isinstance(expr, int):
        return _EpochTrigger(expr, tz=default_tz)
    if isinstance(expr, datetime):
        dt = expr if expr.tzinfo is not None else expr.replace(tzinfo=default_tz)
        return _EpochTrigger(int(dt.timestamp()), tz=dt.tzinfo)
    if isinstance(expr, date):
        return _parse_iso_pattern(expr.isoformat(), default_tz, filter_mode=filter_mode)
    if not isinstance(expr, str):
        raise TypeError(f"Unsupported trigger expression: {expr!r}")

    s = expr.strip()
    if not s:
        raise ValueError("Empty inflow expression")

    m_rep = re.fullmatch(r"[Rr](\d*)/([^/]+)/([^/]+)", s)
    if m_rep:
        count = int(m_rep.group(1)) if m_rep.group(1) else None
        p1, p2 = m_rep.group(2).strip(), m_rep.group(3).strip()
        if p2[:1] in ("P", "p") and p1[:1] not in ("P", "p"):
            start_dt, _ = _parse_exact_iso_dt(p1, default_tz)
            return _RepeatTrigger(start_dt, parse_iso_duration(p2), count, reverse=False)
        if p1[:1] in ("P", "p") and p2[:1] not in ("P", "p"):
            end_dt, _ = _parse_exact_iso_dt(p2, default_tz)
            return _RepeatTrigger(end_dt, parse_iso_duration(p1), count, reverse=True)
        raise ValueError(f"Invalid ISO 8601 repeating interval: {expr!r}")

    if filter_mode and "/" in s:
        left, right = (p.strip() for p in s.split("/", 1))
        if left and right:
            start_dt, start_date_only = _parse_exact_iso_dt(left, default_tz)
            if right[:1] in ("P", "p"):
                end_dt = parse_iso_duration(right).add_to(start_dt, 1)
            else:
                end_dt, end_date_only = _parse_exact_iso_dt(right, start_dt.tzinfo or default_tz)
                if start_date_only and end_date_only:
                    end_dt = IsoDuration(days=1).add_to(end_dt, 1)
            return _IntervalFilter(int(start_dt.timestamp()), int(end_dt.timestamp()), tz=start_dt.tzinfo or default_tz)
    return _parse_iso_pattern(s, default_tz, filter_mode=filter_mode)
