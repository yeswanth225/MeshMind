import { useEffect,useState } from 'react';
import { api,baseUrl,getToken,type Device,type AgentWorkspace,type AgentEvent,type Member,type Task } from './api';

export function AgentActivity({projectId,members=[],showEvents=true}:{projectId:string;members?:Member[];showEvents?:boolean}){
  const [devices,setDevices]=useState<Device[]>([]),[workspaces,setWorkspaces]=useState<AgentWorkspace[]>([]),[events,setEvents]=useState<AgentEvent[]>([]),[tasks,setTasks]=useState<Task[]>([]);
  const [state,setState]=useState('Connecting'),[error,setError]=useState(''),[loading,setLoading]=useState(true);
  useEffect(()=>{
    let active=true,socket:WebSocket|null=null,retry:ReturnType<typeof setTimeout>|null=null,attempt=0;
    async function reload(){try{const [d,w,e,t]=await Promise.all([api.devices(projectId),api.workspaces(projectId),api.agentEvents(projectId),api.tasks(projectId)]);if(active){setDevices(d.filter(x=>x.agent_version!=='browser-demo'));setWorkspaces(w);setEvents(e);setTasks(t);setError('');}}catch(e){if(active)setError((e as Error).message);}finally{if(active)setLoading(false);}}
    void reload();const interval=setInterval(()=>{void reload();},10000);
    const url=new URL(baseUrl);url.protocol=url.protocol==='https:'?'wss:':'ws:';url.pathname=`/api/v1/projects/${projectId}/stream`;
    function connect(){if(!active)return;setState(attempt?'Reconnecting':'Connecting');const ws=new WebSocket(url);socket=ws;
      ws.onopen=()=>ws.send(JSON.stringify({type:'auth',token:getToken()}));
      ws.onmessage=e=>{try{const frame=JSON.parse(e.data);if(frame.type==='ready'){attempt=0;setState('Online');void reload();}if(frame.type==='event'||frame.type==='demo.update'||frame.type==='task.updated')void reload();}catch{}};
      ws.onclose=event=>{if(!active)return;if(event.code===1008){setState('Unavailable');setError('Live stream access was denied. Sign in again or check project membership.');return;}setState('Reconnecting');retry=setTimeout(connect,Math.min(30000,1000*2**Math.min(attempt++,5)));};ws.onerror=()=>ws.close();}
    connect();return()=>{active=false;clearInterval(interval);if(retry)clearTimeout(retry);socket?.close();};
  },[projectId]);
  const heartbeat=(id:string)=>events.find(e=>e.device_id===id&&e.event_type==='device.heartbeat');
  return <section className="agent-activity"><h2>Local agents and workspaces</h2><p>Live stream: {state}</p>{loading?<p>Loading devices…</p>:devices.length?devices.map(d=>{const current=tasks.find(t=>t.assigned_device_id===d.id&&t.status!=='COMPLETED');return <div className="panel" key={d.id}><h3>{d.device_name} · {d.connection_status==='CONNECTED'?'ONLINE':'OFFLINE'}</h3><p>Member: {members.find(m=>m.user_id===d.user_id)?.email||d.user_id}</p><p>{d.operating_system} · agent {d.agent_version}</p><p>Last seen: {new Date(d.last_seen_at).toLocaleString()} · Last heartbeat: {heartbeat(d.id)?new Date(heartbeat(d.id)!.timestamp).toLocaleString():'Not received'}</p><p>Current task: {current?`${current.title} · ${current.status}`:'None'}</p>{workspaces.filter(w=>w.device_id===d.id).map(w=><p key={w.workspace_id}>Workspace {w.workspace_id} · {w.status} · branch {w.branch||'unknown'} · {w.repository_url}</p>)}</div>;}):<p>No local agents registered. Enroll one on a member laptop and register its workspace.</p>}{showEvents&&<><h3>Recent agent activity</h3>{events.length?events.slice(0,30).map(e=><p key={e.event_id}>{new Date(e.timestamp).toLocaleString()} · {e.event_type} · {String(e.metadata.path||e.metadata.branch||e.metadata.workspace_id||'')}</p>):<p>No agent events received.</p>}</>}{error&&<p role="alert">{error}</p>}</section>;
}
