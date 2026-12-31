`PUT /api/push/subscription` (`src/jarvis/api/routers/push.py`) accepts any URL as the subscription `endpoint`. The notification hub later POSTs to it from inside the cluster, so a stranger could make us call internal addresses.

Accept only https URLs whose host is a real browser push service, and answer 422 to everything else without contacting the hub: `web.push.apple.com`, `fcm.googleapis.com`, `updates.push.services.mozilla.com`, any subdomain of `push.services.mozilla.com`, any subdomain of `notify.windows.com`. Compare the parsed host, not a substring of the URL.

Also, in `src/jarvis/notify/client.py`, a 409 from the hub means that the endpoint is registered by another app. Raise a `NotifyError` whose message says so and contains the words "another app". Add tests.
