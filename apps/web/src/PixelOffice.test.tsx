import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {afterEach,expect,test,vi} from 'vitest';
import type {ComponentProps} from 'react';
import {PixelOffice} from './PixelOffice';
import {api,type BrowserDevice,type BrowserSummary,type Member,type Task,type DistributedWorkload} from './api';

afterEach(cleanup);
const members:Member[]=[{user_id:'host-1',email:'host@example.test',role:'HOST'},{user_id:'dev-1',email:'dev@example.test',role:'DEVELOPER'}];
const emptyActivity:BrowserSummary['activity']=[];
function device(overrides:Partial<BrowserDevice>={}):BrowserDevice{return {id:'device-1',user_id:'dev-1',device_name:'Rina Laptop',email:'dev@example.test',connection_status:'CONNECTED',agent_enrollment_status:'ENROLLED',worker_status:'BUSY',worker_capacity:1,active_work_items:1,active_workloads:['Image resize'],worker_handlers:['image.resize.v1'],worker_reported_at:new Date().toISOString(),last_seen_at:new Date().toISOString(),kind:'AGENT',...overrides};}
function task(overrides:Partial<Task>={}):Task{return {id:'task-1',project_id:'project-1',title:'Add auth tests',description:'',status:'BACKLOG',progress:null,accepted_at:null,lease_expires_at:null,failure_reason:null,priority:3,target_module:'web',assigned_user_id:null,assigned_device_id:null,branch_name:null,blocked_by:[],allowed_files:[],restricted_files:[],acceptance_criteria:[],testing_requirements:[],...overrides};}
const renderOffice=(props:Partial<ComponentProps<typeof PixelOffice>>={})=>render(<PixelOffice projectName="Demo Project" hostEmail="host@example.test" streamStatus="Online" devices={[device()]} members={members} tasks={[]} workloads={[]} activity={emptyActivity} onNavigate={vi.fn()} {...props}/>);

test('renders exactly five real or explicitly empty workstation bays',()=>{
  renderOffice({devices:[device()]});
  expect(screen.getAllByRole('button').filter(button=>button.getAttribute('aria-label'))).toHaveLength(5);
  expect(screen.getByRole('button',{name:'MeshMind Host, COORDINATOR'})).toBeTruthy();
  expect(screen.getByRole('button',{name:'Rina Laptop, WORKING'})).toBeTruthy();
  expect(screen.getByRole('button',{name:'Member Bay 2, OPEN BAY'})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Member Bay 2, OPEN BAY'}));
  expect(screen.getByText(/no registered device/i)).toBeTruthy();
});

test('workstation selection shows live member, heartbeat, work and capacity details',()=>{
  renderOffice({devices:[device()]});
  fireEvent.click(screen.getByRole('button',{name:'Rina Laptop, WORKING'}));
  expect(screen.getByRole('heading',{name:'Rina Laptop'})).toBeTruthy();
  expect(screen.getByText('dev@example.test · DEVELOPER')).toBeTruthy();
  expect(screen.getByText('Image resize')).toBeTruthy();
  expect(screen.getByText('1/1')).toBeTruthy();
});

test('a supported command reports real counts and navigates without claiming to run work',()=>{
  const onNavigate=vi.fn();
  renderOffice({devices:[device()],onNavigate});
  fireEvent.change(screen.getByRole('textbox',{name:'Ask the coordinator'}),{target:{value:'show active devices'}});
  fireEvent.click(screen.getByRole('button',{name:'Send'}));
  expect(onNavigate).toHaveBeenCalledWith('Live Monitoring');
  expect(screen.getByRole('status').textContent).toContain('1 connected device');
  fireEvent.change(screen.getByRole('textbox',{name:'Ask the coordinator'}),{target:{value:'process uploaded images'}});
  fireEvent.click(screen.getByRole('button',{name:'Send'}));
  expect(onNavigate).toHaveBeenCalledWith('Task Distribution');
  expect(screen.getByRole('status').textContent).toContain('No work was started');
});

test('animates an assignment only after actual task data changes',async()=>{
  const view=renderOffice({devices:[device()],tasks:[task()]});
  expect(view.container.querySelector('.task-flight')).toBeNull();
  view.rerender(<PixelOffice projectName="Demo Project" hostEmail="host@example.test" streamStatus="Online" devices={[device()]} members={members} tasks={[task({status:'ASSIGNED',assigned_user_id:'dev-1'})]} workloads={[]} activity={emptyActivity} onNavigate={vi.fn()}/>);
  await waitFor(()=>expect(view.container.querySelector('.task-flight')).not.toBeNull());
  expect(screen.getByRole('status').textContent).toContain('Assignment sent: Add auth tests');
});

test('all five supplied-art workstation overlays are selectable and preserve the original background',()=>{
  const view=renderOffice({devices:[]});
  const background=view.container.querySelector('image[href="/office/room-clean.png"]');
  expect(background).not.toBeNull();
  expect(view.container.querySelectorAll('.reference-character')).toHaveLength(5);
  for(const button of view.container.querySelectorAll('.reference-station')){
    fireEvent.click(button);
    expect(button.getAttribute('aria-pressed')).toBe('true');
  }
  fireEvent.keyDown(screen.getByRole('button',{name:'MeshMind Host, COORDINATOR'}),{key:'Enter'});
  expect(screen.getByRole('button',{name:'MeshMind Host, COORDINATOR'}).getAttribute('aria-pressed')).toBe('true');
});

test('offline state overrides old active work and completion follows coordinator task state',async()=>{
  const view=renderOffice({devices:[device({connection_status:'DISCONNECTED'})],tasks:[task({assigned_device_id:'device-1',status:'IN_PROGRESS'})]});
  expect(screen.getByRole('button',{name:'Rina Laptop, OFFLINE'})).toBeTruthy();
  view.rerender(<PixelOffice projectName="Demo" hostEmail="host@example.test" streamStatus="Online" devices={[device({worker_status:'AVAILABLE',active_work_items:0})]} members={members} tasks={[task({assigned_device_id:'device-1',status:'COMPLETED',progress:100})]} workloads={[]} activity={[]} onNavigate={vi.fn()}/>);
  expect(screen.getByRole('button',{name:'Rina Laptop, COMPLETE'})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Rina Laptop, COMPLETE'}));
  expect(screen.getByRole('progressbar',{name:'Add auth tests progress'}).getAttribute('value')).toBe('100');
});

test('shows assigned execution units and distinguishes verified results from worker progress',async()=>{
  const report:DistributedWorkload={id:'work-1',project_id:'project-1',title:'Resize uploaded images',handler_id:'image.resize.v1',status:'RUNNING',priority:3,input_count:10,retry_count:0,created_at:'2026-12-19T12:00:00Z',completed_at:null,counts:{QUEUED:0,ASSIGNED:0,ACCEPTED:0,RUNNING:1,COMPLETED:0,FAILED:0,CANCELLED:0},created_by:'host-1',batch_size:10,max_concurrency:1,options:{max_width:100,max_height:100,operation:'resize'},total_input_bytes:1000,result_manifest:[],error_summary:null,started_at:'2026-12-19T12:00:00Z',updated_at:'2026-12-19T12:01:00Z',workers:[],events:[],items:[{id:'item-1',sequence:1,assigned_device_id:'device-1',assigned_user_id:'dev-1',status:'RUNNING',completed_units:3,total_units:10,attempt_count:1,lease_expires_at:null,started_at:'2026-12-19T12:00:00Z',completed_at:null,failure_reason:null,output_manifest:[]}]};
  const spy=vi.spyOn(api,'distributedWorkload').mockResolvedValue(report);
  renderOffice({workloads:[{id:'work-1',title:report.title} as ComponentProps<typeof PixelOffice>['workloads'][number]]});
  fireEvent.click(screen.getByRole('button',{name:'Rina Laptop, WORKING'}));
  await waitFor(()=>expect(screen.getByText('3/10 execution units · 0/1 results verified by coordinator')).toBeTruthy());
  expect(screen.getByRole('progressbar',{name:'Resize uploaded images execution progress'}).getAttribute('value')).toBe('3');
  spy.mockRestore();
});
