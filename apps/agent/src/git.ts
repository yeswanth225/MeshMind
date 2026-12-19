import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { resolve } from 'node:path';

const run = promisify(execFile);
export type GitOperation = 'branch' | 'status' | 'changed-files' | 'commits' | 'upstream' | 'divergence' | 'remote';

const commands: Record<GitOperation, string[]> = {
  branch: ['symbolic-ref', '--quiet', '--short', 'HEAD'],
  status: ['status', '--porcelain=v1', '-z'],
  'changed-files': ['diff', '--name-only', '-z', 'HEAD'],
  commits: ['log', '-10', '--format=%H%x00%s%x00%an%x00%cI%x00'],
  upstream: ['rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{upstream}'],
  divergence: ['rev-list', '--left-right', '--count', 'HEAD...@{upstream}'],
  remote: ['remote'],
};

/** Read-only Git operations; no shell or coordinator-supplied arguments. */
export async function gitRead(workspace: string, operation: GitOperation): Promise<string> {
  if (!(operation in commands)) throw new Error('Unsupported Git operation');
  const cwd = resolve(workspace);
  const { stdout } = await run('git', ['-c', 'core.quotepath=false', ...commands[operation]], {
    cwd, shell: false, timeout: 5000, maxBuffer: 1024 * 1024, encoding: 'utf8', env: { ...process.env, GIT_CONFIG_NOSYSTEM: '1', GIT_OPTIONAL_LOCKS: '0' },
  });
  return stdout;
}

export function parseStatus(porcelain: string): { code: string; path: string }[] {
  const parts = porcelain.split('\0').filter(Boolean);
  const result: { code: string; path: string }[] = [];
  for (let i = 0; i < parts.length; i++) {
    const entry = parts[i];
    if (entry.length < 4) continue;
    result.push({ code: entry.slice(0, 2), path: entry.slice(3) });
    if (entry[0] === 'R' || entry[0] === 'C' || entry[1] === 'R' || entry[1] === 'C') i++;
  }
  return result;
}

export function parseDivergence(value: string): { ahead: number; behind: number } {
  const [ahead, behind] = value.trim().split(/\s+/).map(Number);
  if (!Number.isInteger(ahead) || !Number.isInteger(behind)) throw new Error('Invalid Git divergence');
  return { ahead, behind };
}
