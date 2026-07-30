import {api} from "./client";
import type {Artifact,Health,Job,MotionCatalog,Page,ProgressEvent,Project,Revision} from "./types";

export const backend = {
  health:()=>api<Health>("/health"),
  motionCatalog:()=>api<MotionCatalog>("/api/v1/motion/catalog"),
  projects:()=>api<Page<Project>>("/api/v1/projects"),
  project:(id:string)=>api<Project>(`/api/v1/projects/${id}`),
  createProject:(value:{name:string;description:string})=>api<Project>("/api/v1/projects",{
    method:"POST",body:JSON.stringify(value),
  }),
  updateProject:(id:string,value:{name?:string;description?:string})=>
    api<Project>(`/api/v1/projects/${id}`,{method:"PATCH",body:JSON.stringify(value)}),
  jobs:(projectId:string)=>api<Page<Job>>(`/api/v1/projects/${projectId}/jobs`),
  job:(id:string)=>api<Job>(`/api/v1/jobs/${id}`),
  createJob:(value:Record<string,unknown>)=>api<Job>("/api/v1/jobs",{
    method:"POST",body:JSON.stringify(value),
  }),
  confirm:(id:string,approved:boolean,comment:string)=>api(
    `/api/v1/jobs/${id}/confirm`,{method:"POST",body:JSON.stringify({approved,comment})}
  ),
  cancel:(id:string)=>api(`/api/v1/jobs/${id}/cancel`,{
    method:"POST",body:JSON.stringify({reason:"Cancelled from Web Studio"}),
  }),
  events:(id:string)=>api<Page<ProgressEvent>>(`/api/v1/jobs/${id}/events`),
  revisions:(projectId:string)=>api<Page<Revision>>(
    `/api/v1/projects/${projectId}/revisions`
  ),
  revision:(id:string)=>api<Revision>(`/api/v1/revisions/${id}`),
  revisionArtifacts:(id:string)=>api<Page<Artifact>>(
    `/api/v1/revisions/${id}/artifacts`
  ),
};
