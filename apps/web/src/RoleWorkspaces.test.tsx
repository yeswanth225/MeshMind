import {afterEach,expect,test,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import App,{HOST_NAV,MEMBER_NAV} from './App';
import {api,type WorkspaceSnapshot} from './api';

afterEach(()=>{cleanup();vi.restoreAllMocks();vi.unstubAllGlobals();});
function setup(role:'HOST'|'DEVELOPER'){
  vi.stubGlobal('WebSocket',class {close(){} send(){} });
  vi.spyOn(api,'me').mockResolvedValue({id:'current',email:'current@example.test'});
  vi.spyOn(api,'projects').mockResolvedValue([{id:'project',name:'Authorized project',description:'',repository_url:'https://github.com/example/repo',status:'ACTIVE'}]);
  const snapshot:WorkspaceSnapshot={role,project_id:'project',user_id:'current',devices:[],members:[{user_id:'current',email:'current@example.test',role}],tasks:[],workloads:[],activity:[],metrics:{enrolled_devices:0,online_devices:0,offline_devices:0,active_workloads:0,completed_workloads:0,failed_workloads:0}};
  vi.spyOn(api,'workspace').mockResolvedValue(snapshot);
  return snapshot;
}
test('host navigation comes from the backend role and exposes actual connectivity actions',async()=>{
  setup('HOST');
  vi.spyOn(api,'connectivity').mockResolvedValue({host_addresses:['192.168.1.2'],coordinator_port:8000,coordinator_url:'http://192.168.1.2:8000',frontend_url:'http://192.168.1.2:5173',health:'ok',lan_enabled:true,checked_at:'2026-12-19T00:00:00Z'});
  vi.spyOn(api,'invitations').mockResolvedValue([]);
  render(<App/>);const nav=await screen.findByRole('navigation',{name:'Main navigation'});
  await screen.findByRole('button',{name:'Connectivity'});
  expect(within(nav).getAllByRole('button').map(b=>b.textContent)).toEqual(HOST_NAV.filter(label=>!label.endsWith('Settings')));
  fireEvent.click(within(nav).getByRole('button',{name:'Connectivity'}));
  expect(await screen.findByText('192.168.1.2')).toBeTruthy();
  expect(await screen.findByRole('button',{name:'Generate Invitation'})).toBeTruthy();
  expect(screen.queryByText('Browser demo')).toBeNull();
});
test('member navigation contains personal pages and no project administration or role selector',async()=>{
  setup('DEVELOPER');render(<App/>);
  const dashboard=await screen.findByRole('button',{name:'My Dashboard'});expect(dashboard).toBeTruthy();
  const nav=screen.getByRole('navigation',{name:'Main navigation'});
  expect(within(nav).getAllByRole('button').map(b=>b.textContent)).toEqual(MEMBER_NAV.filter(label=>!label.endsWith('Settings')));
  expect(within(nav).queryByRole('button',{name:'Connectivity'})).toBeNull();
  expect(screen.queryByRole('button',{name:'Generate single-use invitation'})).toBeNull();
  fireEvent.click(within(nav).getByRole('button',{name:'My Device'}));
  expect(await screen.findByRole('button',{name:'Create one-time agent setup code'})).toBeTruthy();
  expect(screen.queryByRole('button',{name:'Revoke device enrollment'})).toBeNull();
  expect(screen.queryByRole('combobox',{name:/role/i})).toBeNull();
});
test('workspace API failure shows an error and never substitutes demo devices',async()=>{
  setup('DEVELOPER');vi.mocked(api.workspace).mockRejectedValue(new Error('Coordinator unavailable'));
  render(<App/>);
  expect(await screen.findByRole('alert')).toHaveProperty('textContent',expect.stringContaining('Coordinator unavailable'));
  expect(screen.queryByRole('button',{name:'Connectivity'})).toBeNull();
  expect(screen.queryByText('Laptop 2')).toBeNull();
});
