import { mkdtemp, writeFile, readFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { spawn, execFileSync } from 'node:child_process';
import { createServer } from 'node:net';
import { randomUUID, randomBytes } from 'node:crypto';

const agent=resolve('apps/agent'),coordinator=resolve('apps/coordinator'),web=resolve('apps/web');
const root=await mkdtemp(join(tmpdir(),'meshmind-phase7-runtime-'));
const db='sqlite:///'+join(root,'runtime.db').replaceAll('\\','/');
const apiPort=await port(),webPort=await port();
const base=`http://127.0.0.1:${apiPort}`,webUrl=`http://127.0.0.1:${webPort}`;
const env={...process.env,DATABASE_URL:db,JWT_SECRET:randomBytes(48).toString('hex'),CORS_ORIGINS:webUrl};
const children=[];const evidence=[];
function record(step,expected,actual,pass,detail={}){const row={step,expected,actual,status:pass?'PASS':'FAIL',detail};evidence.push(row);console.log('RESULT '+JSON.stringify(row));}
function child(command,args,cwd,extraEnv={}){const p=spawn(command,args,{cwd,env:{...env,...extraEnv},stdio:'ignore',windowsHide:true});p.on('error',e=>console.error('PROCESS_ERROR '+e.message));children.push(p);return p;}
function git(path,...args){return execFileSync('git',['-C',path,...args],{stdio:'pipe'}).toString().trim();}
async function port(){const server=createServer();return new Promise((resolve,reject)=>{server.listen(0,'127.0.0.1',()=>{const address=server.address();server.close(()=>resolve(address.port));});server.on('error',reject);});}
async function waitFor(probe,timeout=40000){const start=Date.now();while(Date.now()-start<timeout){try{const value=await probe();if(value)return value;}catch{}await new Promise(r=>setTimeout(r,350));}throw new Error('Timed out waiting for runtime condition');}
async function request(path,method='GET',token,body){const response=await fetch(base+'/api/v1'+path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:`Bearer ${token}`}:{})},body:body===undefined?undefined:JSON.stringify(body)});const data=await response.json().catch(()=>({}));return {status:response.status,ok:response.ok,data};}
async function api(path,method='GET',token,body){const result=await request(path,method,token,body);if(!result.ok)throw new Error(`${path} ${result.status} ${JSON.stringify(result.data)}`);return result.data;}
async function cli(config,...args){return new Promise(resolve=>{const p=spawn(process.execPath,['--experimental-strip-types','src/cli.ts',...args],{cwd:agent,env:{...env,MESHMIND_AGENT_CONFIG:config},stdio:['ignore','pipe','pipe'],windowsHide:true});let output='';p.stdout.on('data',x=>output+=x.toString());p.stderr.on('data',x=>output+=x.toString());p.on('close',code=>resolve({code,output:output.slice(0,2000)}));});}
async function webTest(extraEnv){return new Promise(done=>{const p=spawn(process.execPath,[resolve('node_modules/vitest/vitest.mjs'),'run','src/Conflicts.runtime.test.tsx'],{cwd:web,env:{...env,...extraEnv},stdio:['ignore','pipe','pipe'],windowsHide:true});let output='';p.stdout.on('data',x=>output+=x.toString());p.stderr.on('data',x=>output+=x.toString());p.on('close',code=>done({code,output:output.slice(-3000)}));});}
try{
  execFileSync('python',['-m','alembic','upgrade','head'],{cwd:coordinator,env,stdio:'pipe'});
  child('python',['-m','uvicorn','app.main:app','--host','127.0.0.1','--port',String(apiPort)],coordinator);
  child(process.execPath,[resolve('node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port',String(webPort)],web,{VITE_API_BASE_URL:base});
  await waitFor(async()=>{const r=await fetch(base+'/api/health');return r.ok;});
  await waitFor(async()=>{const r=await fetch(webUrl);return r.ok;});
  record(1,'Coordinator and web respond; two agents connect','Both HTTP services started',true,{apiHealth:200,webHttp:200});
  const password='runtime-only-'+randomUUID()+'-secure';
  const hostEmail='phase7-host-'+randomUUID()+'@example.com',devEmail='phase7-dev-'+randomUUID()+'@example.com';
  async function account(email){await api('/auth/register','POST',undefined,{email,password});return (await api('/auth/login','POST',undefined,{email,password})).access_token;}
  const hostToken=await account(hostEmail),devToken=await account(devEmail);
  const repositoryUrl='https://github.com/meshmind/phase7-runtime-isolated';
  const project=(await api('/projects','POST',hostToken,{name:'Phase 7 Runtime Verification',repository_url:repositoryUrl})).id;
  await api(`/projects/${project}/members`,'POST',hostToken,{email:devEmail,role:'DEVELOPER'});
  const contract=await api(`/projects/${project}/contracts`,'POST',hostToken,{name:'Runtime API',endpoint:'/runtime/items',method:'POST',request_schema:{type:'object',required:['name'],properties:{name:{type:'string'}}},response_schema:{type:'object',required:['id'],properties:{id:{type:'string'}}},authentication_required:true});
  await api(`/projects/${project}/contracts/${contract.id}/approve`,'POST',hostToken);
  await api(`/projects/${project}/contracts/${contract.id}/publish`,'POST',hostToken);
  const approved=await api(`/projects/${project}/contracts/approved`,'GET',hostToken);
  if(!approved.some(c=>c.id===contract.id))throw new Error('Contract did not publish');
  const repos=[],configs=[];
  for(let i=0;i<2;i++){
    const repo=join(root,`repo-${i}`),config=join(root,`agent-${i}.json`),workspaceId=randomUUID();
    execFileSync('git',['init','-q',repo],{stdio:'pipe'});git(repo,'config','user.email','runtime@example.test');git(repo,'config','user.name','Runtime');
    await writeFile(join(repo,'shared.txt'),'base\n');
    await writeFile(join(repo,'package.json'),JSON.stringify({name:'phase7-runtime',version:'1.0.0',scripts:{pass:'node -e "process.stdout.write(\'OK\')"',fail:'node -e "process.exit(2)"',slow:'node -e "setTimeout(()=>{},5000)"'}}));
    git(repo,'add','.');git(repo,'commit','-qm','Base');git(repo,'branch','-M','main');git(repo,'remote','add','origin',repositoryUrl);
    if(i===0){git(repo,'switch','-qc','feature/merge-check');await writeFile(join(repo,'merge.txt'),'feature\n');git(repo,'add','.');git(repo,'commit','-qm','Feature merge file');git(repo,'switch','-q','main');await writeFile(join(repo,'merge.txt'),'main\n');git(repo,'add','.');git(repo,'commit','-qm','Main merge file');git(repo,'switch','-q','feature/merge-check');}
    await writeFile(config,JSON.stringify({serverUrl:base,projectId:project,deviceName:`Runtime-${i}`,workspaces:[{id:workspaceId,path:repo,projectId:project}],ignorePatterns:[],validationChecks:['pass','fail','slow'].map(identifier=>({identifier,workspaceId,commandKind:'npm_script',scriptName:identifier}))}));
    repos.push({repo,workspaceId});configs.push(config);
    child(process.execPath,['--experimental-strip-types','src/cli.ts','start'],agent,{MESHMIND_AGENT_CONFIG:config,MESHMIND_USER_TOKEN:i===0?hostToken:devToken});
  }
  const devices=await waitFor(async()=>{const d=await api(`/devices?project_id=${project}`, 'GET',hostToken);const w=await api(`/projects/${project}/workspaces`,'GET',hostToken);return d.length===2&&w.length===2&&d.every(x=>x.connection_status==='CONNECTED')?d:false;});
  record(2,'Two registered connected devices','Two devices and workspaces',true,{deviceIds:devices.map(d=>d.id),statuses:devices.map(d=>d.connection_status)});
  await writeFile(join(repos[0].repo,'shared.txt'),'host concurrent edit\n');
  await writeFile(join(repos[1].repo,'shared.txt'),'developer concurrent edit\n');
  await waitFor(async()=>{const events=await api(`/projects/${project}/events`,'GET',hostToken);const reports=await api(`/projects/${project}/git-reports`,'GET',hostToken);return events.filter(e=>e.event_type==='file.changed'&&e.metadata.path==='shared.txt').length>=2&&new Set(reports.filter(r=>r.changed_files.includes('shared.txt')).map(r=>r.device_id)).size===2;},45000);
  record(3,'Two real file events and dirty Git reports','Both agents reported shared.txt',true);
  const analysis=await api(`/projects/${project}/conflicts/analyze`,'POST',hostToken);
  const conflicts=await api(`/projects/${project}/conflicts`,'GET',hostToken);
  const overlap=conflicts.find(c=>c.conflict_type==='FILE_OVERLAP'&&c.affected_files.includes('shared.txt'));
  record(4,'HIGH conflict with both members/devices and event evidence',overlap?`${overlap.severity} ${overlap.title}`:'No overlap',!!overlap&&overlap.severity==='HIGH'&&overlap.involved_members.length===2&&overlap.involved_devices.length===2,{analysis,conflict:overlap&&{id:overlap.id,severity:overlap.severity,files:overlap.affected_files,members:overlap.involved_members,devices:overlap.involved_devices,evidence:overlap.evidence}});
  const missingInventory=await api(`/projects/${project}/conflicts`,'GET',hostToken);
  const contractStates=await api(`/projects/${project}/contract-verification`,'GET',hostToken);
  record(11,'Explicit UNVERIFIED state for published contract with missing implementation OpenAPI inventory',contractStates[0]?.status||'No state',missingInventory.some(c=>c.conflict_type==='API_CONTRACT_UNVERIFIED')&&contractStates[0]?.status==='UNVERIFIED',{approvedContracts:approved.length,conflictTypes:missingInventory.map(c=>c.conflict_type),reason:contractStates[0]?.reason});
  for(const [i,identifier] of ['pass','fail','slow'].entries())await api(`/projects/${project}/validation-checks`,'POST',hostToken,{identifier,check_type:'UNIT_TEST',command_kind:'npm_script',script_name:identifier,workspace_id:repos[0].workspaceId,device_id:devices.find(d=>d.device_name==='Runtime-0').id,timeout_seconds:identifier==='slow'?1:15});
  const validation=[];
  for(const identifier of ['pass','fail','slow'])validation.push({identifier,...await cli(configs[0],'validate',identifier)});
  const results=await api(`/projects/${project}/validation-results`,'GET',hostToken);
  for(const [number,identifier,status,code] of [[7,'pass','PASSED',0],[8,'fail','FAILED',1],[8,'slow','TIMED_OUT',124]]){
    const row=results.find(x=>x.command_identifier===identifier);
    const exit=validation.find(x=>x.identifier===identifier)?.code;
    record(number,`${identifier} persists as ${status} with exit ${code}`,row?.status||'No result',!!row&&row.status===status&&exit===code,{resultId:row?.id,cliExit:exit,summary:row?.output_summary?.slice(0,100)});
  }
  const denied=await cli(configs[0],'validate','unknown-check');
  record(9,'Unknown command rejected without execution',denied.output.includes('Unknown coordinator check identifier')?'Rejected':'Unexpected result',denied.code!==0&&denied.output.includes('Unknown coordinator check identifier'),{exitCode:denied.code});
  if(overlap){
    const changed=await api(`/conflicts/${overlap.id}/status`,'PATCH',hostToken,{status:'ACKNOWLEDGED'});
    const detail=await api(`/conflicts/${overlap.id}`,'GET',hostToken);
    record(6,'ACKNOWLEDGED persists with status history',detail.resolution_status,changed.resolution_status==='ACKNOWLEDGED'&&detail.history.some(h=>h.old_status==='OPEN'&&h.new_status==='ACKNOWLEDGED'),{history:detail.history});
  }
  const ui=await webTest({VITE_API_BASE_URL:base,MESHMIND_RUNTIME_EMAIL:hostEmail,MESHMIND_RUNTIME_PASSWORD:password,MESHMIND_RUNTIME_PROJECT:project});
  record(5,'React Conflicts view renders live API rows and status persists across remount',ui.code===0?'Vitest live API UI test passed':'Vitest live API UI test failed',ui.code===0,{testOutput:ui.output});
  const agentConfig=JSON.parse(await readFile(configs[0],'utf8'));
  const agentToken=agentConfig.deviceToken;
  const inventoryPath='/agents/implementation-inventory';
  const empty=await request(inventoryPath,'POST',agentToken,{workspace_id:repos[0].workspaceId,endpoints:[]});
  const emptyState=await api(`/projects/${project}/contract-verification`,'GET',hostToken);
  record('11-empty','Empty inventory remains UNVERIFIED',emptyState[0]?.status,empty.status===201&&emptyState[0]?.status==='UNVERIFIED',{reason:emptyState[0]?.reason});
  const invalid=await request(inventoryPath,'POST',agentToken,{workspace_id:repos[0].workspaceId,endpoints:[{path:'/runtime/items',method:'POST',request_schema:{type:'invalid'},response_schema:{}}]});
  record('11-invalid','Invalid inventory rejected with 422',String(invalid.status),invalid.status===422,{error:invalid.data.error?.code});
  const matchingEndpoint={path:'/runtime/items',method:'POST',request_schema:{type:'object',required:['name'],properties:{name:{type:'string'}}},response_schema:{type:'object',required:['id'],properties:{id:{type:'string'}}},authentication_required:true,status_codes:[201]};
  const matching=await request(inventoryPath,'POST',agentToken,{workspace_id:repos[0].workspaceId,endpoints:[matchingEndpoint]});
  const matchingState=await api(`/projects/${project}/contract-verification`,'GET',hostToken);
  record('11-matching','Matching reported inventory returns static PASSED',matchingState[0]?.status,matching.status===201&&matchingState[0]?.status==='PASSED');
  const mismatching=await request(inventoryPath,'POST',agentToken,{workspace_id:repos[0].workspaceId,endpoints:[{...matchingEndpoint,request_schema:{type:'object',required:['name'],properties:{name:{type:'integer'}}}}]});
  const mismatchingState=await api(`/projects/${project}/contract-verification`,'GET',hostToken);
  record('11-mismatch','Mismatching reported inventory returns FAILED',mismatchingState[0]?.status,mismatching.status===201&&mismatchingState[0]?.status==='FAILED',{issues:mismatchingState[0]?.issues});
  const before=git(repos[0].repo,'status','--porcelain');
  const merge=await cli(configs[0],'merge-check',repos[0].workspaceId,'main');
  const after=git(repos[0].repo,'status','--porcelain');
  const eventResponse=await request(`/projects/${project}/events`,'GET',hostToken);
  await api(`/projects/${project}/conflicts/analyze`,'POST',hostToken);
  const mergeConflicts=await api(`/projects/${project}/conflicts`,'GET',hostToken);
  const mergeFinding=mergeConflicts.find(c=>c.conflict_type==='GIT_MERGE_CONFLICT');
  const mergeEvent=eventResponse.ok?eventResponse.data.find(e=>e.event_type==='git.merge-check'):null;
  record(10,'Merge conflict reported without changing workspace and retrievable through events API',mergeFinding?'Git merge conflict finding':'No finding',merge.code===0&&!!mergeFinding&&before===after&&eventResponse.status===200&&mergeEvent?.metadata?.conflicted===true,{cliExit:merge.code,workspaceUnchanged:before===after,conflictId:mergeFinding?.id,eventListStatus:eventResponse.status,eventType:mergeEvent?.event_type});
  // Clean the actual working trees in these disposable repositories, then await fresh reports.
  await writeFile(join(repos[0].repo,'shared.txt'),'base\n');await writeFile(join(repos[1].repo,'shared.txt'),'base\n');
  await waitFor(async()=>{const reports=await api(`/projects/${project}/git-reports`,'GET',hostToken);const latest=new Map();for(const r of reports)if(!latest.has(r.device_id))latest.set(r.device_id,r);return latest.size===2&&[...latest.values()].every(r=>!r.changed_files.includes('shared.txt'));},45000);
  await api(`/projects/${project}/conflicts/analyze`,'POST',hostToken);
  const stale=await api(`/projects/${project}/conflicts`,'GET',hostToken);
  const historicalOverlap=stale.find(c=>c.conflict_type==='FILE_OVERLAP'&&c.affected_files.includes('shared.txt'));
  const history=historicalOverlap?await api(`/conflicts/${historicalOverlap.id}`,'GET',hostToken):null;
  record(12,'Overlap becomes RESOLVED after both current Git reports become clean and history is retained',historicalOverlap?.resolution_status||'No record',historicalOverlap?.resolution_status==='RESOLVED'&&history?.history?.some(h=>h.new_status==='RESOLVED'&&h.reason?.includes('fresh clean')),{conflictId:historicalOverlap?.id,reason:history?.history?.at(-1)?.reason});
  await writeFile(join(repos[0].repo,'shared.txt'),'new host edit\n');await writeFile(join(repos[1].repo,'shared.txt'),'new developer edit\n');
  await waitFor(async()=>{const events=await api(`/projects/${project}/events`,'GET',hostToken);const reports=await api(`/projects/${project}/git-reports`,'GET',hostToken);return events.filter(e=>e.event_type==='file.changed'&&e.metadata.path==='shared.txt').length>=4&&new Set(reports.filter(r=>r.changed_files.includes('shared.txt')&&new Date(r.received_at)>new Date(history.history.at(-1).changed_at)).map(r=>r.device_id)).size===2;},45000);
  await api(`/projects/${project}/conflicts/analyze`,'POST',hostToken);
  const reopened=await api(`/conflicts/${historicalOverlap.id}`,'GET',hostToken);
  record('12-reopen','New concurrent edits reopen resolved overlap with history',reopened.resolution_status,reopened.resolution_status==='OPEN'&&reopened.history.at(-1)?.old_status==='RESOLVED'&&reopened.history.at(-1)?.new_status==='OPEN',{historyCount:reopened.history.length,reason:reopened.history.at(-1)?.reason});
  await writeFile(join(root,'evidence.json'),JSON.stringify(evidence,null,2));
  if(evidence.some(row=>row.status!=='PASS'))process.exitCode=1;
  console.log('RUNTIME_VERIFICATION_COMPLETE');
}catch(error){process.exitCode=1;console.error('RUNTIME_ERROR '+String(error?.stack||error));}
finally{for(const config of [join(root,'agent-0.json'),join(root,'agent-1.json')])await writeFile(config+'.stop','stop').catch(()=>{});await new Promise(r=>setTimeout(r,1200));for(const p of children)if(p.exitCode===null)p.kill();console.log('RUNTIME_STOPPED '+root);}
