# SSE frontend integration

The Studio subscribes to `/api/v1/jobs/{job_id}/stream` with native
`EventSource`. Backend `id:` fields become EventSource last-event IDs during
native reconnects. The hook also deduplicates by `event_id`, so historical
replay cannot duplicate the timeline.

Connection states are `connecting`, `live`, `delayed`, and `closed`. A bounded
retry delay is used after errors. Independent job and event polling continues
while the job is non-terminal, keeping confirmation and cancellation usable
during SSE interruption. Streaming stops for completed, failed, or cancelled
jobs. Heartbeats are transport activity and are not presented as invented
progress.

