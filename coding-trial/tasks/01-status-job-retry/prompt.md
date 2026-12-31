`/api/status` reports a failed Job pod as a problem forever, even after a later pod did the same work. Kubernetes keeps failed pods around for their logs.

In `src/jarvis/api/routers/status.py`, add `_made_good(pod: PodDetail, pods: list[PodDetail]) -> bool` and use it so that these pods no longer count as problems. It returns True when `pod` has phase `Failed`, is owned by a Job, and some other pod of the same task, created later, has phase `Succeeded`.

"Same task" means the same namespace and either the same Job (a retry) or another run of the same CronJob. `PodDetail.owner` looks like `Job/pg-backup-29976600`: a CronJob names its Jobs `<cronjob>-<minutes since the epoch>`.

Only Jobs are forgiven, never pods owned by a ReplicaSet or anything else. Add tests.
