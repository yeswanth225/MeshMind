import {mkdtemp,writeFile,readFile,cp} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {spawn,execFileSync} from 'node:child_process';
import {randomUUID} from 'node:crypto';

const root=await mkdtemp(resolve('.runtime/network-lab-'));
const base='http://127.0.0.1:8000',agentDir=resolve('apps/agent');
const children=[];
const results=[];
const delay=ms=>new Promise(r=>setTimeout(r,ms));
async function call(path,method='GET',token,body){const response=await fetch(base+'/api/v1'+path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:`Bearer ${token}`}:{})},body:body===undefined?undefined:JSON.stringify(body)});const data=await response.json().catch(()=>({}));if(!response.ok)throw Error(`${path}: ${response.status} ${JSON.stringify(data)}`);return data;}
async function waitFor(probe,ms=25000){const started=Date.now();while(Date.now()-started<ms){try{const result=await probe();if(result)return result;}catch{}await delay(250);}throw Error('Timed out waiting for runtime condition');}
function git(path,...args){return execFileSync('git',['-C',path,...args],{stdio:'pipe'}).toString().trim();}
function check(name,condition,detail={}){const row={name,status:condition?'VERIFIED':'FAILED',detail};results.push(row);console.log('CHECK '+JSON.stringify(row));if(!condition)throw Error(name+' failed');}
function startAgent(config,token){const child=spawn(process.execPath,['--experimental-strip-types','src/cli.ts','start'],{cwd:agentDir,env:{...process.env,MESHMIND_AGENT_CONFIG:config,MESHMIND_USER_TOKEN:token},windowsHide:true,stdio:['ignore','pipe','pipe']});child.stdout.on('data',()=>{});child.stderr.on('data',v=>{void writeFile(config+'.last-error',String(v));});children.push(child);return child;}
try{
  const health=await fetch(base+'/api/health');check('Coordinator HTTP',health.ok);
  const email=`network-lab-${randomUUID()}@example.com`,password=`demo-${randomUUID()}-password`;
  await call('/auth/register','POST',undefined,{email,password});
  const token=(await call('/auth/login','POST',undefined,{email,password})).access_token;
  const project=(await call('/projects','POST',token,{name:'Network Lab disposable demo',repository_url:'https://github.com/meshmind/disposable-network-lab'})).id;
  const workers=[];
  for(let number=1;number<=2;number++){
    const repo=join(root,`worker-${number}`),config=join(root,`agent-${number}.json`),workspaceId=randomUUID();
    execFileSync('git',['init','-q',repo]);git(repo,'config','user.email','demo@example.com');git(repo,'config','user.name','Demo Worker');
    await writeFile(join(repo,'README.md'),`Disposable worker ${number}\n`);git(repo,'add','.');git(repo,'commit','-qm','Initial');git(repo,'branch','-M','main');git(repo,'remote','add','origin','https://github.com/meshmind/disposable-network-lab');
    await cp(resolve('demo-dataset/images'),join(repo,'demo-images'),{recursive:true});
    await writeFile(config,JSON.stringify({serverUrl:base,projectId:project,deviceName:`Worker Laptop ${number}`,workspaces:[{id:workspaceId,path:repo,projectId:project}],ignorePatterns:['demo-images/**'],demoDelayMs:number===2?500:200}));
    const process=startAgent(config,token);workers.push({repo,config,process});
  }
  const connected=await waitFor(async()=>{const state=await call(`/projects/${project}/network-lab`,'GET',token);return state.devices.filter(d=>d.connection_status==='CONNECTED').length===2?state:null;});
  check('Two independent WebSocket agents',true,{devices:connected.devices.map(d=>({name:d.device_name,id:d.id,status:d.connection_status}))});
  const target=connected.devices.find(d=>d.device_name==='Worker Laptop 1');
  const sent=await call(`/projects/${project}/network-lab/messages`,'POST',token,{device_id:target.id,content:'Hello Worker 1, this is the MeshMind Coordinator.'});
  const ack=await waitFor(async()=>{const state=await call(`/projects/${project}/network-lab`,'GET',token);return state.messages.find(m=>m.id===sent.id&&m.status==='ACKNOWLEDGED');});
  check('Real message round trip',!!ack.response&&ack.latency_ms>=0,{status:ack.status,response:ack.response,latency_ms:ack.latency_ms});
  const created=await call(`/projects/${project}/network-lab/jobs`,'POST',token);
  const completed=await waitFor(async()=>{const state=await call(`/projects/${project}/network-lab`,'GET',token);return state.jobs.find(j=>j.id===created.id&&j.status==='COMPLETED');});
  const imageResults=completed.batches.flatMap(b=>b.results);
  check('Distributed PNG metadata job',completed.batches.length===2&&imageResults.length===10&&new Set(imageResults.map(x=>x.name)).size===10,{batches:completed.batches.map(b=>({device_id:b.device_id,processed:b.processed_count})),images:imageResults.length});
  const interruptedJob=await call(`/projects/${project}/network-lab/jobs`,'POST',token);
  await writeFile(workers[1].config+'.stop','stop');
  const interrupted=await waitFor(async()=>{const state=await call(`/projects/${project}/network-lab`,'GET',token);return state.jobs.find(j=>j.id===interruptedJob.id&&j.status==='INTERRUPTED');});
  check('Disconnect interrupts unfinished batch',interrupted.batches.some(b=>b.status==='INTERRUPTED')&&!interrupted.batches.every(b=>b.status==='COMPLETED'),{status:interrupted.status,batches:interrupted.batches.map(b=>b.status)});
  await waitFor(async()=>workers[1].process.exitCode!==null);
  workers[1].process=startAgent(workers[1].config,token);
  const reconnected=await waitFor(async()=>{const state=await call(`/projects/${project}/network-lab`,'GET',token);return state.devices.filter(d=>d.connection_status==='CONNECTED').length===2?state:null;});
  check('Worker reconnect',reconnected.devices.filter(d=>d.connection_status==='CONNECTED').length===2);
  const finalJob=await call(`/projects/${project}/network-lab/jobs`,'POST',token);
  const final=await waitFor(async()=>{const state=await call(`/projects/${project}/network-lab`,'GET',token);return state.jobs.find(j=>j.id===finalJob.id&&j.status==='COMPLETED');});
  check('Recovered worker processes new batch',final.batches.length===2&&final.batches.every(b=>b.status==='COMPLETED'));
  console.log('DEMO '+JSON.stringify({projectId:project,accountFile:join(root,'login.json'),root}));
  await writeFile(join(root,'login.json'),JSON.stringify({email,password,projectId:project},null,2));
  await writeFile(join(root,'results.json'),JSON.stringify(results,null,2));
}catch(error){process.exitCode=1;console.error('RUNTIME_ERROR '+(error?.stack||error));}
finally{for(const worker of children){if(worker.exitCode===null)worker.kill();}console.log('AGENTS_STOPPED '+root);}
