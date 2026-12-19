import {useEffect,useRef,useState,type FormEvent} from 'react';
import {api,baseUrl,getToken,setToken,type User,type Project,type WorkspaceSnapshot,type InvitationInfo} from './api';
import {Sidebar,SidebarIcon} from './Sidebar';
import {PixelOffice,type OfficePage} from './PixelOffice';
import {TaskBoard} from './TaskBoard';
import {DistributedExecution} from './DistributedExecution';
import {CodeReviews} from './CodeReviews';
import {SharedContext} from './SharedContext';
import {PromptGenerator} from './PromptGenerator';
import {Conflicts} from './Conflicts';
import {ActivityHistory,Monitoring,Connectivity,DeviceWorkspace,ArtifactWorkspace} from './WorkspacePanels';
import './styles.css';
import './dashboard.css';
import './sidebar.css';
import './connectivity.css';

export const HOST_NAV=['Dashboard','Live Monitoring','Devices','Connectivity','Task Management','Task Distribution','Files & Artifacts','Activity History','Host Settings'];
export const MEMBER_NAV=['My Dashboard','My Activity','My Device','My Tasks','Assigned Workloads','My Artifacts','Account Settings'];

export default function App(){
  const [user,setUser]=useState<User|null>(null),[projects,setProjects]=useState<Project[]>([]),[selected,setSelected]=useState<Project|null>(null),[snapshot,setSnapshot]=useState<WorkspaceSnapshot|null>(null);
  const [loading,setLoading]=useState(true),[refreshing,setRefreshing]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[stream,setStream]=useState('Connecting');
  const [collapsed,setCollapsed]=useState(()=>localStorage.getItem('meshmind_sidebar_collapsed')==='true'),[mobileOpen,setMobileOpen]=useState(false);
  const menuButton=useRef<HTMLButtonElement>(null);
  const closeSidebar=()=>{if(mobileOpen){setMobileOpen(false);requestAnimationFrame(()=>menuButton.current?.focus());}};
  useEffect(()=>{localStorage.setItem('meshmind_sidebar_collapsed',String(collapsed));},[collapsed]);
  useEffect(()=>{const query=window.matchMedia?.('(min-width: 901px)');if(!query)return;const close=()=>{if(query.matches)setMobileOpen(false);};query.addEventListener('change',close);return()=>query.removeEventListener('change',close);},[]);
  const [page,setPage]=useState(''),[tool,setTool]=useState('Tasks'),[register,setRegister]=useState(false);
  const [theme,setTheme]=useState<'dark'|'light'>(()=>localStorage.getItem('meshmind_theme')==='dark'?'dark':'light');
  const inviteCode=new URLSearchParams(location.search).get('invite');
  const [invite,setInvite]=useState<InvitationInfo|null>(null),[inviteError,setInviteError]=useState('');
  const enrollmentLanding=useRef<string|null>(null);
  const reloadRef=useRef<()=>Promise<void>>(async()=>{});
  const host=snapshot?.role==='HOST',nav=snapshot?(host?HOST_NAV:MEMBER_NAV):[];
  const activePage=nav.includes(page)?page:nav[0]||'Dashboard';
  useEffect(()=>{document.documentElement.dataset.theme=theme;localStorage.setItem('meshmind_theme',theme);},[theme]);
  useEffect(()=>{if(!inviteCode)return;let active=true;setInvite(null);setInviteError('');api.inspectInvitation(inviteCode).then(value=>{if(active)setInvite(value);}).catch(e=>{if(active)setInviteError(e.message);});return()=>{active=false;};},[inviteCode]);
  useEffect(()=>{const expired=()=>{setUser(null);setSelected(null);setSnapshot(null);setError('Your session expired. Please log in again.');};window.addEventListener('meshmind:session-expired',expired);return()=>window.removeEventListener('meshmind:session-expired',expired);},[]);
  async function loadProjects(me:User){const rows=await api.projects();setProjects(rows);const remembered=localStorage.getItem(`meshmind_project_${me.id}`);setSelected(rows.find(p=>p.id===remembered)||rows[0]||null);}
  useEffect(()=>{api.me().then(async me=>{setUser(me);await loadProjects(me);}).catch(e=>{if(getToken())setError(e.message);}).finally(()=>setLoading(false));},[]);
  useEffect(()=>{
    if(!user||!selected)return;const project=selected;let active=true,inFlight=false,socket:WebSocket|null=null,retry:ReturnType<typeof setTimeout>|null=null,attempt=0;
    setSnapshot(null);setPage(enrollmentLanding.current===project.id?'My Device':'');enrollmentLanding.current=null;setTool('Tasks');setError('');setRefreshing(true);localStorage.setItem(`meshmind_project_${user.id}`,project.id);
    async function reload(){if(inFlight)return;inFlight=true;try{const next=await api.workspace(project.id);if(active){setSnapshot(next);setError('');}}catch(e){if(active)setError(`Refresh failed: ${(e as Error).message}. Previously loaded data may be stale.`);}finally{inFlight=false;if(active)setRefreshing(false);}}
    reloadRef.current=reload;void reload();const poll=setInterval(()=>void reload(),10000);
    const url=new URL(baseUrl);url.protocol=url.protocol==='https:'?'wss:':'ws:';url.pathname=`/api/v1/projects/${project.id}/stream`;
    function connect(){if(!active)return;setStream(attempt?'Reconnecting':'Connecting');const ws=new WebSocket(url);socket=ws;ws.onopen=()=>ws.send(JSON.stringify({type:'auth',token:getToken()}));ws.onmessage=event=>{try{const frame=JSON.parse(event.data);if(frame.type==='ready'){attempt=0;setStream('Online');void reload();}if(['workspace.updated','demo.update','event','task.updated','workload.updated'].includes(frame.type))void reload();}catch{}};ws.onclose=event=>{if(!active)return;if(event.code===1008){setStream('Access denied');setError('Live connection denied. Sign in again or check membership.');return;}setStream('Reconnecting');retry=setTimeout(connect,Math.min(30000,1000*2**Math.min(attempt++,5)));};ws.onerror=()=>ws.close();}
    connect();return()=>{active=false;clearInterval(poll);if(retry)clearTimeout(retry);socket?.close();};
  },[selected?.id,user?.id]);
  function closeInvitation(){history.replaceState(null,'','/');setInvite(null);setInviteError('');setNotice('Invitation closed.');}
  async function joinInvitation(){if(!inviteCode||!user||busy)return;setBusy(true);try{const project=await api.join(inviteCode);enrollmentLanding.current=project.id;setProjects(await api.projects());setSelected(project);history.replaceState(null,'','/');setNotice(`Joined ${project.name}. Connect your agent from My Device.`);setInvite(null);}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  async function authenticate(event:FormEvent<HTMLFormElement>){event.preventDefault();if(busy)return;const form=new FormData(event.currentTarget);setBusy(true);setError('');try{const email=String(form.get('email')),password=String(form.get('password'));if(register)await api.register(email,password);const result=await api.login(email,password);setToken(result.access_token);const me=await api.me();setUser(me);await loadProjects(me);}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  async function createProject(event:FormEvent<HTMLFormElement>){event.preventDefault();if(busy)return;const data=new FormData(event.currentTarget);setBusy(true);setError('');try{const project=await api.createProject({name:data.get('name'),description:data.get('description'),repository_url:data.get('repository_url')});setProjects(await api.projects());setSelected(project);setNotice('Project created. Invite members from Connectivity.');}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  async function logout(){try{await api.logout();}finally{setToken(null);setUser(null);setSelected(null);setSnapshot(null);setProjects([]);setPage('');setError('');}}
  const dashboard=activePage==='Dashboard'||activePage==='My Dashboard';
  function navigateOffice(destination:OfficePage){const mapping:Record<OfficePage,string>={'Live Monitoring':host?'Live Monitoring':'My Device',Devices:host?'Devices':'My Device','Task Distribution':host?'Task Distribution':'Assigned Workloads','Task Board':host?'Task Management':'My Tasks','Activity History':host?'Activity History':'My Activity','Files & Artifacts':host?'Files & Artifacts':'My Artifacts','Project Workspace':host?'Task Management':'My Tasks',Settings:host?'Host Settings':'Account Settings'};setPage(mapping[destination]);}
  const invitationDetails=invite?<><h3>{invite.project_name}</h3><p>Invited by {invite.host_name} · {invite.role}</p><p>Coordinator: {invite.coordinator_url}</p><p>Invitation expires {new Date(invite.expires_at).toLocaleString()}.</p></>:inviteError?<p role="alert">{inviteError}. Ask the host for a fresh invitation.</p>:<p role="status">Validating invitation…</p>;
  const createForm=<form className="task-form" onSubmit={createProject}><h3>Create a project</h3><input name="name" placeholder="Project name" aria-label="Project name" required/><input name="repository_url" type="url" placeholder="HTTPS repository URL" aria-label="Repository URL" required/><textarea name="description" placeholder="Description"/><button disabled={busy}>Create project</button></form>;
  return <main className={`app-layout${dashboard?' virtual-office-shell':''}${collapsed?' sidebar-collapsed':''}`}>
    <div className="mobile-sidebar-bar"><button ref={menuButton} type="button" aria-label="Open navigation" aria-expanded={mobileOpen} onClick={()=>setMobileOpen(!mobileOpen)}><SidebarIcon name="panel"/></button><strong>MeshMind</strong><span>{selected?.name}</span></div>
    {mobileOpen&&<button type="button" className="sidebar-backdrop" aria-label="Close navigation backdrop" onClick={closeSidebar}/>}
    <Sidebar user={user} projects={projects} selected={selected} snapshot={snapshot} nav={nav} page={activePage} stream={stream} collapsed={collapsed} mobileOpen={mobileOpen} onCollapse={()=>setCollapsed(!collapsed)} onClose={closeSidebar} onNavigate={setPage} onProject={setSelected} onLogout={()=>void logout()}/>
  <div className="app-content" inert={mobileOpen}><header className="app-header"><h1>{activePage}</h1><span>{selected?.name}</span></header>
    {loading?<p role="status">Loading account…</p>:!user?<section className="panel auth-panel"><h2>{inviteCode?'Join MeshMind':register?'Register':'Log in'}</h2>{inviteCode&&<>{invitationDetails}<p>{register?'Create your own account to continue.':'Sign in with your own account to continue.'}</p></>}<form onSubmit={authenticate}><input name="email" type="email" aria-label="Email" placeholder="Email" required/><input name="password" type="password" aria-label="Password" placeholder="Password" minLength={register?12:undefined} required/><button disabled={busy||!!inviteError||!!inviteCode&&!invite}>{busy?'Signing in…':'Continue'}</button></form><button disabled={busy} onClick={()=>setRegister(!register)}>Switch to {register?'login':'register'}</button>{inviteCode&&<button onClick={closeInvitation}>Close invitation</button>}</section>:inviteCode?<section className="panel auth-panel"><h2>Join MeshMind</h2>{invitationDetails}<p>Signed in as {user.email}. Joining grants project membership; connecting a worker is a separate step.</p><button disabled={busy||!invite||!!inviteError} onClick={()=>void joinInvitation()}>{busy?'Joining…':'Join Project'}</button><button disabled={busy} onClick={closeInvitation}>Close invitation</button></section>:<>
    {!selected?<section className="panel"><h2>No project membership yet</h2><p>Open a host invitation to join a project, or create a project that you will own.</p>{createForm}</section>:!snapshot?<section className="panel"><p role="status">{refreshing?'Loading authorized workspace…':'Workspace unavailable.'}</p><button onClick={()=>void reloadRef.current()}>Retry</button></section>:<>
      <div className="workspace-connection"><span className={`signal-dot ${stream==='Online'?'signal-live':'signal-wait'}`}/><span>{stream==='Online'?'Live connection':stream}</span>{host&&dashboard&&<button className="invite-member-button" onClick={()=>setPage('Connectivity')}>Invite Member</button>}<button onClick={()=>void reloadRef.current()}>Refresh</button></div>
      {dashboard&&<>
        {host?<div className="workspace-metrics">{Object.entries(snapshot.metrics).map(([key,value])=><div key={key}><span>{key.replace(/_/g,' ')}</span><strong>{value}</strong></div>)}</div>:<section className="personal-summary"><h2>{user.email}</h2><p>{snapshot.devices.map(d=>`${d.device_name} · ${d.connection_status}`).join(' / ')||'No agent device enrolled'}</p><p>{snapshot.tasks.length} assigned tasks · {snapshot.metrics.active_workloads} running workloads · {snapshot.tasks.filter(t=>t.status==='COMPLETED').length} completed tasks</p></section>}
        <PixelOffice key={selected.id} projectName={selected.name} hostEmail={host?user.email:'Project coordinator'} streamStatus={stream} devices={snapshot.devices} members={snapshot.members} tasks={snapshot.tasks} workloads={snapshot.workloads} activity={snapshot.activity.map(a=>({...a,device_id:a.device_id||'',metadata:{}}))} onNavigate={navigateOffice} hideMetrics/>
        <ActivityHistory snapshot={snapshot}/>
      </>}
      {activePage==='Live Monitoring'&&host&&<Monitoring snapshot={snapshot}/>}
      {(activePage==='Devices'||activePage==='My Device')&&<DeviceWorkspace key={selected.id} snapshot={snapshot} onRefresh={()=>reloadRef.current()}/>}
      {activePage==='Connectivity'&&host&&<Connectivity key={selected.id} snapshot={snapshot} onRefresh={()=>reloadRef.current()}/>}
      {(activePage==='Task Distribution'||activePage==='Assigned Workloads')&&<DistributedExecution key={selected.id} projectId={selected.id} isHost={host} devices={snapshot.devices}/>}
      {(activePage==='Task Management'||activePage==='My Tasks')&&<><div className="workspace-tabs">{(host?['Tasks','Code Reviews','Shared Context','AI Prompts','Conflicts']:['Tasks','Code Reviews','Shared Context','AI Prompts']).map(label=><button key={label} aria-pressed={tool===label} onClick={()=>setTool(label)}>{label}</button>)}</div>
        {tool==='Tasks'&&<TaskBoard projectId={selected.id} members={snapshot.members} userId={user.id}/>}
        {tool==='Code Reviews'&&<CodeReviews projectId={selected.id} userId={user.id} isHost={host} members={snapshot.members}/>}
        {tool==='Shared Context'&&<SharedContext projectId={selected.id} isHost={host}/>}
        {tool==='AI Prompts'&&<PromptGenerator projectId={selected.id} userId={user.id} isHost={host}/>}
        {tool==='Conflicts'&&host&&<Conflicts projectId={selected.id} isHost members={snapshot.members}/>}
      </>}
      {(activePage==='Files & Artifacts'||activePage==='My Artifacts')&&<ArtifactWorkspace key={selected.id} projectId={selected.id}/>}
      {(activePage==='Activity History'||activePage==='My Activity')&&<ActivityHistory snapshot={snapshot}/>}
      {(activePage==='Host Settings'||activePage==='Account Settings')&&<section className="panel"><h2>{activePage}</h2><p>{user.email} · {snapshot.role}</p><button onClick={()=>setTheme(theme==='dark'?'light':'dark')}>{theme==='dark'?'Switch to light':'Switch to dark'}</button><p>Coordinator: {baseUrl}</p>{host&&<>{createForm}<p>Project membership and device access are managed in Connectivity and Devices.</p></>}</section>}
    </>}
  </>}{notice&&<p role="status">{notice}</p>}{error&&<p role="alert">{error}</p>}</div></main>;
}
