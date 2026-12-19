import { readFile,writeFile,rename,mkdir,chmod } from 'node:fs/promises';
import { dirname } from 'node:path';
import type { EventEnvelope } from '../events/index.ts';

export class EventQueue {
  private items:EventEnvelope[]=[];
  private file:string;private max:number;private retentionMs:number;
  constructor(file:string,max=1000,retentionMs=7*24*3600*1000){this.file=file;this.max=max;this.retentionMs=retentionMs;}
  async load(){try{this.items=JSON.parse(await readFile(this.file,'utf8')) as EventEnvelope[];}catch{this.items=[];}this.prune();}
  private prune(){const cutoff=Date.now()-this.retentionMs;this.items=this.items.filter(e=>Date.parse(e.timestamp)>=cutoff).slice(-this.max);}
  async persist(){await mkdir(dirname(this.file),{recursive:true,mode:0o700});const temp=this.file+'.tmp-'+process.pid;await writeFile(temp,JSON.stringify(this.items),{mode:0o600});await rename(temp,this.file);if(process.platform!=='win32') await chmod(this.file,0o600);}
  async add(event:EventEnvelope){if(!this.items.some(x=>x.event_id===event.event_id)){this.items.push(event);this.prune();await this.persist();}}
  async ack(id:string){this.items=this.items.filter(e=>e.event_id!==id);await this.persist();}
  all(){return [...this.items];}
  get size(){return this.items.length;}
}
