import { spawn } from 'node:child_process';
import { readFile,realpath } from 'node:fs/promises';
import { join } from 'node:path';
import { inspectWorkspace } from '../workspace/index.ts';
import type { AgentConfig } from '../config/index.ts';

export type ServerCheck={id:string;identifier:string;check_type:string;command_kind:'npm_script'|'git_diff';script_name:string|null;workspace_id:string;device_id:string;timeout_seconds:number;requires_approval:boolean};
export type RunResult={check_id:string;task_id:string|null;status:'PASSED'|'FAILED'|'TIMED_OUT'|'CANCELLED'|'ERROR';started_at:string;completed_at:string;output_summary:string;failure_summary:string;execution_metadata:Record<string,unknown>};
function redact(value:string):string {
  let result=value;
  for(const [key,secret] of Object.entries(process.env)) if(secret && secret.length>=8 && /TOKEN|SECRET|KEY|PASSWORD|CREDENTIAL/i.test(key)) result=result.split(secret).join('[REDACTED]');
  return result.slice(0,4000);
}
export async function runValidation(config:AgentConfig,check:ServerCheck,confirm=false,signal?:AbortSignal):Promise<RunResult>{
  const local=config.validationChecks?.find(x=>x.identifier===check.identifier && x.workspaceId===check.workspace_id);
  if(!local || local.commandKind!==check.command_kind || local.scriptName!== (check.script_name??undefined))throw new Error('Check absent from local allowlist');
  if(check.device_id!==config.deviceId)throw new Error('Device mismatch');
  if(check.requires_approval && !confirm)throw new Error('Human approval required');
  const workspace=config.workspaces.find(x=>x.id===check.workspace_id && x.projectId===config.projectId);
  if(!workspace)throw new Error('Unknown registered workspace');
  const projectUrl=(await import('../network/index.ts')).coordinatorFetch;
  const project=await projectUrl<{repository_url:string}>(config.serverUrl,'/api/v1/agents/project',config.deviceToken!);
  const inspected=await inspectWorkspace(workspace.path,project.repository_url,config.projectId);
  if(inspected.workspace.path.toLowerCase()!==(await realpath(workspace.path)).toLowerCase())throw new Error('Workspace changed');
  let executable:string,args:string[];
  if(check.command_kind==='git_diff') {executable='git';args=['diff','--stat','--no-ext-diff'];}
  else {
    const manifest=JSON.parse(await readFile(join(workspace.path,'package.json'),'utf8')) as {scripts?:Record<string,string>};
    if(!check.script_name || !manifest.scripts?.[check.script_name])throw new Error('Script not present in workspace manifest');
    if(!/^[A-Za-z0-9_-]+$/.test(check.script_name))throw new Error('Invalid script');
    executable=process.platform==='win32'?'cmd.exe':'npm';args=process.platform==='win32'?['/d','/s','/c',`npm run ${check.script_name} --ignore-scripts`]:['run',check.script_name,'--ignore-scripts'];
  }
  const started=new Date();let status:RunResult['status']='ERROR',output='',exitCode:number|null=null;
  const timeoutMs=Math.min(Math.max(check.timeout_seconds,1),300)*1000;
  try {
    await new Promise<void>((resolve,reject)=>{
      const child=spawn(executable,args,{cwd:workspace.path,shell:false,windowsHide:true,env:{...process.env,GIT_TERMINAL_PROMPT:'0'}});
      let timedOut=false,cancelled=false;
      const timer=setTimeout(()=>{timedOut=true;child.kill();},timeoutMs);
      const onAbort=()=>{cancelled=true;child.kill();};signal?.addEventListener('abort',onAbort,{once:true});
      const collect=(chunk:Buffer)=>{if(output.length<8000)output+=chunk.toString('utf8').slice(0,8000-output.length);};
      child.stdout.on('data',collect);child.stderr.on('data',collect);
      child.on('error',error=>{clearTimeout(timer);signal?.removeEventListener('abort',onAbort);reject(error);});
      child.on('close',code=>{clearTimeout(timer);signal?.removeEventListener('abort',onAbort);exitCode=code;status=cancelled?'CANCELLED':timedOut?'TIMED_OUT':code===0?'PASSED':'FAILED';resolve();});
    });
  }catch(error){output+=`\n${(error as Error).message}`;status='ERROR';}
  const safe=redact(output);const finalStatus=status as RunResult['status'];
  return {check_id:check.id,task_id:null,status:finalStatus,started_at:started.toISOString(),completed_at:new Date().toISOString(),output_summary:safe,failure_summary:finalStatus==='PASSED'?'':safe.slice(-1000),execution_metadata:{exit_code:exitCode,duration_ms:Date.now()-started.getTime(),workspace_id:workspace.id,script:check.script_name,timed_out:finalStatus==='TIMED_OUT'}};
}
