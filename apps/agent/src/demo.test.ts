import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,cp} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {inspectDemoImages,imageNames} from './demo/index.ts';

test('reads the ten real PNG fixtures inside a registered workspace',async()=>{
  const workspace=await mkdtemp(join(tmpdir(),'meshmind-demo-image-'));
  await cp(resolve('../../demo-dataset/images'),join(workspace,'demo-images'),{recursive:true});
  const results=await inspectDemoImages(workspace,imageNames);
  assert.equal(results.length,10);
  assert.deepEqual(results.map(x=>x.width),[9,10,11,12,13,14,15,16,17,18]);
  assert.ok(results.every(x=>x.size_bytes>24));
  await assert.rejects(()=>inspectDemoImages(workspace,['../secret.txt']));
  await assert.rejects(()=>inspectDemoImages(workspace,['image-01.png','image-01.png']));
});
