import {MemberTaskActions} from './MemberTaskActions';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { api, type Task, type Member, type GitReport, type Activity, type Dependency, type TaskArtifact } from './api';

const columns = ['BACKLOG','READY','ASSIGNED','PENDING_ACCEPTANCE','ACCEPTED','IN_PROGRESS','BLOCKED','SUBMITTED_FOR_REVIEW','IN_REVIEW','APPROVED','VALIDATION_FAILED','FAILED','REJECTED','CANCELLED','COMPLETED'];

export function TaskBoard({projectId, members, userId}: {projectId: string; members: Member[]; userId: string}) {
  const [tasks,setTasks]=useState<Task[]>([]),[reports,setReports]=useState<GitReport[]>([]),[selected,setSelected]=useState<Task|null>(null);
  const [activity,setActivity]=useState<Activity[]>([]),[dependencies,setDependencies]=useState<Dependency[]>([]),[artifacts,setArtifacts]=useState<TaskArtifact[]>([]);
  const [error,setError]=useState(''),[loading,setLoading]=useState(true);
  const running=useRef(false);const [busy,setBusy]=useState(false);
  const host=members.some(m=>m.user_id===userId&&m.role==='HOST');
  async function reload(){const [next,git]=await Promise.all([api.tasks(projectId),api.gitReports(projectId)]);setTasks(next);setReports(git);setSelected(old=>old?next.find(t=>t.id===old.id)??null:null);}
  useEffect(()=>{let active=true;setLoading(true);setError('');reload().catch(e=>{if(active)setError(e.message);}).finally(()=>{if(active)setLoading(false);});const timer=setInterval(()=>{void reload().catch(e=>{if(active)setError(e.message);});},5000);return()=>{active=false;clearInterval(timer);};},[projectId]);
  useEffect(()=>{if(!selected)return;Promise.all([api.activity(selected.id),api.dependencies(selected.id),api.taskArtifacts(selected.id)]).then(([a,d,files])=>{setActivity(a);setDependencies(d);setArtifacts(files);}).catch(e=>setError(e.message));},[selected?.id,tasks]);
  async function act(action:()=>Promise<unknown>){if(running.current)return false;running.current=true;setBusy(true);try{setError('');await action();await reload();return true;}catch(e){setError((e as Error).message);return false;}finally{running.current=false;setBusy(false);}}
  async function create(e:FormEvent<HTMLFormElement>){e.preventDefault();const element=e.currentTarget;const form=new FormData(element);if(await act(()=>api.createTask(projectId,{title:form.get('title'),description:form.get('description'),target_module:form.get('target_module'),priority:Number(form.get('priority'))})))element.reset();}
  async function download(artifact:TaskArtifact){try{const file=await api.taskArtifact(artifact.task_id,artifact.id);const raw=atob(file.content_base64);const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0));const link=document.createElement('a');link.href=URL.createObjectURL(new Blob([bytes]));link.download=file.file_name;link.click();URL.revokeObjectURL(link.href);}catch(e){setError((e as Error).message);}}
  return <section className="task-section">
    <h2>Tasks</h2>
    {loading?<p>Loading tasks…</p>:<>
      {tasks.length===0?<p>No tasks in this project yet.</p>:<div className="kanban">{columns.filter(status=>status==='BACKLOG'||tasks.some(task=>task.status===status)).map(status=><div className="kanban-column" key={status}><h3>{status.replace(/_/g,' ')}</h3>{tasks.filter(t=>t.status===status).map(t=><button className="task-card" key={t.id} onClick={()=>setSelected(t)}><strong>{t.title}</strong><small>Priority {t.priority} · {t.target_module||'No module'}</small>{t.progress!==null&&<small>Agent reported {t.progress}%</small>}{t.failure_reason&&<small role="alert">{t.failure_reason}</small>}{t.blocked_by.length>0&&<small>Blocked by {t.blocked_by.length} task(s)</small>}</button>)}</div>)}</div>}
      {host&&<form className="task-form" onSubmit={create}><h3>Create task</h3><input name="title" placeholder="Title" required/><textarea name="description" placeholder="Description"/><input name="target_module" placeholder="Target module"/><input name="priority" type="number" min="1" max="5" defaultValue="3"/><button disabled={busy}>Create task</button></form>}
      {selected&&<div className="panel"><h3>{selected.title}</h3><p>{selected.description||'No description'}</p><p>Status: {selected.status} · Branch: {selected.branch_name||'Unassigned'}</p>
        <p>Assignee: {members.find(m=>m.user_id===selected.assigned_user_id)?.email||'Unassigned'} · Device: {selected.assigned_device_id||'Any registered member device'}</p>
        {selected.progress!==null&&<p>Agent reported progress: {selected.progress}%{selected.lease_expires_at?` · Lease expires ${new Date(selected.lease_expires_at).toLocaleString()}`:''}</p>}
        {selected.failure_reason&&<p role="alert">Failure: {selected.failure_reason}</p>}
        <p>Allowed files: {selected.allowed_files.length?selected.allowed_files.join(', '):'None specified'}</p><p>Restricted files: {selected.restricted_files.length?selected.restricted_files.join(', '):'None specified'}</p>
        {selected.blocked_by.length>0&&<p>Blocked by: {selected.blocked_by.map(id=>tasks.find(t=>t.id===id)?.title||id).join(', ')}</p>}
        <p>Dependencies: {dependencies.length?dependencies.map(d=>tasks.find(t=>t.id===d.depends_on_id)?.title||d.depends_on_id).join(', '):'None'}</p>
        {host&&<><select defaultValue="" onChange={e=>e.target.value&&act(()=>api.assignTask(selected.id,e.target.value))}><option value="">Assign member</option>{members.map(m=><option key={m.user_id} value={m.user_id}>{m.email}</option>)}</select>
          <select defaultValue="" onChange={e=>e.target.value&&act(()=>api.addDependency(selected.id,e.target.value))}><option value="">Add dependency</option>{tasks.filter(t=>t.id!==selected.id).map(t=><option key={t.id} value={t.id}>{t.title}</option>)}</select>
          <form onSubmit={e=>{e.preventDefault();const f=new FormData(e.currentTarget);void act(()=>api.editTask(selected.id,{title:f.get('title'),description:f.get('description')}));}}><input name="title" defaultValue={selected.title} required/><textarea name="description" defaultValue={selected.description}/><button disabled={busy}>Save changes</button></form>
          <select defaultValue="" onChange={e=>e.target.value&&act(()=>api.changeStatus(selected.id,e.target.value))}><option value="">Host task decision</option>{['READY','FAILED','CANCELLED','APPROVED'].filter(s=>s!==selected.status).map(s=><option key={s} value={s}>{s.replace(/_/g,' ')}</option>)}</select>
        </>}
        {!host&&selected.assigned_user_id===userId&&<MemberTaskActions key={selected.id+selected.status} task={selected} onUpdated={reload}/>}<h4>Task artifacts</h4>{artifacts.length?artifacts.map(a=><p key={a.id}>{a.direction} · {a.file_name} · {a.size_bytes} bytes · SHA-256 {a.sha256.slice(0,12)}… <button type="button" onClick={()=>void download(a)}>Download</button></p>):<p>No task artifacts.</p>}
        <h4>Activity</h4>{activity.length?activity.map(a=><p key={a.id}>{new Date(a.created_at).toLocaleString()} · {members.find(m=>m.user_id===a.actor_id)?.email||a.actor_id} · {a.action}</p>):<p>No activity yet.</p>}
      </div>}
      <h3>Git reports</h3>{reports.length?reports.map(r=><p key={r.id}>{r.branch} · {r.clean?'Clean':`${r.changed_files.length} changed files`} · ahead {r.ahead}, behind {r.behind} · {new Date(r.received_at).toLocaleString()}</p>):<p>No Git reports received.</p>}
    </>}
    {error&&<p role="alert">{error}</p>}
  </section>;
}
