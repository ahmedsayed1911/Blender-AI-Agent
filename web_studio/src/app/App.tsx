import {useMutation,useQuery,useQueryClient} from "@tanstack/react-query";
import {FormEvent,useEffect,useMemo,useState} from "react";
import {backend} from "../api";
import {artifactDownloadUrl,friendlyError} from "../api/client";
import type {Artifact,Job,JobStatus,Project,ProgressEvent,Revision} from "../api/types";
import {useJobStream,mergeEvents} from "../hooks/useJobStream";
import {ModelViewer} from "../components/viewer/ModelViewer";

const go=(path:string)=>{history.pushState({}, "", path);dispatchEvent(new PopStateEvent("popstate"))};
const fmt=(value:string)=>new Date(value).toLocaleString();
const short=(value:string)=>value.slice(0,10);
const stages=["queued","preparing","planning","awaiting_confirmation","executing",
  "rendering","visual_review","repairing","animating","rendering_video","exporting","completed"];
const terminal=new Set<JobStatus>(["completed","failed","cancelled"]);

function Badge({value}:{value:string}) {
  return <span className={`badge badge-${value}`}>● {value.replaceAll("_"," ")}</span>;
}
function ErrorBox({error}:{error:unknown}) {
  const value=friendlyError(error);
  return <div className="error-box" role="alert"><strong>{value.message}</strong>
    {value.requestId&&<small>Request {value.requestId}</small>}</div>;
}
function HealthPill(){
  const {data,error}=useQuery({queryKey:["health"],queryFn:backend.health,refetchInterval:10000});
  const state=error?"offline":data?.status||"checking";
  return <div className={`health health-${state}`} role="status">
    <span aria-hidden="true">●</span> API {state}
    {data&&<span className="health-detail">Blender {data.blender_worker} · Ollama {data.ollama}</span>}
  </div>;
}
function Shell({children,project}:{children:React.ReactNode;project?:Project}){
  const projects=useQuery({queryKey:["projects"],queryFn:backend.projects});
  return <div className="studio">
    <header><button className="brand" onClick={()=>go("/")}>BA<span>studio</span></button>
      <HealthPill/></header>
    <aside className="sidebar"><div className="sidebar-head"><span>Projects</span>
      <button aria-label="Create project" onClick={()=>go("/")}>＋</button></div>
      <nav>{projects.data?.items.map(item=><button key={item.project_id}
        className={project?.project_id===item.project_id?"active":""}
        onClick={()=>go(`/projects/${item.project_id}`)}>
        <span className="project-mark">{item.name.slice(0,1).toUpperCase()}</span>
        <span>{item.name}</span></button>)}</nav>
      <div className="sidebar-note">Safe MCP creation<br/><small>No raw Python or Blender code</small></div>
    </aside>
    <main>{children}</main>
  </div>
}

function CreateProject(){
  const query=useQueryClient();
  const [name,setName]=useState("");const [description,setDescription]=useState("");
  const create=useMutation({mutationFn:backend.createProject,onSuccess:value=>{
    query.invalidateQueries({queryKey:["projects"]});go(`/projects/${value.project_id}`);
  }});
  return <form className="create-project panel" onSubmit={event=>{
    event.preventDefault();create.mutate({name:name.trim(),description:description.trim()});
  }}><p className="eyebrow">New workspace</p><h2>Create a project</h2>
    <label>Project name<input required maxLength={128} value={name}
      onChange={e=>setName(e.target.value)} placeholder="Product concepts"/></label>
    <label>Description<textarea maxLength={2000} value={description}
      onChange={e=>setDescription(e.target.value)} placeholder="What will you create?"/></label>
    {create.error&&<ErrorBox error={create.error}/>}
    <button className="primary" disabled={!name.trim()||create.isPending}>
      {create.isPending?"Creating…":"Create project →"}</button></form>;
}
function Home(){
  const projects=useQuery({queryKey:["projects"],queryFn:backend.projects});
  return <Shell><div className="home-grid"><section className="hero">
    <p className="eyebrow">Local generative 3D</p>
    <h1>Describe it.<br/><em>Build it safely.</em></h1>
    <p>Plan, generate, review, and revise Blender scenes through a controlled tool pipeline.</p>
    <div className="metric-row"><div><b>{projects.data?.total||0}</b><span>Projects</span></div>
      <div><b>GLB</b><span>Interactive output</span></div><div><b>MCP</b><span>Guarded tools</span></div></div>
    <section className="recent"><h2>Recent projects</h2>
      {projects.isLoading?<p>Loading projects…</p>:projects.data?.items.length?
        <div className="project-cards">{projects.data.items.slice(-4).reverse().map(project=>
          <button key={project.project_id} onClick={()=>go(`/projects/${project.project_id}`)}>
            <span className="project-mark">{project.name[0]}</span><strong>{project.name}</strong>
            <small>{project.revision_ids.length} revisions · Updated {fmt(project.updated_at)}</small>
          </button>)}</div>:<p className="muted">Your projects will appear here.</p>}
    </section></section><CreateProject/></div></Shell>;
}

type JobFormProps={project:Project;parentRevision?:string};
function JobForm({project,parentRevision}:JobFormProps){
  const [prompt,setPrompt]=useState("");const [domain,setDomain]=useState("auto");
  const [quality,setQuality]=useState("balanced");const [auto,setAuto]=useState(false);
  const [refinement,setRefinement]=useState("standard");
  const [video,setVideo]=useState(false);const [preset,setPreset]=useState("turntable_360");
  const [duration,setDuration]=useState(5);const [fps,setFps]=useState(24);
  const [videoQuality,setVideoQuality]=useState("medium");
  const [motionMode,setMotionMode]=useState("auto");
  const [motionClip,setMotionClip]=useState("auto");
  const [motionStyle,setMotionStyle]=useState("reference");
  const [outputs,setOutputs]=useState(["png_preview","glb_model","json_metadata"]);
  // The catalogue decides which clips exist; the Studio never invents one.
  const catalog=useQuery({queryKey:["motion-catalog"],queryFn:backend.motionCatalog,
    staleTime:5*60*1000});
  // Clips are filtered by the family this prompt is heading for, so a castle
  // is never offered a walk.
  const family=domain==="stylized_creature"?"creature":
    domain==="hard_surface_product"?"product":
    domain==="interior_environment"?"architecture":null;
  const familyClips=family?catalog.data?.families[family]:undefined;
  const clipsForMode=(catalog.data?.clips??[]).filter(clip=>
    (!familyClips||familyClips.includes(clip.clip))&&
    (motionMode==="auto"||clip.mode===motionMode));
  const selectedClip=catalog.data?.clips.find(clip=>clip.clip===motionClip);
  const create=useMutation({mutationFn:backend.createJob,onSuccess:value=>go(`/jobs/${value.job_id}`)});
  const toggle=(value:string)=>setOutputs(current=>current.includes(value)?
    current.filter(item=>item!==value):[...current,value]);
  return <form className="generation-form panel" onSubmit={(event:FormEvent)=>{
    event.preventDefault();create.mutate({project_id:project.project_id,prompt:prompt.trim(),
      generation_domain:domain,quality_mode:quality,requested_outputs:outputs,
      refinement_level:refinement,animation_preset:preset,
      animation_duration:duration,animation_fps:fps,video_quality:videoQuality,
      motion_mode:motionMode,motion_clip:motionClip,motion_style:motionStyle,
      auto_confirm:auto,parent_revision_id:parentRevision||null});
  }}><div className="form-title"><div><p className="eyebrow">{parentRevision?"Revision request":"New generation"}</p>
    <h2>{parentRevision?"Refine this design":"What do you want to create?"}</h2></div>
    <span className="safe-chip">Shield · validated tools</span></div>
    <label>Design prompt<textarea required minLength={3} maxLength={8000} value={prompt}
      onChange={e=>setPrompt(e.target.value)}
      placeholder={parentRevision?"Make the blade longer and the grip darker.":"Describe anything: a medieval longsword, a battle robot, a sci-fi spaceship, a fantasy castle…"}/></label>
    <div className="form-grid"><label>Domain<select value={domain} onChange={e=>setDomain(e.target.value)}>
      <option value="auto">Auto detect</option><option value="general_object">General object</option>
      <option value="interior_environment">Interior environment</option>
      <option value="hard_surface_product">Hard-surface product</option>
      <option value="stylized_creature">Stylized creature</option></select></label>
      <label>Quality<select value={quality} onChange={e=>setQuality(e.target.value)}>
        <option value="fast">Fast</option><option value="balanced">Balanced</option>
        <option value="quality">Quality</option></select></label>
      <label>Detail<select value={refinement} onChange={e=>setRefinement(e.target.value)}>
        <option value="draft">Draft</option><option value="standard">Standard</option>
        <option value="high">High</option>
        <option value="presentation">Presentation</option></select></label></div>
    <fieldset><legend>Outputs</legend><div className="checks">
      {[["png_preview","PNG preview"],["glb_model","Interactive GLB"],["json_metadata","Metadata"]].map(([id,label])=>
        <label key={id}><input type="checkbox" checked={outputs.includes(id)}
          onChange={()=>toggle(id)}/><span>{label}</span></label>)}
        <label><input type="checkbox" checked={video}
          onChange={e=>{setVideo(e.target.checked);const id=preset==="creature_idle"?"mp4_animation":"mp4_turntable";
            setOutputs(current=>e.target.checked?[...current.filter(x=>!x.startsWith("mp4_")),id]:
              current.filter(x=>!x.startsWith("mp4_")))}}/><span>Create animation video</span></label>
      </div></fieldset>
    {video&&<div className="form-grid animation-options">
      <label>Animation preset<select value={preset} onChange={e=>{setPreset(e.target.value);
        const id=e.target.value==="creature_idle"?"mp4_animation":"mp4_turntable";
        setOutputs(current=>[...current.filter(x=>!x.startsWith("mp4_")),id])}}>
        <option value="turntable_360">360° turntable</option>
        <option value="camera_orbit">Camera orbit</option>
        <option value="product_reveal">Product reveal</option>
        <option value="creature_idle">Creature idle</option></select></label>
      <label>Duration<select value={duration} onChange={e=>setDuration(Number(e.target.value))}>
        <option value={4}>4 seconds</option><option value={5}>5 seconds</option>
        <option value={6}>6 seconds</option></select></label>
      <label>FPS<select value={fps} onChange={e=>setFps(Number(e.target.value))}>
        <option value={24}>24 FPS</option><option value={30}>30 FPS</option></select></label>
      <label>Video quality<select value={videoQuality} onChange={e=>setVideoQuality(e.target.value)}>
        <option value="draft">Draft</option><option value="medium">Medium</option>
        <option value="high">High</option></select></label></div>}
    {video&&<fieldset className="motion-options"><legend>Motion</legend>
      <div className="form-grid">
        <label>Motion mode<select value={motionMode} onChange={e=>{
          setMotionMode(e.target.value);setMotionClip("auto");
          setOutputs(current=>[...current.filter(x=>!x.startsWith("mp4_")),
            e.target.value==="auto"?"mp4_turntable":"mp4_animation"]);
        }}>
          {(catalog.data?.modes??["auto"]).map(mode=>
            <option key={mode} value={mode}>
              {mode==="auto"?"Auto (preset turntable)":mode[0].toUpperCase()+mode.slice(1)}
            </option>)}</select></label>
        <label>Clip<select value={motionClip} disabled={motionMode==="auto"}
          onChange={e=>{setMotionClip(e.target.value);
            setOutputs(current=>[...current.filter(x=>!x.startsWith("mp4_")),
              "mp4_animation"]);}}>
          <option value="auto">Auto for this subject</option>
          {clipsForMode.map(clip=>
            <option key={clip.clip} value={clip.clip}>{clip.label}</option>)}
        </select></label>
        <label>Motion style<select value={motionStyle}
          onChange={e=>setMotionStyle(e.target.value)}>
          {(catalog.data?.styles??["reference"]).map(style=>
            <option key={style} value={style}>
              {style==="reference"?"Reference profile":"Neutral"}
            </option>)}</select></label>
      </div>
      {selectedClip&&<p className="muted motion-detail">
        {selectedClip.description}
        {selectedClip.required_regions.length>0&&
          <> · needs {selectedClip.required_regions.join(", ")}</>}
        <> · {selectedClip.default_frames} frames</>
      </p>}
      {motionMode!=="auto"&&<p className="muted motion-detail">
        Semantic motion is validated against joint limits and foot contact
        before it is keyed.
      </p>}
    </fieldset>}
    <label className="auto-confirm"><input type="checkbox" checked={auto}
      onChange={e=>setAuto(e.target.checked)}/><span><b>Auto-confirm this job</b>
      <small>Only enable for a plan you intentionally approve in advance.</small></span></label>
    {create.error&&<ErrorBox error={create.error}/>}
    <button className="primary" disabled={create.isPending||!prompt.trim()||!outputs.length}>
      {create.isPending?"Submitting…":parentRevision?"Create immutable revision →":"Generate design →"}</button>
  </form>;
}

function ProjectPage({id}:{id:string}){
  const queryClient=useQueryClient();
  const [editing,setEditing]=useState(false);
  const project=useQuery({queryKey:["project",id],queryFn:()=>backend.project(id)});
  const jobs=useQuery({queryKey:["jobs",id],queryFn:()=>backend.jobs(id),refetchInterval:4000});
  const revisions=useQuery({queryKey:["revisions",id],queryFn:()=>backend.revisions(id)});
  if(project.isLoading)return <Shell><p>Loading project…</p></Shell>;
  if(project.error||!project.data)return <Shell><ErrorBox error={project.error}/></Shell>;
  const updateProject=async(event:FormEvent<HTMLFormElement>)=>{
    event.preventDefault();
    const fields=new FormData(event.currentTarget);
    await backend.updateProject(id,{
      name:String(fields.get("name")||"").trim(),
      description:String(fields.get("description")||"").trim(),
    });
    await queryClient.invalidateQueries({queryKey:["project",id]});
    await queryClient.invalidateQueries({queryKey:["projects"]});
    setEditing(false);
  };
  return <Shell project={project.data}><div className="page project-page">
    <div className="page-heading"><div><p className="eyebrow">Project</p><h1>{project.data.name}</h1>
      <p>{project.data.description||"No description yet."}</p></div><div>
      <span className="revision-count">{revisions.data?.total||0} revisions</span>
      <button className="back edit-project" onClick={()=>setEditing(value=>!value)}>
        {editing?"Close editor":"Edit details"}</button></div></div>
    {editing&&<form className="project-editor panel" onSubmit={updateProject}>
      <label>Project name<input name="name" required maxLength={128}
        defaultValue={project.data.name}/></label>
      <label>Project description<textarea name="description" maxLength={2000}
        defaultValue={project.data.description}/></label>
      <button className="primary">Save project</button>
    </form>}
    <div className="project-layout"><JobForm project={project.data}/>
      <aside className="activity panel"><h2>Recent activity</h2>
        {jobs.data?.items.slice().reverse().slice(0,8).map(job=><button key={job.job_id}
          onClick={()=>go(`/jobs/${job.job_id}`)}><div><Badge value={job.status}/>
          <strong>{job.prompt}</strong></div><small>{Math.round(job.progress_percent)}% · {fmt(job.created_at)}</small></button>)}
        {!jobs.data?.items.length&&<p className="muted">No jobs yet.</p>}
      </aside></div>
    <section className="revisions"><div className="section-title"><h2>Revision history</h2>
      <span>Immutable design snapshots</span></div><div className="revision-grid">
      {revisions.data?.items.slice().reverse().map(revision=><button key={revision.revision_id}
        onClick={()=>go(`/revisions/${revision.revision_id}`)}>
        <div className="revision-thumb">R{revision.revision_number}</div>
        <strong>Revision {revision.revision_number}</strong><p>{revision.prompt}</p>
        <small>{fmt(revision.created_at)} · {short(revision.revision_id)}</small></button>)}</div></section>
  </div></Shell>;
}

function StagePipeline({job}:{job:Job}){
  const current=Math.max(0,stages.indexOf(job.status));
  return <ol className="pipeline">{stages.map((stage,index)=><li key={stage}
    className={index<current?"done":index===current?"current":""}>
    <span>{index<current?"✓":index+1}</span><b>{stage.replaceAll("_"," ")}</b></li>)}</ol>;
}
function Confirmation({job}:{job:Job}){
  const query=useQueryClient();const [comment,setComment]=useState("");
  const confirmation=useMutation({mutationFn:(approved:boolean)=>backend.confirm(job.job_id,approved,comment),
    onSuccess:()=>query.invalidateQueries({queryKey:["job",job.job_id]})});
  return <section className="confirmation panel" aria-labelledby="confirm-title">
    <p className="eyebrow">Your approval is required</p><h2 id="confirm-title">Review generation plan</h2>
    <div className="confirm-summary"><div><span>Domain</span><b>{job.generation_domain}</b></div>
      <div><span>Expected outputs</span><b>{job.requested_outputs.length}</b></div>
      <div><span>Safety</span><b>Validated MCP tools</b></div></div>
    <p>The plan may create or transform Blender objects and write approved artifacts. It cannot execute arbitrary code.</p>
    <label>Optional comment<textarea maxLength={1000} value={comment}
      onChange={e=>setComment(e.target.value)} placeholder="Add a note for this decision"/></label>
    {confirmation.error&&<ErrorBox error={confirmation.error}/>}
    <div className="button-row"><button className="primary" disabled={confirmation.isPending}
      onClick={()=>confirmation.mutate(true)}>Approve and execute</button>
      <button className="danger" disabled={confirmation.isPending}
        onClick={()=>confirmation.mutate(false)}>Reject plan</button></div>
  </section>;
}
function JobPage({id}:{id:string}){
  const query=useQueryClient();
  const job=useQuery({queryKey:["job",id],queryFn:()=>backend.job(id),refetchInterval:q=>
    terminal.has(q.state.data?.status as JobStatus)?false:2500});
  const historical=useQuery({queryKey:["events",id],queryFn:()=>backend.events(id),refetchInterval:5000});
  const stream=useJobStream(id,job.data?.status);
  const events=useMemo(()=>mergeEvents(historical.data?.items||[],stream.events),
    [historical.data,stream.events]);
  useEffect(()=>{if(stream.lastEvent)query.invalidateQueries({queryKey:["job",id]})},
    [stream.lastEvent,id,query]);
  const cancel=useMutation({mutationFn:()=>backend.cancel(id),onSuccess:()=>query.invalidateQueries({queryKey:["job",id]})});
  if(job.isLoading)return <Shell><p>Loading job…</p></Shell>;
  if(job.error||!job.data)return <Shell><ErrorBox error={job.error}/></Shell>;
  const value=job.data;
  return <Shell><div className="page job-page"><div className="page-heading"><div>
    <button className="back" onClick={()=>go(`/projects/${value.project_id}`)}>← Project</button>
    <p className="eyebrow">Generation job · {short(value.job_id)}</p><h1>{value.prompt}</h1></div>
    <Badge value={value.status}/></div>
    <div className="job-summary panel"><div className="progress-head"><div><b>{Math.round(value.progress_percent)}%</b>
      <span>{stream.lastEvent?.message.replaceAll("_"," ")||value.stage}</span></div>
      <span className={`connection connection-${stream.connection}`}>● {stream.connection}</span></div>
      <progress max="100" value={value.progress_percent}>{value.progress_percent}%</progress>
      <div className="job-meta"><span>Domain <b>{value.generation_domain}</b></span>
        <span>Quality <b>{value.quality_mode}</b></span><span>Worker <b>{value.worker_id||"Assigning"}</b></span>
        <span>Started <b>{value.started_at?fmt(value.started_at):"Pending"}</b></span></div></div>
    <StagePipeline job={value}/>
    {value.status==="awaiting_confirmation"&&<Confirmation job={value}/>}
    {value.error&&<ErrorBox error={Object.assign(new Error(value.error.message),{code:value.error.code})}/>}
    <div className="job-columns"><section className="timeline panel"><div className="section-title"><h2>Event timeline</h2>
      <span>{events.length} events</span></div>{events.map(event=><article key={event.event_id}>
        <span className="timeline-dot"/><div><b>{event.message.replaceAll("_"," ")}</b>
        <small>{event.stage} · {Math.round(event.progress_percent)}%</small></div>
        <time>{new Date(event.timestamp).toLocaleTimeString()}</time></article>)}</section>
      <aside className="job-actions panel"><h2>Job details</h2><code>{value.job_id}</code>
        <h3>Outputs</h3>{value.requested_outputs.map(output=><span className="output-chip" key={output}>{output}</span>)}
        {value.revision_id&&<button className="primary" onClick={()=>go(`/revisions/${value.revision_id}`)}>
          Open completed revision →</button>}
        {!terminal.has(value.status)&&value.status!=="awaiting_confirmation"&&
          <button className="danger ghost" onClick={()=>cancel.mutate()}>Cancel job</button>}</aside></div>
  </div></Shell>;
}

function ArtifactGallery({artifacts}:{artifacts:Artifact[]}){
  const groups=artifacts.reduce<Record<string,Artifact[]>>((result,item)=>{
    (result[item.type] ||= []).push(item);return result;
  },{});
  return <section className="artifact-gallery"><div className="section-title"><h2>Artifacts</h2>
    <span>{artifacts.length} immutable files</span></div>
    {Object.entries(groups).map(([type,items])=><div key={type}><h3>{type.replaceAll("_"," ")}</h3>
      <div className="artifact-grid">{items.map(item=><article key={item.artifact_id}>
        {item.preview_url?<img src={artifactDownloadUrl(item.artifact_id)}
          alt={`Generated ${type.replaceAll("_"," ")}`}/>:<div className="file-icon">{item.mime_type.includes("json")?"{ }":"3D"}</div>}
        <div><b>{type.replaceAll("_"," ")}</b><small>{(item.size/1024).toFixed(1)} KB · {fmt(item.created_at)}</small>
          <code>{item.sha256.slice(0,12)}…</code></div>
        <a href={artifactDownloadUrl(item.artifact_id)} download>Download</a></article>)}</div></div>)}
  </section>;
}
function RevisionPage({id}:{id:string}){
  const revision=useQuery({queryKey:["revision",id],queryFn:()=>backend.revision(id)});
  const artifacts=useQuery({queryKey:["revision-artifacts",id],queryFn:()=>backend.revisionArtifacts(id)});
  const project=useQuery({queryKey:["project",revision.data?.project_id],
    queryFn:()=>backend.project(revision.data!.project_id),enabled:!!revision.data});
  if(revision.isLoading)return <Shell><p>Loading revision…</p></Shell>;
  if(revision.error||!revision.data)return <Shell><ErrorBox error={revision.error}/></Shell>;
  const model=artifacts.data?.items.find(item=>item.type==="glb_model");
  const preview=artifacts.data?.items.find(item=>item.type==="png_preview");
  const video=artifacts.data?.items.find(item=>item.type==="mp4_turntable"||item.type==="mp4_animation");
  const poster=artifacts.data?.items.find(item=>item.type==="video_thumbnail")||preview;
  return <Shell project={project.data}><div className="page revision-page">
    <div className="page-heading"><div><button className="back"
      onClick={()=>go(`/projects/${revision.data!.project_id}`)}>← Project</button>
      <p className="eyebrow">Immutable revision</p><h1>Revision {revision.data.revision_number}</h1>
      <p>{revision.data.prompt}</p></div><Badge value="completed"/></div>
    <div className="revision-layout"><div>
      {model?<ModelViewer artifactId={model.artifact_id}/>:preview?
        <figure className="preview-only"><img src={artifactDownloadUrl(preview.artifact_id)}
          alt="Generated Blender scene preview"/><figcaption>Interactive model was not requested for this revision.</figcaption></figure>:
        <div className="empty-viewer">No visual artifact is available.</div>}
      {video&&<section className="video-player panel" aria-label="Rendered animation video">
        <h2>Rendered animation</h2><video controls muted preload="metadata"
          poster={poster?artifactDownloadUrl(poster.artifact_id):undefined}>
          <source src={artifactDownloadUrl(video.artifact_id)} type={video.mime_type}/>
        </video><a href={artifactDownloadUrl(video.artifact_id)} download>Download video</a>
      </section>}
    </div><aside className="revision-details panel"><p className="eyebrow">Design record</p>
      <h2>Revision details</h2><dl><dt>Revision ID</dt><dd>{short(revision.data.revision_id)}</dd>
        <dt>Parent</dt><dd>{revision.data.parent_revision_id?short(revision.data.parent_revision_id):"Original"}</dd>
        <dt>Created</dt><dd>{fmt(revision.data.created_at)}</dd></dl>
      <h3>Quality report</h3><pre>{JSON.stringify(revision.data.quality_report,null,2)}</pre></aside></div>
    <ArtifactGallery artifacts={artifacts.data?.items||[]}/>
    {project.data&&<JobForm project={project.data} parentRevision={revision.data.revision_id}/>}
  </div></Shell>;
}

export function App(){
  const [path,setPath]=useState(location.pathname);
  useEffect(()=>{const update=()=>setPath(location.pathname);addEventListener("popstate",update);
    return()=>removeEventListener("popstate",update)},[]);
  const match=(pattern:RegExp)=>path.match(pattern)?.[1];
  const project=match(/^\/projects\/(prj_[a-f0-9]{32})$/);
  const job=match(/^\/jobs\/(job_[a-f0-9]{32})$/);
  const revision=match(/^\/revisions\/(rev_[a-f0-9]{32})$/);
  if(project)return <ProjectPage id={project}/>;
  if(job)return <JobPage id={job}/>;
  if(revision)return <RevisionPage id={revision}/>;
  return <Home/>;
}
