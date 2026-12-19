import WebSocket from 'ws';
import { EventQueue } from '../queue/index.ts';
import { validateEvent, type EventEnvelope } from '../events/index.ts';
export type ConnectionState='Online'|'Offline'|'Reconnecting'|'Unavailable';
export class AgentConnection {
  private socket:WebSocket|null=null;
  private retry:NodeJS.Timeout|null=null;
  private heartbeat:NodeJS.Timeout|null=null;
  private stopped=false;
  private attempt=0;
  state:ConnectionState='Offline';
  lastSeen:string|null=null;
  private serverUrl:string;private projectId:string;private token:string;private queue:EventQueue;private status:(state:ConnectionState,lastSeen:string|null)=>void;private onReady:()=>Promise<void>;private onEvent?: (event:EventEnvelope)=>void;private onCommand?:(frame:Record<string,unknown>)=>Promise<void>;
  constructor(serverUrl:string,projectId:string,token:string,queue:EventQueue,status:(state:ConnectionState,lastSeen:string|null)=>void,onReady:()=>Promise<void>,onEvent?:(event:EventEnvelope)=>void,onCommand?:(frame:Record<string,unknown>)=>Promise<void>){this.serverUrl=serverUrl;this.projectId=projectId;this.token=token;this.queue=queue;this.status=status;this.onReady=onReady;this.onEvent=onEvent;this.onCommand=onCommand;}
  start(){this.stopped=false;this.connect();}
  private connect(){
    if(this.stopped)return;
    this.state=this.attempt?'Reconnecting':'Offline';this.status(this.state,this.lastSeen);
    const url=new URL(this.serverUrl);url.protocol=url.protocol==='https:'?'wss:':'ws:';url.pathname=`/api/v1/projects/${this.projectId}/stream`;
    const ws=new WebSocket(url,{handshakeTimeout:10000,maxPayload:100000});this.socket=ws;
    ws.on('open',()=>ws.send(JSON.stringify({type:'auth',token:this.token})));
    ws.on('message',async bytes=>{
      let frame:Record<string,unknown>;
      try{frame=JSON.parse(bytes.toString());}catch{return;}
      if(frame.type==='ready'){
        this.attempt=0;this.state='Online';this.lastSeen=new Date().toISOString();this.status(this.state,this.lastSeen);
        try{await this.onReady();await this.flush();}catch(error){console.error(`Agent ready action failed: ${(error as Error).message}`);}
      }else if(frame.type==='ack'&&typeof frame.event_id==='string'){
        await this.queue.ack(frame.event_id);
        this.lastSeen=new Date().toISOString();this.status(this.state,this.lastSeen);
      }else if(frame.type==='event'&&frame.event&&this.onEvent){
        this.onEvent(frame.event as EventEnvelope);
      }else if((frame.type==='demo.message'||frame.type==='demo.batch'||frame.type==='task.updated')&&this.onCommand){
        void this.onCommand(frame).catch(error=>console.error(`Demo command failed: ${(error as Error).message}`));
      }
    });
    ws.on('close',(code)=>{if(this.socket!==ws)return;this.socket=null;this.state=code===1008?'Unavailable':'Offline';this.status(this.state,this.lastSeen);if(!this.stopped&&code!==1008){const delay=Math.min(30000,1000*2**Math.min(this.attempt++,5));this.retry=setTimeout(()=>this.connect(),delay+Math.random()*500);}});
    ws.on('error',()=>{});
  }
  async send(event:EventEnvelope){validateEvent(event);await this.queue.add(event);if(this.socket?.readyState===WebSocket.OPEN&&this.state==='Online')this.socket.send(JSON.stringify({type:'event',event}));}
  async flush(){if(this.socket?.readyState!==WebSocket.OPEN)return;for(const event of this.queue.all())this.socket.send(JSON.stringify({type:'event',event}));}
  reply(frame:Record<string,unknown>){if(this.socket?.readyState!==WebSocket.OPEN||this.state!=='Online')throw new Error('Agent is offline');this.socket.send(JSON.stringify(frame));}
  async stop(){this.stopped=true;if(this.retry)clearTimeout(this.retry);if(this.heartbeat)clearInterval(this.heartbeat);this.socket?.close();this.state='Offline';this.status(this.state,this.lastSeen);}
}

export async function coordinatorFetch<T>(server:string,path:string,token:string,method='GET',body?:object,extraHeaders:Record<string,string>={}):Promise<T>{
  const response=await fetch(new URL(path,server),{method,headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json',...extraHeaders},body:body?JSON.stringify(body):undefined});
  const data=await response.json().catch(()=>({}));
  if(!response.ok)throw new Error(data?.error?.message||`Coordinator returned ${response.status}`);
  return data as T;
}

export async function coordinatorPublicPost<T>(server:string,path:string,body:object):Promise<T>{
  const response=await fetch(new URL(path,server),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await response.json().catch(()=>({}));
  if(!response.ok)throw new Error(data?.error?.message||`Coordinator returned ${response.status}`);
  return data as T;
}
