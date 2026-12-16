"""
Clean the raw warehouse timing extract and work out how long each stage took.

Reads   data/raw/raw_fulfilment_events.csv
Writes  data/clean/clean_fulfilments.csv   one row per order, with timestamps and stage durations
        data/clean/cleaning_log.csv        every fault found, how many rows it touched, and what was done

Every rule is logged so the cleaning can be reviewed and challenged. Where a value
cannot be recovered (a blank timestamp, say) the row is removed rather than guessed.

Run from the project root:  python src/clean_data.py
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
CLEAN_DIR = ROOT / "data" / "clean"

TIMESTAMP_COLUMNS = ["released_at", "picked_at", "packed_at", "shipped_at"]
ISO_FORMAT = "%Y-%m-%d %H:%M:%S"
UK_FORMAT = "%d/%m/%Y %H:%M:%S"


def _log(log, issue, rows, action):
    log.append({"issue": issue, "rows affected": int(rows), "action": action})


def clean(raw):
    """Clean the extract. Returns (clean DataFrame, log as a DataFrame)."""
    log = []
    df = raw.copy()

    # 1. Exact duplicate rows from the export
    n = df.duplicated().sum()
    df = df.drop_duplicates()
    _log(log, "Exact duplicate rows", n, "Removed")

    # 2. Test orders left in the live system
    test = df["fulfilment_id"].str.upper().str.startswith("TEST")
    df = df[~test]
    _log(log, "Test orders (ID starts with TEST)", test.sum(), "Removed")

    # 3. Pack station labels: spelling, case and spacing
    station = df["pack_station"].str.strip().str.replace(r"\s+", " ", regex=True).str.title()
    n = (df["pack_station"] != station).sum()
    df["pack_station"] = station
    _log(log, "Inconsistent pack station labels", n, "Standardised to 'Station N'")

    # 4. Timestamps: two text formats (YYYY-MM-DD and DD/MM/YYYY), plus blanks
    uk_rows = pd.Series(False, index=df.index)
    for col in TIMESTAMP_COLUMNS:
        iso = pd.to_datetime(df[col], format=ISO_FORMAT, errors="coerce")
        uk = pd.to_datetime(df[col], format=UK_FORMAT, errors="coerce")
        parsed = iso.fillna(uk)
        if (parsed.isna() & df[col].notna()).any():
            raise ValueError(f"Unrecognised timestamp format in {col}")
        uk_rows |= uk.notna()
        df[col] = parsed
    _log(log, "Timestamps in DD/MM/YYYY format", uk_rows.sum(), "Converted to real timestamps")

    # 5. Blank timestamps. A missing step time can't be reliably guessed, so the row is removed.
    blank = df[TIMESTAMP_COLUMNS].isna().any(axis=1)
    df = df[~blank]
    _log(log, "Blank timestamp (step not recorded)", blank.sum(), "Removed")

    # 6. Timestamps out of order: the steps must happen released -> picked -> packed -> shipped.
    #    If not, we can't tell which timestamp is wrong, so the row is removed.
    bad = ((df["picked_at"] < df["released_at"]) | (df["packed_at"] < df["picked_at"])
           | (df["shipped_at"] < df["packed_at"]))
    df = df[~bad]
    _log(log, "Timestamps out of order", bad.sum(), "Removed")

    if not df["fulfilment_id"].is_unique:
        raise ValueError("Repeated fulfilment IDs remain")

    # 7. Stage durations
    df["release_to_pick_min"] = (df["picked_at"] - df["released_at"]).dt.total_seconds() / 60
    df["pick_to_pack_min"] = (df["packed_at"] - df["picked_at"]).dt.total_seconds() / 60
    df["pack_to_ship_sec"] = (df["shipped_at"] - df["packed_at"]).dt.total_seconds()

    df = df.sort_values("released_at").reset_index(drop=True)
    return df, pd.DataFrame(log)


def main():
    raw = pd.read_csv(RAW_DIR / "raw_fulfilment_events.csv")
    clean_df, log = clean(raw)

    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    clean_df.to_csv(CLEAN_DIR / "clean_fulfilments.csv", index=False)
    log.to_csv(CLEAN_DIR / "cleaning_log.csv", index=False)

    distinct = len(raw.drop_duplicates())
    print(log.to_string(index=False))
    print(f"\nKept {len(clean_df):,} of {distinct:,} distinct rows ({len(clean_df) / distinct:.1%}).")


if __name__ == "__main__":
    main()
