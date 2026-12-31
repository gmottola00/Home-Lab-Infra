`K8sClient.list_events` in `src/jarvis/tools/k8s/client.py` can miss the most recent events: it passes `limit` to the API server, which returns the first page in key order, not the latest events. The sort happens after the cut.

Fetch every event, sort newest first, then cut to `limit`. To keep this cheap, call the client with `_preload_content=False` as the only keyword argument and parse the JSON body yourself (`await response.read()`, fields in camelCase: `involvedObject`, `lastTimestamp`, `eventTime`). Unparsed responses skip the client's own status check, so a `response.status` of 400 or more must raise `UpstreamError`.

Keep the returned dictionaries as they are today: same keys, `count` defaults to 1, null fields become empty strings, `at` falls back from `lastTimestamp` to `eventTime`. Add tests.
