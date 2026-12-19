import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { execFileSync } from 'node:child_process';
import { gitRead, parseStatus, parseDivergence } from './git.ts';

test('read-only Git collector uses a controlled repository', async () => {
  const path = await mkdtemp(join(tmpdir(), 'meshmind-git-test-'));
  try {
    execFileSync('git', ['init', '-q', path]);
    execFileSync('git', ['-C', path, 'config', 'user.email', 'test@example.com']);
    execFileSync('git', ['-C', path, 'config', 'user.name', 'Test']);
    await writeFile(join(path, 'README.md'), 'first');
    execFileSync('git', ['-C', path, 'add', 'README.md']);
    execFileSync('git', ['-C', path, 'commit', '-qm', 'Initial']);
    await writeFile(join(path, 'README.md'), 'changed');
    assert.ok((await gitRead(path, 'branch')).trim());
    assert.deepEqual(parseStatus(await gitRead(path, 'status')), [{code:' M', path:'README.md'}]);
    assert.equal(await gitRead(path, 'changed-files'), 'README.md\0');
    assert.match(await gitRead(path, 'commits'), /Initial/);
    assert.deepEqual(parseDivergence('2\t3'), {ahead:2, behind:3});
    await assert.rejects(gitRead(path, 'reset' as never), /Unsupported Git operation/);
  } finally { await rm(path, {recursive:true, force:true}); }
});
