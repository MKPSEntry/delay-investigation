"""
Check that cleaning recovers the correct values from deliberately messy data.

Run from the project root:  python -m pytest
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import clean_data  # noqa: E402
import generate_raw_data as gen  # noqa: E402

TIMESTAMPS = ["released_at", "picked_at", "packed_at", "shipped_at"]


def _run(seed=1, base_orders=120):
    raw, truth = gen.generate(seed=seed, base_orders=base_orders)
    clean, log = clean_data.clean(raw)
    return raw, truth, clean, log


def test_raw_data_really_is_messy():
    raw, *_ = _run()
    assert raw.duplicated().any()
    assert raw[TIMESTAMPS].isna().any().any()
    assert raw["pack_station"].nunique() > 8
    assert raw["fulfilment_id"].str.startswith("TEST").any()


def test_clean_data_has_no_duplicates_or_blanks():
    *_, clean, _ = _run()
    assert not clean.isna().any().any()
    assert clean["fulfilment_id"].is_unique
    assert not clean["fulfilment_id"].str.startswith("TEST").any()
    assert clean["pack_station"].nunique() == 8


def test_timestamps_are_in_order_and_durations_are_not_negative():
    *_, clean, _ = _run()
    for earlier, later in zip(TIMESTAMPS, TIMESTAMPS[1:]):
        assert (clean[later] >= clean[earlier]).all()
    assert (clean[["release_to_pick_min", "pick_to_pack_min", "pack_to_ship_sec"]] >= 0).all().all()


def test_cleaned_values_match_the_truth():
    _, truth, clean, _ = _run()
    merged = clean.merge(truth, on="fulfilment_id", suffixes=("", "_true"), validate="one_to_one")
    assert len(merged) == len(clean), "cleaning invented orders that don't exist"
    for col in TIMESTAMPS:
        assert (merged[col] == merged[f"{col}_true"]).all(), col
    assert (merged["pack_station"] == merged["pack_station_true"]).all()
    assert (merged["lines"] == merged["lines_true"]).all()


def test_cleaning_keeps_most_rows_and_logs_everything():
    raw, _, clean, log = _run()
    assert len(clean) / len(raw.drop_duplicates()) > 0.97
    assert (log["rows affected"] >= 0).all()
    assert len(log) >= 6


def test_the_step_change_is_in_the_data():
    _, truth, _, _ = _run(seed=3, base_orders=300)
    truth = truth.assign(
        wait=(truth["packed_at"] - truth["picked_at"]).dt.total_seconds() / 60,
        after=truth["packed_at"] >= gen.GO_LIVE,
    )
    before, after = truth.loc[~truth["after"], "wait"].median(), truth.loc[truth["after"], "wait"].median()
    assert after < before


def test_unrecognised_timestamp_format_raises_an_error():
    raw, _ = gen.generate(seed=2, base_orders=60)
    raw.loc[raw.index[0], "picked_at"] = "yesterday afternoon"
    try:
        clean_data.clean(raw)
    except ValueError as err:
        assert "Unrecognised timestamp format" in str(err)
    else:
        raise AssertionError("an unreadable timestamp should stop the pipeline")
