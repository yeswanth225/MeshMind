import {useEffect,useState} from 'react';
import {api,baseUrl,type WorkspaceSnapshot} from './api';
import {CopyField} from './CopyField';

export const powershellQuote=(text:string)=>`'${text.replace(/'/g,"''")}'`;
export function setupCommand(coordinator:string,project:string,device:string,insecure:boolean){
  return `.\\scripts\\setup-agent.ps1 -CoordinatorUrl ${powershellQuote(coordinator)} -ProjectId ${powershellQuote(project)} -DeviceName ${powershellQuote(device)}${insecure?' -AllowInsecureLan':''}`;
}
export function AgentSetup({snapshot}:{snapshot:WorkspaceSnapshot}){
  const [deviceName,setDeviceName]=useState(''),[trusted,setTrusted]=useState(false),[code,setCode]=useState(''),[expires,setExpires]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[now,setNow]=useState(Date.now());
  useEffect(()=>{const timer=setInterval(()=>setNow(Date.now()),1000);return()=>clearInterval(timer);},[]);
  const url=new URL(baseUrl),http=url.protocol==='http:',loopback=['localhost','127.0.0.1','[::1]'].includes(url.hostname);
  const expired=!!expires&&Date.parse(expires)<=now;
  const allowed=!!deviceName.trim()&&!loopback&&(!http||trusted);
  async function generate(){if(busy||!allowed)return;setBusy(true);setError('');try{const result=await api.createAgentEnrollmentCode(snapshot.project_id);setCode(result.code);setExpires(result.expires_at);}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  return <section className="agent-setup" aria-label="Connect this laptop"><h3>Connect this laptop</h3>
    <p>Your account has joined the project. A local agent must run on this laptop before it can receive work.</p>
    <dl className="connection-details"><div><dt>Coordinator</dt><dd>{baseUrl}</dd></div><div><dt>Project ID</dt><dd>{snapshot.project_id}</dd></div></dl>
    {loopback&&<p role="alert">This coordinator address points to the current laptop. Ask the host to start MeshMind with scripts/start-host.ps1 -Lan and share the LAN invitation link.</p>}
    <ol className="setup-steps"><li><h4>Get the MeshMind agent source</h4><p>Install Node.js 24 or later and Git. In PowerShell, get the official repository once. If already present, open its root folder instead. No project repository clone is needed for image workloads.</p><CopyField label="Get agent source" multiline value={'git clone https://github.com/yeswanth225/MeshMind.git\nSet-Location MeshMind'}/><p>No signed installer is available. Review the repository and setup script before running them.</p></li>
    <li><h4>Enroll this device</h4><label>Device name<input aria-label="Device name" maxLength={120} value={deviceName} onChange={e=>setDeviceName(e.target.value)} placeholder="e.g. Maya-Laptop"/></label>
      {http&&<label className="lan-consent"><input type="checkbox" checked={trusted} onChange={e=>setTrusted(e.target.checked)}/>I am using a trusted private LAN and accept unencrypted HTTP for this development session.</label>}
      <button type="button" disabled={busy||!allowed} onClick={()=>void generate()}>{busy?'Creating setup code…':'Create one-time agent setup code'}</button>
      {code&&<>{expired?<p role="alert">Setup code expired. Create a new code before enrolling.</p>:<><CopyField label="One-time setup code" value={code} buttonLabel="Copy setup code"/><p>Expires {new Date(expires).toLocaleTimeString()}. Paste it only into the setup script’s hidden prompt. A new code invalidates your previous unused code.</p></>}</>}
      {allowed&&<CopyField label="Enroll device command" value={setupCommand(baseUrl,snapshot.project_id,deviceName.trim(),http&&trusted)} multiline/>}
      <p>The setup script installs agent dependencies and saves a device credential under your Windows account. It never needs your browser access token.</p></li>
    <li><h4>Start and verify the agent</h4>{allowed&&<CopyField label="Start agent command" value={`.\\scripts\\start-agent.ps1${http?' -AllowInsecureLan':''}`} multiline/>}<p>Keep PowerShell running. Device status updates automatically below and on the host. “Online” requires an authenticated agent connection and fresh contact; workload eligibility also requires a fresh capacity report.</p></li></ol>
    <details><summary>Connection troubleshooting and reconnecting</summary><CopyField label="Connection diagnostic" value={`.\\scripts\\check-connection.ps1 -CoordinatorUrl ${powershellQuote(baseUrl)} -SkipFrontend`} multiline/><p>Both laptops must reach the same host on the private LAN. Check the host address, VPN/client isolation, ports and the host’s Private-network firewall rules. Restart with the same start command after a disconnect; do not enroll again unless credentials expired or were revoked. Stop safely with Ctrl+C or scripts/stop-agent.ps1.</p></details>
    {error&&<p role="alert">{error}</p>}
  </section>;
}
