// Disposable two-agent coordinator workflow. No network Git operations or merges.
import {mkdtemp,writeFile,readFile,appendFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {spawn,execFileSync} from 'node:child_process';
import {randomUUID} from 'node:crypto';

const root=await mkdtemp(resolve('.runtime/phase9-'));
const base='http://127.0.0.1:8000',agentDir=resolve('apps/agent'),agents=[];
const results=[];
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function request(path,method='GET',token,body){const r=await fetch(base+'/api/v1'+path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:`Bearer ${token}`}:{})},body:body===undefined?undefined:JSON.stringify(body)});const data=await r.json().catch(()=>({}));if(!r.ok)throw Error(`${path}: ${r.status} ${JSON.stringify(data)}`);return data;}
async function waitFor(probe,limit=30000){const until=Date.now()+limit;while(Date.now()<until){try{const result=await probe();if(result)return result;}catch{}await sleep(300);}throw Error('Timed out waiting for condition');}
function check(name,pass,detail){results.push({name,status:pass?'PASS':'FAIL',detail});console.log('CHECK '+JSON.stringify(results.at(-1)));if(!pass)throw Error(name);}
function git(repo,...args){return execFileSync('git',['-C',repo,...args],{stdio:'pipe'}).toString().trim();}
function startAgent(config,token){const child=spawn(process.execPath,['--experimental-strip-types','src/cli.ts','start'],{cwd:agentDir,env:{...process.env,MESHMIND_AGENT_CONFIG:config,MESHMIND_USER_TOKEN:token},windowsHide:true,stdio:['ignore','ignore','pipe']});child.stderr.on('data',x=>{void appendFile(config+'.stderr.log',x);});agents.push(child);return child;}
try{
  const health=await fetch(base+'/api/health');check('Coordinator health',health.ok,health.status);
  const suffix=randomUUID(),password='phase9-'+randomUUID()+'-password';
  async function account(role){const email=`phase9-${role}-${suffix}@example.com`;await request('/auth/register','POST',undefined,{email,password});const token=(await request('/auth/login','POST',undefined,{email,password})).access_token;const id=(await request('/auth/me','GET',token)).id;return {email,token,id};}
  const host=await account('host'),member1=await account('one'),member2=await account('two');
  const remote='https://github.com/meshmind/disposable-phase9';
  const project=(await request('/projects','POST',host.token,{name:'Phase 9 disposable multi-agent',repository_url:remote})).id;
  for(const member of [member1,member2])await request(`/projects/${project}/members`,'POST',host.token,{email:member.email,role:'DEVELOPER'});
  const workers=[];
  for(const [i,member] of [member1,member2].entries()){
    const repo=join(root,`worker-${i+1}`),config=join(root,`agent-${i+1}.json`),branch=`feature/phase9-worker-${i+1}`,workspaceId=randomUUID();
    execFileSync('git',['init','-q',repo]);git(repo,'config','user.email','test@example.com');git(repo,'config','user.name','Disposable Worker');
    await writeFile(join(repo,'shared.txt'),'initial\n');git(repo,'add','.');git(repo,'commit','-qm','Initial');git(repo,'branch','-M','main');git(repo,'remote','add','origin',remote);git(repo,'switch','-qc',branch);
    await writeFile(config,JSON.stringify({serverUrl:base,projectId:project,deviceName:`Phase 9 Worker ${i+1}`,workspaces:[{id:workspaceId,path:repo,projectId:project}],ignorePatterns:[]}));
    const process=startAgent(config,member.token);workers.push({repo,config,branch,workspaceId,process,member});
  }
  const connected=await waitFor(async()=>{const d=await request(`/devices?project_id=${project}`,'GET',host.token);return d.length===2&&d.every(x=>x.connection_status==='CONNECTED')?d:null;});
  check('Independent agent authentication and presence',connected.length===2,connected.map(x=>({id:x.id,member:x.user_id,status:x.connection_status})));
  for(const worker of workers){worker.device=connected.find(x=>x.user_id===worker.member.id);if(!worker.device)throw Error('Device owner mismatch');}
  await waitFor(async()=>{const w=await request(`/projects/${project}/workspaces`,'GET',host.token);return w.length===2?w:null;});
  check('Two registered independent workspaces',true,workers.map(x=>x.workspaceId));
  const heartbeats=await waitFor(async()=>{const events=await request(`/projects/${project}/events`,'GET',host.token);return workers.every(w=>events.some(e=>e.event_type==='device.heartbeat'&&e.device_id===w.device.id))?events:null;},45000);
  check('Real agent heartbeats persisted',true,heartbeats.filter(e=>e.event_type==='device.heartbeat').map(e=>({device_id:e.device_id,event_id:e.event_id})));
  for(const [i,worker] of workers.entries()){
    const task=await request(`/projects/${project}/tasks`,'POST',host.token,{title:`Worker ${i+1} shared file change`,branch_name:worker.branch,allowed_files:['shared.txt']});
    await request(`/tasks/${task.id}/assign`,'POST',host.token,{user_id:worker.member.id,device_id:worker.device.id});worker.task=task;
    const token=JSON.parse(await readFile(worker.config,'utf8')).deviceToken;
    const assigned=await waitFor(async()=>{const list=await request('/agents/tasks','GET',token);return list.some(x=>x.id===task.id)?list:null;});
    check(`Task assignment to worker ${i+1}`,assigned.some(x=>x.id===task.id),{task_id:task.id,device_id:worker.device.id});
  }
  for(const [i,worker] of workers.entries())await writeFile(join(worker.repo,'shared.txt'),`changed by worker ${i+1}\n`);
  const changes=await waitFor(async()=>{const events=await request(`/projects/${project}/events`,'GET',host.token);return workers.every(w=>events.some(e=>e.event_type==='file.changed'&&e.device_id===w.device.id&&e.metadata.path==='shared.txt'))?events:null;});
  check('Real file changes from both workspaces',true,changes.filter(x=>x.event_type==='file.changed').map(x=>({device_id:x.device_id,path:x.metadata.path,branch:x.metadata.branch,task:x.metadata.related_task_id})));
  await waitFor(async()=>{const reports=await request(`/projects/${project}/git-reports`,'GET',host.token);return workers.every(w=>reports.some(x=>x.device_id===w.device.id&&x.changed_files.includes('shared.txt')))?reports:null;},40000);
  await request(`/projects/${project}/conflicts/analyze`,'POST',host.token);
  const conflicts=await request(`/projects/${project}/conflicts`,'GET',host.token);
  check('Current file overlap has evidence',conflicts.some(c=>c.conflict_type==='FILE_OVERLAP'&&c.severity==='HIGH'&&c.affected_files.includes('shared.txt')&&c.involved_devices.length===2),conflicts.filter(c=>c.conflict_type==='FILE_OVERLAP').map(c=>({severity:c.severity,files:c.affected_files,devices:c.involved_devices,evidence:c.evidence})));
  await writeFile(workers[1].config+'.stop','stop');
  await waitFor(async()=>{const d=await request(`/devices?project_id=${project}`,'GET',host.token);return d.find(x=>x.id===workers[1].device.id)?.connection_status==='OFFLINE';});
  check('Disconnected agent becomes offline',true,workers[1].device.id);
  await waitFor(async()=>workers[1].process.exitCode!==null);
  workers[1].process=startAgent(workers[1].config,workers[1].member.token);
  await waitFor(async()=>{const d=await request(`/devices?project_id=${project}`,'GET',host.token);return d.find(x=>x.id===workers[1].device.id)?.connection_status==='CONNECTED';});
  check('Agent reconnect restores presence',true,workers[1].device.id);
  console.log('ROOT '+root+' PROJECT '+project);
}catch(e){process.exitCode=1;console.error('RUNTIME_ERROR '+(e?.stack||e));}
finally{for(const child of agents)if(child.exitCode===null)child.kill();await writeFile(join(root,'results.json'),JSON.stringify(results,null,2));}
