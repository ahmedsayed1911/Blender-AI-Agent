# Web 3D viewer foundation

The standalone Three.js viewer supports GLB loading, orbit, zoom, pan,
neutral lighting, bounds-based auto-framing, loading/error states, and model
metadata. It is intentionally not a studio or scene editor.

```powershell
cd web_viewer
npm install
npm run dev
```

With the API on `127.0.0.1:8000`, open:

```text
http://127.0.0.1:5173/art_<32-lowercase-hex-characters>
```

The development server proxies `/api` to the local backend. The viewer derives
only same-origin artifact endpoints from the validated opaque ID; it does not
accept a remote model URL or execute model metadata. Production builds use:

```powershell
npm run build
```

Browser verification: confirm `Loaded`, inspect the metadata panel, orbit with
primary drag, zoom with the wheel, pan with secondary drag, and verify no fatal
console messages.

The React Studio reuses this same viewer runtime rather than maintaining a
second loader. It adds reset-camera, grid, wireframe, fullscreen, accessible
status, and text metadata fallback controls.
