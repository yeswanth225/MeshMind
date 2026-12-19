import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp,writeFile,rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { execFileSync } from 'node:child_process';
import { mergeCheck } from './git/index.ts';
import { runValidation,type ServerCheck } from './validation/index.ts';

test('non-destructive merge-tree detects conflicting branches',async()=>{
  const dir=await mkdtemp(join(tmpdir(),'meshmind-merge-'));
  const git=(...args:string[])=>execFileSync('git',['-C',dir,...args]);
  try{
    git('init','-q');git('config','user.email','test@example.com');git('config','user.name','Test');
    await writeFile(join(dir,'a.txt'),'base\n');git('add','.');git('commit','-qm','base');git('branch','-M','main');
    git('switch','-qc','feature');await writeFile(join(dir,'a.txt'),'feature\n');git('commit','-qam','feature');
    git('switch','-q','main');await writeFile(join(dir,'a.txt'),'main\n');git('commit','-qam','main');
    git('switch','-q','feature');
    const before=git('status','--porcelain').toString();
    assert.equal((await mergeCheck(dir,'main')).conflicted,true);
    assert.equal(git('status','--porcelain').toString(),before);
  }finally{await rm(dir,{recursive:true,force:true});}
});

test('validation denies checks absent from local allowlist before execution',async()=>{
  const check:ServerCheck={id:'c',identifier:'test',check_type:'UNIT_TEST',command_kind:'npm_script',script_name:'test',workspace_id:'w',device_id:'d',timeout_seconds:5,requires_approval:false};
  await assert.rejects(runValidation({serverUrl:'http://localhost',projectId:'p',deviceName:'d',deviceId:'d',workspaces:[],ignorePatterns:[]},check),/local allowlist/);
});

test('registered and locally allowed scripts report pass, failure, and timeout',async()=>{
  const dir=await mkdtemp(join(tmpdir(),'meshmind-check-'));const originalFetch=globalThis.fetch;
  const url='https://github.com/acme/validation-test';
  try{
    execFileSync('git',['init','-q',dir]);execFileSync('git',['-C',dir,'remote','add','origin',url]);
    await writeFile(join(dir,'package.json'),JSON.stringify({scripts:{pass:'node -e "process.stdout.write(\'ok\')"',fail:'node -e "process.exit(2)"',slow:'node -e "setTimeout(()=>{},5000)"'}}));
    globalThis.fetch=async()=>new Response(JSON.stringify({repository_url:url}),{status:200,headers:{'content-type':'application/json'}});
    const config={serverUrl:'http://localhost',projectId:'p',deviceName:'d',deviceId:'d',deviceToken:'token',workspaces:[{id:'w',path:dir,projectId:'p'}],ignorePatterns:[],validationChecks:['pass','fail','slow'].map(identifier=>({identifier,workspaceId:'w',commandKind:'npm_script' as const,scriptName:identifier}))};
    const check=(identifier:string):ServerCheck=>({id:identifier,identifier,check_type:'UNIT_TEST',command_kind:'npm_script',script_name:identifier,workspace_id:'w',device_id:'d',timeout_seconds:identifier==='slow'?1:10,requires_approval:false});
    assert.equal((await runValidation(config,check('pass'))).status,'PASSED');
    assert.equal((await runValidation(config,check('fail'))).status,'FAILED');
    assert.equal((await runValidation(config,check('slow'))).status,'TIMED_OUT');
  }finally{globalThis.fetch=originalFetch;await rm(dir,{recursive:true,force:true});}
});
