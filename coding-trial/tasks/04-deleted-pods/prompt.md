`/api/status` lists warning events about pods that no longer exist. After a rollout, "readiness probe failed" stays on the pod that was just deleted: that is history, not a problem.

In `src/jarvis/api/routers/status.py`, drop warning events whose object is a Pod missing from the current pod list. Events about other kinds of object stay. When the pod list could not be fetched, nothing is known about which pods exist, so keep the events.

Add an event of this kind to the fixtures in `src/jarvis/tools/k8s/fake.py`, and a test.
