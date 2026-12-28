# Results

## Every result

Each number comes from a recorded run on my laptop. The raw output is linked.

| What I tested | Result |
|---|---|
| Launching a service, 10 times in a row | 10 of 10 healthy. Median 2 min 53 s, slowest 3 min 17 s ([output](evidence/phase3/ten-launches.jsonl)) |
| 8 identical requests at once, and the worker killed in all 7 steps | One service, no duplicates, live after 192 s ([output](evidence/phase2/identical-and-killed.txt)) |
| 16 pods offered to the cluster: 1 good, 15 bad | The good one accepted, all 15 bad ones refused ([output](evidence/phase4/policies.txt)) |
| An unsigned image put into the GitOps repo by hand | Refused after 8 s. The old version answered 253 of 253 requests ([output](evidence/phase4/bad-release.txt)) |
| A brand-new service with those rules on | Healthy after 3 min 9 s, all 6 security checks pass. One run ([output](evidence/phase4/new-service.txt)) |
| A new release with those rules on | Healthy. 1435 of 1435 requests answered meanwhile ([output](evidence/phase4/normal-release.txt)) |
| A brand-new service, and then a fault in the service it needs | It had its alerts, goal and dashboard without any setup. Its alert fired 107 s after the fault began ([output](evidence/phase5/brand-new-service.txt)) |
| A release that fails under traffic | The canary check stopped it 58 s after half of the traffic went to it, and the old version is back in Git ([output](evidence/phase5/canary-stops-bad-release.txt)) |
| A release with a fault nobody touched at first | Not seen by the canary. The alert fired 95 s after people started to use the broken page ([output](evidence/phase5/rollback.txt)) |
| Rolling back through Git | 4 rollbacks to an older version took 95, 115, 147 and 148 s, most of it waiting for Argo CD to look at Git. No other request failed ([output](evidence/phase5/rollback.txt)) |
| The eight alerts, each set off by a real fault | All eight fired. The slowest took 3.5 minutes ([output](evidence/phase5/alerts.txt)) |
| Healing: 10 faults written down first, three runs each | 27 of 30 right, against 3 of 10 before I improved the healer (one run each). No healthy service was restarted, before that in 5 of 10 runs ([score and misses](#healing)) |
| Healing: 2 more faults, unseen until the end | 1 of 2 right |
| From the fault to good answers again, when repaired | Median 105 s, most of it waiting for the alert. A stuck queue takes about 6 minutes ([details](#wrong-actions-unnoticed-faults-and-times)) |
| From a pull request to its ready copy | 215, 200, 220 and 245 s. After closing one, everything was gone in 75 and 81 s ([output](evidence/phase7/previews-live.txt), [second](evidence/phase7/preview-second-run.txt) and [third run](evidence/phase7/preview-third-run.txt)) |
| The image of a pull request, offered to the real service | Refused ([output](evidence/phase7/policies.txt)) |
| Memory of everything, Self-Heal included | 5.8 GiB ([output](evidence/phase8/memory.txt)) |
| Accessibility (Lighthouse) | 100 on every page checked, after a fix on Previews ([output](evidence/phase8/lighthouse.txt)). Still 100 with the new first page and tour ([output](evidence/phase9/lighthouse.txt)) |
| A release that crashes | Stopped, and the old version put back in Git. 0 of 691 requests failed ([output](evidence/phase2/release-bad.txt)) |

**What went wrong on the way:** the first launch from the website took 12 minutes and needed my help, because an image download stalled. One refused release blocked the next good one for 24 minutes, until I changed how Argo CD retries. Later, a service that had crashed was killed again by its own health check and came back minutes late. All three are fixed. In the healing tests, all four misses had one cause: after a repair that didn't help, the healer doesn't try that fix on the same service again for an hour. That limit is still there. [Why four runs failed](#why-four-runs-failed) explains it. The 10 launches were timed before the SBOM and the cluster's rules existed. The SBOM adds about 11 s to a build.

**Check it without my laptop.** The signature is public. This asks whether the running `orders` image was built by Launchpad's workflow. You only need Docker:

```bash
docker run --rm ghcr.io/sigstore/cosign/cosign:v3.1.7 verify ghcr.io/siddant-launchpad/orders@sha256:47c358e02dcb25ebc077364c9594255233080799b6ffde1aa134f0e933ba2015 --certificate-identity https://github.com/siddant-launchpad/launchpad/.github/workflows/service.yml@refs/heads/main --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

# Healing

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
