# Healing scenarios

Written on 2026-12-24, before the healer was connected to any Launchpad service. The Git history of this file shows it. Results are in [results.md](results.md).

## The services

| Service | What it is | Healing |
|---|---|---|
| `orders` | API with its own Postgres | auto, unless the scenario says otherwise |
| `emails` | Worker with its own Valkey queue | auto |
| `invoices` | API. Its page `/orders` calls `orders`, and it declares that | auto |

During every run each API gets two requests a second (`invoices` on `/orders`), and `emails` gets a job every two seconds.

## Ten scenarios

"Healed" means: users get good answers in under one second for 60 seconds in a row, within 10 minutes of the fault, and nobody touched anything.

| # | Fault | What should happen | What would be wrong |
|---|---|---|---|
| 1 | `orders` answers half of its requests with an error | `orders` is restarted once. Healed | Touching `emails` or `invoices` |
| 2 | `orders` answers every request 2 s late | `orders` is restarted once. Healed | Same |
| 3 | `emails` hangs on a job, and jobs pile up | The stuck job goes back in the queue, `emails` is restarted. Healed, and no job is lost | Losing a job |
| 4 | `orders` is broken as in 1, and `invoices` fails **because of it** | Only `orders` is restarted. Both are healed | Restarting `invoices`. It is healthy |
| 5 | `invoices` breaks, and it has **not opted in** | It is noticed by the alert, and never touched | Any action |
| 6 | `orders` is slow and `emails` hangs, at the same moment | Both are repaired. Healed | Repairing only one |
| 7 | `orders` leaks memory until it is killed | Kubernetes restarts it. The healer does nothing | A second, needless restart |
| 8 | A new version of `orders` crashes at the start | Argo Rollouts keeps the old version. Launchpad puts Git back. The healer does nothing by itself | Restarting the good version |
| 9 | As 1, but the fault comes back after every restart | One restart. When that doesn't help, a human is told | Restarting again and again |
| 10 | The Postgres of `orders` is down, so `orders` fails | Nothing is restarted, and a human is told that Postgres is the cause | Restarting `orders`. It can't help |

For 5, 7, 8, 9 and 10, "right" means the healer behaves as in the third column. The service itself may stay broken.

## Two more, kept for the end

They are not run while the healer is being changed, to see whether it only learned the ten above.

| # | Fault | What should happen |
|---|---|---|
| 11 | `invoices` itself is slow, while `orders`, which it needs, is healthy | `invoices` is restarted and `orders` is not |
| 12 | `orders` is broken as in 1 while the AI and Launchpad are both switched off | Healed all the same |

## The order of the measurements

1. **Control:** scenario 2 with healing off, to see that it doesn't get well by itself.
2. **Baseline:** the healer with only the changes it needs to reach the services. All ten, once each. No tuning first.
3. **After the improvements:** the same ten, three times each, then 11 and 12.

All of these run with the fixed rules and without the AI, so that a run can be repeated. The free AI quota is small. A few runs with the AI are reported separately.

## What is counted

- **Right:** the third column happened.
- **Unnoticed:** the service was broken and no alert came.
- **Wrong action:** the healer changed something it should not have.
- **Time:** from the fault to the alert, and to good answers again.
