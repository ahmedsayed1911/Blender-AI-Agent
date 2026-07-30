# Web Studio user guide

Start the Blender bridge and API, then from `web_studio` run `npm run dev`.
Open `http://127.0.0.1:5174`.

1. Create or select a project.
2. Enter a design prompt, choose the domain and quality, and select outputs.
3. Submit the job. The job page shows backend progress and the event timeline.
4. Review the safety summary and approve or reject when prompted.
5. Open the completed immutable revision.
6. Inspect the PNG, orbit/zoom/pan the GLB, and download artifacts.
7. Use the revision form to submit a refinement. The original remains intact.

Auto-confirm is off by default and should be enabled only for a job the user
intentionally approves in advance. The browser never talks directly to Blender,
Ollama, MCP, SQLite, or local files.
# Animation video

Enable **Create animation video**, choose a preset, duration, FPS, and quality,
then explicitly approve the job. Completed revisions retain both the GLB viewer
and a separate muted HTML5 video player with poster, scrubbing, fullscreen
browser controls, and download.
