import { stat,lstat,realpath,readdir } from 'node:fs/promises';
import { resolve,dirname,basename } from 'node:path';
import { execFile,spawn } from 'node:child_process';
import { promisify } from 'node:util';
import { gitRepository } from '../git/index.ts';
import { id } from '../security/index.ts';
import type { WorkspaceConfig } from '../config/index.ts';
const exec=promisify(execFile);
export async function inspectWorkspace(path:string,approvedUrl:string,projectId:string):Promise<{workspace:WorkspaceConfig;branch:string;status:string;changedFiles:string[]}>{
  const canonical=await realpath(resolve(path));
  if(!(await stat(canonical)).isDirectory()) throw new Error('Workspace must be a directory');
  const repo=await gitRepository(canonical);
  if(!repo.remote||repo.remote!==approvedUrl) throw new Error('Repository remote does not match the approved project URL');
  const root=(await exec('git',['rev-parse','--show-toplevel'],{cwd:canonical,shell:false,timeout:5000})).stdout.trim();
  if(await realpath(root)!==canonical) throw new Error('Register the repository root, not a subdirectory');
  return {workspace:{id:id(),path:canonical,projectId},branch:repo.branch,status:'READY',changedFiles:repo.status.map(x=>x.path)};
}
export async function cloneApproved(url:string,destination:string,approvedUrl:string,confirmed=false,onProgress:(line:string)=>void=()=>{}):Promise<void>{
  if(!confirmed) throw new Error('Explicit confirmation required');
  if(url!==approvedUrl||!url.startsWith('https://')||new URL(url).username||new URL(url).password) throw new Error('Repository URL is not approved HTTPS URL');
  const target=resolve(destination);
  try{if((await lstat(target)).isSymbolicLink())throw new Error('Destination symlinks are not allowed');}catch(e){if((e as NodeJS.ErrnoException).code!=='ENOENT')throw e;}
  try{const entries=await readdir(target);if(entries.length) throw new Error('Destination is not empty');}catch(e){if((e as NodeJS.ErrnoException).code!=='ENOENT')throw e;}
  await new Promise<void>((resolveClone,rejectClone)=>{
    const child=spawn('git',['clone','--progress','--',url,target],{cwd:dirname(target),shell:false,env:{...process.env,GIT_TERMINAL_PROMPT:'0'}});
    let errors='';const timeout=setTimeout(()=>child.kill(),300000);
    child.stderr.on('data',(bytes:Buffer)=>{const lines=bytes.toString().split(/[\r\n]+/).filter(Boolean);for(const line of lines){const safe=line.replace(/https?:\/\/[^\s@]+@/g,'https://[REDACTED]@');onProgress(safe.slice(0,300));errors=(errors+'\n'+safe).slice(-2000);}});
    child.on('error',error=>{clearTimeout(timeout);rejectClone(error);});
    child.on('close',code=>{clearTimeout(timeout);if(code===0)resolveClone();else rejectClone(new Error(`Git clone failed (${code}): ${errors}`));});
  });
}
