# 3. Creating a service is a saved workflow, with Postgres as the queue

**Status:** accepted

**The question:** a create takes about three minutes and touches GitHub, a registry and the cluster. What if Launchpad stops halfway?

**Decision:** each create is a run with seven steps, saved in Postgres. The worker takes a run with `FOR UPDATE SKIP LOCKED`, tries one step and saves the result. Every step can safely run twice. A run that fails for good is undone.

**Why not a queue such as Redis or RabbitMQ?** The state is in Postgres anyway. With a second system, the two could disagree after a crash. Here a job and its state change in one transaction.

**Why not a workflow engine such as Temporal?** It does this and much more, but it is another service to run, with its own database, for seven steps.

**The price**
- I had to write retries, time limits and undo myself, and test them by killing the worker in every step.
- One worker does one thing at a time. That is enough for three services. More workers would work because of the lock, but I have not tested that.
