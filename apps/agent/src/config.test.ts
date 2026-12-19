import test from 'node:test';
import assert from 'node:assert/strict';
import {validateCoordinatorUrl} from './config/index.ts';

test('coordinator URL validation accepts local development and HTTPS LAN addresses',()=>{
  assert.equal(validateCoordinatorUrl('http://127.0.0.1:8000').port,'8000');
  assert.equal(validateCoordinatorUrl('https://mesh.example.test:8443').protocol,'https:');
  assert.equal(validateCoordinatorUrl('http://192.168.24.17:8000',true).hostname,'192.168.24.17');
});

test('coordinator URL validation rejects malformed, credential-bearing, path, and unapproved LAN HTTP URLs',()=>{
  for(const url of ['not a url','ftp://host.test','http://user:password@host.test','https://host.test/api','https://host.test/?token=x']){
    assert.throws(()=>validateCoordinatorUrl(url),/Coordinator URL/);
  }
  assert.throws(()=>validateCoordinatorUrl('http://10.20.30.40:8000'),/without transport encryption/);
});
