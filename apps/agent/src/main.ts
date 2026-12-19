import { readFile,unlink,writeFile,access } from 'node:fs/promises';
import { hostname } from 'node:os';
import { loadConfig,saveConfig,saveStatus,stopPath,queuePath,type AgentConfig } from './config/index.ts';
import { identity } from './device/index.ts';
import { coordinatorFetch,AgentConnection } from './network/index.ts';
import { EventQueue } from './queue/index.ts';
import { makeEvent,type EventType } from './events/index.ts';
import { inspectWorkspace } from './workspace/index.ts';
import { watchWorkspace } from './watcher/index.ts';
import { gitRead,gitRepository,collectGitReport } from './git/index.ts';
import type { FSWatcher } from 'chokidar';
import { inspectDemoImages } from './demo/index.ts';
import { WorkloadWorker } from './workload/worker.ts';

type Project={id:string;repository_url:string};
type User={id:string};
type Device={id:string;device_name:string;project_id:string};
type Credential={device_token:string};
type AssignedTask={id:string;branch_name:string|null;allowed_files:string[];target_module:string};

export async function enroll(config:AgentConfig,userToken:string):Promise<AgentConfig>{
  const project=await coordinatorFetch<Project>(config.serverUrl,`/api/v1/projects/${config.projectId}`,userToken);
  const user=await coordinatorFetch<User>(config.serverUrl,'/api/v1/auth/me',userToken);
  const existing=await coordinatorFetch<Device[]>(config.serverUrl,`/api/v1/devices?project_id=${config.projectId}`,userToken);
  let device=existing.find(x=>x.device_name===config.deviceName&&x.project_id===config.projectId&&(x as Device & {user_id:string}).user_id===user.id);
  if(!device)device=await coordinatorFetch<Device>(config.serverUrl,'/api/v1/devices/register',userToken,'POST',{project_id:config.projectId,device_name:config.deviceName,operating_system:identity(config).operatingSystem,agent_version:identity(config).agentVersion});
  if(!device?.id)throw new Error('Device registration failed');
  const credential=await coordinatorFetch<Credential>(config.serverUrl,`/api/v1/devices/${device.id}/enroll`,userToken,'POST');
  config.deviceId=device.id;config.deviceToken=credential.device_token;config.userId=user.id;
  await saveConfig(config);
  return config;
}

export async function startAgent():Promise<void>{
  let config=await loadConfig();
  if(!config.deviceId||!config.deviceToken||!config.userId){
    const token=process.env.MESHMIND_USER_TOKEN;
    if(!token)throw new Error('Set MESHMIND_USER_TOKEN once to enroll the device');
    config=await enroll(config,token);
  }
  const project=await coordinatorFetch<Project>(config.serverUrl,'/api/v1/agents/project',config.deviceToken!);
  if(project.id!==config.projectId)throw new Error('Agent credential project mismatch');
  const queue=new EventQueue(queuePath);await queue.load();
  let assignments=await coordinatorFetch<AssignedTask[]>(config.serverUrl,'/api/v1/agents/tasks',config.deviceToken!);
  const who={projectId:config.projectId,deviceId:config.deviceId!,userId:config.userId!};
  const send=(type:EventType,metadata:Record<string,unknown>={})=>connection.send(makeEvent(type,who,metadata));
  const watchers:FSWatcher[]=[];
  const readyWorkspaces:{id:string;path:string;branch:string;status:string;repository_url:string}[]=[];
  const approvedUrl=project.repository_url;
  for(const entry of config.workspaces.filter(x=>x.projectId===config.projectId)){
    try{
      const check=await inspectWorkspace(entry.path,approvedUrl,config.projectId);
      readyWorkspaces.push({id:entry.id,path:entry.path,branch:check.branch,status:'READY',repository_url:approvedUrl});
    }catch(e){console.error(`Workspace ${entry.id}: ${(e as Error).message}`);}
  }
  const connection=new AgentConnection(config.serverUrl,config.projectId,config.deviceToken!,queue,(state,lastSeen)=>{void saveStatus({state,lastSeen,deviceId:config.deviceId,projectId:config.projectId,queueSize:queue.size});},async()=>{
    await send('agent.connected',{agent_version:identity(config).agentVersion});
    for(const w of readyWorkspaces)await send('workspace.status',{workspace_id:w.id,repository_url:w.repository_url,branch:w.branch,status:w.status});
    for(const w of readyWorkspaces)await reportGit(w);
  },undefined,async frame=>{
    if(frame.type==='task.updated'){
      await refreshAssignments();
      return;
    }
    if(frame.type==='demo.message'){
      if(typeof frame.message_id!=='string'||typeof frame.content!=='string'||frame.content.length>300)return;
      connection.reply({type:'demo.message.reply',message_id:frame.message_id,response:`Message received successfully from ${config.deviceName}.`});
      return;
    }
    if(frame.type==='demo.batch'){
      if(typeof frame.batch_id!=='string'||typeof frame.workspace_id!=='string'||!Array.isArray(frame.image_names))return;
      const workspace=readyWorkspaces.find(w=>w.id===frame.workspace_id);
      if(!workspace)return;
      connection.reply({type:'demo.batch.started',batch_id:frame.batch_id});
      try{
        const results=[];
        for(const name of frame.image_names as string[]){
          if(config.demoDelayMs){await new Promise(r=>setTimeout(r,Math.min(3000,Math.max(0,config.demoDelayMs!))));}
          results.push(...await inspectDemoImages(workspace.path,[name]));
          connection.reply({type:'demo.batch.progress',batch_id:frame.batch_id,processed_count:results.length});
        }
        connection.reply({type:'demo.batch.result',batch_id:frame.batch_id,status:'COMPLETED',results});
      }catch(error){connection.reply({type:'demo.batch.result',batch_id:frame.batch_id,status:'FAILED',error:(error as Error).message.slice(0,300)});}
    }
  });
  const latestCommit=new Map<string,string>();
  async function refreshAssignments(){try{assignments=await coordinatorFetch<AssignedTask[]>(config.serverUrl,'/api/v1/agents/tasks',config.deviceToken!);}catch{}}
  function relatedTask(path:string,branch:string){
    const matching=assignments.filter(t=>t.branch_name===branch||t.allowed_files.includes(path));
    return matching.length===1?matching[0].id:null;
  }
  async function reportGit(w:{id:string;path:string;branch:string}){
    const report=await collectGitReport(w.path,config.deviceId!);
    await coordinatorFetch(config.serverUrl,'/api/v1/agents/git-report',config.deviceToken!,'POST',report);
    const sha=report.commits[0]?.sha;
    if(sha&&latestCommit.has(w.id)&&latestCommit.get(w.id)!==sha)await send('git.commit',{workspace_id:w.id,branch:report.branch,sha,subject:report.commits[0].subject});
    if(sha)latestCommit.set(w.id,sha);
  }
  connection.start();
  console.log(`Agent ${config.deviceName} connecting to coordinator ${config.serverUrl}; WebSocket authentication and worker capacity will be reported after connection.`);
  for(const w of readyWorkspaces){
    const watcher=watchWorkspace(w.path,async change=>{
      try{const branch=(await gitRead(w.path,'branch')).trim();await send('file.changed',{workspace_id:w.id,path:change.path,change_type:change.change_type,old_path:change.old_path,branch,related_task_id:relatedTask(change.path,branch)});}
      catch(e){console.error(`File event: ${(e as Error).message}`);}
    },config.ignorePatterns);
    watchers.push(watcher);
  }
  const heartbeat=setInterval(()=>{void send('device.heartbeat',{queue_size:queue.size});},30000);
  const workloadWorker=new WorkloadWorker(config);workloadWorker.start();
  let lastBranches=new Map(readyWorkspaces.map(w=>[w.id,w.branch]));
  const gitPoll=setInterval(()=>{void refreshAssignments();for(const w of readyWorkspaces){void gitRepository(w.path).then(async repo=>{if(lastBranches.get(w.id)!==repo.branch){lastBranches.set(w.id,repo.branch);await send('git.branch.updated',{workspace_id:w.id,branch:repo.branch});}w.branch=repo.branch;await reportGit(w);}).catch(()=>{});}},15000);
  let stopped=false;
  const stop=async()=>{if(stopped)return;stopped=true;clearInterval(heartbeat);clearInterval(gitPoll);clearInterval(stopPoll);for(const w of watchers)await w.close();await workloadWorker.stop();await send('agent.disconnected',{});await connection.stop();await saveStatus({state:'Stopped',lastSeen:connection.lastSeen,deviceId:config.deviceId,projectId:config.projectId,queueSize:queue.size});};
  const stopPoll=setInterval(()=>{void access(stopPath).then(async()=>{await unlink(stopPath);await stop();}).catch(()=>{});},1000);
  process.once('SIGINT',()=>{void stop().then(()=>process.exit(0));});
  process.once('SIGTERM',()=>{void stop().then(()=>process.exit(0));});
  await new Promise<void>(resolve=>{const check=setInterval(()=>{if(stopped){clearInterval(check);resolve();}},500);});
}
