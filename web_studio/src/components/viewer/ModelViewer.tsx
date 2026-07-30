import {useEffect,useRef,useState} from "react";
import {loadViewer} from "../../../../web_viewer/src/viewer";
import {artifactDownloadUrl} from "../../api/client";

type Runtime = Awaited<ReturnType<typeof loadViewer>>;

export function ModelViewer({artifactId,metadata}:{
  artifactId:string;metadata?:Record<string,unknown>;
}) {
  const host=useRef<HTMLDivElement>(null);
  const runtime=useRef<Runtime|null>(null);
  const [state,setState]=useState<"loading"|"loaded"|"error">("loading");
  const [grid,setGrid]=useState(false);
  const [wire,setWire]=useState(false);
  useEffect(()=>{
    let active=true;
    loadViewer(host.current!,artifactDownloadUrl(artifactId)).then(value=>{
      if(!active){value.dispose();return}
      runtime.current=value;setState("loaded");
    }).catch(()=>active&&setState("error"));
    return()=>{active=false;runtime.current?.dispose();runtime.current=null};
  },[artifactId]);
  const toggleGrid=()=>{
    const next=!grid;setGrid(next);
    runtime.current?.setGrid(next);
  };
  return <section className="viewer-shell" aria-label="Interactive 3D model">
    <div ref={host} className="viewer-canvas"/>
    <div className="viewer-tools" aria-label="Viewer controls">
      <button onClick={()=>runtime.current?.resetCamera()}>Reset camera</button>
      <button aria-pressed={grid} onClick={toggleGrid}>Grid</button>
      <button aria-pressed={wire} onClick={()=>{
        const next=!wire;setWire(next);runtime.current?.setWireframe(next);
      }}>Wireframe</button>
      <button onClick={()=>host.current?.requestFullscreen()}>Fullscreen</button>
    </div>
    <p className={`viewer-state ${state}`} role="status">
      {state==="loading"?"Loading 3D model…":state==="error"?"Model could not be loaded.":"3D model loaded. Drag to orbit, wheel to zoom, right-drag to pan."}
    </p>
    <details className="sr-fallback"><summary>Model text description</summary>
      <pre>{JSON.stringify(metadata||{},null,2)}</pre>
    </details>
  </section>;
}
