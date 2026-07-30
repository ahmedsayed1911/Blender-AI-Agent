import "@testing-library/jest-dom/vitest";
import {afterEach,vi} from "vitest";
import {cleanup} from "@testing-library/react";
afterEach(()=>{cleanup();vi.restoreAllMocks();history.replaceState({},"","/")});

class MockEventSource {
  static instances:MockEventSource[]=[];
  onerror:((event:Event)=>void)|null=null;
  listeners:Record<string,((event:any)=>void)[]>={};
  constructor(public url:string){MockEventSource.instances.push(this)}
  addEventListener(name:string,callback:(event:any)=>void){
    (this.listeners[name]||=[]).push(callback);
  }
  close(){}
  emit(name:string,data:unknown,lastEventId=""){
    this.listeners[name]?.forEach(callback=>callback({data:JSON.stringify(data),lastEventId}));
  }
}
Object.assign(globalThis,{EventSource:MockEventSource});
