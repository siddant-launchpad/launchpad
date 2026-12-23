# 4. Asking GitHub instead of being told

**Status:** accepted

**The question:** GitHub can call a webhook when a build ends. Why ask every 30 seconds?

**Decision:** the worker polls. It sends the `ETag` of the last answer, so an unchanged answer doesn't count against GitHub's rate limit, and it waits when GitHub says so.

**Why:** GitHub can't reach my laptop. A tunnel would fix that, but it opens the laptop to the internet and depends on another company.

**The price**
- A release starts up to about 30 seconds late.
- It grows with the number of services. With hundreds, on a server with a public address, I would use webhooks, and keep slow polling for the ones that get lost.
