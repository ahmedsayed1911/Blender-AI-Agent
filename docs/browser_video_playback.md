# Browser Playback and Motion Integrity

Web Studio keeps the interactive GLB viewer and rendered animation separate.
The revision page displays the MP4 in an HTML5 video player with poster,
play/pause, timeline scrubbing, mute state, fullscreen support supplied by the
browser, metadata, and a stable-ID download link.

Deterministic motion integrity validates owned actions, expected transform
motion, loop-compatible endpoints, bounded timing, MP4 structure, and retained
subject/factory state. It is not an artistic-quality claim and does not run
vision inference per frame.

For local verification, open a completed revision, confirm both the GLB load
status and video duration, play the video, scrub to another time, and inspect
the browser console. Byte-range behavior can be checked independently through
the artifact endpoint.
