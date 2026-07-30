# Web Studio frontend architecture

`web_studio` is React, TypeScript, Vite, TanStack Query, native EventSource,
and the shared Three.js runtime from `web_viewer`.

- `api/` is the only HTTP boundary and uses `/api/v1`.
- TanStack Query owns server state; form and viewer toggles are local state.
- URL routes identify projects, jobs, and immutable revisions by opaque IDs.
- `useJobStream` deduplicates historical/live events and polling remains active
  as a fallback.
- `ModelViewer` derives same-origin model URLs from validated artifact IDs.
- Model output is rendered through React text nodes or `textContent`; no
  untrusted HTML is injected.

The browser has no Tool-call, Python, `bpy`, filesystem, or arbitrary model URL
surface.

