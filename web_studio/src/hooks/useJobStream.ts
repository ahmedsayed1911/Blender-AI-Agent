import {useEffect,useRef,useState} from "react";
import {apiUrl} from "../api/client";
import type {JobStatus,ProgressEvent} from "../api/types";

const terminal = new Set<JobStatus>(["completed","failed","cancelled"]);

export function mergeEvents(
  previous:ProgressEvent[], incoming:ProgressEvent[],
):ProgressEvent[] {
  const byId = new Map(previous.map(event=>[event.event_id,event]));
  incoming.forEach(event=>byId.set(event.event_id,event));
  return [...byId.values()].sort((a,b)=>a.timestamp.localeCompare(b.timestamp));
}

export function useJobStream(jobId:string|undefined,status?:JobStatus) {
  const [events,setEvents] = useState<ProgressEvent[]>([]);
  const [connection,setConnection] = useState<"connecting"|"live"|"delayed"|"closed">("connecting");
  const reconnects = useRef(0);
  useEffect(()=>{
    if (!jobId || (status && terminal.has(status))) {
      setConnection("closed"); return;
    }
    let source:EventSource|undefined;
    let timer:number|undefined;
    let disposed=false;
    const connect=()=>{
      if(disposed)return;
      setConnection(reconnects.current ? "delayed":"connecting");
      source=new EventSource(apiUrl(`/api/v1/jobs/${jobId}/stream`));
      source.addEventListener("progress",(raw)=>{
        const event=JSON.parse((raw as MessageEvent).data) as ProgressEvent;
        setEvents(current=>mergeEvents(current,[event]));
        setConnection("live");
        if(terminal.has(event.status)){source?.close();setConnection("closed")}
      });
      source.onerror=()=>{
        source?.close(); reconnects.current++;
        setConnection("delayed");
        timer=window.setTimeout(connect,Math.min(1000*reconnects.current,5000));
      };
    };
    connect();
    return()=>{disposed=true;source?.close();if(timer)clearTimeout(timer)};
  },[jobId,status]);
  return {events,connection,lastEvent:events.at(-1)};
}
