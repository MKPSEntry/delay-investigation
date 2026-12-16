"""
Generate a synthetic, deliberately messy extract of warehouse order timings.

All identifiers, volumes and timings are invented. No real order, employee or
system data is used.

The extract has one row per order (a "fulfilment") with four timestamps:

  released_at  the order was released to the warehouse
  picked_at    picking was confirmed in the system
  packed_at    packing was confirmed in the system
  shipped_at   the shipment was confirmed in the system

The story built into the data: orders take longer to get through the system at busy
times, because the processing queue backs up. On 14 April 2026 extra processing
capacity goes live, and the system-driven waits drop suddenly. Human steps, such as
picking, are unchanged, and order volumes are the same before and after.

Faults are added while the data is created, the way they appear in real exports.
src/clean_data.py is the script that fixes them.

Run from the project root:  python src/generate_raw_data.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"

SEED = 42
BASE_ORDERS = 1000                       # average orders on a normal weekday
START, END = "2026-03-02", "2026-05-29"
GO_LIVE = pd.Timestamp("2026-04-14 07:00")   # extra processing capacity goes live
BANK_HOLIDAYS = ["2026-04-03", "2026-04-06", "2026-05-04", "2026-05-25"]
SPIKE_DAYS = {"2026-03-25": 1.8, "2026-05-14": 1.8}   # one promotion before, one after
DAY_OF_WEEK_FACTOR = [1.15, 1.05, 1.00, 0.95, 0.85]   # Monday to Friday

RELEASE_HOURS = np.arange(8, 17)
RELEASE_HOUR_WEIGHTS = np.array([0.06, 0.12, 0.15, 0.15, 0.13, 0.12, 0.12, 0.10, 0.05])

TIMESTAMP_COLUMNS = ["released_at", "picked_at", "packed_at", "shipped_at"]


def working_days():
    days = pd.bdate_range(START, END)
    return days[~days.isin(pd.to_datetime(BANK_HOLIDAYS))]


# ------------------------------------------------------------------ the underlying truth
def build_truth(rng, base_orders=BASE_ORDERS):
    """One row per order with the correct timestamps, before any faults are added."""
    days = working_days()

    # Orders released each day, with a lunchtime-heavy profile
    parts = []
    for day in days:
        factor = (DAY_OF_WEEK_FACTOR[day.dayofweek]
                  * SPIKE_DAYS.get(day.strftime("%Y-%m-%d"), 1.0)
                  * rng.lognormal(0, 0.06))
        n = rng.poisson(base_orders * factor)
        hours = rng.choice(RELEASE_HOURS, size=n, p=RELEASE_HOUR_WEIGHTS)
        seconds = rng.integers(0, 3600, size=n)
        parts.append(day + pd.to_timedelta(hours * 3600 + seconds, unit="s"))
    released = parts[0].append(parts[1:]).sort_values()
    n = len(released)

    lines = np.clip(1 + rng.poisson(2.2, n), 1, 25)
    station = rng.integers(1, 9, n)

    # Picking is a human step: unchanged before and after go-live
    pick_minutes = rng.lognormal(np.log(8 + 1.5 * lines), 0.45)
    picked = pd.Series(released + pd.to_timedelta(pick_minutes * 60, unit="s"))

    # Orders picked after 17:00 are carried over and picked the next working morning
    last_day = days[-1]
    late = (picked.dt.hour >= 17) & (picked.dt.normalize() < last_day)
    if late.any():
        next_day = days[np.minimum(days.searchsorted(picked[late].dt.normalize(), side="right"),
                                   len(days) - 1)]
        picked.loc[late] = (next_day + pd.to_timedelta(8 * 3600 + rng.integers(0, 5400, late.sum()),
                                                        unit="s")).to_numpy()

    # Packing is a human step too. The packer scans the parcel; the system then takes
    # a moment to confirm it, and that wait is the system-driven part
    pack_minutes = (1.4 + 0.3 * lines) * rng.lognormal(0, 0.4, n)
    pack_scan = picked + pd.to_timedelta(pack_minutes * 60, unit="s")

    # Load = how many orders are being packed in the same clock hour
    hour_bin = pack_scan.dt.floor("h")
    load = hour_bin.map(hour_bin.value_counts()).to_numpy()
    after = (pack_scan >= GO_LIVE).to_numpy()

    # System wait to confirm packing: grows with load before go-live, tiny and flat after
    wait_median = np.where(after, 5.0, 30 + 0.9 * load)
    wait_sigma = np.where(after, 0.30, 0.35)
    pack_wait = np.clip(rng.lognormal(np.log(wait_median), wait_sigma), 1, None)
    packed = pack_scan + pd.to_timedelta(pack_wait, unit="s")

    # System time to confirm shipment (label creation): same pattern
    ship_median = np.where(after, 5.0, 15 + 0.4 * load)
    ship_sigma = np.where(after, 0.30, 0.35)
    ship_wait = np.clip(rng.lognormal(np.log(ship_median), ship_sigma), 1, None)
    shipped = packed + pd.to_timedelta(ship_wait, unit="s")

    truth = pd.DataFrame({
        "fulfilment_id": [f"IF-{200001 + i}" for i in range(n)],
        "released_at": pd.Series(released).dt.floor("s").to_numpy(),
        "picked_at": picked.dt.floor("s").to_numpy(),
        "packed_at": packed.dt.floor("s").to_numpy(),
        "shipped_at": shipped.dt.floor("s").to_numpy(),
        "lines": lines,
        "pack_station": [f"Station {s}" for s in station],
    })
    return truth


# ------------------------------------------------------------------ the faults
def make_raw_extract(truth, rng):
    raw = truth.copy()
    n = len(raw)

    def pick(rate, size=None):
        return rng.random(n if size is None else size) < rate

    # Timestamps entered out of order: picked and packed swapped (~0.2%)
    swap = pick(0.002)
    raw.loc[swap, ["picked_at", "packed_at"]] = raw.loc[swap, ["packed_at", "picked_at"]].to_numpy()

    # Timestamps exported as text, ~6% of cells in DD/MM/YYYY format
    for col in TIMESTAMP_COLUMNS:
        text = raw[col].dt.strftime("%Y-%m-%d %H:%M:%S").astype(object)
        uk = pick(0.06)
        text[uk] = raw.loc[uk, col].dt.strftime("%d/%m/%Y %H:%M:%S")
        raw[col] = text

    # Blank timestamps: system hadn't recorded the step (~0.2-0.4%)
    raw.loc[pick(0.002), "picked_at"] = np.nan
    raw.loc[pick(0.003), "packed_at"] = np.nan
    raw.loc[pick(0.004), "shipped_at"] = np.nan

    # Station labels with inconsistent case and spacing (~3%)
    station = raw["pack_station"].astype(object)
    mask = pick(0.03)
    station[mask] = [rng.choice([s.lower(), s.upper(), s.replace(" ", "  "), s + " "])
                     for s in raw.loc[mask, "pack_station"]]
    raw["pack_station"] = station

    # Test orders left in the live system (~0.1%)
    tests = raw.sample(frac=0.001, random_state=int(rng.integers(1_000_000))).copy()
    tests["fulfilment_id"] = [f"TEST-{i + 1:03d}" for i in range(len(tests))]
    raw = pd.concat([raw, tests])

    # Exact duplicate rows from the export (~0.3%)
    dupes = raw.sample(frac=0.003, random_state=int(rng.integers(1_000_000)))
    raw = pd.concat([raw, dupes])

    return raw.sample(frac=1, random_state=int(rng.integers(1_000_000))).reset_index(drop=True)


def generate(seed=SEED, base_orders=BASE_ORDERS):
    """Return (raw, truth). `truth` holds the correct values and is only used by the
    tests, to check that cleaning recovers them."""
    rng = np.random.default_rng(seed)
    truth = build_truth(rng, base_orders)
    return make_raw_extract(truth, rng), truth


def main():
    raw, _ = generate()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    raw.to_csv(RAW_DIR / "raw_fulfilment_events.csv", index=False)
    print(f"raw_fulfilment_events.csv: {len(raw):,} rows")


if __name__ == "__main__":
    main()
