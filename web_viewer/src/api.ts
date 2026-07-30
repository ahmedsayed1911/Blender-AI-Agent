const ARTIFACT_ID = /^art_[a-f0-9]{32}$/;

export function validateArtifactId(id: string): string {
  if (!ARTIFACT_ID.test(id)) throw new Error("Invalid artifact ID");
  return id;
}

export function artifactUrls(id: string) {
  const safe = validateArtifactId(id);
  // Same-origin relative URLs only: no model-controlled or query-string URL.
  return {
    model: `/api/v1/artifacts/${safe}/download`,
    metadata: `/api/v1/artifacts/${safe}/model-metadata`,
  };
}
