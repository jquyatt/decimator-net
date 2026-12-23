import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import test from 'node:test'
const context=vm.createContext({})
vm.runInContext(readFileSync(new URL('../src/decimator_net/static/connection-status.js',import.meta.url),'utf8'),context)
const describe=context.describeConnection
const snap=(devices=[],discovery_error=null,source='usb')=>({devices,discovery_error,source})
const device=(error,props={})=>({online:false,error,...props})
test('transport and fixture states do not imply physical connection',()=>{
  assert.equal(describe(null,null).code,'connecting')
  assert.equal(describe(snap(),null,{status:401,message:'HTTP 401'}).code,'auth-required')
  assert.equal(describe(snap(),null,{message:'NetworkError'}).code,'gateway-unreachable')
  assert.equal(describe(snap([device(null)],null,'ucp-offline-fixture'),null).code,'offline-fixture')
  assert.equal(describe(snap([],null,'fixture'),null).code,'snapshot-fixture')
})
test('specific USB failures are classified only with supporting text',()=>{
  for(const [error,code] of [
    ['LibraryMissingError: libftdi library not found','native-library'],
    ['PermissionError: permission denied','usb-permission'],
    ['FtdiError: LIBUSB_ERROR_BUSY','usb-busy'],
    ['FtdiError: usb_find_all failed','discovery-error'],
  ]) assert.equal(describe(snap([],error),null).code,code)
  for(const [error,code] of [
    ['USB device not found','device-missing'],
    ['FtdiError: resource busy','usb-busy'],
    ['PermissionError: denied','usb-permission'],
    ['RuntimeError: truncated register snapshot','device-read-error'],
  ]) assert.equal(describe(snap([device(error)]),device(error)).code,code)
})
test('no discovered devices, identity-only and selected read-only shown distinctly',()=>{
  assert.equal(describe(snap(),null).code,'no-device')
  const ident=device(null,{fleet_status:'identity_only'})
  assert.equal(describe(snap([ident]),ident).code,'identity-only')
  const read={online:true,web_ucp:{mode:'read-only'}}
  assert.equal(describe(snap([read]),read).code,'usb-readable')
  assert.match(describe(snap([read]),read).message,/read-only/)
})
