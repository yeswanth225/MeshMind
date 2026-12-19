import {render,screen,cleanup} from '@testing-library/react';
import {afterEach,test,expect} from 'vitest';
import {DeviceStatusList} from './DeviceStatusList';
import type {BrowserDevice,Member} from './api';

afterEach(cleanup);
const member:Member={user_id:'user-2',email:'worker@example.test',role:'DEVELOPER'};
function device(connection_status:string,worker_status:string):BrowserDevice{return {id:'device-2',user_id:member.user_id,device_name:'Worker laptop',email:member.email,connection_status,agent_enrollment_status:'ENROLLED',worker_status,worker_capacity:1,active_work_items:worker_status==='BUSY'?1:0,active_workloads:worker_status==='BUSY'?['Image resize']:[],worker_handlers:['image.resize.v1'],worker_reported_at:null,last_seen_at:new Date().toISOString(),kind:'AGENT'};}

test('distinguishes member joined, enrolled agent, disconnected socket, and unavailable worker',()=>{
  render(<DeviceStatusList devices={[device('OFFLINE','DISCONNECTED')]} members={[member]}/>);
  expect(screen.getAllByText(/Member joined/)).toHaveLength(2);
  expect(screen.getByText(/Agent enrollment: enrolled/)).toBeTruthy();
  expect(screen.getByText(/Agent connection: disconnected/)).toBeTruthy();
  expect(screen.getByText(/Worker availability: Disconnected/)).toBeTruthy();
});

test('shows a connected busy worker and its active workload',()=>{
  render(<DeviceStatusList devices={[device('CONNECTED','BUSY')]} members={[member]}/>);
  expect(screen.getByText(/Agent connection: connected/)).toBeTruthy();
  expect(screen.getByText(/Worker availability: Busy/)).toBeTruthy();
  expect(screen.getByText(/Current workload Image resize/)).toBeTruthy();
});
