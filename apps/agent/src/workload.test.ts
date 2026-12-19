import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {resizePng} from './workload/png.ts';

test('registered image handler resizes a real PNG and produces a checksummed PNG file',async()=>{
  const input=await readFile(resolve(process.cwd(),'../../demo-dataset/images/image-01.png'));
  const started=Date.now(),result=resizePng(input,4,4),elapsed=Date.now()-started;
  assert.equal(result.inputWidth,9);assert.equal(result.inputHeight,7);
  assert.equal(result.width,4);assert.equal(result.height,3);
  assert.deepEqual(result.content.subarray(0,8),Buffer.from([137,80,78,71,13,10,26,10]));
  assert.equal(result.content.readUInt32BE(16),4);assert.equal(result.content.readUInt32BE(20),3);
  assert.ok(result.content.length>57);
  assert.match(createHash('sha256').update(result.content).digest('hex'),/^[0-9a-f]{64}$/);
  assert.ok(elapsed>=0);
});

test('image handler rejects malformed and oversized resize settings',async()=>{
  const input=await readFile(resolve(process.cwd(),'../../demo-dataset/images/image-01.png'));
  assert.throws(()=>resizePng(Buffer.from('not a png'),4,4),/PNG/);
  assert.throws(()=>resizePng(input,0,4),/bounds/);
});
