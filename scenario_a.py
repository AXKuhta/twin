"""Single boneheaded 5-day baseline scenario starting 2026-12-01 (Tue–Sat)."""

from datetime import datetime, timezone

from twin.sim import Shop

SCENARIO_NAME = "Simulator Demo Dec 1–5, 2026"
START_DT = datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)
END_DT = datetime(2026, 12, 6, 0, 0, 0, tzinfo=timezone.utc)


def build_default_scenario() -> Shop:
    """Construct a simple 2-worker, 2-SKU, 5-day shop scenario starting 2026-12-01."""
    shop = Shop(policy="pull", seed=4, tz="UTC")

    # Board A: standard 4-stage line with 20% test rework loop
    shop.action("smt_a").costs(1, "todo:a").costs(1, "part:pcb").costs(1, "part:paste").costs(2100, "sec:smt").yields(1, "board:a:pasted")
    shop.action("tht_a").costs(1, "board:a:pasted").costs(2, "part:ic").costs(1800, "sec:tht").yields( 1, "board:a:soldered" )
    shop.action("test_a").costs(1, "board:a:soldered").costs(2400, "sec:test").yields( good="board:a:ready", bad="board:a:rework", passed=4, failed=1 )
    shop.action("rework_a").costs(1, "board:a:rework").costs(1, "part:ic").costs(1500, "sec:tht").yields( 1, "board:a:soldered" )
    shop.action("pack_a").costs(1, "board:a:ready").costs(900, "sec:pack").yields(1, "kit:a:shipped")

    # Board B: lighter fast-turn SKU
    shop.action("smt_b").costs(1, "todo:b").costs(1, "part:pcb").costs(1, "part:paste").costs(1500, "sec:smt").yields( 1, "board:b:pasted" )
    shop.action("tht_b").costs(1, "board:b:pasted").costs(1, "part:ic").costs(1200, "sec:tht").yields( 1, "board:b:soldered" )
    shop.action("test_b").costs(1, "board:b:soldered").costs(1200, "sec:test").yields(1, "board:b:ready")
    shop.action("pack_b").costs(1, "board:b:ready").costs(600, "sec:pack").yields(1, "kit:b:shipped")

    # Weekday 08:00-16:00 shifts (8h = 28800s); alice covers smt+pack, bob covers tht+test
    (
        shop.inflow("08:00:00")
        .sans_weekends()
        .add("PT8H", "sec:smt:alice")
        .add("PT8H", "sec:pack:alice")
        .add("PT8H", "sec:tht:bob")
        .add("PT8H", "sec:test:bob")
    )
    shop.expire("16:00:00").sans_weekends().zero("sec:*:alice", "sec:*:bob")

    # Daily weekday solder paste tub (perishable at 17:00)
    shop.inflow("08:00:00").sans_weekends().add(8, "part:paste")
    shop.expire("17:00:00").sans_weekends().zero("part:paste")

    # Tue Dec 1 — light startup
    shop.inflow("2026-12-01 08:30:00").add(3, "todo:a").add(1, "todo:b")

    # Wed Dec 2 — crunch + rework + shift-boundary pause across 16:00
    shop.inflow("2026-12-02 08:15:00").add(4, "todo:a").add(2, "todo:b")
    shop.inflow("2026-12-02 11:30:00").add(12, "part:pcb").add(24, "part:ic")
    shop.inflow("2026-12-02 13:30:00").add(2, "todo:a")

    # Thu Dec 3 — resume carried-over job + steady intake
    shop.inflow("2026-12-03 09:45:00").add(2, "todo:a").add(1, "todo:b")
    shop.inflow("2026-12-03 13:15:00").add(1, "todo:b")

    # Fri Dec 4 — brisk wrap-up before weekend
    shop.inflow("2026-12-04 08:00:00").add(1, "todo:a").add(1, "todo:b")
    shop.inflow("2026-12-04 11:00:00").add(1, "todo:b")

    # Sat Dec 5 — weekend (no worker shifts), automated morning dock restock only
    shop.inflow("2026-12-05 09:00:00").add(12, "part:pcb").add(24, "part:ic")

    shop.reset(t0=int(START_DT.timestamp()), initial={"part:pcb": 14, "part:ic": 28})
    return shop


def run_default_scenario() -> Shop:
    """Play out the single 5-day scenario once and return the finished Shop."""
    shop = build_default_scenario()
    shop.run_until(int(END_DT.timestamp()))
    return shop
