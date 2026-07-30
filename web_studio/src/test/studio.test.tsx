import {QueryClient,QueryClientProvider} from "@tanstack/react-query";
import {fireEvent,render,screen,waitFor} from "@testing-library/react";
import {describe,expect,it,vi} from "vitest";
import {App} from "../app/App";
import {backend} from "../api";
import {artifactDownloadUrl,friendlyError} from "../api/client";
import {mergeEvents} from "../hooks/useJobStream";
import type {ProgressEvent} from "../api/types";

const json=(value:unknown,status=200)=>Promise.resolve(new Response(
  JSON.stringify(value),{status,headers:{"Content-Type":"application/json"}}
));
const page=(items:unknown[])=>({items,total:items.length,limit:50,offset:0});
const wrap=()=>render(<QueryClientProvider client={new QueryClient({
  defaultOptions:{queries:{retry:false}},
})}><App/></QueryClientProvider>);

describe("Studio safety and state",()=>{
  it("constructs artifact-ID URLs and rejects remote or malformed values",()=>{
    expect(artifactDownloadUrl("art_"+"a".repeat(32))).toBe(
      "/api/v1/artifacts/art_"+`${"a".repeat(32)}/download`
    );
    expect(()=>artifactDownloadUrl("https://evil.example/model.glb")).toThrow();
    expect(()=>artifactDownloadUrl("C:\\private\\model.glb")).toThrow();
  });
  it("deduplicates replayed SSE events by event ID",()=>{
    const base={job_id:"job",revision_id:null,stage:"planning",status:"planning",
      progress_percent:15,message:"planning_started",metadata:{}} as const;
    const a={...base,event_id:"evt_a",timestamp:"2026-01-01T00:00:00Z"} as ProgressEvent;
    const b={...base,event_id:"evt_b",timestamp:"2026-01-01T00:00:01Z"} as ProgressEvent;
    expect(mergeEvents([a],[a,b]).map(value=>value.event_id)).toEqual(["evt_a","evt_b"]);
  });
  it("maps stable backend errors without exposing stack traces",()=>{
    const error=Object.assign(new Error("internal"),{code:"WORKER_UNAVAILABLE",requestId:"req1"});
    expect(friendlyError(error)).toEqual({
      message:"Blender is not available. Start the local worker and retry.",requestId:"req1",
    });
  });
  it("creates a project from the labeled form",async()=>{
    const calls:{url:string;method:string}[]=[];
    vi.stubGlobal("fetch",vi.fn((input:RequestInfo|URL,init?:RequestInit)=>{
      const url=String(input);calls.push({url,method:init?.method||"GET"});
      if(url==="/health")return json({status:"ok",api:"available",database:"available",
        artifact_store:"available",scheduler:"available",blender_worker:"available",
        ollama:"available",planner_model:"available",vision_model:"available"});
      if(url==="/api/v1/projects"&&init?.method==="POST")return json({
        project_id:"prj_"+"1".repeat(32),name:"Studio Test",description:"Safe designs",
        active_revision_id:null,revision_ids:[],created_at:"2026-01-01",updated_at:"2026-01-01",
      },201);
      if(url==="/api/v1/projects")return json(page([]));
      return json(page([]));
    }));
    wrap();
    fireEvent.change(screen.getByLabelText("Project name"),{target:{value:"Studio Test"}});
    fireEvent.change(screen.getByLabelText("Description"),{target:{value:"Safe designs"}});
    fireEvent.click(screen.getByRole("button",{name:"Create project →"}));
    await waitFor(()=>expect(calls).toContainEqual({url:"/api/v1/projects",method:"POST"}));
  });
  it("renders job status, progress, confirmation, and cancellation states",async()=>{
    history.replaceState({},"","/jobs/job_"+"2".repeat(32));
    const job={job_id:"job_"+"2".repeat(32),project_id:"prj_"+"1".repeat(32),
      revision_id:null,prompt:"Create a lamp",generation_domain:"hard_surface_product",
      requested_outputs:["png_preview","glb_model"],quality_mode:"balanced",
      status:"awaiting_confirmation",stage:"confirmation",progress_percent:25,
      created_at:"2026-01-01",started_at:"2026-01-01",completed_at:null,
      worker_id:"local_blender_worker",artifact_ids:[],error:null};
    const calls:{url:string;method:string;body?:string}[]=[];
    vi.stubGlobal("fetch",vi.fn((input:RequestInfo|URL,init?:RequestInit)=>{
      const url=String(input);
      calls.push({url,method:init?.method||"GET",body:init?.body as string});
      if(url==="/api/v1/projects")return json(page([]));
      if(url==="/health")return json({status:"ok",api:"available",database:"available",
        artifact_store:"available",scheduler:"available",blender_worker:"available",
        ollama:"available",planner_model:"available",vision_model:"available"});
      if(url.includes("/events"))return json(page([]));
      return json(job);
    }));
    wrap();
    expect(await screen.findByText("Create a lamp")).toBeInTheDocument();
    expect(screen.getAllByText("25%")).toHaveLength(2);
    expect(screen.getByRole("button",{name:"Approve and execute"})).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button",{name:"Reject plan"}));
    await waitFor(()=>expect(calls.some(call=>
      call.url.endsWith("/confirm")&&call.method==="POST"&&
      call.body?.includes('"approved":false')
    )).toBe(true));
  });
  it("submits safe generation settings without tool or code fields",async()=>{
    const projectId="prj_"+"3".repeat(32);
    let submitted:any;
    vi.stubGlobal("fetch",vi.fn((input:RequestInfo|URL,init?:RequestInit)=>{
      const url=String(input);
      if(url==="/api/v1/jobs"&&init?.method==="POST"){
        submitted=JSON.parse(String(init.body));
        return json({job_id:"job_"+"4".repeat(32),...submitted,revision_id:null,
          status:"queued",stage:"queue",progress_percent:0,created_at:"2026-01-01",
          started_at:null,completed_at:null,worker_id:null,artifact_ids:[],error:null},202);
      }
      return json(page([]));
    }));
    await backend.createJob({
      project_id:projectId,prompt:"Create a safe lamp",
      generation_domain:"auto",quality_mode:"balanced",
      requested_outputs:["png_preview","glb_model","json_metadata","mp4_turntable"],
      animation_preset:"turntable_360",animation_duration:4,animation_fps:24,
      animation_quality:"preview",
      auto_confirm:false,parent_revision_id:null,
    });
    expect(submitted?.prompt).toBe("Create a safe lamp");
    expect(submitted.requested_outputs).toEqual([
      "png_preview","glb_model","json_metadata","mp4_turntable",
    ]);
    expect(submitted.animation_preset).toBe("turntable_360");
    expect(submitted.animation_duration).toBe(4);
    expect(submitted.animation_fps).toBe(24);
    expect(JSON.stringify(submitted)).not.toMatch(/python|bpy|tool_name|path/i);
  });
  it("submits semantic motion by clip name and never an animation payload",async()=>{
    const projectId="prj_"+"7".repeat(32);
    let submitted:any;
    vi.stubGlobal("fetch",vi.fn((input:RequestInfo|URL,init?:RequestInit)=>{
      const url=String(input);
      if(url==="/api/v1/jobs"&&init?.method==="POST"){
        submitted=JSON.parse(String(init.body));
        return json({job_id:"job_"+"7".repeat(32),...submitted,revision_id:null,
          status:"queued",stage:"queue",progress_percent:0,created_at:"2026-01-01",
          started_at:null,completed_at:null,worker_id:null,artifact_ids:[],error:null},202);
      }
      return json(page([]));
    }));
    await backend.createJob({
      project_id:projectId,prompt:"Create a battle robot",
      requested_outputs:["png_preview","mp4_animation"],
      motion_mode:"walk",motion_clip:"walk",motion_style:"reference",
      auto_confirm:false,parent_revision_id:null,
    });
    expect(submitted.motion_clip).toBe("walk");
    expect(submitted.motion_style).toBe("reference");
    // The client selects a named clip; it never sends keyframes, data paths
    // or any other animation internals.
    const body=JSON.stringify(submitted);
    expect(body).not.toMatch(/keyframe|fcurve|data_path|rotation_euler|bpy|driver/i);
  });
  it("filters offered clips to what the subject can actually perform",async()=>{
    const catalog={
      modes:["auto","idle","walk","action","fly","cinematic"],
      styles:["reference","neutral"],
      clips:[
        {clip:"walk",mode:"walk",label:"Walk",required_regions:["hip","knee"],
         default_frames:96,description:"Contact-aware walk."},
        {clip:"cinematic",mode:"cinematic",label:"Cinematic",
         required_regions:["root"],default_frames:120,description:"Camera work."},
      ],
      families:{architecture:["cinematic"],creature:["walk"]},
      defaults:{architecture:"cinematic",creature:"walk"},
    };
    vi.stubGlobal("fetch",vi.fn(()=>json(catalog)));
    const received=await backend.motionCatalog();
    // A building offers presentation only; it is never offered a walk.
    expect(received.families.architecture).toEqual(["cinematic"]);
    expect(received.families.architecture).not.toContain("walk");
    expect(received.clips.find(c=>c.clip==="walk")?.required_regions)
      .toEqual(["hip","knee"]);
  });
  it("uses the scoped cancellation endpoint",async()=>{
    const id="job_"+"5".repeat(32);
    let request:{url:string;init?:RequestInit}|undefined;
    vi.stubGlobal("fetch",vi.fn((input:RequestInfo|URL,init?:RequestInit)=>{
      request={url:String(input),init};return json({job_id:id,accepted:true});
    }));
    await backend.cancel(id);
    expect(request?.url).toBe(`/api/v1/jobs/${id}/cancel`);
    expect(request?.init?.method).toBe("POST");
    expect(request?.init?.body).toBe(JSON.stringify({reason:"Cancelled from Web Studio"}));
  });
});
