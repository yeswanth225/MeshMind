import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn,execFileSync} from 'node:child_process';
import {mkdtemp,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';

test('CLI exit codes follow persisted pass, fail, timeout and allowlist rejection', {timeout:40000},async()=>{
  const root=await mkdtemp(join(tmpdir(),'meshmind-cli-exit-'));
  const url='https://github.com/acme/cli-exit-test';const received:string[]=[];
  const server=createServer(async(req,res)=>{
    res.setHeader('Content-Type','application/json');
    if(req.url==='/api/v1/agents/project'){res.end(JSON.stringify({repository_url:url}));return;}
    if(req.url==='/api/v1/agents/validation-checks'){
      res.end(JSON.stringify(['pass','fail','slow'].map(identifier=>({id:identifier,identifier,check_type:'UNIT_TEST',command_kind:'npm_script',script_name:identifier,workspace_id:'w',device_id:'d',timeout_seconds:identifier==='slow'?1:10,requires_approval:false}))));return;
    }
    if(req.url==='/api/v1/agents/validation-results'){
      let body='';for await(const chunk of req)body+=chunk;received.push(JSON.parse(body).status);res.statusCode=201;res.end('{}');return;
    }
    res.statusCode=404;res.end('{}');
  });
  try{
    execFileSync('git',['init','-q',root]);execFileSync('git',['-C',root,'remote','add','origin',url]);
    await writeFile(join(root,'package.json'),JSON.stringify({scripts:{pass:'node -e "process.stdout.write(\'ok\')"',fail:'node -e "process.exit(2)"',slow:'node -e "setTimeout(()=>{},5000)"'}}));
    await new Promise<void>(done=>server.listen(0,'127.0.0.1',done));
    const address=server.address();assert.ok(address&&typeof address!=='string');
    const config=join(root,'agent.json');
    await writeFile(config,JSON.stringify({serverUrl:`http://127.0.0.1:${address.port}`,projectId:'p',deviceName:'D',deviceId:'d',deviceToken:'test-only',workspaces:[{id:'w',path:root,projectId:'p'}],ignorePatterns:[],validationChecks:['pass','fail','slow'].map(identifier=>({identifier,workspaceId:'w',commandKind:'npm_script',scriptName:identifier}))}));
    const run=(identifier:string)=>new Promise<{code:number|null;stdout:string;stderr:string}>(done=>{
      const child=spawn(process.execPath,['--experimental-strip-types','src/cli.ts','validate',identifier],{cwd:process.cwd(),env:{...process.env,MESHMIND_AGENT_CONFIG:config},stdio:['ignore','pipe','pipe']});
      let stdout='',stderr='';child.stdout.on('data',x=>stdout+=x);child.stderr.on('data',x=>stderr+=x);
      child.on('close',code=>done({code,stdout,stderr}));
    });
    const pass=await run('pass'),fail=await run('fail'),slow=await run('slow'),unknown=await run('unknown');
    assert.equal(pass.code,0,`pass stdout=${pass.stdout} stderr=${pass.stderr}`);assert.match(pass.stdout,/PASSED/);
    assert.equal(fail.code,1);assert.match(fail.stdout,/FAILED/);assert.match(fail.stderr,/Validation FAILED/);
    assert.equal(slow.code,124);assert.match(slow.stdout,/TIMED_OUT/);assert.match(slow.stderr,/Validation TIMED_OUT/);
    assert.equal(unknown.code,1);assert.match(unknown.stderr,/Unknown coordinator check identifier/);
    assert.deepEqual(received,['PASSED','FAILED','TIMED_OUT']);
  }finally{server.close();await rm(root,{recursive:true,force:true,maxRetries:5,retryDelay:100});}
});
