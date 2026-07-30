import "./styles.css";
import {artifactUrls} from "./api";
import {loadViewer} from "./viewer";

// Development route: /art_<32 hex characters>. Production may inject the same
// validated opaque ID. A raw model URL is never accepted from browser input.
const pathId = decodeURIComponent(location.pathname.slice(1));
const artifactId = (globalThis as any).BAA_ARTIFACT_ID || pathId;
const status = document.querySelector("#status")!;

if (/^art_[a-f0-9]{32}$/.test(artifactId)) {
  const urls = artifactUrls(artifactId);
  status.textContent = "Loading…";
  Promise.all([
    loadViewer(document.querySelector("#viewer")!, urls.model),
    fetch(urls.metadata).then(response => {
      if (!response.ok) throw Error("Metadata unavailable");
      return response.json();
    }),
  ]).then(([, metadata]) => {
    status.textContent = "Loaded";
    document.querySelector("#metadata")!.textContent =
      JSON.stringify(metadata, null, 2);
  }).catch(error => {
    status.textContent = `Error: ${error.message}`;
  });
} else {
  status.textContent = "Open /art_<artifact-id> to load a model.";
}
