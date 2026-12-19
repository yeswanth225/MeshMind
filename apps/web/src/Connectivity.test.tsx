import {afterEach,expect,test,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {AgentSetup,setupCommand} from './AgentSetup';
import {copyText} from './CopyField';
import {api,type WorkspaceSnapshot} from './api';
vi.mock('./api',async original=>({...await original<object>(),baseUrl:'http://192.168.1.20:8000'}));
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.unstubAllGlobals();});
const snapshot={role:'DEVELOPER',project_id:'project',user_id:'member'} as WorkspaceSnapshot;

test('member must name the device and consent to LAN HTTP; command never embeds the setup code',async()=>{
  vi.spyOn(api,'createAgentEnrollmentCode').mockResolvedValue({code:'one-time-test-code',expires_at:new Date(Date.now()+900000).toISOString()});
  render(<AgentSetup snapshot={snapshot}/>);
  const create=screen.getByRole('button',{name:'Create one-time agent setup code'}) as HTMLButtonElement;
  expect(create.disabled).toBe(true);
  fireEvent.change(screen.getByRole('textbox',{name:'Device name'}),{target:{value:"Maya's Laptop"}});
  expect(create.disabled).toBe(true);
  fireEvent.click(screen.getByRole('checkbox'));
  expect(create.disabled).toBe(false);fireEvent.click(create);
  expect(await screen.findByRole('textbox',{name:'One-time setup code'})).toHaveProperty('value','one-time-test-code');
  const command=screen.getByRole('textbox',{name:'Enroll device command'}) as HTMLTextAreaElement;
  expect(command.value).toContain("-DeviceName 'Maya''s Laptop'");expect(command.value).toContain('192.168.1.20:8000');
  expect(command.value).not.toContain('one-time-test-code');expect(command.value).not.toContain('localhost');
  expect(screen.getByText(/local agent must run/)).toBeTruthy();
});
test('expired setup codes are identified without showing a usable code',async()=>{
  vi.spyOn(api,'createAgentEnrollmentCode').mockResolvedValue({code:'expired',expires_at:'2020-01-01T00:00:00Z'});
  render(<AgentSetup snapshot={snapshot}/>);fireEvent.change(screen.getByRole('textbox',{name:'Device name'}),{target:{value:'Laptop'}});fireEvent.click(screen.getByRole('checkbox'));fireEvent.click(screen.getByRole('button',{name:'Create one-time agent setup code'}));
  expect(await screen.findByRole('alert')).toHaveProperty('textContent',expect.stringContaining('expired'));
  expect(screen.queryByRole('textbox',{name:'One-time setup code'})).toBeNull();
});
test('LAN clipboard fallback copies exact text and removes its temporary field',async()=>{
  vi.stubGlobal('navigator',{clipboard:undefined});
  const command=vi.fn(()=>true);Object.defineProperty(document,'execCommand',{configurable:true,value:command});
  await copyText('http://private-host/?invite=test-only');
  expect(command).toHaveBeenCalledWith('copy');expect(document.querySelector('textarea')).toBeNull();
  command.mockReturnValue(false);await expect(copyText('test')).rejects.toThrow('copy it manually');
  Reflect.deleteProperty(document,'execCommand');
});
test('invitation login does not silently join; joining explicitly opens agent enrollment',async()=>{
  const {default:App}=await import('./App');
  history.replaceState(null,'','/?invite=test-invitation');
  vi.stubGlobal('WebSocket',class{close(){} send(){}});
  vi.spyOn(api,'inspectInvitation').mockResolvedValue({project_id:'project',project_name:'LAN project',host_name:'Host',coordinator_url:'http://192.168.1.20:8000',role:'DEVELOPER',expires_at:'2030-01-01T00:00:00Z'});
  vi.spyOn(api,'me').mockResolvedValue({id:'member',email:'different@example.test'});
  vi.spyOn(api,'projects').mockResolvedValue([]);
  vi.spyOn(api,'workspace').mockResolvedValue({...snapshot,devices:[],members:[],tasks:[],workloads:[],activity:[],metrics:{enrolled_devices:0,online_devices:0,offline_devices:0,active_workloads:0,completed_workloads:0,failed_workloads:0}});
  const join=vi.spyOn(api,'join').mockResolvedValue({id:'project',name:'LAN project',description:'',repository_url:'https://github.com/example/project',status:'ACTIVE'});
  try{
    render(<App/>);expect(await screen.findByRole('heading',{name:'Join MeshMind'})).toBeTruthy();
    expect(await screen.findByText('Invited by Host · DEVELOPER')).toBeTruthy();expect(join).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button',{name:'Join Project'}));
    await waitFor(()=>expect(join).toHaveBeenCalledWith('test-invitation'));
    expect(await screen.findByRole('heading',{name:'My device'})).toBeTruthy();
    expect(screen.getByText('No agent device registered yet.')).toBeTruthy();
    expect(location.search).toBe('');
  }finally{history.replaceState(null,'','/');}
});
