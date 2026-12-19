import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,expect,test,vi} from 'vitest';
import {Sidebar} from './Sidebar';
import type {WorkspaceSnapshot} from './api';

afterEach(cleanup);
test('real device state and project selection stay interactive without inventing device activity',()=>{
  const project={id:'p',name:'Image workers',description:'',repository_url:'https://github.com/example/repo',status:'ACTIVE'};
  const other={...project,id:'other',name:'Other project'};
  const snapshot={role:'HOST',devices:[{id:'device',device_name:'Member laptop',connection_status:'OFFLINE',worker_status:'DISCONNECTED',worker_capacity:2,active_work_items:0}]} as WorkspaceSnapshot;
  const onNavigate=vi.fn(),onProject=vi.fn(),onClose=vi.fn(),onCollapse=vi.fn();
  render(<Sidebar user={{id:'u',email:'host@example.test'}} projects={[project,other]} selected={project} snapshot={snapshot} nav={['Dashboard','Devices','Connectivity','Host Settings']} page="Dashboard" stream="Online" collapsed={false} mobileOpen={false} onCollapse={onCollapse} onClose={onClose} onNavigate={onNavigate} onProject={onProject} onLogout={vi.fn()}/>);
  const devices=screen.getByRole('region',{name:'Workspace devices'});
  expect(within(devices).getByText('Offline')).toBeTruthy();
  expect(within(devices).getByRole('meter').getAttribute('aria-valuenow')).toBe('0');
  fireEvent.click(within(devices).getByRole('button',{name:'Member laptop, Offline'}));
  expect(onNavigate).toHaveBeenCalledWith('Devices');
  fireEvent.click(within(devices).getByRole('button',{name:'Toggle devices'}));
  expect(within(devices).queryByText('Member laptop')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Other project'}));expect(onProject).toHaveBeenCalledWith(other);
  fireEvent.click(screen.getByRole('button',{name:'Collapse sidebar'}));expect(onCollapse).toHaveBeenCalled();
  expect(screen.queryByText('Agents')).toBeNull();
});
