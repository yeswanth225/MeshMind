import { writeFile,access,mkdir,realpath,stat } from 'node:fs/promises';
import { readFile } from 'node:fs/promises';
import { join,dirname,resolve,sep,basename,isAbsolute } from 'node:path';
import { createHash } from 'node:crypto';
import { hostname } from 'node:os';
import { loadConfig,saveConfig,readStatus,stopPath,configPath,type AgentConfig,validateCoordinatorUrl } from '../config/index.ts';
import { coordinatorFetch,coordinatorPublicPost } from '../network/index.ts';
import { identity } from '../device/index.ts';
import { enroll,startAgent } from '../main.ts';
import { inspectWorkspace,cloneApproved } from '../workspace/index.ts';
import { gitRepository,git,gitRead,mergeCheck,collectGitReport,reviewSnapshot,integrateApproved } from '../git/index.ts';
import { runValidation,type ServerCheck } from '../validation/index.ts';

type Project={id:string;repository_url:string};
export async function cli(args:string[]):Promise<void>{
  const [command,...rest]=args;
  if(command==='configure'){
    const [serverUrl,projectId,deviceName]=rest;
    if(!serverUrl||!projectId)throw new Error('Usage: configure <server-url> <project-id> [device-name]');
    try{await access(configPath);throw new Error('Configuration already exists; choose a separate MESHMIND_AGENT_CONFIG path to avoid overwriting enrollment and workspaces');}catch(e){if((e as NodeJS.ErrnoException).code!=='ENOENT')throw e;}
    validateCoordinatorUrl(serverUrl);
    const value:AgentConfig={serverUrl,projectId,deviceName:deviceName||hostname(),workspaces:[],ignorePatterns:[]};
    await saveConfig(value);await loadConfig();console.log('Agent configuration saved');return;
  }
  if(command==='stop'){await writeFile(stopPath,'stop',{mode:0o600});console.log('Stop requested');return;}
  if(command==='status'){
    const state=await readStatus() as {state?:string;lastSeen?:string};
    if(state.state==='Online'&&(!state.lastSeen||Date.now()-Date.parse(state.lastSeen)>120000))state.state='Offline';
    console.log(JSON.stringify(state,null,2));return;
  }
  const config=await loadConfig();
  if(command==='enroll-code'){
    const code=process.env.MESHMIND_AGENT_ENROLLMENT_CODE;
    if(!code)throw new Error('Set a one-time MESHMIND_AGENT_ENROLLMENT_CODE in the setup process; do not pass it as a command argument');
    delete process.env.MESHMIND_AGENT_ENROLLMENT_CODE;
    const details=identity(config);
    const enrolled=await coordinatorPublicPost<{device_id:string;user_id:string;device_token:string}>(config.serverUrl,'/api/v1/agents/enrollment/redeem',
      {code,device_name:config.deviceName,operating_system:details.operatingSystem,agent_version:details.agentVersion});
    config.deviceId=enrolled.device_id;config.userId=enrolled.user_id;config.deviceToken=enrolled.device_token;
    await saveConfig(config);
    console.log(`Agent enrolled as ${config.deviceName}; start it with scripts/start-agent.ps1`);return;
  }
  if(command==='enroll'){
    const token=process.env.MESHMIND_USER_TOKEN;
    if(!token)throw new Error('Set MESHMIND_USER_TOKEN from user login; it is not stored');
    await enroll(config,token);console.log('Device enrolled');return;
  }
  if(command==='add-workspace'){
    if(!config.deviceToken)throw new Error('Enroll the device first');
    const path=rest[0];if(!path)throw new Error('Usage: add-workspace <repository-root>');
    const project=await coordinatorFetch<Project>(config.serverUrl,'/api/v1/agents/project',config.deviceToken);
    if(project.id!==config.projectId)throw new Error('Project mismatch');
    const check=await inspectWorkspace(path,project.repository_url,config.projectId);
    if(config.workspaces.some(w=>w.path===check.workspace.path))throw new Error('Workspace already registered');
    config.workspaces.push(check.workspace);await saveConfig(config);console.log(`Workspace registered: ${check.branch}`);return;
  }
  if(command==='tasks'){
    if(!config.deviceToken)throw new Error('Enroll the device first');
    const rows=await coordinatorFetch<Array<{id:string;title:string;description:string;status:string;branch_name:string|null;allowed_files:string[];restricted_files:string[]}>>(config.serverUrl,'/api/v1/agents/tasks',config.deviceToken);
    console.log(JSON.stringify(rows,null,2));return;
  }
  if(command==='task'){
    if(!config.deviceToken||!config.deviceId)throw new Error('Enroll the device first');
    const [action,taskId,arg,option]=rest;if(!action||!taskId)throw new Error('Usage: task <accept|reject|start|progress|fail|submit|run|artifacts|download|upload> <task-id> [arguments]');
    const path=`/api/v1/agents/tasks/${taskId}`;
    const taskListPath='/api/v1/agents/tasks';
    const currentTasks=()=>coordinatorFetch<Array<{id:string;title:string;description:string;status:string;branch_name:string|null;allowed_files:string[];restricted_files:string[];progress:number|null}>>(config.serverUrl,taskListPath,config.deviceToken!);
    if(action==='artifacts'){
      const rows=await coordinatorFetch<Array<{id:string;file_name:string;sha256:string;size_bytes:number;direction:string}>>(config.serverUrl,path+'/artifacts',config.deviceToken);
      console.log(JSON.stringify(rows,null,2));return;
    }
    if(action==='download'){
      if(!arg)throw new Error('Usage: task download <task-id> <artifact-id>');
      const artifact=await coordinatorFetch<{file_name:string;sha256:string;size_bytes:number;content_base64:string}>(config.serverUrl,path+`/artifacts/${arg}`,config.deviceToken);
      const safeName=basename(artifact.file_name);
      if(safeName!==artifact.file_name||safeName==='.'||safeName==='..')throw new Error('Unsafe artifact filename');
      const bytes=Buffer.from(artifact.content_base64,'base64');
      if(bytes.length!==artifact.size_bytes||createHash('sha256').update(bytes).digest('hex')!==artifact.sha256)throw new Error('Artifact checksum or size mismatch');
      const target=join(dirname(configPath),'artifacts',taskId,'input',safeName);await mkdir(dirname(target),{recursive:true});
      try{const old=await readFile(target);if(createHash('sha256').update(old).digest('hex')!==artifact.sha256)throw new Error('Refusing to overwrite an existing artifact with different content');}
      catch(e){if((e as NodeJS.ErrnoException).code==='ENOENT')await writeFile(target,bytes,{flag:'wx'});else throw e;}
      console.log(`Input artifact verified and saved: ${target}`);return;
    }
    if(action==='upload'){
      const workspaceId=arg,relative=rest[2];if(!workspaceId||!relative||isAbsolute(relative)||relative.split(/[\\/]/).some(p=>p==='..'||p===''))throw new Error('Usage: task upload <task-id> <workspace-id> <allowed-relative-output-path>');
      const workspace=config.workspaces.find(w=>w.id===workspaceId&&w.projectId===config.projectId);if(!workspace)throw new Error('Unknown registered workspace');
      const assigned=(await currentTasks()).find(x=>x.id===taskId);if(!assigned)throw new Error('Task is not assigned to this device');
      if(!assigned.allowed_files.includes(relative.replaceAll('\\','/')))throw new Error('Output file must be listed in the task allowed files');
      const root=await realpath(workspace.path),candidate=await realpath(resolve(root,relative));
      if(candidate!==root&&!candidate.startsWith(root+sep))throw new Error('Output path escapes the registered workspace');
      const info=await stat(candidate);if(!info.isFile()||info.size<1||info.size>5*1024*1024)throw new Error('Output must be a regular file between 1 byte and 5 MiB');
      const bytes=await readFile(candidate),sha256=createHash('sha256').update(bytes).digest('hex');
      const result=await coordinatorFetch(config.serverUrl,path+'/artifacts',config.deviceToken,'POST',{file_name:basename(candidate),sha256,content_base64:bytes.toString('base64')});
      console.log(JSON.stringify(result,null,2));return;
    }
    if(action==='accept'){console.log(JSON.stringify(await coordinatorFetch(config.serverUrl,path+'/accept',config.deviceToken,'POST',{})));return;}
    if(action==='reject'){if(!arg)throw new Error('Provide a rejection reason');console.log(JSON.stringify(await coordinatorFetch(config.serverUrl,path+'/reject',config.deviceToken,'POST',{reason:arg})));return;}
    if(action==='start'){console.log(JSON.stringify(await coordinatorFetch(config.serverUrl,path+'/start',config.deviceToken,'POST',{})));return;}
    if(action==='progress'){const completed=Number(arg),total=Number(rest[2]);if(!Number.isSafeInteger(completed)||!Number.isSafeInteger(total)||total<1)throw new Error('Usage: task progress <task-id> <completed-units> <total-units>');console.log(JSON.stringify(await coordinatorFetch(config.serverUrl,path+'/progress',config.deviceToken,'POST',{completed_units:completed,total_units:total,detail:'Agent-reported completed work units'})));return;}
    if(action==='fail'){if(!arg)throw new Error('Provide a failure reason');console.log(JSON.stringify(await coordinatorFetch(config.serverUrl,path+'/fail',config.deviceToken,'POST',{reason:arg})));return;}
    if(action==='submit'){if(!arg)throw new Error('Submission requires a persisted passed validation result ID');console.log(JSON.stringify(await coordinatorFetch(config.serverUrl,path+'/submit',config.deviceToken,'POST',{evidence:{validation_result_id:arg}})));return;}
    if(action==='run'){
      if(!arg)throw new Error('Usage: task run <task-id> <validation-check-identifier>');
      const assignments=await coordinatorFetch<Array<{id:string;status:string}>>(config.serverUrl,'/api/v1/agents/tasks',config.deviceToken);
      if(!assignments.some(x=>x.id===taskId&&x.status==='ACCEPTED'))throw new Error('Accept the assigned task before running a check');
      const checks=await coordinatorFetch<ServerCheck[]>(config.serverUrl,'/api/v1/agents/validation-checks',config.deviceToken);
      const check=checks.find(x=>x.identifier===arg);if(!check)throw new Error('Check is not registered for this device');
      const confirm=option==='--confirm';if(check.requires_approval&&!confirm)throw new Error('This check requires host approval; rerun with --confirm after obtaining approval');
      await coordinatorFetch(config.serverUrl,path+'/start',config.deviceToken,'POST',{});
      const result=await runValidation(config,check,confirm);result.task_id=taskId;
      const saved=await coordinatorFetch<{id:string}>(config.serverUrl,'/api/v1/agents/validation-results',config.deviceToken,'POST',result);
      if(result.status==='PASSED')await coordinatorFetch(config.serverUrl,path+'/submit',config.deviceToken,'POST',{evidence:{validation_result_id:saved.id,check_identifier:check.identifier}});
      else await coordinatorFetch(config.serverUrl,path+'/fail',config.deviceToken,'POST',{reason:`Allowlisted check ${check.identifier} ${result.status}: ${result.failure_summary||result.output_summary}`});
      console.log(JSON.stringify({task_id:taskId,validation_result_id:saved.id,status:result.status},null,2));
      if(result.status!=='PASSED')process.exitCode=1;return;
    }
    throw new Error('Unsupported task action');
  }
  if(command==='clone'){
    if(!config.deviceToken)throw new Error('Enroll the device first');
    const [destination,confirmation]=rest;
    if(!destination||confirmation!=='--confirm')throw new Error('Usage: clone <destination> --confirm');
    const project=await coordinatorFetch<Project>(config.serverUrl,'/api/v1/agents/project',config.deviceToken);
    await cloneApproved(project.repository_url,destination,project.repository_url,true,line=>console.error(line));
    console.log('Clone completed. Register the workspace with add-workspace.');return;
  }
  if(command==='git'){
    const [workspaceId,operation,value,flag]=rest;
    const workspace=config.workspaces.find(w=>w.id===workspaceId);
    if(!workspace)throw new Error('Unknown registered workspace');
    if(operation==='status'){console.log(JSON.stringify(await gitRepository(workspace.path),null,2));return;}
    if(['branch','changed-files','commits','upstream','divergence','remote'].includes(operation)){
      console.log(await gitRead(workspace.path,operation as 'branch'|'changed-files'|'commits'|'upstream'|'divergence'|'remote'));return;
    }
    if(!['branches','fetch','create-branch','checkout','push'].includes(operation))throw new Error('Unsupported Git operation');
    const confirmed=operation==='branches'||value==='--confirm'||flag==='--confirm';
    console.log(await git(workspace.path,operation as 'branches'|'fetch'|'create-branch'|'checkout'|'push',value==='--confirm'?undefined:value,confirmed));return;
  }
  if(command==='allow-validation'){
    const [workspaceId,identifier,kind,scriptName]=rest;
    if(!config.workspaces.some(w=>w.id===workspaceId))throw new Error('Unknown registered workspace');
    if(!identifier||!/^[A-Za-z0-9_-]{1,100}$/.test(identifier)||!['npm_script','git_diff'].includes(kind))throw new Error('Usage: allow-validation <workspace-id> <check-id> <npm_script|git_diff> [script-name]');
    if(kind==='npm_script'&&(!scriptName||!/^[A-Za-z0-9_-]+$/.test(scriptName)))throw new Error('Script name required');
    if(config.validationChecks?.some(x=>x.identifier===identifier))throw new Error('Validation identifier already allowed');
    config.validationChecks??=[];config.validationChecks.push({workspaceId,identifier,commandKind:kind as 'npm_script'|'git_diff',scriptName:kind==='npm_script'?scriptName:undefined});
    await saveConfig(config);console.log('Local validation allowlist updated');return;
  }
  if(command==='validate'){
    const [identifier,taskOrFlag,flag]=rest;
    if(!config.deviceToken||!config.deviceId)throw new Error('Enroll device first');
    const checks=await coordinatorFetch<ServerCheck[]>(config.serverUrl,'/api/v1/agents/validation-checks',config.deviceToken);
    const check=checks.find(x=>x.identifier===identifier);
    if(!check)throw new Error('Unknown coordinator check identifier');
    const result=await runValidation(config,check,taskOrFlag==='--confirm'||flag==='--confirm');
    if(taskOrFlag && taskOrFlag!=='--confirm')result.task_id=taskOrFlag;
    await coordinatorFetch(config.serverUrl,'/api/v1/agents/validation-results',config.deviceToken,'POST',result);
    console.log(JSON.stringify({status:result.status,output_summary:result.output_summary,failure_summary:result.failure_summary},null,2));
    if(result.status!=='PASSED'){
      console.error(`Validation ${result.status}: ${check.identifier}`);
      process.exitCode=result.status==='TIMED_OUT'?124:1;
    }
    return;
  }
  if(command==='merge-check'){
    const [workspaceId,target]=rest;const workspace=config.workspaces.find(x=>x.id===workspaceId);
    if(!workspace||!config.deviceToken)throw new Error('Registered workspace and enrolled device required');
    const project=await coordinatorFetch<Project & {default_branch:string}>(config.serverUrl,'/api/v1/agents/project',config.deviceToken);
    if(target!==project.default_branch)throw new Error('Target must match project default branch');
    const branch=(await gitRead(workspace.path,'branch')).trim();
    const result=await mergeCheck(workspace.path,target);
    await coordinatorFetch(config.serverUrl,'/api/v1/agents/merge-check',config.deviceToken,'POST',{workspace_id:workspaceId,branch,target_branch:target,...result});
    console.log(JSON.stringify(result));return;
  }
  if(command==='submit-review'){
    const [workspaceId,taskId]=rest;const workspace=config.workspaces.find(x=>x.id===workspaceId);
    if(!workspace||!taskId||!config.deviceToken||!config.deviceId)throw new Error('Registered workspace, task ID, and enrollment required');
    const project=await coordinatorFetch<Project & {default_branch:string}>(config.serverUrl,'/api/v1/agents/project',config.deviceToken);
    await inspectWorkspace(workspace.path,project.repository_url,config.projectId);
    const report=await collectGitReport(workspace.path,config.deviceId);
    if(!report.clean)throw new Error('Commit or protect uncommitted changes before review');
    await coordinatorFetch(config.serverUrl,'/api/v1/agents/git-report',config.deviceToken,'POST',report);
    const snapshot=await reviewSnapshot(workspace.path,project.default_branch);
    if(!snapshot.changed_files.length)throw new Error('No committed changes to review');
    const review=await coordinatorFetch<{id:string}>(config.serverUrl,'/api/v1/agents/reviews/submit',config.deviceToken,'POST',{task_id:taskId,workspace_id:workspaceId,...snapshot});
    console.log(`Review submitted: ${review.id}`);return;
  }
  if(command==='integrate-review'){
    const [workspaceId,authorizationId,flag]=rest;const workspace=config.workspaces.find(x=>x.id===workspaceId);
    if(!workspace||!authorizationId||!config.deviceToken||flag!=='--confirm')throw new Error('Usage: integrate-review <workspace-id> <authorization-id> --confirm');
    const project=await coordinatorFetch<Project & {default_branch:string}>(config.serverUrl,'/api/v1/agents/project',config.deviceToken);
    await inspectWorkspace(workspace.path,project.repository_url,config.projectId);
    const approved=await coordinatorFetch<{id:string;branch:string;head_sha:string;target_branch:string}>(config.serverUrl,`/api/v1/agents/integration-authorizations/${authorizationId}`,config.deviceToken);
    if(approved.target_branch!==project.default_branch)throw new Error('Target branch changed');
    const outcome=await integrateApproved(workspace.path,approved.branch,approved.target_branch,approved.head_sha,true);
    const record=await coordinatorFetch<{id:string}>(config.serverUrl,`/api/v1/agents/integration-authorizations/${authorizationId}/complete`,config.deviceToken,'POST',outcome);
    console.log(`Integration recorded: ${record.id} ${outcome.target_after_sha}`);return;
  }
  if(command==='report-metadata'){
    const workspace=config.workspaces.find(x=>x.id===rest[0]);
    if(!workspace||!config.deviceToken)throw new Error('Registered workspace and enrolled device required');
    const project=await coordinatorFetch<Project>(config.serverUrl,'/api/v1/agents/project',config.deviceToken);
    await inspectWorkspace(workspace.path,project.repository_url,config.projectId);
    const branch=(await gitRead(workspace.path,'branch')).trim();
    try{
      const manifest=JSON.parse(await readFile(join(workspace.path,'package.json'),'utf8')) as {dependencies?:Record<string,string>;devDependencies?:Record<string,string>};
      const dependencies={...manifest.dependencies,...manifest.devDependencies};
      await coordinatorFetch(config.serverUrl,'/api/v1/agents/dependency-manifest',config.deviceToken,'POST',{workspace_id:workspace.id,branch,path:'package.json',dependencies});
    }catch(e){if((e as NodeJS.ErrnoException).code!=='ENOENT')throw e;}
    try{
      const document=JSON.parse(await readFile(join(workspace.path,'openapi.json'),'utf8')) as {paths?:Record<string,Record<string,{requestBody?:{content?:Record<string,{schema?:object}>};responses?:Record<string,{content?:Record<string,{schema?:object}>}>;security?:unknown[] }>>};
      const endpoints=[] as object[];
      for(const [path,methods] of Object.entries(document.paths||{}))for(const [method,operation] of Object.entries(methods)){
        if(!['get','post','put','patch','delete'].includes(method))continue;
        const summarize=(schema:unknown)=>{const value=schema as {required?:string[];properties?:Record<string,{type?:string}>}|undefined;return {required:value?.required?.slice(0,100)||[],properties:Object.fromEntries(Object.entries(value?.properties||{}).slice(0,100).map(([name,field])=>[name,field.type?{type:field.type}:{}]))};};
        const request_schema=summarize(operation.requestBody?.content?.['application/json']?.schema);
        const response_schema=summarize(operation.responses?.['200']?.content?.['application/json']?.schema||operation.responses?.['201']?.content?.['application/json']?.schema);
        endpoints.push({path,method:method.toUpperCase(),request_schema,response_schema,authentication_required:Array.isArray(operation.security)?operation.security.length>0:null,status_codes:Object.keys(operation.responses||{}).filter(x=>/^\d+$/.test(x)).map(Number)});
      }
      await coordinatorFetch(config.serverUrl,'/api/v1/agents/implementation-inventory',config.deviceToken,'POST',{workspace_id:workspace.id,endpoints});
    }catch(e){if((e as NodeJS.ErrnoException).code!=='ENOENT')throw e;}
    console.log('Available metadata reported');return;
  }
  if(command==='start'){await startAgent();return;}
  throw new Error('Commands: configure, enroll-code, enroll, add-workspace, clone, git, allow-validation, validate, tasks, task accept|reject|start|progress|fail|run|submit|artifacts|download|upload, start, stop, status');
}
