import { createHash, randomUUID } from 'node:crypto';
export function id():string{return randomUUID();}
export function hash(value:string):string{return createHash('sha256').update(value).digest('hex');}
export function safePath(path:string):boolean {return !!path&&!path.includes('\0')&&!path.split(/[\\/]/).includes('..');}
