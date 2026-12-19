import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp,writeFile,rm,readFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join,resolve } from 'node:path';
import { spawn,execFileSync,type ChildProcess } from 'node:child_process';
import { createServer } from 'node:net';
import { randomUUID,createHash } from 'node:crypto';

async function port():Promise<number>{const server=createServer();return new Promise((resolve,reject)=>{server.listen(0,'127.0.0.1',()=>{const address=server.address();const p=typeof address==='object'&&address?address.port:0;server.close(()=>resolve(p));});server.on('error',reject);});}
async function waitFor<T>(probe:()=>Promise<T|false>,timeout=25000):Promise<T>{const start=Date.now();while(Date.now()-start<timeout){try{const result=await probe();if(result)return result;}catch{}await new Promise(r=>setTimeout(r,250));}throw new Error('Timed out waiting for integration condition');}
function git(root:string,args:string[]){execFileSync('git',['-C',root,...args]);}

test('two independent agent processes deliver real workspace events and reconnect', {timeout:120000}, async()=>{
  const root=await mkdtemp(join(tmpdir(),'meshmind-two-agents-'));
  const coordinator=resolve('..','coordinator');
  const database='sqlite:///'+join(root,'coordinator.db').replaceAll('\\','/');
  const env={...process.env,DATABASE_URL:database,JWT_SECRET:'integration-secret-at-least-32-characters'};
  const children:ChildProcess[]=[];
  const agentLogs:string[]=[];
  let server:ChildProcess|null=null;
  try{
    execFileSync('python',['-m','alembic','upgrade','head'],{cwd:coordinator,env,stdio:'pipe'});
    const listen=await port();const base=`http://127.0.0.1:${listen}`;
    const launch=()=>{const child=spawn('python',['-m','uvicorn','app.main:app','--host','127.0.0.1','--port',String(listen)],{cwd:coordinator,env,stdio:'ignore'});children.push(child);return child;};
    server=launch();await waitFor(async()=>{const r=await fetch(base+'/api/health');return r.ok;});
    async function api(path:string,method='GET',token?:string,body?:object){const r=await fetch(base+'/api/v1'+path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:`Bearer ${token}`}:{})},body:body?JSON.stringify(body):undefined});const data=await r.json().catch(()=>({}));assert.ok(r.ok,`${path}: ${r.status} ${JSON.stringify(data)}`);return data;}
    const emailA='a'+randomUUID()+'@example.com',emailB='b'+randomUUID()+'@example.com';
    async function user(email:string){await api('/auth/register','POST',undefined,{email,password:'a-long-secure-password'});return (await api('/auth/login','POST',undefined,{email,password:'a-long-secure-password'})).access_token as string;}
    const tokenA=await user(emailA),tokenB=await user(emailB);
    const repositoryUrl='https://github.com/meshmind/integration';
    const project=(await api('/projects','POST',tokenA,{name:'Integration',repository_url:repositoryUrl})).id as string;
    const invitation=await api(`/projects/${project}/invitations`,'POST',tokenA,{});
    const preview=await api(`/invitations/${invitation.code}`);
    assert.equal(preview.project_name,'Integration');assert.ok(preview.host_name);assert.equal(preview.coordinator_url,base);
    await api('/invitations/join','POST',tokenB,{code:invitation.code});
    const devId=(await api('/auth/me','GET',tokenB)).id as string;
    const task=(await api(`/projects/${project}/tasks`,'POST',tokenA,{title:'Device B work',allowed_files:['from-b.txt']})).id as string;
    await api(`/tasks/${task}/assign`,'POST',tokenA,{user_id:devId});
    const configs:string[]=[];
    for(const [index,userToken] of [[0,tokenA],[1,tokenB]] as const){
      const repo=join(root,'repo'+index);execFileSync('git',['init','-q',repo]);git(repo,['config','user.email','test@example.com']);git(repo,['config','user.name','Test']);await writeFile(join(repo,'README.md'),'start');git(repo,['add','README.md']);git(repo,['commit','-qm','Initial']);git(repo,['remote','add','origin',repositoryUrl]);
      const config=join(root,`agent${index}.json`);configs.push(config);
      await writeFile(config,JSON.stringify({serverUrl:base,projectId:project,deviceName:'Local-'+index,workspaces:[{id:randomUUID(),path:repo,projectId:project}],ignorePatterns:[]}),{mode:0o600});
      const setupCode=await api(`/projects/${project}/agent-enrollment-codes`,'POST',userToken,{}) as {code:string};
      execFileSync(process.execPath,['--experimental-strip-types','src/cli.ts','enroll-code'],{cwd:process.cwd(),env:{...env,MESHMIND_AGENT_CONFIG:config,MESHMIND_AGENT_ENROLLMENT_CODE:setupCode.code},stdio:'pipe'});
      const child=spawn(process.execPath,['--experimental-strip-types','src/cli.ts','start'],{cwd:process.cwd(),env:{...env,MESHMIND_AGENT_CONFIG:config},stdio:['ignore','pipe','pipe']});
      child.stdout?.on('data',chunk=>agentLogs.push(String(chunk).slice(0,500)));
      child.stderr?.on('data',chunk=>agentLogs.push(String(chunk).slice(0,500)));
      children.push(child);
    }
    try{await waitFor(async()=>{const d=await api(`/devices?project_id=${project}`,'GET',tokenA);const w=await api(`/projects/${project}/workspaces`,'GET',tokenA);return d.length===2&&d.every((x:{connection_status:string})=>x.connection_status==='CONNECTED')&&w.length===2;});}
    catch(error){throw new Error(`${(error as Error).message}; agent logs: ${agentLogs.join(' | ')}`);}
    const workload=await api(`/projects/${project}/workloads`,'POST',tokenA,{title:'Two independent agents resize real PNG inputs',batch_size:1,max_concurrency:2,max_width:4,max_height:4}) as {id:string};
    const fixtureDir=resolve('..','..','demo-dataset','images');
    for(const file of ['image-01.png','image-02.png']){
      const bytes=await readFile(join(fixtureDir,file));
      await api(`/workloads/${workload.id}/inputs`,'POST',tokenA,{file_name:file,sha256:createHash('sha256').update(bytes).digest('hex'),content_base64:bytes.toString('base64')});
    }
    await api(`/workloads/${workload.id}/start`,'POST',tokenA);
    const completed=await waitFor(async()=>{const value=await api(`/workloads/${workload.id}`,'GET',tokenA) as {status:string;result_manifest:Array<{worker_device_id:string;input_file_name:string;output_width:number;output_height:number}>};return value.status==='COMPLETED'?value:false;},40000);
    assert.equal(completed.result_manifest.length,2);
    assert.deepEqual(completed.result_manifest.map(row=>row.input_file_name).sort(),['image-01.png','image-02.png']);
    assert.ok(completed.result_manifest.every(row=>row.output_width<=4&&row.output_height<=4));
    assert.ok(completed.result_manifest.every(row=>row.worker_device_id));
    assert.equal(new Set(completed.result_manifest.map(row=>row.worker_device_id)).size,2,'Both independent agents should contribute a completed image');
    const workloadSummary=await api(`/projects/${project}/workloads`,'GET',tokenA) as Array<{id:string;completed_images:number;counts:{COMPLETED:number;FAILED:number}}>;
    assert.equal(workloadSummary.find(row=>row.id===workload.id)?.completed_images,2);
    assert.equal(workloadSummary.find(row=>row.id===workload.id)?.counts.FAILED,0);
    const zip=await fetch(base+`/api/v1/workloads/${workload.id}/result.zip`,{headers:{Authorization:`Bearer ${tokenA}`}});
    assert.equal(zip.status,200);const zipBytes=Buffer.from(await zip.arrayBuffer());assert.equal(zipBytes.subarray(0,2).toString(),'PK');assert.ok(zipBytes.length>100);
    // Confirm a later authenticated heartbeat, not just the first socket handshake.
    const connectedAt=Date.now();
    await waitFor(async()=>{const rows=await api(`/devices?project_id=${project}`,'GET',tokenA);return rows.length===2&&rows.every((d:{last_seen_at:string;connection_status:string})=>d.connection_status==='CONNECTED'&&Date.parse(d.last_seen_at)>connectedAt+1000);},40000);
    const memberWorkspace=await api(`/projects/${project}/workspace`,'GET',tokenB);
    assert.equal(memberWorkspace.devices.length,1);assert.equal(memberWorkspace.devices[0].device_name,'Local-1');
    await waitFor(async()=>{const reports=await api(`/projects/${project}/git-reports`,'GET',tokenA);return reports.length>=2&&reports.some((r:{commits:unknown[]})=>r.commits.length>0);});
    await writeFile(join(root,'repo0','from-a.txt'),'real A');
    await writeFile(join(root,'repo1','from-b.txt'),'real B');
    await waitFor(async()=>{const events=await api(`/projects/${project}/events`,'GET',tokenA);return events.some((e:{metadata:{path?:string}})=>e.metadata.path==='from-a.txt')&&events.some((e:{metadata:{path?:string}})=>e.metadata.path==='from-b.txt');});
    const related=(await api(`/projects/${project}/events`,'GET',tokenA)).find((e:{metadata:{path?:string}})=>e.metadata.path==='from-b.txt');
    assert.equal(related.metadata.related_task_id,task);
    await writeFile(configs[0]+'.stop','stop');
    await waitFor(async()=>{const d=await api(`/devices?project_id=${project}`,'GET',tokenA);return d.find((x:{device_name:string})=>x.device_name==='Local-0')?.connection_status==='OFFLINE';});
    const restarted=spawn(process.execPath,['--experimental-strip-types','src/cli.ts','start'],{cwd:process.cwd(),env:{...env,MESHMIND_AGENT_CONFIG:configs[0]},stdio:'ignore'});children.push(restarted);
    await waitFor(async()=>{const rows=await api(`/devices?project_id=${project}`,'GET',tokenA);return rows.length===2&&rows.every((d:{connection_status:string})=>d.connection_status==='CONNECTED');});
    server.kill();await new Promise(r=>setTimeout(r,700));
    await writeFile(join(root,'repo1','after-restart.txt'),'queued while coordinator offline');
    await waitFor(async()=>{const queued=JSON.parse(await readFile(configs[1]+'.queue','utf8')) as {metadata:{path?:string}}[];return queued.some(e=>e.metadata.path==='after-restart.txt');});
    server=launch();await waitFor(async()=>{const r=await fetch(base+'/api/health');return r.ok;});
    await waitFor(async()=>{const events=await api(`/projects/${project}/events`,'GET',tokenA);return events.some((e:{metadata:{path?:string}})=>e.metadata.path==='after-restart.txt');},40000);
    const events=await api(`/projects/${project}/events`,'GET',tokenA);
    assert.equal(events.filter((e:{metadata:{path?:string}})=>e.metadata.path==='after-restart.txt').length,1);
  }finally{
    for(const config of [join(root,'agent0.json'),join(root,'agent1.json')])await writeFile(config+'.stop','stop').catch(()=>{});
    await new Promise(r=>setTimeout(r,1500));
    for(const child of children)if(child.exitCode===null)child.kill();
    await rm(root,{recursive:true,force:true,maxRetries:5,retryDelay:250});
  }
});
