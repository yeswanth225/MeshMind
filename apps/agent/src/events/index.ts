import { id } from '../security/index.ts';
export const eventTypes = ['agent.connected','agent.disconnected','member.connected','member.disconnected','device.heartbeat','file.changed','git.branch.updated','git.commit','workspace.status','task.updated','conflict.detected'] as const;
export type EventType=typeof eventTypes[number];
export type EventEnvelope={event_id:string;event_type:EventType;project_id:string;device_id:string;user_id:string;timestamp:string;metadata:Record<string,unknown>};
const allowedOutgoing=new Set<EventType>(['agent.connected','agent.disconnected','device.heartbeat','file.changed','git.branch.updated','git.commit','workspace.status']);
export function makeEvent(type:EventType,identity:{projectId:string;deviceId:string;userId:string},metadata:Record<string,unknown>={}):EventEnvelope {
  const event={event_id:id(),event_type:type,project_id:identity.projectId,device_id:identity.deviceId,user_id:identity.userId,timestamp:new Date().toISOString(),metadata};
  validateEvent(event);return event;
}
export function validateEvent(value:unknown):asserts value is EventEnvelope {
  if(!value||typeof value!=='object') throw new Error('Invalid event');
  const v=value as Record<string,unknown>;
  if(!allowedOutgoing.has(v.event_type as EventType)||!['event_id','project_id','device_id','user_id'].every(k=>typeof v[k]==='string'&&/^[0-9a-f-]{36}$/i.test(v[k] as string))||typeof v.timestamp!=='string'||Number.isNaN(Date.parse(v.timestamp))||!v.metadata||typeof v.metadata!=='object'||Array.isArray(v.metadata)) throw new Error('Invalid event');
  const data=JSON.stringify(v.metadata);
  if(data.length>10000||Object.keys(v.metadata).some(k=>['content','source','password','token','secret'].includes(k))) throw new Error('Sensitive or oversized event metadata');
}
