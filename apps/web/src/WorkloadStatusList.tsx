import type {ProjectWorkloadSummary} from './api';

export function WorkloadStatusList({workloads}:{workloads:ProjectWorkloadSummary[]}){
  return <section className="panel" aria-label="Distributed workload status">
    <h2>Distributed workloads</h2>
    {workloads.length?workloads.slice(0,5).map(workload=>{
      const totalBatches=Object.values(workload.counts).reduce((sum,count)=>sum+count,0);
      const percent=workload.input_count?Math.round(workload.completed_images*100/workload.input_count):0;
      return <div className="work-item-row" key={workload.id}>
        <strong>{workload.title} · {workload.status}</strong>
        <span>{workload.completed_images}/{workload.input_count} images · {percent}% · {workload.counts.COMPLETED}/{totalBatches} batches complete · {workload.counts.FAILED} failed · {workload.retry_count} retries</span>
        <div className="workload-progress" role="progressbar" aria-label={`${workload.title} progress`} aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}><span style={{width:`${percent}%`}}/></div>
      </div>;
    }):<p>No distributed workloads submitted.</p>}
  </section>;
}
