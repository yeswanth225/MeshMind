import { mkdir, readFile, writeFile, rename, chmod, stat } from 'node:fs/promises';
import { homedir } from 'node:os';
import { join, dirname } from 'node:path';

export type WorkspaceConfig = { id:string; path:string; projectId:string };
export type LocalValidationCheck = { identifier:string; workspaceId:string; commandKind:'npm_script'|'git_diff'; scriptName?:string };
export type AgentConfig = { serverUrl:string; projectId:string; deviceName:string; deviceId?:string; deviceToken?:string; userId?:string; workspaces:WorkspaceConfig[]; ignorePatterns:string[]; validationChecks?:LocalValidationCheck[]; demoDelayMs?:number; workloadConcurrency?:number };
export const configPath = process.env.MESHMIND_AGENT_CONFIG || join(homedir(),'.meshmind','agent.json');
export const statusPath = configPath+'.status';
export const stopPath = configPath+'.stop';
export const queuePath = configPath+'.queue';

export function validateCoordinatorUrl(value:string,allowInsecureLan=process.env.MESHMIND_ALLOW_INSECURE_LAN==='1'):URL{
  let url:URL;
  try{url=new URL(value);}catch{throw new Error('Coordinator URL must be a complete http:// or https:// URL');}
  if(!['http:','https:'].includes(url.protocol)||url.username||url.password||url.search||url.hash||url.pathname!=='/')throw new Error('Coordinator URL must contain only scheme, host, and optional port; credentials and paths are not allowed');
  const local=['localhost','127.0.0.1','::1'].includes(url.hostname.toLowerCase());
  if(url.protocol==='http:'&&!local&&!allowInsecureLan)throw new Error('HTTP on a LAN sends credentials without transport encryption. Use HTTPS or explicitly enable trusted-LAN HTTP with MESHMIND_ALLOW_INSECURE_LAN=1');
  return url;
}

export async function loadConfig():Promise<AgentConfig> {
  const value = JSON.parse(await readFile(configPath,'utf8')) as AgentConfig;
  validateCoordinatorUrl(value.serverUrl);
  if (!value.projectId || !value.deviceName || !Array.isArray(value.workspaces)) throw new Error('Invalid agent configuration');
  return value;
}
export async function saveConfig(value:AgentConfig):Promise<void> {
  await mkdir(dirname(configPath),{recursive:true,mode:0o700});
  const temp=configPath+'.tmp-'+process.pid;
  await writeFile(temp,JSON.stringify(value,null,2),{mode:0o600});
  await rename(temp,configPath);
  if(process.platform!=='win32') await chmod(configPath,0o600);
}
export async function saveStatus(value:object):Promise<void> {await writeFile(statusPath,JSON.stringify(value,null,2),{mode:0o600});}
export async function readStatus():Promise<object> {try{return JSON.parse(await readFile(statusPath,'utf8'));}catch{return {state:'Stopped'};}}
