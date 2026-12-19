import {useEffect,useMemo,useRef,useState,type FormEvent} from 'react';
import {ReferenceOfficeScene as OfficeScene} from './ReferenceOfficeScene';
import {MEMBER_POSITIONS as POSITIONS,HOST_POSITION} from './officeLayout';
import {api,type BrowserDevice,type BrowserSummary,type Member,type ProjectWorkloadSummary,type Task,type DistributedWorkload,type DistributedWorkItem} from './api';
type OfficeEvent=BrowserSummary['activity'][number];

export type OfficePage='Live Monitoring'|'Devices'|'Task Distribution'|'Task Board'|'Activity History'|'Files & Artifacts'|'Project Workspace'|'Settings';
type OfficeState='HOST'|'OPEN'|'OFFLINE'|'IDLE'|'RECEIVING'|'WORKING'|'TESTING'|'REVIEWING'|'BLOCKED'|'COMPLETED'|'BROWSER';
export type OfficeSlot={id:string;device:BrowserDevice|null;member:Member|null;host:boolean;x:number;y:number;name:string;role:string;state:OfficeState;tasks:Task[];workloads:string[]};
export type Flight={id:number;from:string;to:string;label:string;kind:'out'|'back'};

function statusOf(device:BrowserDevice|null,tasks:Task[],items:DistributedWorkItem[]=[]):OfficeState{
  if(!device)return 'OPEN';
  if(device.kind==='BROWSER')return device.connection_status==='CONNECTED'?'BROWSER':'OFFLINE';
  if(device.connection_status!=='CONNECTED')return 'OFFLINE';
  const current=tasks.find(t=>!['COMPLETED','CANCELLED','FAILED'].includes(t.status));
  if(current?.status==='BLOCKED')return 'BLOCKED';
  if(current?.status==='IN_REVIEW')return 'REVIEWING';
  if(current?.status==='VALIDATING'||current?.status==='TESTING')return 'TESTING';
  if(current?.status==='ASSIGNED'||current?.status==='READY')return 'RECEIVING';
  if(current&&['IN_PROGRESS','RUNNING'].includes(current.status))return 'WORKING';
  if(items.some(item=>item.status==='RUNNING'))return 'WORKING';
  if(items.some(item=>['ASSIGNED','ACCEPTED'].includes(item.status)))return 'RECEIVING';
  if((device.active_work_items||0)>0||device.worker_status==='BUSY')return 'WORKING';
  if(tasks.some(t=>t.status==='COMPLETED')||items.some(item=>item.status==='COMPLETED'&&item.output_manifest.length>0&&item.output_manifest.every(output=>output.verified)))return 'COMPLETED';
  return 'IDLE';
}

function ExecutionDetails({slot,reports,error}:{slot:OfficeSlot;reports:DistributedWorkload[];error:string}){
  return <div className="workstation-execution"><h3>Assigned work</h3>
    {slot.tasks.length?slot.tasks.map(task=><div className="station-task" key={task.id}><strong>{task.title}</strong><span>{task.status}</span>{task.progress!==null&&<><progress max="100" value={task.progress} aria-label={`${task.title} progress`}/><small>{task.progress}% reported</small></>}</div>):<p>No assigned development tasks.</p>}
    <h3>Distributed workload progress</h3>{error&&<p role="alert">{error}</p>}
    {reports.filter(report=>report.items.some(item=>item.assigned_device_id===slot.device?.id)).map(report=>{
      const items=report.items.filter(item=>item.assigned_device_id===slot.device?.id),total=items.reduce((n,item)=>n+item.total_units,0),done=items.reduce((n,item)=>n+item.completed_units,0);
      const verified=items.filter(item=>item.status==='COMPLETED'&&item.output_manifest.length>0&&item.output_manifest.every(output=>output.verified)).length;
      return <div className="station-task" key={report.id}><strong>{report.title}</strong><span>{report.status}</span>{total>0&&<progress max={total} value={done} aria-label={`${report.title} execution progress`}/>}<small>{done}/{total} execution units · {verified}/{items.length} results verified by coordinator</small></div>;
    })}
    {!error&&!reports.some(report=>report.items.some(item=>item.assigned_device_id===slot.device?.id))&&<p>No workload assigned to this device.</p>}
  </div>;
}

function InfoPanel({slot,hostEmail,streamStatus,members,onNavigate}:{slot:OfficeSlot;hostEmail:string;streamStatus:string;members:Member[];onNavigate:(page:OfficePage)=>void}){
  if(slot.host)return <div className="inspector-content"><p className="inspector-kicker">COORDINATOR HOST</p><h2>{hostEmail||'Host workstation'}</h2><p><span className={`signal-dot ${streamStatus==='Online'?'signal-live':'signal-wait'}`}/>Coordinator connection · {streamStatus}</p><dl><div><dt>Role</dt><dd>Project host</dd></div><div><dt>Workspace</dt><dd>Coordinator</dd></div><div><dt>Current activity</dt><dd>Serving project coordination and live updates</dd></div><div><dt>Host agent</dt><dd>{slot.device?`${slot.device.connection_status} · ${slot.device.worker_status}`:'No local worker enrolled'}</dd></div><div><dt>Last heartbeat</dt><dd>{slot.device?new Date(slot.device.last_seen_at).toLocaleString():'Not received'}</dd></div><div><dt>Assigned tasks</dt><dd>{slot.tasks.length}</dd></div><div><dt>Completed tasks</dt><dd>{slot.tasks.filter(t=>t.status==='COMPLETED').length}</dd></div></dl></div>;
  if(!slot.device)return <div className="inspector-content"><p className="inspector-kicker">MEMBER STATION</p><h2>Open workstation</h2><p>This bay has no registered device. It is an empty station, not an online member.</p><button type="button" className="quiet-button" onClick={()=>onNavigate('Devices')}>Open devices</button></div>;
  const {device}=slot;const member=members.find(m=>m.user_id===device.user_id);const heartbeat=new Date(device.last_seen_at);
  return <div className="inspector-content"><p className="inspector-kicker">{device.kind==='BROWSER'?'BROWSER SESSION':'AGENT WORKSTATION'}</p><h2>{device.device_name}</h2><p className="inspector-member">{member?.email||device.email} · {member?.role||'Project member'}</p><p><span className={`signal-dot ${device.connection_status==='CONNECTED'?'signal-live':'signal-off'}`}/>{device.connection_status==='CONNECTED'?'Connected':'Disconnected'} · {device.kind==='BROWSER'?'Browser session':device.worker_status}</p>
    <dl><div><dt>Agent</dt><dd>{device.kind==='BROWSER'?'Browser demo':device.agent_enrollment_status||'Not enrolled'}</dd></div><div><dt>Current activity</dt><dd>{slot.tasks[0]?.title||device.active_workloads?.[0]||'Idle'}</dd></div><div><dt>Task status</dt><dd>{slot.tasks[0]?.status||'No assigned task'}</dd></div><div><dt>Progress</dt><dd>{slot.tasks[0]?.progress!=null?`${slot.tasks[0].progress}%`:device.active_work_items?`${device.active_work_items} active work item(s)`:'—'}</dd></div><div><dt>Last heartbeat</dt><dd>{Number.isNaN(heartbeat.getTime())?'Not received':heartbeat.toLocaleString()}</dd></div><div><dt>Completed tasks</dt><dd>{slot.tasks.filter(t=>t.status==='COMPLETED').length}</dd></div><div><dt>Workload capacity</dt><dd>{device.kind==='BROWSER'?'Not a worker':`${device.active_work_items||0}/${device.worker_capacity||0}`}</dd></div></dl>
  </div>;
}

export function PixelOffice({projectName,hostEmail,streamStatus,devices,members,tasks,workloads,activity,onNavigate,hideMetrics=false}:{projectName:string;hostEmail:string;streamStatus:string;devices:BrowserDevice[];members:Member[];tasks:Task[];workloads:ProjectWorkloadSummary[];activity:OfficeEvent[];onNavigate:(page:OfficePage)=>void;hideMetrics?:boolean}){
  const [reports,setReports]=useState<DistributedWorkload[]>([]),[reportError,setReportError]=useState('');
  useEffect(()=>{let current=true;setReportError('');Promise.all(workloads.map(w=>api.distributedWorkload(w.id))).then(rows=>{if(current)setReports(rows);}).catch(()=>{if(current){setReports([]);setReportError('Workload details unavailable. Open Task Distribution to retry.');}});return()=>{current=false;};},[workloads]);
  const hostUserId=members.find(m=>m.role==='HOST')?.user_id;
  const agents=useMemo(()=>devices.filter(d=>(d.kind==='AGENT'||d.kind==='BROWSER')&&d.user_id!==hostUserId).slice(0,4),[devices,hostUserId]);
  const hostDevice=devices.find(d=>d.kind==='AGENT'&&d.user_id===hostUserId)||null;
  const slots=useMemo<OfficeSlot[]>(()=>[
    {id:'host',device:hostDevice,member:members.find(m=>m.role==='HOST')||null,host:true,x:HOST_POSITION.x,y:HOST_POSITION.y,name:'MeshMind Host',role:'HOST',state:hostDevice?statusOf(hostDevice,tasks.filter(t=>t.assigned_device_id===hostDevice.id||t.assigned_user_id===hostDevice.user_id)):'HOST',tasks:tasks.filter(t=>t.assigned_device_id===hostDevice?.id||(t.assigned_user_id===hostUserId)),workloads:hostDevice?.active_workloads||[]},
    ...POSITIONS.map((position,index)=>{const device=agents[index]||null;const member=device?members.find(m=>m.user_id===device.user_id)||null:null;const assigned=tasks.filter(t=>t.assigned_device_id===device?.id||(device&&t.assigned_device_id==null&&t.assigned_user_id===device.user_id));return {id:device?.id||`open-${index}`,device,member,host:false,x:position.x,y:position.y,name:device?.device_name||`Member Bay ${index+1}`,role:member?.role||'OPEN',state:statusOf(device,assigned,reports.flatMap(r=>r.items).filter(item=>item.assigned_device_id===device?.id)),tasks:assigned.sort((a,b)=>Number(['COMPLETED','CANCELLED'].includes(a.status))-Number(['COMPLETED','CANCELLED'].includes(b.status))),workloads:device?.active_workloads||[]};})
  ],[agents,hostDevice,hostUserId,members,tasks,reports]);
  const [selectedId,setSelectedId]=useState('host');const [command,setCommand]=useState('');const [commandReply,setCommandReply]=useState('');const [flight,setFlight]=useState<Flight|null>(null);const previous=useRef<{devices:BrowserDevice[];tasks:Task[];workloads:ProjectWorkloadSummary[]}|null>(null);
  const selected=slots.find(s=>s.id===selectedId)||slots[0];
  const online=devices.filter(d=>d.connection_status==='CONNECTED').length;const activeTasks=tasks.filter(t=>['ASSIGNED','IN_PROGRESS','RUNNING','VALIDATING','IN_REVIEW','BLOCKED'].includes(t.status)).length;const completed=tasks.filter(t=>t.status==='COMPLETED').length;const activeWorkloads=workloads.filter(w=>!['COMPLETED','FAILED','CANCELLED'].includes(w.status)).length;
  useEffect(()=>{const old=previous.current;if(!old){previous.current={devices,tasks,workloads};return;}let event:Flight|null=null;
    const findOfficeSlot=(deviceId:string|null,userId:string|null)=>slots.find(s=>s.device?.id===deviceId||(!deviceId&&userId&&s.device?.user_id===userId));
    for(const task of tasks){const before=old.tasks.find(t=>t.id===task.id);if(!before)continue;
      if(before.status!=='COMPLETED'&&task.status==='COMPLETED'){const target=findOfficeSlot(task.assigned_device_id,task.assigned_user_id);if(target)event={id:Date.now(),from:target.id,to:'host',label:task.title,kind:'back'};break;}
      const changedAssignee=task.assigned_device_id!==before.assigned_device_id||task.assigned_user_id!==before.assigned_user_id||(before.status!==task.status&&task.status==='ASSIGNED');
      if(changedAssignee&&['ASSIGNED','IN_PROGRESS'].includes(task.status)){const target=findOfficeSlot(task.assigned_device_id,task.assigned_user_id);if(target)event={id:Date.now(),from:'host',to:target.id,label:task.title,kind:'out'};if(event)break;}
    }
    if(!event){for(const device of devices){const before=old.devices.find(d=>d.id===device.id);if(before&&(before.active_work_items||0)===0&&(device.active_work_items||0)>0){event={id:Date.now(),from:'host',to:device.id,label:device.active_workloads?.[0]||'Work packet',kind:'out'};break;}}}
    if(!event){for(const workload of workloads){const before=old.workloads.find(w=>w.id===workload.id);if(before&&!['COMPLETED','FAILED'].includes(before.status)&&workload.status==='COMPLETED'){setCommandReply(`Coordinator verified workload: ${workload.title}`);break;}}}
    previous.current={devices,tasks,workloads};if(event){setFlight(event);setCommandReply(`${event.kind==='back'?'Completed result returned':'Assignment sent'}: ${event.label}`);}
  },[devices,tasks,workloads,slots]);
  useEffect(()=>{if(!flight)return;const timeout=window.setTimeout(()=>setFlight(null),4200);return()=>window.clearTimeout(timeout);},[flight]);
  function submitCommand(event:FormEvent<HTMLFormElement>){event.preventDefault();const value=command.trim().toLowerCase();if(!value)return;
    if(value.includes('active device')||value.includes('connected device')||value.includes('show devices')){setCommandReply(`${online} connected device${online===1?'':'s'} reported by the coordinator.`);onNavigate('Live Monitoring');}
    else if(value.includes('completed task')||value.includes('review completed')){setCommandReply(`${completed} completed task${completed===1?'':'s'} in this project.`);onNavigate('Task Board');}
    else if(value.includes('current workload')||value.includes('check workload')||value.includes('workload progress')){setCommandReply(`${activeWorkloads} active workload${activeWorkloads===1?'':'s'} · ${workloads.reduce((sum,w)=>sum+w.completed_images,0)} verified image result(s).`);onNavigate('Task Distribution');}
    else if(value.includes('process')||value.includes('assign this workload')){setCommandReply('Open Task Distribution to select inputs and start a workload. No work was started by this message.');onNavigate('Task Distribution');}
    else if(value.includes('task')){setCommandReply(`${activeTasks} active task${activeTasks===1?'':'s'} · ${completed} completed.`);onNavigate('Task Board');}
    else setCommandReply('Try “show active devices”, “check current workload”, “review completed tasks”, or open Task Distribution to start processing.');
    setCommand('');
  }
  const latest=activity.slice(0,4);
  return <section className="office-page" aria-label="Virtual office">
    <div className="office-heading"><div><p className="office-eyebrow">MESH MIND · PROJECT FLOOR</p><h2>{projectName||'Virtual Office'}</h2><p className="office-subtitle">A live view of your coordinator and member workstations.</p></div><div className="office-live"><span className={`signal-dot ${streamStatus==='Online'?'signal-live':'signal-wait'}`}/>{streamStatus==='Online'?'LIVE COORDINATION':streamStatus.toUpperCase()}</div></div>
    {!hideMetrics&&<div className="office-metrics"><div><span>CONNECTED</span><strong>{online}</strong></div><div><span>ACTIVE TASKS</span><strong>{activeTasks}</strong></div><div><span>COMPLETED</span><strong>{completed}</strong></div><div><span>ACTIVE WORKLOADS</span><strong>{activeWorkloads}</strong></div></div>}
    <div className="office-layout">
      <div className="office-main"><div className="scene-caption"><span>ENGINEERING FLOOR <b>01</b></span><span>5 WORKSTATIONS · LIVE STATE</span></div><div className="scene-scroll"><OfficeScene slots={slots} selectedId={selected.id} onSelect={setSelectedId} flight={flight}/></div>
        <p className="reference-art-note">Select HOST or M1–M4 to inspect live device, task, and workload details.</p><div className="scene-legend"><span><i className="legend-green"/>Connected</span><span><i className="legend-amber"/>Working / receiving</span><span><i className="legend-red"/>Offline / blocked</span><span>Live overlays: HOST, M1–M4. Empty bays are not devices.</span></div>
        <form className="office-command" onSubmit={submitCommand}><div className="command-mark" aria-hidden="true">&gt;_</div><label className="sr-only" htmlFor="office-command">Ask the coordinator</label><input id="office-command" value={command} onChange={e=>setCommand(e.target.value)} placeholder="Ask about devices, tasks, or workloads…"/><button type="submit" disabled={!command.trim()}>Send</button></form>
        {commandReply&&<p className="command-reply" role="status">{commandReply}</p>}
      </div>
      <aside className="office-inspector" aria-label="Selected workstation details"><div className="inspector-header"><span>WORKSTATION DETAILS</span><span className="inspector-index">{selected.host?'HOST':selected.device?`DEVICE ${devices.findIndex(d=>d.id===selected.device?.id)+1}`:'OPEN'}</span></div><InfoPanel slot={selected} hostEmail={hostEmail} streamStatus={streamStatus} members={members} onNavigate={onNavigate}/><ExecutionDetails slot={selected} reports={reports} error={reportError}/>
        <div className="office-recent"><div className="recent-heading"><span>RECENT ACTIVITY</span><button type="button" onClick={()=>onNavigate('Activity History')}>View all</button></div>{latest.length?latest.map(item=><div className="recent-item" key={item.id}><span className="recent-pixel"/><span><strong>{item.event_type.replace(/[._]/g,' ')}</strong><small>{new Date(item.timestamp).toLocaleTimeString()}</small></span></div>):<p className="recent-empty">Waiting for project events.</p>}</div>
      </aside>
    </div>
  </section>;
}
