import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { gitRead,parseStatus,parseDivergence } from '../git.ts';
const exec=promisify(execFile);
export {gitRead,parseStatus,parseDivergence};
export async function mergeCheck(workspace:string,targetBranch:string):Promise<{conflicted:boolean;summary:string}> {
  if(!branchPattern.test(targetBranch))throw new Error('Invalid target branch');
  const branch=(await gitRead(workspace,'branch')).trim();
  if(branch===targetBranch)throw new Error('Target branch must differ');
  try {
    const {stdout}=await exec('git',['merge-tree','--write-tree',targetBranch,branch],{cwd:workspace,shell:false,timeout:20000,maxBuffer:100000});
    return {conflicted:false,summary:stdout.split('\n')[0].slice(0,80)};
  } catch(e){
    const error=e as Error & {code?:number;stdout?:string};
    if(error.code===1)return {conflicted:true,summary:(error.stdout||'Merge conflict').split('\n').filter(x=>x.startsWith('CONFLICT')).join('; ').slice(0,1000)};
    throw new Error('Non-destructive merge check failed');
  }
}
const branchPattern=/^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$/;
export async function git(workspace:string,operation:'branches'|'fetch'|'create-branch'|'checkout'|'push',value?:string,confirmed=false):Promise<string>{
  if(['fetch','create-branch','checkout','push'].includes(operation)&&!confirmed) throw new Error('Explicit confirmation required');
  if(value&&!branchPattern.test(value)) throw new Error('Invalid branch name');
  if(operation==='checkout'){
    const status=parseStatus(await gitRead(workspace,'status'));
    if(status.length) throw new Error('Checkout refused: working tree has changes');
  }
  const args=operation==='branches'?['branch','--list']:operation==='fetch'?['fetch','--no-tags','origin']:operation==='create-branch'?['branch',value!]:operation==='checkout'?['switch',value!]:['push','origin',value!];
  const {stdout}=await exec('git',args,{cwd:workspace,shell:false,timeout:120000,maxBuffer:1024*1024,env:{...process.env,GIT_TERMINAL_PROMPT:'0'}});
  return stdout;
}
export async function gitRepository(workspace:string):Promise<{branch:string;status:{code:string;path:string}[];remote:string|null}>{
  const branch=(await gitRead(workspace,'branch')).trim();
  const status=parseStatus(await gitRead(workspace,'status'));
  let remote:string|null=null;
  try{const {stdout}=await exec('git',['remote','get-url','origin'],{cwd:workspace,shell:false,timeout:5000});remote=stdout.trim();}catch{}
  return {branch,status,remote};
}

export async function collectGitReport(workspace:string,deviceId:string){
  const repo=await gitRepository(workspace);
  let upstream:string|null=null,ahead=0,behind=0;
  try{upstream=(await gitRead(workspace,'upstream')).trim();({ahead,behind}=parseDivergence(await gitRead(workspace,'divergence')));}catch{}
  const fields=(await gitRead(workspace,'commits')).split('\0').map(x=>x.trim());
  const commits=[] as {sha:string;subject:string;author:string;committed_at:string}[];
  for(let i=0;i+3<fields.length;i+=4){
    if(!/^[0-9a-f]{40}$/.test(fields[i]))continue;
    commits.push({sha:fields[i],subject:fields[i+1].slice(0,300),author:fields[i+2].slice(0,200),committed_at:fields[i+3]});
  }
  return {device_id:deviceId,branch:repo.branch,remote:repo.remote,upstream,ahead,behind,changed_files:repo.status.map(x=>x.path).slice(0,500),commits:commits.slice(0,10),clean:repo.status.length===0,collected_at:new Date().toISOString()};
}

export async function reviewSnapshot(workspace:string,targetBranch:string){
  if(!branchPattern.test(targetBranch))throw new Error('Invalid target branch');
  const branch=(await gitRead(workspace,'branch')).trim();
  if(branch===targetBranch)throw new Error('Review branch must differ from target');
  const head_sha=(await exec('git',['rev-parse','HEAD'],{cwd:workspace,shell:false,timeout:5000})).stdout.trim();
  const base=(await exec('git',['merge-base',targetBranch,branch],{cwd:workspace,shell:false,timeout:5000})).stdout.trim();
  const changed_files=(await exec('git',['diff','--name-only','-z',`${base}..${head_sha}`],{cwd:workspace,shell:false,timeout:10000,maxBuffer:100000})).stdout.split('\0').filter(Boolean).slice(0,500);
  const raw=(await exec('git',['log','--format=%H%x00%s%x00%an%x00%aI%x00',`${base}..${head_sha}`],{cwd:workspace,shell:false,timeout:10000,maxBuffer:100000})).stdout.split('\0');
  const commits=[] as {sha:string;subject:string;author:string;committed_at:string}[];
  for(let i=0;i+3<raw.length;i+=4)if(/^[0-9a-f]{40}$/.test(raw[i].trim()))commits.push({sha:raw[i].trim(),subject:raw[i+1].slice(0,300),author:raw[i+2].slice(0,200),committed_at:raw[i+3].trim()});
  return {branch,head_sha,changed_files,commits:commits.slice(0,30)};
}

export async function integrateApproved(workspace:string,branch:string,targetBranch:string,approvedHead:string,confirmed=false){
  if(!confirmed)throw new Error('Local confirmation required');
  if(!branchPattern.test(branch)||!branchPattern.test(targetBranch)||!/^[0-9a-f]{40}$/.test(approvedHead))throw new Error('Invalid integration parameters');
  const status=parseStatus(await gitRead(workspace,'status'));
  if(status.length)throw new Error('Integration refused: uncommitted changes');
  const read=(ref:string)=>exec('git',['rev-parse',ref],{cwd:workspace,shell:false,timeout:5000});
  const source_sha=(await read(branch)).stdout.trim();
  if(source_sha!==approvedHead)throw new Error('Branch head changed after authorization');
  const target_before_sha=(await read(targetBranch)).stdout.trim();
  const base=(await exec('git',['merge-base',targetBranch,branch],{cwd:workspace,shell:false,timeout:5000})).stdout.trim();
  if(base!==target_before_sha)throw new Error('Integration is not fast-forward; review a new head');
  await exec('git',['switch',targetBranch],{cwd:workspace,shell:false,timeout:10000});
  await exec('git',['merge','--ff-only',branch],{cwd:workspace,shell:false,timeout:20000,env:{...process.env,GIT_TERMINAL_PROMPT:'0'}});
  const target_after_sha=(await read(targetBranch)).stdout.trim();
  if(target_after_sha!==source_sha)throw new Error('Integrated head differs from approved head');
  return {source_sha,target_before_sha,target_after_sha};
}
