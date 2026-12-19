import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp,writeFile,readFile,rm,mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { execFileSync } from 'node:child_process';
import { EventQueue } from './queue/index.ts';
import { makeEvent,validateEvent } from './events/index.ts';
import { inspectWorkspace,cloneApproved } from './workspace/index.ts';
import { shouldIgnore,watchWorkspace,type FileChange } from './watcher/index.ts';

test('workspace restrictions and repository detection',async()=>{
  const root=await mkdtemp(join(tmpdir(),'meshmind-workspace-'));
  try{
    await assert.rejects(inspectWorkspace(root,'https://github.com/acme/repo','project'),/git|repository/i);
    execFileSync('git',['init','-q',root]);
    execFileSync('git',['-C',root,'config','user.email','test@example.com']);
    execFileSync('git',['-C',root,'config','user.name','Test']);
    await writeFile(join(root,'README.md'),'hello');execFileSync('git',['-C',root,'add','README.md']);execFileSync('git',['-C',root,'commit','-qm','Initial']);
    execFileSync('git',['-C',root,'remote','add','origin','https://github.com/acme/repo']);
    const info=await inspectWorkspace(root,'https://github.com/acme/repo','project');
    assert.equal(info.status,'READY');assert.ok(info.branch);
    await assert.rejects(inspectWorkspace(root,'https://github.com/other/repo','project'),/approved/);
    assert.equal(shouldIgnore(root,join(root,'node_modules','x.js')),true);
    assert.equal(shouldIgnore(root,join(root,'src','good.ts')),false);
  }finally{await rm(root,{recursive:true,force:true});}
});

test('persistent queue keeps identifiers and acknowledges once',async()=>{
  const root=await mkdtemp(join(tmpdir(),'meshmind-queue-'));
  try{
    const file=join(root,'queue.json');const queue=new EventQueue(file,2);await queue.load();
    const who={projectId:'11111111-1111-4111-8111-111111111111',deviceId:'22222222-2222-4222-8222-222222222222',userId:'33333333-3333-4333-8333-333333333333'};
    const first=makeEvent('device.heartbeat',who);
    await queue.add(first);await queue.add(first);assert.equal(queue.size,1);
    const restored=new EventQueue(file,2);await restored.load();assert.equal(restored.all()[0].event_id,first.event_id);
    await restored.ack(first.event_id);assert.equal(restored.size,0);
    assert.throws(()=>validateEvent({...first,metadata:{content:'source file'}}),/Sensitive/);
  }finally{await rm(root,{recursive:true,force:true});}
});

test('clone refuses an occupied destination before running Git',async()=>{
  const root=await mkdtemp(join(tmpdir(),'meshmind-clone-'));
  try{
    await writeFile(join(root,'existing.txt'),'keep me');
    const url='https://github.com/acme/repo';
    await assert.rejects(cloneApproved(url,root,url,true),/not empty/);
    assert.equal(await readFile(join(root,'existing.txt'),'utf8'),'keep me');
    await assert.rejects(cloneApproved(url,join(root,'new'),url,false),/confirmation/);
    await assert.rejects(cloneApproved('https://other.example/repo',join(root,'new'),url,true),/approved/);
  }finally{await rm(root,{recursive:true,force:true});}
});

test('watcher reports real changes, debounces, and ignores generated directories',async()=>{
  const root=await mkdtemp(join(tmpdir(),'meshmind-watch-'));
  const events:FileChange[]=[];
  const watcher=watchWorkspace(root,e=>events.push(e),[],100);
  try{
    await new Promise<void>(resolve=>watcher.on('ready',()=>resolve()));
    await writeFile(join(root,'file.txt'),'one');
    await new Promise(r=>setTimeout(r,400));
    await writeFile(join(root,'file.txt'),'two');await writeFile(join(root,'file.txt'),'three');
    await mkdir(join(root,'node_modules'));await writeFile(join(root,'node_modules','ignored.js'),'x');
    await new Promise(r=>setTimeout(r,500));
    assert.ok(events.some(e=>e.path==='file.txt'&&e.change_type==='created'));
    assert.ok(events.some(e=>e.path==='file.txt'&&e.change_type==='modified'));
    assert.ok(!events.some(e=>e.path.includes('node_modules')));
  }finally{await watcher.close();await rm(root,{recursive:true,force:true});}
});
