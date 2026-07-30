export type Page<T> = {items:T[];limit:number;offset:number;total:number};
export type Project = {
  project_id:string;name:string;description:string;active_revision_id:string|null;
  revision_ids:string[];created_at:string;updated_at:string;
};
export type JobStatus =
  "queued"|"preparing"|"planning"|"awaiting_confirmation"|"executing"|
  "rendering"|"visual_review"|"repairing"|"exporting"|"completed"|"failed"|"cancelled";
export type Job = {
  job_id:string;project_id:string;revision_id:string|null;prompt:string;
  generation_domain:string;requested_outputs:string[];quality_mode:string;
  refinement_level:string;
  animation_preset:string;animation_duration:number;animation_fps:number;
  video_quality:string;
  motion_mode?:string;motion_clip?:string;motion_style?:string;
  status:JobStatus;stage:string;progress_percent:number;created_at:string;
  started_at:string|null;completed_at:string|null;worker_id:string|null;
  artifact_ids:string[];error:{code:string;message:string;details?:unknown}|null;
};
/** Which semantic motion each kind of subject can perform. Served by the
 *  backend so the Studio never offers a clip the subject has no joints for. */
export type MotionClip = {
  clip:string;mode:string;label:string;required_regions:string[];
  default_frames:number;description:string;
};
export type MotionCatalog = {
  modes:string[];styles:string[];clips:MotionClip[];
  families:Record<string,string[]>;defaults:Record<string,string>;
};
export type ProgressEvent = {
  event_id:string;job_id:string;revision_id:string|null;stage:string;
  status:JobStatus;progress_percent:number;message:string;timestamp:string;
  metadata:Record<string,unknown>;
};
export type Revision = {
  revision_id:string;project_id:string;job_id:string;parent_revision_id:string|null;
  revision_number:number;prompt:string;artifact_ids:string[];
  quality_report:Record<string,unknown>;created_at:string;
};
export type Artifact = {
  artifact_id:string;project_id:string;revision_id:string;job_id:string;
  type:string;mime_type:string;size:number;sha256:string;created_at:string;
  download_url:string;preview_url:string|null;
};
export type Health = {
  status:string;api:string;database:string;artifact_store:string;scheduler:string;
  blender_worker:string;ollama:string;planner_model:string;vision_model:string;
};
export type ApiError = Error & {code?:string;requestId?:string;status?:number};
