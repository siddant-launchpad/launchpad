# Healing results

**Not finished.** The scenarios and the right answers were written first: [healing-scenarios.md](healing-scenarios.md). Raw output: [evidence/phase6/](evidence/phase6/).

| Round | Right | Wrong or not good enough |
|---|---|---|
| Control: healing off, scenario 2 | as expected | `orders` stayed slow for the whole 570 s |
| Before the improvements, each scenario once | **3 of 10** (3, 5, 7) | In 1, 2, 4, 6 and 9 the healthy `invoices` was restarted. In 9 the hourly limit then stopped the repair of `orders`. In 10 no human was told that Postgres was the cause. In 8 the healer did nothing wrong, but 1 of 805 requests failed |
| After, round 1 | **9 of 9** so far | Scenario 6 has not run: the laptop was restarted |
| After, rounds 2 and 3 | not run | |
| The unseen scenarios 11 and 12 | not run | |

The runs before the improvements were single runs, so 3 of 10 is a rough number.
