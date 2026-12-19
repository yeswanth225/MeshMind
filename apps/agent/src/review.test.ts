import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {execFileSync} from 'node:child_process';
import {reviewSnapshot,integrateApproved} from './git/index.ts';

test('review snapshot and approved fast-forward integration in disposable Git repository',async()=>{
  const dir=await mkdtemp(join(tmpdir(),'meshmind-review-git-'));
  const git=(...args:string[])=>execFileSync('git',['-C',dir,...args]).toString().trim();
  try{
    git('init','-q');git('config','user.email','test@example.com');git('config','user.name','Test');
    await writeFile(join(dir,'demo.js'),'const value=1;\n');git('add','.');git('commit','-qm','Base');git('branch','-M','main');
    const before=git('rev-parse','main');git('switch','-qc','feature/review');
    await writeFile(join(dir,'demo.js'),'const value=2;\n');git('add','.');git('commit','-qm','Change value');
    const snapshot=await reviewSnapshot(dir,'main');
    assert.deepEqual(snapshot.changed_files,['demo.js']);assert.equal(snapshot.commits.length,1);
    await assert.rejects(integrateApproved(dir,'feature/review','main',snapshot.head_sha),/confirmation/);
    await assert.rejects(integrateApproved(dir,'feature/review','main','f'.repeat(40),true),/head changed/);
    const result=await integrateApproved(dir,'feature/review','main',snapshot.head_sha,true);
    assert.equal(result.target_before_sha,before);assert.equal(result.target_after_sha,snapshot.head_sha);
    assert.equal(git('rev-parse','main'),snapshot.head_sha);
  }finally{await rm(dir,{recursive:true,force:true});}
});
