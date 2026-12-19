import {useEffect,useState,type FormEvent} from 'react';
import {api,type DistributedWorkload,type DistributedWorkloadSummary,type BrowserDevice} from './api';

function encode(bytes:Uint8Array):string{
  let binary='';const chunk=0x8000;
  for(let i=0;i<bytes.length;i+=chunk)binary+=String.fromCharCode(...bytes.subarray(i,i+chunk));
  return btoa(binary);
}

export function DistributedExecution({projectId,isHost,devices=[]}:{projectId:string;isHost:boolean;devices?:BrowserDevice[]}){
  const [rows,setRows]=useState<DistributedWorkloadSummary[]>([]),[selected,setSelected]=useState(''),[detail,setDetail]=useState<DistributedWorkload|null>(null);
  const [loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[uploadCount,setUploadCount]=useState(0),[uploadTotal,setUploadTotal]=useState(0),[error,setError]=useState(''),[notice,setNotice]=useState('');
  async function reload(){const next=await api.distributedWorkloads(projectId);setRows(next);if(selected){const full=await api.distributedWorkload(selected);setDetail(full);}}
  useEffect(()=>{let active=true;const refresh=async()=>{try{const next=await api.distributedWorkloads(projectId);if(!active)return;setRows(next);if(selected){const full=await api.distributedWorkload(selected);if(active)setDetail(full);}}catch(e){if(active)setError((e as Error).message);}finally{if(active)setLoading(false);}};setLoading(true);void refresh();const id=setInterval(()=>void refresh(),5000);return()=>{active=false;clearInterval(id);};},[projectId,selected]);
  useEffect(()=>{if(!selected){setDetail(null);return;}let active=true;api.distributedWorkload(selected).then(v=>{if(active)setDetail(v);}).catch(e=>{if(active)setError((e as Error).message);});return()=>{active=false;};},[selected]);
  async function create(e:FormEvent<HTMLFormElement>){e.preventDefault();const form=e.currentTarget;const data=new FormData(form);const files=Array.from(data.getAll('images')).filter((item):item is File=>item instanceof File&&item.size>0);
    if(!files.length){setError('Select one or more PNG images.');return;}if(files.length>1000){setError('A workload can include at most 1,000 images.');return;}
    if(files.some(f=>f.size>5*1024*1024||!f.name.toLowerCase().endsWith('.png'))){setError('Each input must be a PNG file no larger than 5 MiB.');return;}
    setBusy(true);setError('');setNotice('');setUploadCount(0);setUploadTotal(files.length);
    try{
      const work=await api.createDistributedWorkload(projectId,{title:data.get('title'),priority:Number(data.get('priority')),batch_size:Number(data.get('batch_size')),max_concurrency:Number(data.get('max_concurrency')),max_width:Number(data.get('max_width')),max_height:Number(data.get('max_height')),eligible_device_ids:data.getAll('eligible_device_ids')});
      setSelected(work.id);
      let cursor=0;const uploaders=Array.from({length:Math.min(4,files.length)},async()=>{while(cursor<files.length){const index=cursor++;const file=files[index];const bytes=new Uint8Array(await file.arrayBuffer());const sha=await crypto.subtle.digest('SHA-256',bytes);const hash=Array.from(new Uint8Array(sha),x=>x.toString(16).padStart(2,'0')).join('');await api.uploadWorkloadInput(work.id,{file_name:file.name,sha256:hash,content_base64:encode(bytes)});setUploadCount(n=>n+1);}});
      await Promise.all(uploaders);const started=await api.startDistributedWorkload(work.id);setDetail(started);await reload();setNotice(`Queued ${files.length} images in ${started.items.length} batches for connected agents.`);form.reset();
    }catch(e){setError((e as Error).message);}finally{setBusy(false);}
  }
  async function cancel(){if(!detail)return;setBusy(true);setError('');try{setDetail(await api.cancelDistributedWorkload(detail.id));await reload();setNotice('Workload cancelled. Workers will stop at their next lease check.');}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  async function download(){if(!detail)return;setError('');try{const blob=await api.downloadWorkloadResult(detail.id);const url=URL.createObjectURL(blob);const anchor=document.createElement('a');anchor.href=url;anchor.download=`meshmind-${detail.id}.zip`;anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){setError((e as Error).message);}}
  const active=detail?detail.counts.ASSIGNED+detail.counts.ACCEPTED+detail.counts.RUNNING:0;
  const available=detail?.workers.filter(worker=>worker.available).length||0;
  return <section className="panel distributed-execution">
    <h2>Distributed image processing</h2>
    <p>Agents run the registered PNG resize handler on their own computers. Results are accepted after file checksums and output dimensions are verified. Inputs and outputs are limited to 5 MiB per image.</p>
    {isHost&&<form className="task-form" onSubmit={create}>
      <h3>Create a workload</h3><input name="title" placeholder="Workload title" defaultValue="Resize images" required maxLength={200}/>
      <label>PNG input images <input name="images" type="file" accept="image/png,.png" multiple required/></label>
      <div className="workload-options"><label>Max width <input name="max_width" type="number" min="1" max="4096" defaultValue="512"/></label><label>Max height <input name="max_height" type="number" min="1" max="4096" defaultValue="512"/></label><label>Images per batch <input name="batch_size" type="number" min="1" max="25" defaultValue="10"/></label><label>Workload concurrency <input name="max_concurrency" type="number" min="1" max="64" defaultValue="16"/></label><label>Priority <input name="priority" type="number" min="1" max="5" defaultValue="3"/></label></div>
      <fieldset><legend>Eligible workers (leave unchecked for automatic scheduling)</legend>{devices.map(device=><label key={device.id}><input type="checkbox" name="eligible_device_ids" value={device.id} disabled={device.connection_status!=='CONNECTED'||device.worker_status!=='AVAILABLE'&&device.worker_status!=='BUSY'}/>{device.device_name} · {device.worker_status}</label>)}</fieldset><button disabled={busy}>{busy?`Uploading ${uploadCount}/${uploadTotal}…`:'Upload and distribute'}</button>
    </form>}
    <h3>Workloads</h3>
    {loading?<p>Loading workload data…</p>:rows.length===0?<p>No distributed workloads for this project yet.</p>:<div className="workload-list">{rows.map(row=><button className="workload-card" key={row.id} aria-pressed={selected===row.id} onClick={()=>setSelected(row.id)}><strong>{row.title}</strong><span>{row.status} · {row.input_count} images · {row.counts.COMPLETED}/{row.counts.QUEUED+row.counts.ASSIGNED+row.counts.ACCEPTED+row.counts.RUNNING+row.counts.COMPLETED+row.counts.FAILED} batches complete</span>{row.retry_count>0&&<small>Retries {row.retry_count}</small>}</button>)}</div>}
    {detail&&<div className="workload-detail"><h3>{detail.title}</h3><p>{detail.status} · {detail.handler_id} · priority {detail.priority} · target {detail.options.max_width}×{detail.options.max_height}</p>
      <div className="workload-metrics"><span>Connected available workers <strong>{available}</strong></span><span>Pending batches <strong>{detail.counts.QUEUED}</strong></span><span>Running or assigned <strong>{active}</strong></span><span>Completed <strong>{detail.counts.COMPLETED}</strong></span><span>Failed <strong>{detail.counts.FAILED}</strong></span><span>Retries <strong>{detail.retry_count}</strong></span></div>
      <div className="workload-progress" role="progressbar" aria-valuenow={detail.input_count?Math.round(detail.result_manifest.length*100/detail.input_count):0} aria-valuemin={0} aria-valuemax={100}><span style={{width:`${detail.input_count?Math.round(detail.result_manifest.length*100/detail.input_count):0}%`}}/></div>
      {detail.workers.length>0&&<><h4>Worker devices</h4>{detail.workers.map(worker=>{const outputs=detail.result_manifest.filter(result=>result.worker_device_id===worker.device_id),processingMs=outputs.reduce((sum,result)=>sum+result.processing_ms,0);return <div className="worker-row" key={worker.device_id}><strong>{worker.device_name}</strong><span>{worker.connection_status}{worker.available?' · available':''}</span><span>CPU cores {worker.cpu_cores??'unknown'} · free memory {worker.available_memory_bytes===null?'unknown':`${Math.round(worker.available_memory_bytes/1024/1024)} MiB`}</span><span>Slots {worker.free_slots} · items {worker.assigned_count} assigned, {worker.running_count} running, {worker.completed_count} complete</span><span>Reported image progress {worker.progress_units}/{worker.total_units}{processingMs>0?` · ${((outputs.length*1000)/processingMs).toFixed(2)} images/s measured handler time`:''}</span></div>;})}</>}
      <h4>Batch status</h4>{detail.items.map(item=><div className="work-item-row" key={item.id}><span>Batch {item.sequence+1} · {item.status} · {item.completed_units}/{item.total_units} images · attempt {item.attempt_count}</span>{item.failure_reason&&<span role="alert">{item.failure_reason}</span>}{item.output_manifest.map(output=><small key={output.artifact_id}>{output.input_file_name} → {output.file_name} · SHA-256 verified · {output.sha256.slice(0,12)}…</small>)}</div>)}
      {detail.error_summary&&<p role="alert">{detail.error_summary}</p>}
      {detail.status==='COMPLETED'&&isHost&&<button onClick={()=>void download()}>Download verified result ZIP</button>}
      {isHost&&!['COMPLETED','FAILED','CANCELLED'].includes(detail.status)&&<button disabled={busy} onClick={()=>void cancel()}>Cancel workload</button>}
    </div>}
    {notice&&<p role="status">{notice}</p>}{error&&<p role="alert">{error}</p>}
  </section>;
}
