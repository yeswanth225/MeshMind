import {useState} from 'react';
import {api,type Task} from './api';

export function MemberTaskActions({task,onUpdated}:{task:Task;onUpdated:()=>Promise<void>}){
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[reason,setReason]=useState(''),[progress,setProgress]=useState(task.progress||0),[validation,setValidation]=useState('');
  async function action(name:string){if(busy)return;setBusy(true);setError('');try{await api.memberAction(task.id,{action:name,reason,progress,validation_result_id:validation||null});await onUpdated();}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  return <div className="member-task-actions"><h4>My task actions</h4>
    {task.status==='PENDING_ACCEPTANCE'&&<><button disabled={busy} onClick={()=>void action('accept')}>Accept assignment</button><input aria-label="Rejection reason" placeholder="Reason if rejecting" value={reason} onChange={e=>setReason(e.target.value)}/><button disabled={busy||!reason.trim()} onClick={()=>void action('reject')}>Reject assignment</button></>}
    {task.status==='ACCEPTED'&&<button disabled={busy} onClick={()=>void action('start')}>Start task</button>}
    {task.status==='IN_PROGRESS'&&<><label>Reported progress (%)<input type="number" min={task.progress||0} max="99" value={progress} onChange={e=>setProgress(Number(e.target.value))}/></label><button disabled={busy} onClick={()=>void action('progress')}>Report progress</button><label>Passed validation result ID<input value={validation} onChange={e=>setValidation(e.target.value)}/></label><button disabled={busy||!validation} onClick={()=>void action('submit')}>Submit for review</button><p>Run the configured validation using your authorized local agent. The coordinator checks its persisted result before accepting submission.</p></>}
    {error&&<p role="alert">{error}</p>}
  </div>;
}
