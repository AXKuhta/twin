"""Full-year multi-family electronics shop scenario with supply-chain disruptions (Scenario B).

Scenario B is a self-contained, standalone source of truth for a 365-day discrete-event
simulation spanning **2026-12-01 00:00:00 UTC -> 2027-12-01 00:00:00 UTC** (250 regular US
workdays across the 2026 | 2027 year boundary).

1. Product Catalog (2 families, 6 PCBA SKUs, 26 actions, 111 real MPN parts)
---------------------------------------------------------------------------
- **ips-h2 Industrial Control Kit (`kit:ips:ready`)** — 25 boards/kit:
    10 x `chs`  (controller / RS-485 hub, 50 SMT + 4 THT parts, ~24.4m SMT)
    10 x `mled` (4-channel LED driver,    21 SMT + 2 THT parts, ~10.0m SMT)
     5 x `ms`   (monitoring slave,        15 SMT + 3 THT parts,  ~4.4m SMT)
  Expected work content per kit (incl. scrap/rework):
    SMT ~6.19 h | THT+Rework ~0.95 h | Test ~0.86 h | Pack ~0.21 h

- **tjc-ms2 Environmental Sensor Kit (`kit:tjc:ready`)** — 3 boards/kit:
     1 x `atm` (CO2 / T&H / pressure carrier, 51 SMT + 6 THT parts, ~23.6m SMT)
     1 x `ard` (field I/O carrier,            53 SMT + 4 THT parts, ~24.6m SMT)
     1 x `mem` (NVM logging carrier,          55 SMT + 2 THT parts, ~25.0m SMT)
  All three `tjc-ms2` boards share a 43-part common power/RS-485 carrier backbone,
  and 37 parts are shared across both `ips-h2` and `tjc-ms2`.
  Expected work content per kit (incl. scrap/rework):
    SMT ~1.24 h | THT+Rework ~0.16 h | Test ~0.11 h | Pack ~0.03 h

Stage durations follow `twin.sim.ActionBuilder`'s implicit time model (`sec:smt`, `sec:tht`,
`sec:test`, `sec:pack`), with stochastic yields:
  - SMT:  1.5% scrap (`passed=197, failed=3`), emitting `scrap:<sku>` and auto-requeuing `todo:<sku>`
  - THT:  2.5% rework (`passed=78, failed=2`), routing to `board:<sku>:rework`
  - Test: 5.0% rework on complex boards (`chs`, `atm`, `ard`, `mem`: `57/3`),
          2.5% rework on simpler boards (`mled`, `ms`: `117/3`)
  - Rework: deterministic repair on `sec:tht` returning `board:<sku>:soldered`

2. Workforce & Shift Structure (UTC, US Federal Holidays)
---------------------------------------------------------
SMT is ~6.5x-8x heavier than THT or Test, so staffing reflects an SMT-constrained floor:
  - `maya` (Day SMT Lead, 08:00-15:00 PT7H): dedicated `sec:smt:maya` on US workdays;
      out on year-end PTO (`2026-12-28..31`) and reflow PM (`2027-07-28..30`).
  - `liam` (Day Cross-Trained Tech, 08:00-15:00 PT7H): `sec:pack:liam` + `sec:tht:liam`
      all shift, plus `sec:smt:liam` afternoon assist (`13:00-15:00 PT2H`, suppressed
      during reflow PM `2027-07-28..30` while THT/Pack remain open to drain WIP).
      Under `"pull"` policy (`pack > test > rework > tht > smt`), Liam clears packing,
      rework, and THT first, then swings onto the second SMT bench once downstream is clear.
  - `nora` (Evening Test Tech, 16:00-23:00 PT7H): dedicated `sec:test:nora` on US workdays,
      preserving a clean day-build / evening-test / next-morning-rework rhythm inside each
      UTC day without spilling midnight expiry markers onto weekends or holidays.
  - `omar` (Flex / Surge SMT Operator): activated Tue/Thu `08:00-15:00` across the Q4 peak
      (`2027-10-05..2027-11-30`), plus full-crew Saturday overtime recovery shifts (`08:00-16:00`)
      after major supply-chain disruptions and during Q4 peak burn-down.

3. Tiered Procurement & Engineered Supply-Chain Story Beats
-----------------------------------------------------------
All 111 parts are grouped into three procurement tiers arriving on Tuesdays at `07:30 UTC`
(zero US holiday collisions across Dec 2026 - Nov 2027):
  - Tier 1 (`passive`, 50 parts):  28-day bulk reel drops (`R13/2026-12-29T07:30:00/P28D`), deep buffer.
  - Tier 2 (`active_mech`, 52 parts): 14-day distributor drops (`R26/2026-12-15T07:30:00/P14D`), moderate buffer.
  - Tier 3 (`pcb` 6 + `sensor` 3): 28-day fab/allocation lots (`R13/2026-12-29T07:30:00/P28D`), lean buffer.

Six distinct disruptions & operational regimes are scripted across the year:
  1. `2026-12-07..2027-01-04` — Year-End Contract Rush & Holiday Skeleton Week
       Institutional year-end order drop (+4 `ips`, +6 `tjc`) collides with Christmas,
       Maya's Dec 28-31 PTO, and New Year's across the `2026 | 2027` year boundary.
  2. `2027-01-26..2027-02-20` — Lunar New Year Bare-PCB Fab Slip (`part:PCB-IPS-H2-CHS-A2`)
       Jan 26 fab lot skipped; `smt_chs` stalls upstream in early-to-mid Feb while `mled`/`ms`
       accumulate unable to kit and `tjc-ms2` ships unaffected. Air freight lands Feb 18 + Sat OT Feb 20.
  3. `2027-03-23..2027-04-20` — Sensirion CO2 Sensor Allocation Delay (`part:SCD41-D-R2`)
       Mar 23 allocation skipped; downstream `tht_atm` stalls while SMT keeps pasting `atm`
       (`board:atm:pasted` piles up) and `ard`/`mem` stack up at `pack_tjc`. Air freight lands Apr 19.
  4. `2027-06-07..2027-06-26` — Quarantined MCU Lot Recall (`part:STM32G030F6Px`) + Split Expedite
       Mid-shift QA quarantine (`expire("2027-06-07 10:30:00")`) zeroes all on-hand `STM32G030F6Px`
       (shared across all 3 `ips-h2` boards, zero on `tjc-ms2`), freezing the entire `ips-h2` family.
       Jun 15 delivery held for lot audit; partial broker air tray lands Jun 14, certified lot Jun 22 + Sat OT Jun 26.
  5. `2027-07-28..2027-07-30` — Planned Reflow Oven Maintenance (3-Day SMT Outage)
       `sec:smt:maya` and `sec:smt:liam` suppressed Wed-Fri while `tht`, `pack`, and evening
       `test` stay staffed; queued orders hold at SMT until Mon Aug 2 restart.
  6. `2027-08-24..2027-11-30` — Cross-Family Power-IC Crunch (`part:BD9G101-TR`) -> Q4 Peak Surge
       Aug 24 and Sep 7 distributor drops missed on `BD9G101-TR` (used on `chs`, `atm`, `ard`, `mem`),
       stalling both kit families simultaneously until consolidated expedite lands Sep 17. Recovery
       collides into Q4 seasonal surge (`Oct-Nov`), resolved by Omar's Tue/Thu flex shifts + 3 Saturday OTs.
"""

from datetime import datetime, timezone

from twin.sim import Shop

SCENARIO_NAME = "Full-Year Supply Chain 2026–2027 (Scenario B)"
START_DT = datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)
END_DT = datetime(2027, 12, 1, 0, 0, 0, tzinfo=timezone.utc)
SEED = 202612

# Structured ledger of the six engineered story beats for documentation & inspection.
SUPPLY_CHAIN_EVENTS: tuple[dict[str, object], ...] = (
    {
        "id": "year_end_holiday_rush",
        "title": "Year-End Contract Surge & Holiday Skeleton Week",
        "window": "2026-12-07/2027-01-04",
        "affected_slots": ("sec:smt:maya", "todo:ips", "todo:tjc"),
        "mechanism": "Institutional Dec 7 order spike + Christmas/New Year holidays + Maya PTO Dec 28-31",
        "blast_radius": "Both families experience reduced SMT bandwidth across the 2026 | 2027 boundary",
        "recovery": "Full weekday crew returns Mon Jan 4 and clears holiday carryover",
    },
    {
        "id": "lny_pcb_fab_slip",
        "title": "Lunar New Year Bare-PCB Fab Slip",
        "window": "2027-01-26/2027-02-20",
        "affected_slots": ("part:PCB-IPS-H2-CHS-A2",),
        "mechanism": "Jan 26 28-day fab shipment skipped (.sans) ahead of Lunar New Year (Feb 6)",
        "blast_radius": "Single-board upstream stall (smt_chs); mled/ms pile up ready, tjc-ms2 unaffected",
        "recovery": "Air-freighted PCB lot lands Thu Feb 18 + Saturday overtime recovery Feb 20",
    },
    {
        "id": "scd41_sensor_allocation",
        "title": "Sensirion CO2 Sensor Allocation Delay",
        "window": "2027-03-23/2027-04-20",
        "affected_slots": ("part:SCD41-D-R2",),
        "mechanism": "Mar 23 specialty sensor drop skipped (.sans) under factory allocation",
        "blast_radius": "Downstream THT-only stall (tht_atm); board:atm:pasted & ard/mem ready pile up, ips-h2 unaffected",
        "recovery": "Air-freighted sensor tray arrives Mon Apr 19, flushing queued tjc kits through THT/Test/Pack",
    },
    {
        "id": "stm32_quarantine_recall",
        "title": "Quarantined MCU Lot Recall & Split Expedite",
        "window": "2027-06-07/2027-06-26",
        "affected_slots": ("part:STM32G030F6Px",),
        "mechanism": "Mid-shift QA expire() zeroes all on-hand STM32G030F6Px Jun 7 10:30; Jun 15 drop held",
        "blast_radius": "Entire ips-h2 family (chs, mled, ms) freezes at SMT; tjc-ms2 cruises untouched",
        "recovery": "Partial broker air tray Jun 14 + certified replacement reel Jun 22 + Sat OT Jun 26",
    },
    {
        "id": "reflow_oven_pm",
        "title": "Planned Reflow Oven Preventive Maintenance",
        "window": "2027-07-28/2027-07-30",
        "affected_slots": ("sec:smt:maya", "sec:smt:liam"),
        "mechanism": "3-day SMT-only calendar exclusion (.sans) Wed-Fri while THT, Pack, and Evening Test stay staffed",
        "blast_radius": "Upstream SMT halts Wed-Fri; queued orders hold while downstream stations stay staffed",
        "recovery": "SMT resumes Mon Aug 2 on a clear downstream floor",
    },
    {
        "id": "bd9g101_cross_family_crunch",
        "title": "Cross-Family Power-IC Shortage into Q4 Peak Surge",
        "window": "2027-08-24/2027-11-30",
        "affected_slots": ("part:BD9G101-TR", "sec:smt:omar"),
        "mechanism": "Aug 24 & Sep 7 distributor drops missed on BD9G101-TR (chs, atm, ard, mem)",
        "blast_radius": "Dual-family systemic shock: both kit:ips and kit:tjc stall simultaneously",
        "recovery": "Consolidated expedite lands Fri Sep 17; Omar joins Tue/Thu Oct-Nov + 3 Sat OTs clear Q4 surge",
    },
)


def build_scenario_b(*, seed: int = SEED, policy: str = "pull") -> Shop:
    """Construct the configured full-year Scenario B shop ready to run from 2026-12-01."""
    shop = Shop(policy=policy, seed=seed, tz="UTC", holidays="US")

    # -----------------------------------------------------------------------
    # 1. Product Catalog (6 PCBA SKUs x 4 stages + 2 kit packing stations)
    # -----------------------------------------------------------------------

    # ips-h2 family: chs, mled, ms
    shop.action("smt_chs")\
    .costs(1, "todo:chs")\
    .costs(1, "part:PCB-IPS-H2-CHS-A2")\
    .costs(1, "part:AO4485")\
    .costs(1, "part:ASE-8.000MHZ-LC-T")\
    .costs(1, "part:BD9G101-TR")\
    .costs(4, "part:BLM21PG331SH1D")\
    .costs(1, "part:BU33TD3WG-TR")\
    .costs(1, "part:BZX84-C8V2.215")\
    .costs(1, "part:CBC3225T100KR")\
    .costs(1, "part:CC0603KRX7R9BB105")\
    .costs(8, "part:CC0805JRX7R9BB104")\
    .costs(3, "part:CC1206KKX7R9BB475")\
    .costs(19, "part:CL10B104KB8NNNC")\
    .costs(1, "part:CL21B105KBFNNNG")\
    .costs(1, "part:ERA6AEB183V")\
    .costs(4, "part:ESDALC6V1W5")\
    .costs(1, "part:FYLS-0603BPGC")\
    .costs(1, "part:FYLS-3528RGBC")\
    .costs(1, "part:GRM188R71H153KA01D")\
    .costs(1, "part:GRM188Z71E225KE43D")\
    .costs(1, "part:GRM31C5C1H104JA01L")\
    .costs(2, "part:GRM31CR71E106KA12L")\
    .costs(1, "part:GRM32ER71H106KA12L")\
    .costs(1, "part:MMSZ4684")\
    .costs(2, "part:PE1206FKE470R02Z")\
    .costs(1, "part:PESD5V0S1UB.115")\
    .costs(1, "part:RB060M-60")\
    .costs(4, "part:RC0603FR-070RL")\
    .costs(12, "part:RC0603FR-0710KL")\
    .costs(1, "part:RC0603FR-0713KL")\
    .costs(1, "part:RC0603FR-071KL")\
    .costs(2, "part:RC0603FR-0720KL")\
    .costs(1, "part:RC0603FR-0722KL")\
    .costs(1, "part:RC0603FR-0722RL")\
    .costs(2, "part:RC0603FR-074K7L")\
    .costs(6, "part:RC0603FR-075K1L")\
    .costs(3, "part:RC0805FR-0710KL")\
    .costs(1, "part:RT0805BRD0712KL")\
    .costs(1, "part:RT0805BRE0768KL")\
    .costs(1, "part:SMF40A")\
    .costs(1, "part:SN74LVC1G125DBV")\
    .costs(4, "part:SRF0504-102Y")\
    .costs(1, "part:STM32F405RG")\
    .costs(1, "part:STM32G030F6Px")\
    .costs(7, "part:TCC0603X7R474K500CT")\
    .costs(2, "part:TCC0805X5R475K500FT")\
    .costs(1, "part:THVD2410DR")\
    .costs(4, "part:THVD2450DR")\
    .costs(2, "part:YC164-JR-072KL")\
    .costs(1, "part:YC164-JR-073K9L")\
    .costs(1, "part:YC164-JR-076K8L")\
    .costs("sec:smt")\
    .yields(good="board:chs:pasted", bad=("scrap:chs", "todo:chs"), passed=197, failed=3)

    shop.action("tht_chs")\
    .costs(1, "board:chs:pasted")\
    .costs(1, "part:215079-4")\
    .costs(2, "part:338068-8")\
    .costs(2, "part:L-KLS1-201-14-S-B")\
    .costs(3, "part:L-KLS7-TS3603B-4.3-180")\
    .costs("sec:tht")\
    .yields(good="board:chs:soldered", bad="board:chs:rework", passed=78, failed=2)

    shop.action("test_chs")\
    .costs(1, "board:chs:soldered")\
    .costs("sec:test")\
    .yields(good="board:chs:ready", bad="board:chs:rework", passed=57, failed=3)

    shop.action("rework_chs")\
    .costs(1, "board:chs:rework")\
    .costs("sec:tht")\
    .yields(1, "board:chs:soldered")

    shop.action("smt_mled")\
    .costs(1, "todo:mled")\
    .costs(1, "part:PCB-IPS-H2-MLED-A1")\
    .costs(1, "part:CDL050M102JGBPKKKV00R")\
    .costs(2, "part:CL10B104KB8NNNC")\
    .costs(2, "part:CL10C470JB8NNNC")\
    .costs(2, "part:DTC143ECA")\
    .costs(2, "part:JMTP440P04A")\
    .costs(2, "part:MMBTA56LT1G")\
    .costs(2, "part:MMSZ4684")\
    .costs(4, "part:PT4115")\
    .costs(4, "part:RB060M-60")\
    .costs(4, "part:RC0603FR-0710KL")\
    .costs(2, "part:RC0603FR-0739KL")\
    .costs(2, "part:RC0603FR-073K9L")\
    .costs(2, "part:RC0805FR-0710RL")\
    .costs(4, "part:RC1206FR-072RL")\
    .costs(1, "part:RS3007-3.3AYF3")\
    .costs(1, "part:STM32G030F6Px")\
    .costs(1, "part:STPS2L60A")\
    .costs(8, "part:SWPA4018S221MT")\
    .costs(1, "part:TCC0603X7R474K500CT")\
    .costs(2, "part:TCC0805X5R475K500FT")\
    .costs("sec:smt")\
    .yields(good="board:mled:pasted", bad=("scrap:mled", "todo:mled"), passed=197, failed=3)

    shop.action("tht_mled")\
    .costs(1, "board:mled:pasted")\
    .costs(2, "part:L-KLS1-204FV-04-R")\
    .costs(1, "part:L-KLS1-204FV-08-R")\
    .costs("sec:tht")\
    .yields(good="board:mled:soldered", bad="board:mled:rework", passed=78, failed=2)

    shop.action("test_mled")\
    .costs(1, "board:mled:soldered")\
    .costs("sec:test")\
    .yields(good="board:mled:ready", bad="board:mled:rework", passed=117, failed=3)

    shop.action("rework_mled")\
    .costs(1, "board:mled:rework")\
    .costs("sec:tht")\
    .yields(1, "board:mled:soldered")

    shop.action("smt_ms")\
    .costs(1, "todo:ms")\
    .costs(1, "part:PCB-IPS-H2-MS-A1")\
    .costs(1, "part:BZX84-C24.215")\
    .costs(1, "part:BZX84-C8V2.215")\
    .costs(1, "part:CL10B102JB8NNNC")\
    .costs(2, "part:CL10B104KB8NNNC")\
    .costs(3, "part:CL21B105KBFNNNG")\
    .costs(2, "part:RC0603FR-0710KL")\
    .costs(2, "part:RC0805FR-0712KL")\
    .costs(1, "part:RC0805FR-071K1L")\
    .costs(2, "part:RC0805FR-071KL")\
    .costs(1, "part:RC0805JR-0724KL")\
    .costs(1, "part:RS3007-3.3AYF3")\
    .costs(1, "part:STM32G030F6Px")\
    .costs(1, "part:TCC0603X7R474K500CT")\
    .costs(2, "part:TCC0805X5R475K500FT")\
    .costs("sec:smt")\
    .yields(good="board:ms:pasted", bad=("scrap:ms", "todo:ms"), passed=197, failed=3)

    shop.action("tht_ms")\
    .costs(1, "board:ms:pasted")\
    .costs(1, "part:3296W-1-202LF")\
    .costs(1, "part:L-KLS1-204FV-04-R")\
    .costs(1, "part:L-KLS1-204FV-08-R")\
    .costs("sec:tht")\
    .yields(good="board:ms:soldered", bad="board:ms:rework", passed=78, failed=2)

    shop.action("test_ms")\
    .costs(1, "board:ms:soldered")\
    .costs("sec:test")\
    .yields(good="board:ms:ready", bad="board:ms:rework", passed=117, failed=3)

    shop.action("rework_ms")\
    .costs(1, "board:ms:rework")\
    .costs("sec:tht")\
    .yields(1, "board:ms:soldered")

    # tjc-ms2 family: atm, ard, mem
    shop.action("smt_atm")\
    .costs(1, "todo:atm")\
    .costs(1, "part:PCB-TJC-MS2-ATM-A2")\
    .costs(1, "part:ASE-8.000MHZ-LC-T")\
    .costs(1, "part:B0520X")\
    .costs(1, "part:BD9G101-TR")\
    .costs(1, "part:BL3085A[H]")\
    .costs(4, "part:BLM21PG331SH1D")\
    .costs(1, "part:BU33TD3WG-TR")\
    .costs(1, "part:BZX84-C8V2.215")\
    .costs(1, "part:CBC3225T100KR")\
    .costs(1, "part:CC0603KRX7R9BB105")\
    .costs(3, "part:CC0805JRX7R9BB104")\
    .costs(3, "part:CC1206KKX7R9BB475")\
    .costs(11, "part:CL10B104KB8NNNC")\
    .costs(1, "part:CL21B105KBFNNNG")\
    .costs(1, "part:ERA6AEB183V")\
    .costs(1, "part:FYLS-3528RGBC")\
    .costs(1, "part:GRM188R71H153KA01D")\
    .costs(1, "part:GRM31C5C1H104JA01L")\
    .costs(2, "part:GRM31CR71E106KA12L")\
    .costs(1, "part:GRM32ER71H106KA12L")\
    .costs(1, "part:LTSTC19HE1WT")\
    .costs(1, "part:MMSZ4684")\
    .costs(2, "part:PE1206FKE470R02Z")\
    .costs(1, "part:PESD3V3L1UB")\
    .costs(1, "part:PESD5V0S1UB.115")\
    .costs(1, "part:RB060M-60")\
    .costs(4, "part:RC0603FR-070RL")\
    .costs(15, "part:RC0603FR-0710KL")\
    .costs(1, "part:RC0603FR-0713KL")\
    .costs(1, "part:RC0603FR-0722KL")\
    .costs(6, "part:RC0603FR-0722RL")\
    .costs(3, "part:RC0603FR-072KL")\
    .costs(2, "part:RC0603FR-073KL")\
    .costs(5, "part:RC0603FR-075K1L")\
    .costs(2, "part:RC0805FR-0710KL")\
    .costs(1, "part:RS3112-3.3XSF3")\
    .costs(4, "part:RT0603BRD0710KL")\
    .costs(1, "part:RT0603BRD073KL")\
    .costs(1, "part:RT0805BRD0712KL")\
    .costs(1, "part:RT0805BRE0768KL")\
    .costs(1, "part:SN74LVC1G02DBVR")\
    .costs(1, "part:SN74LVC1G125DBV")\
    .costs(2, "part:STM32G030K6x")\
    .costs(1, "part:TCC0603X5R475K250CT")\
    .costs(7, "part:TCC0603X7R474K500CT")\
    .costs(6, "part:TCC0805X5R475K500FT")\
    .costs(2, "part:TP181A3-CR")\
    .costs(2, "part:TPT75176HL1-SO1R")\
    .costs(1, "part:USBLC6-2SC6")\
    .costs(1, "part:WMS14P03T1")\
    .costs(2, "part:YC164-JR-076K8L")\
    .costs("sec:smt")\
    .yields(good="board:atm:pasted", bad=("scrap:atm", "todo:atm"), passed=197, failed=3)

    shop.action("tht_atm")\
    .costs(1, "board:atm:pasted")\
    .costs(1, "part:215079-4")\
    .costs(2, "part:DS1128-09-S8B8X")\
    .costs(1, "part:HP203B")\
    .costs(3, "part:L-KLS7-TS3603B-4.3-180")\
    .costs(1, "part:SCD41-D-R2")\
    .costs(1, "part:SHT30-DIS-B")\
    .costs("sec:tht")\
    .yields(good="board:atm:soldered", bad="board:atm:rework", passed=78, failed=2)

    shop.action("test_atm")\
    .costs(1, "board:atm:soldered")\
    .costs("sec:test")\
    .yields(good="board:atm:ready", bad="board:atm:rework", passed=57, failed=3)

    shop.action("rework_atm")\
    .costs(1, "board:atm:rework")\
    .costs("sec:tht")\
    .yields(1, "board:atm:soldered")

    shop.action("smt_ard")\
    .costs(1, "todo:ard")\
    .costs(1, "part:PCB-TJC-MS2-ARD-A1")\
    .costs(1, "part:B0520X")\
    .costs(1, "part:BD9G101-TR")\
    .costs(1, "part:BL3085A[H]")\
    .costs(4, "part:BLM21PG331SH1D")\
    .costs(1, "part:BU33TD3WG-TR")\
    .costs(1, "part:BZX84-C8V2.215")\
    .costs(1, "part:CBC3225T100KR")\
    .costs(1, "part:CC0603KRX7R9BB105")\
    .costs(3, "part:CC0805JRX7R9BB104")\
    .costs(3, "part:CC1206KKX7R9BB475")\
    .costs(9, "part:CL10B104KB8NNNC")\
    .costs(1, "part:CL21B105KBFNNNG")\
    .costs(1, "part:ERA6AEB183V")\
    .costs(1, "part:FYLS-3528RGBC")\
    .costs(1, "part:GRM188R71H153KA01D")\
    .costs(1, "part:GRM31C5C1H104JA01L")\
    .costs(2, "part:GRM31CR71E106KA12L")\
    .costs(1, "part:GRM32ER71H106KA12L")\
    .costs(2, "part:IP4220CZ6")\
    .costs(1, "part:LTSTC19HE1WT")\
    .costs(1, "part:MMSZ4684")\
    .costs(2, "part:PE1206FKE470R02Z")\
    .costs(1, "part:PESD3V3L1UB")\
    .costs(1, "part:PESD5V0S1UB.115")\
    .costs(1, "part:RB060M-60")\
    .costs(4, "part:RC0603FR-070RL")\
    .costs(11, "part:RC0603FR-0710KL")\
    .costs(1, "part:RC0603FR-0713KL")\
    .costs(5, "part:RC0603FR-071KL")\
    .costs(1, "part:RC0603FR-0722KL")\
    .costs(11, "part:RC0603FR-0722RL")\
    .costs(3, "part:RC0603FR-072KL")\
    .costs(2, "part:RC0603FR-073KL")\
    .costs(5, "part:RC0603FR-075K1L")\
    .costs(2, "part:RC0805FR-0710KL")\
    .costs(1, "part:RS3112-3.3XSF3")\
    .costs(4, "part:RT0603BRD0710KL")\
    .costs(1, "part:RT0603BRD073KL")\
    .costs(1, "part:RT0805BRD0712KL")\
    .costs(1, "part:RT0805BRE0768KL")\
    .costs(1, "part:SJK-3N-8.000-3.3-100-C")\
    .costs(1, "part:SN74LVC1G02DBVR")\
    .costs(1, "part:SN74LVC1G125DBV")\
    .costs(1, "part:STM32G030K8T6")\
    .costs(1, "part:STM32G070KBT6")\
    .costs(7, "part:TCC0603X7R474K500CT")\
    .costs(6, "part:TCC0805X5R475K500FT")\
    .costs(2, "part:TP181A3-CR")\
    .costs(2, "part:TPT75176HL1-SO1R")\
    .costs(1, "part:USBLC6-2SC6")\
    .costs(1, "part:WMS14P03T1")\
    .costs(2, "part:YC164-JR-076K8L")\
    .costs("sec:smt")\
    .yields(good="board:ard:pasted", bad=("scrap:ard", "todo:ard"), passed=197, failed=3)

    shop.action("tht_ard")\
    .costs(1, "board:ard:pasted")\
    .costs(2, "part:DS1023-2x2S21")\
    .costs(1, "part:DS1023-2x5S21")\
    .costs(2, "part:DS1128-09-S8B8X")\
    .costs(3, "part:L-KLS7-TS3603B-4.3-180")\
    .costs("sec:tht")\
    .yields(good="board:ard:soldered", bad="board:ard:rework", passed=78, failed=2)

    shop.action("test_ard")\
    .costs(1, "board:ard:soldered")\
    .costs("sec:test")\
    .yields(good="board:ard:ready", bad="board:ard:rework", passed=57, failed=3)

    shop.action("rework_ard")\
    .costs(1, "board:ard:rework")\
    .costs("sec:tht")\
    .yields(1, "board:ard:soldered")

    shop.action("smt_mem")\
    .costs(1, "todo:mem")\
    .costs(1, "part:PCB-TJC-MS2-MEM-A1")\
    .costs(1, "part:23K256T-I/SN")\
    .costs(1, "part:B0520X")\
    .costs(1, "part:BD9G101-TR")\
    .costs(1, "part:BL3085A[H]")\
    .costs(4, "part:BLM21PG331SH1D")\
    .costs(1, "part:BU33TD3WG-TR")\
    .costs(1, "part:BZX84-C8V2.215")\
    .costs(1, "part:CBC3225T100KR")\
    .costs(1, "part:CC0603KRX7R9BB105")\
    .costs(3, "part:CC0805JRX7R9BB104")\
    .costs(3, "part:CC1206KKX7R9BB475")\
    .costs(12, "part:CL10B104KB8NNNC")\
    .costs(1, "part:CL21B105KBFNNNG")\
    .costs(1, "part:ERA6AEB183V")\
    .costs(3, "part:FYLS-0603BUWC")\
    .costs(1, "part:FYLS-3528RGBC")\
    .costs(1, "part:GRM188R71H153KA01D")\
    .costs(1, "part:GRM31C5C1H104JA01L")\
    .costs(2, "part:GRM31CR71E106KA12L")\
    .costs(1, "part:GRM32ER71H106KA12L")\
    .costs(1, "part:LTSTC19HE1WT")\
    .costs(1, "part:MMSZ4684")\
    .costs(2, "part:PE1206FKE470R02Z")\
    .costs(1, "part:PESD3V3L1UB")\
    .costs(1, "part:PESD5V0S1UB.115")\
    .costs(1, "part:RB060M-60")\
    .costs(4, "part:RC0603FR-070RL")\
    .costs(13, "part:RC0603FR-0710KL")\
    .costs(1, "part:RC0603FR-0713KL")\
    .costs(1, "part:RC0603FR-0722KL")\
    .costs(6, "part:RC0603FR-0722RL")\
    .costs(6, "part:RC0603FR-072KL")\
    .costs(2, "part:RC0603FR-073KL")\
    .costs(5, "part:RC0603FR-075K1L")\
    .costs(2, "part:RC0805FR-0710KL")\
    .costs(1, "part:RS3112-3.3XSF3")\
    .costs(4, "part:RT0603BRD0710KL")\
    .costs(1, "part:RT0603BRD073KL")\
    .costs(1, "part:RT0805BRD0712KL")\
    .costs(1, "part:RT0805BRE0768KL")\
    .costs(1, "part:SJK-3N-8.000-3.3-100-C")\
    .costs(1, "part:SN74LVC1G02DBVR")\
    .costs(1, "part:SN74LVC1G125DBV")\
    .costs(1, "part:STM32G030K8T6")\
    .costs(1, "part:STM32G070KBT6")\
    .costs(7, "part:TCC0603X7R474K500CT")\
    .costs(6, "part:TCC0805X5R475K500FT")\
    .costs(2, "part:TP181A3-CR")\
    .costs(2, "part:TPT75176HL1-SO1R")\
    .costs(1, "part:USBLC6-2SC6")\
    .costs(1, "part:W25Q80DVSSIG")\
    .costs(1, "part:WMS14P03T1")\
    .costs(2, "part:YC164-JR-076K8L")\
    .costs(1, "part:ZD24C08A-STGMT")\
    .costs("sec:smt")\
    .yields(good="board:mem:pasted", bad=("scrap:mem", "todo:mem"), passed=197, failed=3)

    shop.action("tht_mem")\
    .costs(1, "board:mem:pasted")\
    .costs(2, "part:DS1128-09-S8B8X")\
    .costs(3, "part:L-KLS7-TS3603B-4.3-180")\
    .costs("sec:tht")\
    .yields(good="board:mem:soldered", bad="board:mem:rework", passed=78, failed=2)

    shop.action("test_mem")\
    .costs(1, "board:mem:soldered")\
    .costs("sec:test")\
    .yields(good="board:mem:ready", bad="board:mem:rework", passed=57, failed=3)

    shop.action("rework_mem")\
    .costs(1, "board:mem:rework")\
    .costs("sec:tht")\
    .yields(1, "board:mem:soldered")

    # Kits: ips and tjc
    shop.action("pack_ips")\
    .costs(1, "todo:ips")\
    .costs(10, "board:chs:ready")\
    .costs(10, "board:mled:ready")\
    .costs(5, "board:ms:ready")\
    .costs("sec:pack")\
    .yields(1, "kit:ips:ready")

    shop.action("pack_tjc")\
    .costs(1, "todo:tjc")\
    .costs(1, "board:atm:ready")\
    .costs(1, "board:ard:ready")\
    .costs(1, "board:mem:ready")\
    .costs("sec:pack")\
    .yields(1, "kit:tjc:ready")

    # -----------------------------------------------------------------------
    # 2. Workforce & Shifts (UTC, US Federal Holidays)
    # -----------------------------------------------------------------------

    # Maya: primary SMT lead (08:00-15:00), out on Dec year-end PTO and Jul reflow PM.
    shop.inflow("08:00:00")\
    .sans_weekends()\
    .sans_holidays()\
    .sans("2026-12-28/2026-12-31")\
    .sans("2027-07-28/2027-07-30")\
    .add("PT7H", "sec:smt:maya")

    shop.expire("15:00:00")\
    .sans_weekends()\
    .sans_holidays()\
    .sans("2026-12-28/2026-12-31")\
    .sans("2027-07-28/2027-07-30")\
    .zero("sec:*:maya")

    # Liam: cross-trained day tech (08:00-15:00 THT + Pack every workday;
    # 13:00-15:00 SMT assist suppressed during Jul reflow PM so downstream WIP drains).
    shop.inflow("08:00:00")\
    .sans_weekends()\
    .sans_holidays()\
    .add("PT7H", "sec:pack:liam")\
    .add("PT7H", "sec:tht:liam")

    shop.inflow("13:00:00")\
    .sans_weekends()\
    .sans_holidays()\
    .sans("2027-07-28/2027-07-30")\
    .add("PT2H", "sec:smt:liam")

    shop.expire("15:00:00")\
    .sans_weekends()\
    .sans_holidays()\
    .zero("sec:*:liam")

    # Nora: evening test specialist (16:00-23:00 inside the same UTC day).
    shop.inflow("16:00:00").sans_weekends().sans_holidays().add("PT7H", "sec:test:nora")
    shop.expire("23:00:00").sans_weekends().sans_holidays().zero("sec:*:nora")

    # Omar: Q4 flex SMT operator (Tue & Thu 08:00-15:00 across Oct-Nov 2027, sans holidays).
    shop.inflow("R9/2027-10-05T08:00:00/P7D").sans_holidays().add("PT7H", "sec:smt:omar")
    shop.expire("R9/2027-10-05T15:00:00/P7D").sans_holidays().zero("sec:*:omar")
    shop.inflow("R8/2027-10-07T08:00:00/P7D").sans_holidays().add("PT7H", "sec:smt:omar")
    shop.expire("R8/2027-10-07T15:00:00/P7D").sans_holidays().zero("sec:*:omar")

    # Targeted Saturday overtime recovery shifts (08:00-16:00 day crew + 16:00-22:00 test).

    # 2027-02-20 — Post-LNY PCB recovery
    shop.inflow("2027-02-20 08:00:00")\
    .add("PT8H", "sec:smt:maya")\
    .add("PT8H", "sec:smt:omar")\
    .add("PT8H", "sec:pack:liam")\
    .add("PT8H", "sec:tht:liam")\
    .add("PT8H", "sec:smt:liam")
    shop.expire("2027-02-20 16:00:00").zero("sec:*:maya", "sec:*:omar", "sec:*:liam")
    shop.inflow("2027-02-20 16:00:00").add("PT6H", "sec:test:nora")
    shop.expire("2027-02-20 22:00:00").zero("sec:*:nora")

    # 2027-06-26 — Post-STM32 quarantine recovery
    shop.inflow("2027-06-26 08:00:00")\
    .add("PT8H", "sec:smt:maya")\
    .add("PT8H", "sec:smt:omar")\
    .add("PT8H", "sec:pack:liam")\
    .add("PT8H", "sec:tht:liam")\
    .add("PT8H", "sec:smt:liam")
    shop.expire("2027-06-26 16:00:00").zero("sec:*:maya", "sec:*:omar", "sec:*:liam")
    shop.inflow("2027-06-26 16:00:00").add("PT6H", "sec:test:nora")
    shop.expire("2027-06-26 22:00:00").zero("sec:*:nora")

    # 2027-09-25 — Post-BD9G101 cross-family recovery
    shop.inflow("2027-09-25 08:00:00")\
    .add("PT8H", "sec:smt:maya")\
    .add("PT8H", "sec:smt:omar")\
    .add("PT8H", "sec:pack:liam")\
    .add("PT8H", "sec:tht:liam")\
    .add("PT8H", "sec:smt:liam")
    shop.expire("2027-09-25 16:00:00").zero("sec:*:maya", "sec:*:omar", "sec:*:liam")
    shop.inflow("2027-09-25 16:00:00").add("PT6H", "sec:test:nora")
    shop.expire("2027-09-25 22:00:00").zero("sec:*:nora")

    # 2027-10-16 — Q4 peak surge
    shop.inflow("2027-10-16 08:00:00")\
    .add("PT8H", "sec:smt:maya")\
    .add("PT8H", "sec:smt:omar")\
    .add("PT8H", "sec:pack:liam")\
    .add("PT8H", "sec:tht:liam")\
    .add("PT8H", "sec:smt:liam")
    shop.expire("2027-10-16 16:00:00").zero("sec:*:maya", "sec:*:omar", "sec:*:liam")
    shop.inflow("2027-10-16 16:00:00").add("PT6H", "sec:test:nora")
    shop.expire("2027-10-16 22:00:00").zero("sec:*:nora")

    # 2027-11-13 — Q4 institutional drop burn-down
    shop.inflow("2027-11-13 08:00:00")\
    .add("PT8H", "sec:smt:maya")\
    .add("PT8H", "sec:smt:omar")\
    .add("PT8H", "sec:pack:liam")\
    .add("PT8H", "sec:tht:liam")\
    .add("PT8H", "sec:smt:liam")
    shop.expire("2027-11-13 16:00:00").zero("sec:*:maya", "sec:*:omar", "sec:*:liam")
    shop.inflow("2027-11-13 16:00:00").add("PT6H", "sec:test:nora")
    shop.expire("2027-11-13 22:00:00").zero("sec:*:nora")

    # -----------------------------------------------------------------------
    # 3. Demand (Weekly Staggered Cadence, Seasonal Ramps, Institutional Drops)
    # -----------------------------------------------------------------------

    # Baseline weekly cadence: 10 TJC every Tuesday 08:15, 2 IPS every Wednesday 08:15 (52 weeks).
    shop.inflow("R52/2026-12-01T08:15:00/P7D")\
    .add(10, "todo:tjc")\
    .add(10, "todo:atm")\
    .add(10, "todo:ard")\
    .add(10, "todo:mem")

    shop.inflow("R52/2026-12-02T08:15:00/P7D")\
    .add(2, "todo:ips")\
    .add(20, "todo:chs")\
    .add(20, "todo:mled")\
    .add(10, "todo:ms")

    # Spring TJC uplift: +2 kits/week across Mar-May (13 Tuesdays: Mar 2 .. May 25).
    shop.inflow("R13/2027-03-02T08:15:00/P7D")\
    .add(2, "todo:tjc")\
    .add(2, "todo:atm")\
    .add(2, "todo:ard")\
    .add(2, "todo:mem")

    # Q4 peak seasonal ramp: +5 TJC/week (8 Tuesdays Oct 5..Nov 23) and +1 IPS/week (8 Wednesdays Oct 6..Nov 24).
    shop.inflow("R8/2027-10-05T08:15:00/P7D")\
    .add(5, "todo:tjc")\
    .add(5, "todo:atm")\
    .add(5, "todo:ard")\
    .add(5, "todo:mem")

    shop.inflow("R8/2027-10-06T08:15:00/P7D")\
    .add(1, "todo:ips")\
    .add(10, "todo:chs")\
    .add(10, "todo:mled")\
    .add(5, "todo:ms")

    # Event 1: Year-end closeout surge (+4 ips, +6 tjc).
    shop.inflow("2026-12-07 08:30:00")\
    .add(4, "todo:ips")\
    .add(6, "todo:tjc")\
    .add(40, "todo:chs")\
    .add(40, "todo:mled")\
    .add(20, "todo:ms")\
    .add(6, "todo:atm")\
    .add(6, "todo:ard")\
    .add(6, "todo:mem")

    # Mid-year field rollout (+4 ips, +12 tjc).
    shop.inflow("2027-05-03 08:30:00")\
    .add(4, "todo:ips")\
    .add(12, "todo:tjc")\
    .add(40, "todo:chs")\
    .add(40, "todo:mled")\
    .add(20, "todo:ms")\
    .add(12, "todo:atm")\
    .add(12, "todo:ard")\
    .add(12, "todo:mem")

    # Q4 flagship deployment (+5 ips, +14 tjc).
    shop.inflow("2027-11-03 08:30:00")\
    .add(5, "todo:ips")\
    .add(14, "todo:tjc")\
    .add(50, "todo:chs")\
    .add(50, "todo:mled")\
    .add(25, "todo:ms")\
    .add(14, "todo:atm")\
    .add(14, "todo:ard")\
    .add(14, "todo:mem")

    # -----------------------------------------------------------------------
    # 4. Supply Chain — Baseline Tiered Replenishment (Tuesdays 07:30 UTC)
    # -----------------------------------------------------------------------

    # Tier 1: passive components — 28-day bulk reel drops (50 parts, Dec 29 .. Nov 30).
    shop.inflow("R13/2026-12-29T07:30:00/P28D")\
    .add(75, "part:3296W-1-202LF")\
    .add(1100, "part:BLM21PG331SH1D")\
    .add(300, "part:CBC3225T100KR")\
    .add(300, "part:CC0603KRX7R9BB105")\
    .add(1400, "part:CC0805JRX7R9BB104")\
    .add(900, "part:CC1206KKX7R9BB475")\
    .add(125, "part:CDL050M102JGBPKKKV00R")\
    .add(75, "part:CL10B102JB8NNNC")\
    .add(4200, "part:CL10B104KB8NNNC")\
    .add(250, "part:CL10C470JB8NNNC")\
    .add(450, "part:CL21B105KBFNNNG")\
    .add(300, "part:ERA6AEB183V")\
    .add(300, "part:GRM188R71H153KA01D")\
    .add(125, "part:GRM188Z71E225KE43D")\
    .add(300, "part:GRM31C5C1H104JA01L")\
    .add(600, "part:GRM31CR71E106KA12L")\
    .add(300, "part:GRM32ER71H106KA12L")\
    .add(600, "part:PE1206FKE470R02Z")\
    .add(1100, "part:RC0603FR-070RL")\
    .add(4000, "part:RC0603FR-0710KL")\
    .add(300, "part:RC0603FR-0713KL")\
    .add(400, "part:RC0603FR-071KL")\
    .add(250, "part:RC0603FR-0720KL")\
    .add(300, "part:RC0603FR-0722KL")\
    .add(1400, "part:RC0603FR-0722RL")\
    .add(700, "part:RC0603FR-072KL")\
    .add(250, "part:RC0603FR-0739KL")\
    .add(250, "part:RC0603FR-073K9L")\
    .add(350, "part:RC0603FR-073KL")\
    .add(250, "part:RC0603FR-074K7L")\
    .add(1500, "part:RC0603FR-075K1L")\
    .add(700, "part:RC0805FR-0710KL")\
    .add(250, "part:RC0805FR-0710RL")\
    .add(125, "part:RC0805FR-0712KL")\
    .add(75, "part:RC0805FR-071K1L")\
    .add(125, "part:RC0805FR-071KL")\
    .add(75, "part:RC0805JR-0724KL")\
    .add(450, "part:RC1206FR-072RL")\
    .add(700, "part:RT0603BRD0710KL")\
    .add(200, "part:RT0603BRD073KL")\
    .add(300, "part:RT0805BRD0712KL")\
    .add(300, "part:RT0805BRE0768KL")\
    .add(450, "part:SRF0504-102Y")\
    .add(900, "part:SWPA4018S221MT")\
    .add(75, "part:TCC0603X5R475K250CT")\
    .add(2100, "part:TCC0603X7R474K500CT")\
    .add(1600, "part:TCC0805X5R475K500FT")\
    .add(250, "part:YC164-JR-072KL")\
    .add(125, "part:YC164-JR-073K9L")\
    .add(450, "part:YC164-JR-076K8L")

    # Tier 2: active & mechanical components — 14-day distributor drops (50 non-disrupted parts, Dec 15 .. Nov 30).
    shop.inflow("R26/2026-12-15T07:30:00/P14D")\
    .add(90, "part:215079-4")\
    .add(30, "part:23K256T-I/SN")\
    .add(120, "part:338068-8")\
    .add(60, "part:AO4485")\
    .add(90, "part:ASE-8.000MHZ-LC-T")\
    .add(90, "part:B0520X")\
    .add(90, "part:BL3085A[H]")\
    .add(140, "part:BU33TD3WG-TR")\
    .add(30, "part:BZX84-C24.215")\
    .add(175, "part:BZX84-C8V2.215")\
    .add(60, "part:DS1023-2x2S21")\
    .add(30, "part:DS1023-2x5S21")\
    .add(175, "part:DS1128-09-S8B8X")\
    .add(120, "part:DTC143ECA")\
    .add(225, "part:ESDALC6V1W5")\
    .add(60, "part:FYLS-0603BPGC")\
    .add(90, "part:FYLS-0603BUWC")\
    .add(140, "part:FYLS-3528RGBC")\
    .add(60, "part:IP4220CZ6")\
    .add(120, "part:JMTP440P04A")\
    .add(120, "part:L-KLS1-201-14-S-B")\
    .add(140, "part:L-KLS1-204FV-04-R")\
    .add(90, "part:L-KLS1-204FV-08-R")\
    .add(425, "part:L-KLS7-TS3603B-4.3-180")\
    .add(90, "part:LTSTC19HE1WT")\
    .add(120, "part:MMBTA56LT1G")\
    .add(250, "part:MMSZ4684")\
    .add(90, "part:PESD3V3L1UB")\
    .add(140, "part:PESD5V0S1UB.115")\
    .add(225, "part:PT4115")\
    .add(375, "part:RB060M-60")\
    .add(90, "part:RS3007-3.3AYF3")\
    .add(90, "part:RS3112-3.3XSF3")\
    .add(60, "part:SJK-3N-8.000-3.3-100-C")\
    .add(60, "part:SMF40A")\
    .add(90, "part:SN74LVC1G02DBVR")\
    .add(140, "part:SN74LVC1G125DBV")\
    .add(60, "part:STM32F405RG")\
    .add(60, "part:STM32G030K6x")\
    .add(60, "part:STM32G030K8T6")\
    .add(60, "part:STM32G070KBT6")\
    .add(60, "part:STPS2L60A")\
    .add(60, "part:THVD2410DR")\
    .add(225, "part:THVD2450DR")\
    .add(175, "part:TP181A3-CR")\
    .add(175, "part:TPT75176HL1-SO1R")\
    .add(90, "part:USBLC6-2SC6")\
    .add(30, "part:W25Q80DVSSIG")\
    .add(90, "part:WMS14P03T1")\
    .add(30, "part:ZD24C08A-STGMT")

    # Tier 3: bare PCBs & specialty sensors — 28-day fab/allocation drops (7 non-disrupted parts, Dec 29 .. Nov 30).
    shop.inflow("R13/2026-12-29T07:30:00/P28D")\
    .add(55, "part:HP203B")\
    .add(110, "part:PCB-IPS-H2-MLED-A1")\
    .add(55, "part:PCB-IPS-H2-MS-A1")\
    .add(55, "part:PCB-TJC-MS2-ARD-A1")\
    .add(55, "part:PCB-TJC-MS2-ATM-A2")\
    .add(55, "part:PCB-TJC-MS2-MEM-A1")\
    .add(55, "part:SHT30-DIS-B")

    # Q4 pre-build buffer for non-disrupted Tier 3 parts.
    shop.inflow("2027-09-28 07:30:00")\
    .add(30, "part:HP203B")\
    .add(60, "part:PCB-IPS-H2-MLED-A1")\
    .add(30, "part:PCB-IPS-H2-MS-A1")\
    .add(30, "part:PCB-TJC-MS2-ARD-A1")\
    .add(30, "part:PCB-TJC-MS2-ATM-A2")\
    .add(30, "part:PCB-TJC-MS2-MEM-A1")\
    .add(30, "part:SHT30-DIS-B")

    # -----------------------------------------------------------------------
    # 5. Supply Chain — Engineered Disruptions, Recall & Expedites
    # -----------------------------------------------------------------------

    # Event 2: Lunar New Year Bare-PCB Fab Slip (part:PCB-IPS-H2-CHS-A2)
    # Baseline demand: 20 chs/wk (80/28d) + Dec 7 rush (+40) + May (+40) + Q4 (+130).
    # Opening 135 covers Dec; skipping Jan 26 stalls smt_chs around Feb 3 until Feb 18 air freight.
    shop.inflow("R13/2026-12-29T07:30:00/P28D")\
    .sans("2027-01-26")\
    .add(90, "part:PCB-IPS-H2-CHS-A2")
    shop.inflow("2027-02-18 09:00:00").add(100, "part:PCB-IPS-H2-CHS-A2")  # Air-freight recovery lot
    shop.inflow("2027-04-27 07:30:00").add(45, "part:PCB-IPS-H2-CHS-A2")   # Pre-May rollout fab lot
    shop.inflow("2027-09-28 07:30:00").add(145, "part:PCB-IPS-H2-CHS-A2")  # Pre-Q4 fab release

    # Event 3: Sensirion CO2 Sensor Allocation Delay (part:SCD41-D-R2)
    # Baseline demand: 10/wk (40/28d), rising to 12/wk in Mar-May.
    # Skipping Mar 23 starves tht_atm around Apr 1 while smt_atm keeps pasting until Apr 19 air freight.
    shop.inflow("R13/2026-12-29T07:30:00/P28D")\
    .sans("2027-03-23")\
    .add(44, "part:SCD41-D-R2")
    shop.inflow("2027-04-19 10:00:00").add(65, "part:SCD41-D-R2")  # Air-freighted allocation release
    shop.inflow("2027-05-04 07:30:00").add(20, "part:SCD41-D-R2")  # Mid-year field rollout allocation
    shop.inflow("2027-09-28 07:30:00").add(80, "part:SCD41-D-R2")  # Q4 seasonal sensor allocation

    # Event 4: Quarantined MCU Lot Recall (part:STM32G030F6Px) + Split Expedite
    # Used on all 3 ips-h2 boards (25/kit). Mon Jun 7 10:30 QA quarantine zeroes all on-hand stock
    # mid-shift and Jun 15 drop is held for lot audit; partial broker tray Jun 14 + certified reel Jun 22.
    shop.inflow("R26/2026-12-15T07:30:00/P14D")\
    .sans("2027-06-15")\
    .add(120, "part:STM32G030F6Px")
    shop.expire("2027-06-07 10:30:00").zero("part:STM32G030F6Px")
    shop.inflow("2027-06-14 09:00:00").add(80, "part:STM32G030F6Px")   # Emergency partial broker tray
    shop.inflow("2027-06-22 09:00:00").add(260, "part:STM32G030F6Px")  # Certified replacement reel
    shop.inflow("2027-09-28 07:30:00").add(260, "part:STM32G030F6Px")  # Q4 surge buffer

    # Event 6: Cross-Family Power-IC Crunch (part:BD9G101-TR)
    # Used on chs (10/ips) + atm/ard/mem (3/tjc). Skipping Aug 24 and Sep 7 drops drives stock
    # to 0 around Sep 1, stalling both kit families until consolidated expedite lands Sep 17.
    shop.inflow("R26/2026-12-15T07:30:00/P14D")\
    .sans("2027-08-24/2027-09-08")\
    .add(106, "part:BD9G101-TR")
    shop.inflow("2027-05-04 07:30:00").add(80, "part:BD9G101-TR")   # Mid-year rollout supplement
    shop.inflow("2027-09-17 09:00:00").add(310, "part:BD9G101-TR")  # Consolidated recovery expedite
    shop.inflow("2027-09-28 07:30:00").add(280, "part:BD9G101-TR")  # Q4 surge pre-allocation

    # -----------------------------------------------------------------------
    # 6. Opening Inventory & Reset
    # -----------------------------------------------------------------------

    shop.reset(
        t0=int(START_DT.timestamp()),
        initial={
            "part:215079-4": 250,
            "part:23K256T-I/SN": 90,
            "part:3296W-1-202LF": 125,
            "part:338068-8": 350,
            "part:AO4485": 175,
            "part:ASE-8.000MHZ-LC-T": 250,
            "part:B0520X": 250,
            "part:BD9G101-TR": 195,  # Event 6: cross-family power-IC crunch
            "part:BL3085A[H]": 250,
            "part:BLM21PG331SH1D": 2200,
            "part:BU33TD3WG-TR": 425,
            "part:BZX84-C24.215": 90,
            "part:BZX84-C8V2.215": 500,
            "part:CBC3225T100KR": 600,
            "part:CC0603KRX7R9BB105": 600,
            "part:CC0805JRX7R9BB104": 2700,
            "part:CC1206KKX7R9BB475": 1600,
            "part:CDL050M102JGBPKKKV00R": 250,
            "part:CL10B102JB8NNNC": 125,
            "part:CL10B104KB8NNNC": 8100,
            "part:CL10C470JB8NNNC": 450,
            "part:CL21B105KBFNNNG": 900,
            "part:DS1023-2x2S21": 175,
            "part:DS1023-2x5S21": 90,
            "part:DS1128-09-S8B8X": 500,
            "part:DTC143ECA": 350,
            "part:ERA6AEB183V": 600,
            "part:ESDALC6V1W5": 675,
            "part:FYLS-0603BPGC": 175,
            "part:FYLS-0603BUWC": 250,
            "part:FYLS-3528RGBC": 425,
            "part:GRM188R71H153KA01D": 600,
            "part:GRM188Z71E225KE43D": 250,
            "part:GRM31C5C1H104JA01L": 600,
            "part:GRM31CR71E106KA12L": 1100,
            "part:GRM32ER71H106KA12L": 600,
            "part:HP203B": 95,
            "part:IP4220CZ6": 175,
            "part:JMTP440P04A": 350,
            "part:L-KLS1-201-14-S-B": 350,
            "part:L-KLS1-204FV-04-R": 425,
            "part:L-KLS1-204FV-08-R": 250,
            "part:L-KLS7-TS3603B-4.3-180": 1225,
            "part:LTSTC19HE1WT": 250,
            "part:MMBTA56LT1G": 350,
            "part:MMSZ4684": 750,
            "part:PCB-IPS-H2-CHS-A2": 135,  # Event 2: LNY bare-PCB fab slip
            "part:PCB-IPS-H2-MLED-A1": 190,
            "part:PCB-IPS-H2-MS-A1": 95,
            "part:PCB-TJC-MS2-ARD-A1": 95,
            "part:PCB-TJC-MS2-ATM-A2": 95,
            "part:PCB-TJC-MS2-MEM-A1": 95,
            "part:PE1206FKE470R02Z": 1100,
            "part:PESD3V3L1UB": 250,
            "part:PESD5V0S1UB.115": 425,
            "part:PT4115": 675,
            "part:RB060M-60": 1075,
            "part:RC0603FR-070RL": 2200,
            "part:RC0603FR-0710KL": 7800,
            "part:RC0603FR-0713KL": 600,
            "part:RC0603FR-071KL": 800,
            "part:RC0603FR-0720KL": 450,
            "part:RC0603FR-0722KL": 600,
            "part:RC0603FR-0722RL": 2700,
            "part:RC0603FR-072KL": 1300,
            "part:RC0603FR-0739KL": 450,
            "part:RC0603FR-073K9L": 450,
            "part:RC0603FR-073KL": 700,
            "part:RC0603FR-074K7L": 450,
            "part:RC0603FR-075K1L": 2900,
            "part:RC0805FR-0710KL": 1300,
            "part:RC0805FR-0710RL": 450,
            "part:RC0805FR-0712KL": 250,
            "part:RC0805FR-071K1L": 125,
            "part:RC0805FR-071KL": 250,
            "part:RC0805JR-0724KL": 125,
            "part:RC1206FR-072RL": 900,
            "part:RS3007-3.3AYF3": 250,
            "part:RS3112-3.3XSF3": 250,
            "part:RT0603BRD0710KL": 1300,
            "part:RT0603BRD073KL": 350,
            "part:RT0805BRD0712KL": 600,
            "part:RT0805BRE0768KL": 600,
            "part:SCD41-D-R2": 54,  # Event 3: CO2 sensor allocation delay
            "part:SHT30-DIS-B": 95,
            "part:SJK-3N-8.000-3.3-100-C": 175,
            "part:SMF40A": 175,
            "part:SN74LVC1G02DBVR": 250,
            "part:SN74LVC1G125DBV": 425,
            "part:SRF0504-102Y": 900,
            "part:STM32F405RG": 175,
            "part:STM32G030F6Px": 280,  # Event 4: MCU lot quarantine recall
            "part:STM32G030K6x": 175,
            "part:STM32G030K8T6": 175,
            "part:STM32G070KBT6": 175,
            "part:STPS2L60A": 175,
            "part:SWPA4018S221MT": 1800,
            "part:TCC0603X5R475K250CT": 125,
            "part:TCC0603X7R474K500CT": 4100,
            "part:TCC0805X5R475K500FT": 3000,
            "part:THVD2410DR": 175,
            "part:THVD2450DR": 675,
            "part:TP181A3-CR": 500,
            "part:TPT75176HL1-SO1R": 500,
            "part:USBLC6-2SC6": 250,
            "part:W25Q80DVSSIG": 90,
            "part:WMS14P03T1": 250,
            "part:YC164-JR-072KL": 450,
            "part:YC164-JR-073K9L": 250,
            "part:YC164-JR-076K8L": 900,
            "part:ZD24C08A-STGMT": 90,
        },
    )
    return shop


def run_scenario_b(*, seed: int = SEED, policy: str = "pull") -> Shop:
    """Simulate the full 365-day Scenario B run (2026-12-01 -> 2027-12-01) and return Shop."""
    shop = build_scenario_b(seed=seed, policy=policy)
    shop.run_until(int(END_DT.timestamp()))
    return shop
