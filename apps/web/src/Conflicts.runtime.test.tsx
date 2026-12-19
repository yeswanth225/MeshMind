import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {afterEach,test,expect} from 'vitest';
import {setToken} from './api';
import {Conflicts} from './Conflicts';

afterEach(()=>{cleanup();setToken(null);});

test.skipIf(!process.env.MESHMIND_RUNTIME_EMAIL)('renders real coordinator conflicts and persists status after remount',async()=>{
  const base=process.env.VITE_API_BASE_URL!;
  const email=process.env.MESHMIND_RUNTIME_EMAIL!;
  const password=process.env.MESHMIND_RUNTIME_PASSWORD!;
  const projectId=process.env.MESHMIND_RUNTIME_PROJECT!;
  const login=await fetch(`${base}/api/v1/auth/login`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email,password})});
  expect(login.status).toBe(200);
  const token=(await login.json()).access_token;setToken(token);
  const membersResponse=await fetch(`${base}/api/v1/projects/${projectId}/members`,{headers:{Authorization:`Bearer ${token}`}});
  const members=await membersResponse.json();
  const view=render(<Conflicts projectId={projectId} isHost={true} members={members}/>);
  expect(await screen.findByText(/No implementation OpenAPI inventory has been reported/)).toBeTruthy();
  expect(screen.getByText('UNVERIFIED')).toBeTruthy();
  const button=await screen.findByRole('button',{name:/HIGH · Concurrent edits: shared.txt/});
  expect(button.textContent).toContain('ACKNOWLEDGED');
  fireEvent.click(button);
  expect(await screen.findByText(/Multiple members have current uncommitted changes/)).toBeTruthy();
  const select=screen.getAllByRole('combobox')[1];
  fireEvent.change(select,{target:{value:'IN_PROGRESS'}});
  expect(await screen.findByText(/OPEN → ACKNOWLEDGED/)).toBeTruthy();
  view.unmount();
  render(<Conflicts projectId={projectId} isHost={true} members={members}/>);
  expect((await screen.findByRole('button',{name:/HIGH · Concurrent edits: shared.txt/})).textContent).toContain('IN_PROGRESS');
});
