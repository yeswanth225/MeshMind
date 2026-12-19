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

export async function loadConfig():Promise<AgentConfig> {
  const value = JSON.parse(await readFile(configPath,'utf8')) as AgentConfig;
  const url = new URL(value.serverUrl);
  if (!['http:','https:'].includes(url.protocol) || url.username || url.password || !value.projectId || !value.deviceName || !Array.isArray(value.workspaces)) throw new Error('Invalid agent configuration');
  if (url.protocol === 'http:' && !['localhost','127.0.0.1','::1'].includes(url.hostname) && process.env.MESHMIND_ALLOW_INSECURE_LAN !== '1') throw new Error('Use HTTPS for LAN connections or explicitly set MESHMIND_ALLOW_INSECURE_LAN=1 for a trusted test network');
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
