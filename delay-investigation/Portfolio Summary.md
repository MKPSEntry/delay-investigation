# Why Were Orders Slow to Move Through the Warehouse System?

*A Python investigation into delays between picking, packing and shipping, and whether extra processing capacity fixed them. Built on synthetic data.*

## Overview

Orders were taking longer than they should to move from picked, to packed, to shipped, and the first question was whether this was about people, order volumes or the system. I carried out the original investigation on real data. I have rebuilt it using synthetic data that follows the same structure, so that I can share the method publicly without sharing anything commercially sensitive.

## The Data and How I Cleaned It

The starting point was one raw extract of 62,683 orders over 13 weeks (around 1,000 orders on a normal weekday), each with four timestamps: released, picked, packed and shipped. As with most real exports it was messy, with duplicate rows, test orders left in the live system, inconsistent station labels, timestamps in two different text formats, blanks, and a small number of orders where the timestamps were in the wrong order.

I wrote the cleaning as a standalone, logged script with tests, rather than as a series of notebook cells. Where a value couldn't be recovered (a blank timestamp, or timestamps out of order, where we can't tell which one is wrong) I removed the row instead of guessing, and 98.8% of distinct rows were kept.

## How I Investigated It

- **Where was the slowdown?** I plotted the daily median for each stage. Picked-to-packed and packed-to-shipped (the two stages with a system step in them) both dropped sharply on the day the extra capacity went live, whilst released-to-picked (which depends on people) didn't move. That last stage acted as a control.
- **Was it something else?** Volumes were similar before and after (about 1,040 orders a day against 990), and every pack station and order size improved by roughly the same amount, so it wasn't a quieter period or one team.
- **Was it the system?** Before go-live, each extra 100 orders packed in an hour added about 1.6 minutes to picked-to-packed time. After go-live, that link disappeared. This is the pattern of a queue at a capacity limit.
- **Does the data find the date by itself?** Scanning every possible split date, without being told when go-live was, picked out 14 April.

## What I Found

- Median picked-to-packed time fell from 4.9 to 2.4 minutes, and packed-to-shipped fell from 66 to 5 seconds, with clearly significant results (and no change in the control stage).
- The busiest days were hit hardest. On a busy promotion day before go-live, the slowest 10% of orders took 11.7 minutes or more from picked to shipped, against 4.4 minutes or more on a similarly busy day afterwards.
- Across a typical day, the change removes about 60 order-hours of waiting. I wouldn't treat that as staff time saved (packers often start the next parcel whilst the system catches up), so I showed a range of roughly 1 to 6 hours a day, depending on how much of the waiting was true idle time.

## Recommendations

- Treat processing capacity as the root cause, and keep it under review as volumes grow.
- Track the stage medians and the load link as an early warning, as the return of the load pattern would suggest capacity is running out again.
- Ask the people who pack how much of the wait was idle time, so that the benefit can be reported properly, instead of relying on the timestamps alone.

## Results and Reflections

I was pleased with how well the control stage worked, as it made the argument much easier to explain than a before-and-after chart on its own. The main limitation is that the data is synthetic, so the cause is built in, and in a real investigation I would also want technical evidence such as queue logs, plus a check for any other change made on the same day.

I also chose not to analyse individuals at all. The delays turned out to be system-driven, and comparing people could easily have meant blaming them for something outside their control. If I did it again, I would involve the packing team earlier, as they are best placed to say how much of the waiting was really lost time.

## Tools

Python (pandas, NumPy, SciPy, matplotlib), Jupyter, pytest.

**Code and notebook:** [add link to repository]
