# Warehouse Delay Investigation

Orders were taking too long to move from picked, to packed, to shipped. Was the cause people, order volumes or the system, and did the fix work? This project cleans a messy extract of order timings, tests each explanation in turn, and measures the effect of extra processing capacity going live.

> **All data is synthetic.** Order numbers, timings and volumes are invented. The project follows the structure of a real investigation I completed, rebuilt here so it can be shared publicly. No real figures, systems or people are included.

## Headline Results

- Extra processing capacity went live on **14 April 2026**. On that day, median picked-to-packed time fell from **4.9 to 2.4 minutes**, and packed-to-shipped fell from **66 to 5 seconds**.
- The stage that depends on people, released to picked, **did not change** (12.7 minutes before and after), so it acts as a control.
- Daily volumes were similar before and after (about 1,040 orders a day against about 990), and every pack station and order size improved by about the same amount. It wasn't a quieter period, or one team.
- Before go-live, each extra 100 orders packed in an hour added about **1.6 minutes** to picked-to-packed time (correlation 0.97). After go-live, the link disappeared. That is the pattern of a queue at a capacity limit.
- Scanning every possible date, without being told when go-live was, finds the change on **14 April**.
- On a busy promotion day before go-live, the slowest 10% of orders took **11.7 minutes or more** from picked to shipped. On a similarly busy day afterwards, it was **4.4 minutes or more**.
- Across a typical day, the extra capacity removes about **60 order-hours of waiting**. Only part of that is recoverable staff time, so the notebook shows a range (about 1 to 6 hours a day, for 2% to 10% of the waiting being true idle time).

Because the data is synthetic, the cause is built in, and these numbers show the method rather than a real-world result.

## Project Structure

```
delay-investigation/
├── data/
│   ├── raw/
│   │   └── raw_fulfilment_events.csv    messy extract of order timings (input)
│   └── clean/
│       ├── clean_fulfilments.csv        cleaned orders with stage durations (output)
│       └── cleaning_log.csv             every fault found and how it was handled (output)
├── src/
│   ├── generate_raw_data.py             creates the synthetic raw data, with faults built in
│   └── clean_data.py                    cleans the extract and calculates stage durations
├── notebooks/
│   └── delay_investigation.ipynb        the investigation, from symptom to impact
├── tests/
│   └── test_pipeline.py                 checks cleaning recovers the correct values
├── docs/
│   └── portfolio_summary.md             short write-up of the project
└── requirements.txt
```

## How to Run It

```bash
pip install -r requirements.txt

python src/generate_raw_data.py     # creates data/raw/raw_fulfilment_events.csv
python src/clean_data.py            # creates data/clean/*.csv
python -m pytest                    # runs the tests
jupyter notebook notebooks/delay_investigation.ipynb
```

The raw data is already included, so you can go straight to the notebook. The generator uses a fixed random seed, so re-running it gives identical files.

## The Data

**`raw_fulfilment_events.csv`** (62,683 rows, one per order)

| Column | Meaning |
|---|---|
| `fulfilment_id` | Order identifier |
| `released_at` | When the order was released to the warehouse |
| `picked_at` | When picking was confirmed in the system |
| `packed_at` | When packing was confirmed in the system |
| `shipped_at` | When the shipment was confirmed in the system |
| `lines` | Number of lines on the order |
| `pack_station` | Which of eight pack stations handled it |

It covers 13 weeks (2 March to 29 May 2026), with about 1,000 orders on a normal weekday, a lunchtime-heavy release pattern, bank holidays with no orders, and two busy promotion days (one before go-live, one after).

## Data Cleaning

`src/clean_data.py` fixes each fault and logs how many rows it touched in `data/clean/cleaning_log.csv`.

| Fault | How it is handled |
|---|---|
| Exact duplicate rows | Removed |
| Test orders left in the live system (`TEST-...`) | Removed |
| Inconsistent pack station labels (`station 3`, `STATION  3`) | Standardised to `Station N` |
| Timestamps stored as text, in two formats (`2026-04-14 09:30:00` and `14/04/2026 09:30:00`) | Converted to real timestamps |
| Blank timestamps | Removed, because a missing step time can't be reliably guessed |
| Timestamps out of order (for example, packed before picked) | Removed, because we can't tell which timestamp is wrong |

The script keeps about 99% of distinct rows. It stops with an error, instead of passing data through quietly, if it meets a timestamp format it doesn't recognise or any repeated order IDs.

## Method

1. **Find the symptom.** Plot the daily median of each stage, with the go-live date marked.
2. **Use a control.** One stage (released to picked) is driven by people, not the system, so it shows whether anything else changed.
3. **Rule out the obvious.** Compare volumes before and after, and the improvement by station and by order size.
4. **Test the system explanation.** Check whether waits grow with hourly load before go-live, and whether that link disappears afterwards.
5. **Pin down the date.** Scan every possible split date in the daily medians, and compare the best one with the known go-live date.
6. **Measure the effect.** Mann-Whitney tests and bootstrapped confidence intervals for the fall in each stage's median.
7. **Estimate the impact.** Convert the saving into order-hours of waiting, with a clearly labelled range for how much is recoverable staff time.

## Testing

`tests/test_pipeline.py` generates messy data, cleans it, and compares the result with the known correct values. It checks that:

- the raw data really is messy
- the cleaned data has no duplicates, blanks or test orders
- timestamps are in order and no duration is negative
- every cleaned value matches the original, and no orders were invented
- the step change really is in the data
- an unreadable timestamp raises an error

## Limitations

- **The data is synthetic**, so the cause is built in. In a real investigation, the system explanation would also need technical evidence such as queue logs, not just timings.
- **Correlation is not proof.** The control stage, the load pattern and the change on a single date make a strong case, but another change on the same day can't be ruled out from this data alone.
- **Timestamps record the system, not the person.** Stage times include system confirmation steps as well as human work, so the two can't be separated exactly.
- **Waiting is not lost labour.** The staff-time estimate rests on assumptions and should be checked with the people who do the work.
- **No individual-level analysis.** The data has no operator names, and the notebook never compares individuals. The delays turned out to be system-driven, and tracking individuals could have meant blaming people for something outside their control.

## Tools

Python (pandas, NumPy, SciPy, matplotlib), Jupyter, pytest.
