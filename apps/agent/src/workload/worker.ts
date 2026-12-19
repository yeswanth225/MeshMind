import {createHash} from 'node:crypto';
import {mkdir,writeFile} from 'node:fs/promises';
import {join,dirname} from 'node:path';
import {cpus,freemem,totalmem} from 'node:os';
import {configPath,type AgentConfig} from '../config/index.ts';
import {coordinatorFetch} from '../network/index.ts';
import {resizePng} from './png.ts';

type Input={id:string;file_name:string;sha256:string;size_bytes:number};
type Assignment={id:string;workload_id:string;title:string;handler_id:string;status:'ASSIGNED'|'ACCEPTED'|'RUNNING';lease_token:string;lease_expires_at:string;attempt_count:number;sequence:number;completed_units:number;completed_input_ids:string[];options:{max_width:number;max_height:number};inputs:Input[]};
type Download=Input&{content_base64:string};
type Capacity={device_id:string;max_concurrency:number;handler_ids:string[];reported_at:string};
const handlerId='image.resize.v1';
const handlerState=join(dirname(configPath),'workloads');
function sha(data:Buffer):string{return createHash('sha256').update(data).digest('hex');}

export function localWorkerCapacity(config:AgentConfig):{slots:number;cpuCores:number;totalMemoryBytes:number;availableMemoryBytes:number}{
  const cpuCores=Math.max(1,cpus().length),totalMemoryBytes=totalmem(),availableMemoryBytes=freemem();
  const requested=Number.isInteger(config.workloadConcurrency)?Math.max(0,Math.min(4,config.workloadConcurrency!)):1;
  const slots=availableMemoryBytes<128*1024*1024?0:Math.min(requested,cpuCores,Math.max(1,Math.floor(availableMemoryBytes/(256*1024*1024))));
  return {slots,cpuCores,totalMemoryBytes,availableMemoryBytes};
}

export class WorkloadWorker{
  private stopped=false;
  private active=new Map<string,Promise<void>>();
  private loop:Promise<void>|null=null;
  private wakeWait:(()=>void)|null=null;
  private readonly config:AgentConfig;
  constructor(config:AgentConfig){this.config=config;}
  start():void{if(this.loop)return;this.loop=this.run();}
  async stop():Promise<void>{this.stopped=true;this.wakeWait?.();await this.loop;await Promise.allSettled([...this.active.values()]);}
  private wait(ms:number):Promise<void>{return new Promise(resolve=>{const timer=setTimeout(()=>{this.wakeWait=null;resolve();},ms);this.wakeWait=()=>{clearTimeout(timer);this.wakeWait=null;resolve();};});}
  private async run():Promise<void>{
    if(!this.config.deviceToken)throw new Error('Enroll the device before starting workload execution');
    let nextCapacityAt=0;
    let retryDelay=2000,lastConnectionMessage='';
    while(!this.stopped){
      let waitFor=2000;
      try{
        const capacity=localWorkerCapacity(this.config);
        if(Date.now()>=nextCapacityAt){
          const saved=await coordinatorFetch<Capacity>(this.config.serverUrl,'/api/v1/agents/workloads/capacity',this.config.deviceToken,'POST',
            {max_concurrency:capacity.slots,cpu_cores:capacity.cpuCores,total_memory_bytes:capacity.totalMemoryBytes,available_memory_bytes:capacity.availableMemoryBytes,handler_ids:[handlerId]});
          nextCapacityAt=Date.now()+30000;
          if(saved.max_concurrency===0)console.warn('Workload worker paused: available memory is below the safe minimum');
        }
        const assignments=await coordinatorFetch<Assignment[]>(this.config.serverUrl,'/api/v1/agents/workloads/assignments',this.config.deviceToken);
        for(const assignment of assignments){
          if(this.active.size>=capacity.slots)break;
          this.launch(assignment);
        }
        while(!this.stopped&&this.active.size<capacity.slots){
          const claimed=await coordinatorFetch<{assignment:Assignment|null}>(this.config.serverUrl,'/api/v1/agents/workloads/claim',this.config.deviceToken,'POST',{});
          if(!claimed.assignment)break;
          this.launch(claimed.assignment);
        }
        retryDelay=2000;lastConnectionMessage='';
      }catch(error){
        const message=(error as Error).message.replace(/Bearer\s+\S+/gi,'Bearer [REDACTED]').slice(0,300);
        if(message!==lastConnectionMessage){console.error(`Workload scheduler unavailable; will retry: ${message}`);lastConnectionMessage=message;}
        nextCapacityAt=0;waitFor=retryDelay;retryDelay=Math.min(30000,retryDelay*2);
      }
      await this.wait(waitFor);
    }
  }
  private launch(assignment:Assignment):void{
    if(this.active.has(assignment.id)||this.active.size>=4)return;
    const work=this.execute(assignment).catch(error=>console.error(`Work item ${assignment.id} stopped: ${(error as Error).message.slice(0,300)}`));
    this.active.set(assignment.id,work);
    void work.finally(()=>{if(this.active.get(assignment.id)===work)this.active.delete(assignment.id);});
  }
  private async execute(assignment:Assignment):Promise<void>{
    const token=this.config.deviceToken!;
    if(assignment.handler_id!==handlerId){
      if(assignment.status==='ASSIGNED')await coordinatorFetch(this.config.serverUrl,`/api/v1/agents/work-items/${assignment.id}/reject`,token,'POST',{lease_token:assignment.lease_token,reason:'This agent does not register the assigned workload handler'});
      return;
    }
    let status=assignment.status;
    try{
      if(status==='ASSIGNED'){await coordinatorFetch(this.config.serverUrl,`/api/v1/agents/work-items/${assignment.id}/accept`,token,'POST',{lease_token:assignment.lease_token});status='ACCEPTED';}
      if(status==='ACCEPTED'){await coordinatorFetch(this.config.serverUrl,`/api/v1/agents/work-items/${assignment.id}/start`,token,'POST',{lease_token:assignment.lease_token});status='RUNNING';}
      if(status!=='RUNNING')throw new Error(`Unsupported work item state ${status}`);
      const directory=join(handlerState,assignment.workload_id,assignment.id);await mkdir(directory,{recursive:true});
      let leaseLost=false;
      const pulse=setInterval(()=>{void coordinatorFetch(this.config.serverUrl,`/api/v1/agents/work-items/${assignment.id}/heartbeat`,token,'POST',{lease_token:assignment.lease_token}).catch(()=>{leaseLost=true;});},12000);
      try{
        const completedInputs=new Set(assignment.completed_input_ids);
        let completedUnits=Math.max(assignment.completed_units,completedInputs.size);
        for(let index=0;index<assignment.inputs.length;index++){
          if(leaseLost)throw new Error('Work item lease lost during local processing');
          const input=assignment.inputs[index];
          if(completedInputs.has(input.id))continue;
          const fetched=await coordinatorFetch<Download>(this.config.serverUrl,`/api/v1/agents/work-items/${assignment.id}/inputs/${input.id}`,token,'GET',undefined,{'X-Work-Lease':assignment.lease_token});
          const original=Buffer.from(fetched.content_base64,'base64');
          if(original.length!==input.size_bytes||sha(original)!==input.sha256)throw new Error(`Input integrity verification failed for ${input.file_name}`);
          const started=Date.now(),resized=resizePng(original,assignment.options.max_width,assignment.options.max_height),processingMs=Date.now()-started;
          const outputPath=join(directory,`${index.toString().padStart(4,'0')}-${input.file_name}`);
          await writeFile(outputPath,resized.content);
          const outputSha=sha(resized.content);
          await coordinatorFetch(this.config.serverUrl,`/api/v1/agents/work-items/${assignment.id}/outputs`,token,'POST',{
            lease_token:assignment.lease_token,input_artifact_id:input.id,sha256:outputSha,content_base64:resized.content.toString('base64'),
            input_width:resized.inputWidth,input_height:resized.inputHeight,output_width:resized.width,output_height:resized.height,processing_ms:processingMs});
          if(leaseLost)throw new Error('Work item lease was revoked before progress could be reported');
          completedUnits++;
          await coordinatorFetch(this.config.serverUrl,`/api/v1/agents/work-items/${assignment.id}/progress`,token,'POST',{
            lease_token:assignment.lease_token,completed_units:completedUnits,detail:`Processed ${input.file_name}; ${processingMs} ms`});
        }
        if(leaseLost)throw new Error('Work item lease lost before completion');
        await coordinatorFetch(this.config.serverUrl,`/api/v1/agents/work-items/${assignment.id}/complete`,token,'POST',{lease_token:assignment.lease_token});
      }finally{clearInterval(pulse);}
    }catch(error){
      const reason=(error as Error).message.slice(0,900);
      try{await coordinatorFetch(this.config.serverUrl,`/api/v1/agents/work-items/${assignment.id}/fail`,token,'POST',{lease_token:assignment.lease_token,reason});}catch{}
      throw error;
    }
  }
}
