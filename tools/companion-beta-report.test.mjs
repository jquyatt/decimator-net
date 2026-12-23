// Cross-project contract test for the packaged Companion report action.
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { pathToFileURL } from 'node:url'
import test from 'node:test'

test('Companion beta reports validate in the installed CLI library', {
  skip: !process.env.UCP_PYTHON || !process.env.UCP_COMPANION_ENTRY,
}, async () => {
  const { default: Instance } = await import(pathToFileURL(process.env.UCP_COMPANION_ENTRY).href)
  const state = { actions: {}, values: {} }
  const previous = globalThis.fetch
  let requests = 0
  globalThis.fetch = async url => {
    requests++
    assert.equal(String(url), 'http://bench/api/status')
    return { ok: true, json: async () => ({ devices: [{ serial: 'CLDprivate', model: 'MD-HX', firmware: '2.0', online: true }] }) }
  }
  const context = { id: 'test', label: 'test', _isInstanceContext: true,
    setActionDefinitions(v) { state.actions = v }, setFeedbackDefinitions() {}, setPresetDefinitions() {},
    setVariableDefinitions() {}, setVariableValues(v) { Object.assign(state.values, v) }, updateStatus() {},
    checkFeedbacks() {}, checkAllFeedbacks() {}, checkFeedbacksById() {}, saveConfig() {} }
  const instance = new Instance(context)
  try {
    await instance.init({ baseUrl: 'http://bench', serial: 'CLDprivate', pollInterval: 10000 }, false, {})
    const before = requests
    await state.actions.prepare_hardware_beta_report.callback({ options: {
      wheel_sha256: 'a'.repeat(64), model_prefix: 'CLD', control: 'Safe Action',
      baseline: 'Off', requested: 'On', expected: 'On', observed: 'On',
      independent_evidence: 'redacted screenshot', restore: 'exact', result: 'pass',
    } })
    assert.equal(requests, before)
    const json = state.values.beta_report_json
    assert.ok(!json.includes('CLDprivate'))
    assert.equal(JSON.parse(json).candidate_version, '0.2.0b77')
    const validation = spawnSync(process.env.UCP_PYTHON, ['-c',
      'import json,sys; from decimator_net.beta_report import validate; validate(json.load(sys.stdin))'],
    { input: json, encoding: 'utf8' })
    assert.equal(validation.status, 0, validation.stderr)
  } finally { await instance.destroy(); globalThis.fetch = previous }
})
