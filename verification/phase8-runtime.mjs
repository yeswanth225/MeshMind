import {mkdtemp,writeFile,readFile,appendFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {spawn,execFileSync} from 'node:child_process';
import {createServer} from 'node:net';
import {randomUUID,randomBytes} from 'node:crypto';

const root=await mkdtemp(join(resolve('.runtime'),'meshmind-phase8-'));
const coordinator=resolve('apps/coordinator'),agent=resolve('apps/agent'),web=resolve('apps/web');
const external=process.env.MESHMIND_EXTERNAL_HOST==='1';
const apiPort=external?8000:await port(),webPort=external?5173:await port(),base=`http://127.0.0.1:${apiPort}`;
const env={...process.env,DATABASE_URL:'sqlite:///'+join(root,'coordinator.db').replaceAll('\\','/'),JWT_SECRET:randomBytes(48).toString('hex'),CORS_ORIGINS:`http://127.0.0.1:${webPort}`};
const children=[];const results=[];
async function port(){const server=createServer();return new Promise((ok,fail)=>{server.listen(0,'127.0.0.1',()=>{const address=server.address();server.close(()=>ok(address.port));});server.on('error',fail);});}
function launch(executable,args,cwd,extra={}){const p=spawn(executable,args,{cwd,env:{...env,...extra},stdio:['ignore','pipe','pipe'],windowsHide:true});const log=join(root,executable==='python'?'coordinator.log':cwd===web?'web.log':'agent.log');p.stdout.on('data',x=>{void appendFile(log,x)});p.stderr.on('data',x=>{void appendFile(log,x)});p.on('error',e=>console.error('PROCESS_ERROR '+e.message));children.push(p);return p;}
async function waitFor(probe,timeout=40000){const start=Date.now();while(Date.now()-start<timeout){try{const value=await probe();if(value)return value;}catch{}await new Promise(r=>setTimeout(r,300));}throw new Error('Timed out waiting for condition');}
async function call(path,method='GET',token,body){const r=await fetch(base+'/api/v1'+path,{method,headers:{'Content-Type':'application/json',...(token?{Authorization:`Bearer ${token}`}:{})},body:body===undefined?undefined:JSON.stringify(body)});const data=await r.json().catch(()=>({}));return {status:r.status,data};}
async function api(path,method='GET',token,body){const r=await call(path,method,token,body);if(r.status>=400)throw new Error(`${path} ${r.status} ${JSON.stringify(r.data)}`);return r.data;}
function git(path,...args){return execFileSync('git',['-C',path,...args],{stdio:'pipe'}).toString().trim();}
async function cli(config,...args){return new Promise(done=>{const p=spawn(process.execPath,['--experimental-strip-types','src/cli.ts',...args],{cwd:agent,env:{...env,MESHMIND_AGENT_CONFIG:config},stdio:['ignore','pipe','pipe'],windowsHide:true});let output='';p.stdout.on('data',x=>output+=x);p.stderr.on('data',x=>output+=x);p.on('close',code=>done({code,output:output.slice(-1600)}));});}
function check(name,passed,detail={}){const row={name,status:passed?'PASS':'FAIL',detail};results.push(row);console.log('RESULT '+JSON.stringify(row));if(!passed)throw new Error(`${name} failed`);}
try{
  if(!external){
    execFileSync('python',['-m','alembic','upgrade','head'],{cwd:coordinator,env,stdio:'pipe'});
    launch('python',['-m','uvicorn','app.main:app','--host','127.0.0.1','--port',String(apiPort)],coordinator);
    launch(process.execPath,[resolve('node_modules/vite/bin/vite.js'),'--host','127.0.0.1','--port',String(webPort)],web,{VITE_API_BASE_URL:base});
  }
  await waitFor(async()=>{const r=await fetch(base+'/api/health');return r.ok;});
  await waitFor(async()=>{const r=await fetch(`http://127.0.0.1:${webPort}`);return r.ok;});
  check('Services',true,{apiPort,webPort});
  const password='test-'+randomUUID()+'-long-password';
  const hostEmail='phase8-host-'+randomUUID()+'@example.com',devEmail='phase8-dev-'+randomUUID()+'@example.com';
  async function account(email){await api('/auth/register','POST',undefined,{email,password});const token=(await api('/auth/login','POST',undefined,{email,password})).access_token;return {token,id:(await api('/auth/me','GET',token)).id};}
  const host=await account(hostEmail),dev=await account(devEmail);
  const repoUrl='https://github.com/meshmind/disposable-phase8';
  const project=(await api('/projects','POST',host.token,{name:'Phase 8 disposable demonstration',repository_url:repoUrl})).id;
  await api(`/projects/${project}/members`,'POST',host.token,{email:devEmail,role:'DEVELOPER'});
  const branch='feature/task-review-demo';
  const task=(await api(`/projects/${project}/tasks`,'POST',host.token,{title:'Improve demo function',branch_name:branch,allowed_files:['demo.js']})).id;
  await api(`/tasks/${task}/assign`,'POST',host.token,{user_id:dev.id});
  const repo=join(root,'developer-repo'),config=join(root,'developer-agent.json'),workspaceId=randomUUID();
  execFileSync('git',['init','-q',repo]);git(repo,'config','user.email','test@example.com');git(repo,'config','user.name','Disposable Developer');
  await writeFile(join(repo,'demo.js'),'export const value = 1;\n');
  await writeFile(join(repo,'package.json'),JSON.stringify({name:'phase8-demo',version:'1.0.0',scripts:{test:'node -e "process.stdout.write(\'PASS\')"'}}));
  git(repo,'add','.');git(repo,'commit','-qm','Base');git(repo,'branch','-M','main');git(repo,'remote','add','origin',repoUrl);
  git(repo,'switch','-qc',branch);await writeFile(join(repo,'demo.js'),'export const value = 2;\n');git(repo,'add','.');git(repo,'commit','-qm','Update demo value');
  await writeFile(config,JSON.stringify({serverUrl:base,projectId:project,deviceName:'Disposable developer',workspaces:[{id:workspaceId,path:repo,projectId:project}],ignorePatterns:[],validationChecks:[{identifier:'unit',workspaceId,commandKind:'npm_script',scriptName:'test'}]}));
  launch(process.execPath,['--experimental-strip-types','src/cli.ts','start'],agent,{MESHMIND_AGENT_CONFIG:config,MESHMIND_USER_TOKEN:dev.token});
  const devices=await waitFor(async()=>{const d=await api(`/devices?project_id=${project}`,'GET',host.token);return d.length===1&&d[0].connection_status==='CONNECTED'?d:false;});
  const device=devices[0];check('Device and WebSocket',true,{status:device.connection_status,deviceId:device.id});
  await api(`/projects/${project}/validation-checks`,'POST',host.token,{identifier:'unit',check_type:'UNIT_TEST',command_kind:'npm_script',script_name:'test',workspace_id:workspaceId,device_id:device.id,timeout_seconds:15});
  const validation=await cli(config,'validate','unit',task);check('Task validation',validation.code===0,{exit:validation.code});
  const firstSubmit=await cli(config,'submit-review',workspaceId,task);
  check('Initial review submission',firstSubmit.code===0,{exit:firstSubmit.code,output:firstSubmit.output});
  const first=(await api(`/projects/${project}/reviews`,'GET',host.token))[0];
  check('Review metadata',first?.changed_files.includes('demo.js')&&first?.commits.length>0&&first?.validations.some(v=>v.status==='PASSED'),{reviewId:first?.id,files:first?.changed_files,commits:first?.commits.length,validations:first?.validations.length});
  await api(`/reviews/${first.id}/comments`,'POST',host.token,{body:'Please add a short explanation in the code.',file_path:'demo.js'});
  await api(`/reviews/${first.id}/decision`,'POST',host.token,{decision:'CHANGES_REQUESTED'});
  const feedback=await api(`/reviews/${first.id}`,'GET',dev.token);
  check('Developer sees feedback',feedback.status==='CHANGES_REQUESTED'&&feedback.comments.some(c=>c.body.includes('short explanation')),{status:feedback.status,comments:feedback.comments.length});
  await writeFile(join(repo,'demo.js'),'// Reviewed demo value\nexport const value = 2;\n');git(repo,'add','.');git(repo,'commit','-qm','Explain demo value');
  const secondSubmit=await cli(config,'submit-review',workspaceId,task);
  check('Corrected review submission',secondSubmit.code===0,{exit:secondSubmit.code,output:secondSubmit.output});
  const second=(await api(`/projects/${project}/reviews`,'GET',host.token))[0];
  await api(`/reviews/${second.id}/decision`,'POST',host.token,{decision:'APPROVED'});
  const approved=await api(`/reviews/${second.id}`,'GET',host.token);
  check('Review approval',approved.status==='APPROVED'&&approved.head_sha===git(repo,'rev-parse','HEAD'),{status:approved.status,head:approved.head_sha});
  const unauthorized=await cli(config,'integrate-review',workspaceId,randomUUID(),'--confirm');
  check('Integration requires host authorization',unauthorized.code!==0,{exit:unauthorized.code});
  const authorization=await api(`/reviews/${second.id}/authorize-integration`,'POST',host.token);
  const before=git(repo,'rev-parse','main');
  const integrated=await cli(config,'integrate-review',workspaceId,authorization.id,'--confirm');
  const after=git(repo,'rev-parse','main');
  const history=await api(`/projects/${project}/integrations`,'GET',host.token);
  check('Authorized local integration',integrated.code===0&&after===second.head_sha&&before!==after&&history.length===1&&history[0].target_after_sha===after,{exit:integrated.code,before,after,historyCount:history.length});
  const reuse=await cli(config,'integrate-review',workspaceId,authorization.id,'--confirm');
  check('Authorization cannot be reused',reuse.code!==0,{exit:reuse.code});
  console.log('DEMO '+JSON.stringify({webUrl:`http://127.0.0.1:${webPort}`,healthUrl:base+'/api/health',projectId:project,reviewId:second.id}));
  if(external)await writeFile(resolve('.runtime/phase8-demo-login.json'),JSON.stringify({email:hostEmail,password,projectId:project},null,2));
  await writeFile(join(root,'results.json'),JSON.stringify(results,null,2));
}catch(error){process.exitCode=1;console.error('RUNTIME_ERROR '+String(error?.stack||error));for(const file of ['coordinator.log','web.log','agent.log'])try{console.error(file+' '+(await readFile(join(root,file),'utf8')).slice(-1800));}catch{}}
finally{try{await writeFile(join(root,'developer-agent.json.stop'),'stop');}catch{}await new Promise(r=>setTimeout(r,1200));for(const p of children)if(p.exitCode===null)p.kill();console.log('RUNTIME_STOPPED '+root);}
