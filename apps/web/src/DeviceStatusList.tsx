import type {BrowserDevice,Member} from './api';

const workerStatus:Record<string,string>={
  AVAILABLE:'Available',BUSY:'Busy',DISCONNECTED:'Disconnected',CAPACITY_UNKNOWN:'Waiting for capacity report',
  UNSUPPORTED:'Handler unavailable',NO_CAPACITY:'No available capacity',UNAVAILABLE:'Enrollment expired',
  NOT_ENROLLED:'Not enrolled',NOT_A_WORKER:'Browser session only'
};

export function DeviceStatusList({devices,members}:{devices:BrowserDevice[];members:Member[]}){
  const agents=devices.filter(device=>device.kind==='AGENT');
  return <section aria-label="Agent device status">
    <h3>Project members · joined status</h3>
    {members.length?members.map(member=><p key={member.user_id}>{member.email} · {member.role} · Member joined{member.role==='HOST'?' · Coordinator host':''}</p>):<p>No members found.</p>}
    <h3>Agent devices · {agents.filter(device=>device.connection_status==='CONNECTED').length} connected</h3>
    {agents.length?agents.map(device=><div className="worker-row" key={device.id}>
      <strong>{device.device_name} · {device.email}</strong>
      <span>Member joined · Agent enrollment: {device.agent_enrollment_status==='ENROLLED'?'enrolled':'not enrolled'}</span>
      <span>Agent connection: {device.connection_status==='CONNECTED'?'connected':device.connection_status==='UNAVAILABLE'?'unavailable':'disconnected'}</span>
      <span>Worker availability: {workerStatus[device.worker_status||'CAPACITY_UNKNOWN']||'Unknown'} · active work {device.active_work_items??0}/{device.worker_capacity??0}</span>
      <span>Last coordinator contact {new Date(device.last_seen_at).toLocaleString()} · capacity report {device.worker_reported_at?new Date(device.worker_reported_at).toLocaleString():'not received'}</span>
      <span>Current workload {device.active_workloads?.join(', ')||'none'}</span>
    </div>):<p>Members have not enrolled a local agent yet. A browser login alone does not connect a worker.</p>}
  </section>;
}
