# Healing results

Measured on 2026-12-24. The scenarios and the right answers were written first: [healing-scenarios.md](healing-scenarios.md). Every run is in [evidence/phase6/](evidence/phase6/), one JSON line each, with the healer's own record of what it did and why. The AI was off in all of them.

## Score

| Round | Right | Wrong or not good enough |
|---|---|---|
| Control: healing off, scenario 2 | as expected | `orders` stayed slow for the whole 570 s |
| Before the improvements, each scenario once | **3 of 10** (3, 5, 7) | In 1, 2, 4, 6 and 9 the healthy `invoices` was restarted. In 9 the hourly limit then stopped the repair of `orders`. In 10 no human was told that Postgres was the cause. In 8 the healer did nothing wrong, but 1 of 805 requests failed |
| After, each scenario three times | **27 of 30** (10, 10, 7) | In round 3, scenarios 1, 2 and 6: `orders` was not repaired |
| The unseen scenarios, once each | **1 of 2** (11) | 12: `orders` was not repaired |
| The four failed runs again, with the test script corrected | 4 of 4 | |

The last row does not replace the failures above it. The score is 27 of 30 and 1 of 2.

## Why four runs failed

One cause for all four. In scenario 9 the repair fails on purpose. After that the healer doesn't try the same fix on that service for an hour and tells a human instead, as its [contract](healing-contract.md) says. The four runs began 5 to 40 minutes after such a failed repair, so the healer refused, and said why.

- **The test was wrong:** the script promises to wait until the healer's limits would allow a repair, and it didn't know this limit. Now it does. The healer and the scenarios were not changed between the runs and the reruns.
- **The limit is real:** after one repair that didn't help, a new and different fault in the same service isn't repaired for up to an hour, even if the service was healthy in between. A human is told each time. Not changed, because changing the healer after seeing the unseen scenarios would spoil the measurement.

## Wrong actions, unnoticed faults and times

| | Before (10 runs) | After (36 runs, reruns included) |
|---|---|---|
| Runs where a healthy service was restarted | 5 | 0 |
| Service that didn't opt in was touched | 0 of 1 | 0 of 3 |
| Fault without any alert | 0 | 0 |
| Jobs lost in scenario 3 | 0 of 1 run | 0 of 3 runs |

- **From the fault to good answers again,** scenarios 1, 2, 4, 6 and 12 when repaired: median 105 s, 92 to 120 s (13 runs). Most of that is waiting for the alert.
- Before the improvements it was just as fast (median 104.5 s, 4 runs). They made the healer more careful, not quicker.
- **A stuck queue** (scenario 3) takes longer: quiet again after 352 to 363 s, because its alert waits until jobs have really piled up.

## What these numbers don't show

- I wrote the scenarios, also the unseen ones. A stranger's would be a better test.
- One run each before the improvements, so 3 of 10 is a rough number.
- Three small services on one laptop, and faults from built-in switches.
- The laptop was restarted after round 1's ninth run. Scenario 6 of that round ran afterwards.
