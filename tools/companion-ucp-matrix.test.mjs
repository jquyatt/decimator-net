// Offline cross-project contract test. Set UCP_PYTHON and UCP_COMPANION_ENTRY.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { pathToFileURL } from 'node:url'
import test from 'node:test'

test('every advertised UCP control has matching Companion definitions', {
  skip: !process.env.UCP_PYTHON || !process.env.UCP_COMPANION_ENTRY, timeout: 120000,
}, async t => {
  const { default: DecimatorInstance } = await import(pathToFileURL(process.env.UCP_COMPANION_ENTRY).href)
  const script = `
import json
from decimator_net.fleet import MODELS
from decimator_net.ucp_fixture import FixtureSession
raw = bytearray(b"GW" + bytes(510))
raw[0x7c] = 0xa6
images = {prefix + "001": bytearray(raw) for prefix in MODELS}
for prefix in ("CLD", "CLE", "CLF"):
    images[prefix + "001"][0x10:0x12] = bytes.fromhex("02 10")
eeprom = bytearray(128)
eeprom[92:108] = b"Camera 7".ljust(16, b"\\0")
session = FixtureSession(images, identities={serial: eeprom for serial in images})
print(json.dumps(session.status()["devices"]))
`
  const result = spawnSync(process.env.UCP_PYTHON, ['-c', script], {
    encoding: 'utf8', maxBuffer: 64 * 1024 * 1024, timeout: 60000,
  })
  assert.equal(result.status, 0, result.stderr || String(result.error ?? ''))
  const devices = JSON.parse(result.stdout)
  assert.equal(devices.length, 30)
  let actions = 0, feedbacks = 0
  const originalFetch = globalThis.fetch
  try {
    for (const device of devices) {
      const state = { actions: {}, feedbacks: {}, definitions: {}, values: {} }
      const controls = device.configuration.ucp_controls
      const id = field => 'ucp_' + field.replaceAll('-', '_')
      globalThis.fetch = async (url, options) => {
        if (String(url).endsWith('/api/status')) return { ok: true, json: async () => ({ devices: [device] }) }
        assert.ok(String(url).endsWith('/api/ucp/fixture/control'))
        const request = JSON.parse(options.body)
        const control = controls.find(item => item.field === request.field)
        assert.ok(control?.editable, `${device.serial}: ${request.field}`)
        control.value = request.value
        return { ok: true, json: async () => ({ value: control.value }) }
      }
      const context = { id: device.serial, label: 'matrix', _isInstanceContext: true,
        setActionDefinitions(v) { state.actions = v }, setFeedbackDefinitions(v) { state.feedbacks = v },
        setPresetDefinitions() {}, setVariableDefinitions(v) { state.definitions = v },
        setVariableValues(v) { Object.assign(state.values, v) }, updateStatus() {},
        checkFeedbacks() {}, saveConfig() {} }
      const instance = new DecimatorInstance(context)
      try {
        await instance.init({ baseUrl: 'http://fixture', serial: device.serial, pollInterval: 60000 }, false, {})
        for (const control of controls) {
          const key = id(control.field)
          feedbacks++
          assert.ok(state.definitions[key], `${device.serial}: missing variable ${key}`)
          assert.ok(state.feedbacks[key + '_matches'], `${device.serial}: missing feedback ${key}`)
          assert.equal(Boolean(state.actions[key]), control.editable, `${device.serial}: action gate ${key}`)
          if (control.field === 'custom-name') {
            assert.equal(control.value, 'Camera 7')
            assert.equal(control.editable, false)
            assert.equal(state.feedbacks[key + '_matches'].callback({
              options: { value: 'Camera 7' },
            }), true)
          }
          if (control.field === 'auto-save') {
            assert.equal(control.editable, false)
            assert.equal(state.actions[key], undefined)
            assert.equal(state.feedbacks[key + '_matches'].callback({
              options: { value: control.value },
            }), true)
          }
          if (control.field === 'firmware-version') {
            assert.equal(control.value, '0.0')
            assert.equal(control.editable, false)
            const matches = state.feedbacks[key + '_matches'].callback
            assert.equal(matches({ options: { value: '0.0' } }), true)
            assert.equal(matches({ options: { value: '9.9' } }), false)
          }
          if (control.field === 'sdi-input-status' && /^(CLD|CLE|CLF)/.test(device.serial)) {
            assert.equal(control.value, 'SD 720x576i50')
            assert.equal(control.editable, false)
            assert.equal(state.feedbacks[key + '_matches'].callback({
              options: { value: 'SD 720x576i50' },
            }), true)
          }
          if (/^status-format-\d+$/.test(control.field)) {
            assert.equal(control.value, 'Unlocked')
            assert.equal(control.editable, false)
            assert.equal(state.feedbacks[key + '_matches'].callback({
              options: { value: 'Unlocked' },
            }), true)
          }
        }
        // Exercise every advertised action and feedback. Register-level restore
        // is independently checked by the Python fixture probes.
        for (const control of controls.filter(item => item.editable)) {
          actions++
          const type = control.type
          const key = id(control.field), baseline = control.value
          const value = type === 'text' ? (baseline === 'UCP TEST' ? 'UCP ALT' : 'UCP TEST')
            : control.options.find(option => option.value !== baseline)?.value
          assert.notEqual(value, undefined, `${device.serial}: no alternate for ${key}`)
          const feedback = state.feedbacks[key + '_matches'].callback
          assert.equal(feedback({ options: { value: baseline } }), true)
          await state.actions[key].callback({ options: { value } })
          assert.equal(feedback({ options: { value } }), true)
          await state.actions[key].callback({ options: { value: baseline } })
          assert.equal(feedback({ options: { value: baseline } }), true)
        }
      } finally { await instance.destroy() }
    }
  } finally { globalThis.fetch = originalFetch }
  t.diagnostic(`${devices.length} prefixes, ${actions} action round trips, ${feedbacks} feedback definitions`)
})

test('unmapped meter codes remain observable and cannot be changed', {
  skip: !process.env.UCP_PYTHON || !process.env.UCP_COMPANION_ENTRY, timeout: 120000,
}, async () => {
  const { default: DecimatorInstance } = await import(pathToFileURL(process.env.UCP_COMPANION_ENTRY).href)
  const script = `
import json
from decimator_net.ucp_fixture import FixtureSession
raw = bytearray(b"GW" + bytes(510))
raw[0x70] = 255
print(json.dumps(FixtureSession({p + "001": raw for p in ("MQD", "VFA")}).status()["devices"]))
`
  const result = spawnSync(process.env.UCP_PYTHON, ['-c', script], {
    encoding: 'utf8', maxBuffer: 64 * 1024 * 1024,
  })
  assert.equal(result.status, 0, result.stderr)
  const originalFetch = globalThis.fetch
  try {
    for (const device of JSON.parse(result.stdout)) {
      const state = {}
      globalThis.fetch = async () => ({ ok: true, json: async () => ({ devices: [device] }) })
      const context = { id: device.serial, label: 'meter', _isInstanceContext: true,
        setActionDefinitions(v) { state.actions = v }, setFeedbackDefinitions(v) { state.feedbacks = v },
        setPresetDefinitions() {}, setVariableDefinitions() {}, setVariableValues() {}, updateStatus() {},
        checkFeedbacks() {}, saveConfig() {} }
      const instance = new DecimatorInstance(context)
      try {
        await instance.init({ baseUrl: 'http://fixture', serial: device.serial, pollInterval: 60000 }, false, {})
        const key = 'ucp_window_1_meter_left'
        assert.equal(state.actions[key], undefined)
        assert.equal(state.actions[key + '_raw'], undefined)
        assert.equal(state.feedbacks[key + '_raw_matches'].callback({
          options: { value: device.serial.startsWith('MQD') ? '3' : '15' },
        }), true)
      } finally { await instance.destroy() }
    }
  } finally { globalThis.fetch = originalFetch }
})
