import type {ApiError} from "./types";

const configured = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/,"");
export const API_BASE = configured;
export const apiUrl = (path:string) => `${API_BASE}${path}`;

export async function api<T>(path:string, init?:RequestInit):Promise<T> {
  const response = await fetch(apiUrl(path), {
    ...init,
    headers:{"Content-Type":"application/json",...(init?.headers||{})},
  });
  if (!response.ok) {
    let payload:any = {};
    try { payload = await response.json(); } catch {}
    const error = new Error(payload.message || `Request failed (${response.status})`) as ApiError;
    error.code = payload.code;
    error.requestId = payload.request_id || response.headers.get("x-request-id") || undefined;
    error.status = response.status;
    throw error;
  }
  return response.json() as Promise<T>;
}

export const artifactDownloadUrl = (id:string) => {
  if (!/^art_[a-f0-9]{32}$/.test(id)) throw new Error("Invalid artifact ID");
  return apiUrl(`/api/v1/artifacts/${id}/download`);
};

export const friendlyError = (error:unknown) => {
  const value = error as ApiError;
  const messages:Record<string,string> = {
    WORKER_UNAVAILABLE:"Blender is not available. Start the local worker and retry.",
    PLANNER_UNAVAILABLE:"The planning model is unavailable.",
    VISION_UNAVAILABLE:"Visual review is unavailable.",
    INVALID_JOB_STATE:"This action is not available for the current job state.",
    CONFIRMATION_NOT_PENDING:"This job is no longer waiting for confirmation.",
    ARTIFACT_NOT_FOUND:"This artifact is no longer available.",
  };
  return {
    message:messages[value?.code || ""] || value?.message || "Something went wrong.",
    requestId:value?.requestId,
  };
};
