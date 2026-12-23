import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdtemp, writeFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import { pathToFileURL } from 'node:url'
import test from 'node:test'

test('Companion synchronizes and restores local converter previews', {
  skip: !process.env.UCP_PYTHON || !process.env.UCP_COMPANION_ENTRY, timeout: 30000,
}, async () => {
  const { default: Instance } = await import(pathToFileURL(process.env.UCP_COMPANION_ENTRY).href)
  const directory = await mkdtemp(join(tmpdir(), 'ucp-preview-'))
  const image = join(directory, 'registers.bin')
  const raw = Buffer.alloc(512)
  raw.write('GW')
  Buffer.from('0140ee58', 'hex').copy(raw, 0x10)
  raw[0x22] = 4
  raw[0x23] = 2
  await writeFile(image, raw)
  const child = spawn(process.env.UCP_PYTHON, ['-m', 'decimator_net.ucp_fixture',
    '--image', `KPA001=${image}`, '--port', '0'], { stdio: ['ignore', 'pipe', 'inherit'] })
  const lines = createInterface({ input: child.stdout })
  let instance
  try {
    const line = await new Promise((resolve, reject) => {
      lines.once('line', resolve)
      child.once('error', reject)
      child.once('exit', code => reject(new Error(`Fixture exited ${code}`)))
    })
    const { port } = JSON.parse(line)
    const state = {}
    const context = { id: 'test', label: 'test', _isInstanceContext: true,
      setActionDefinitions(v) { state.actions = v }, setFeedbackDefinitions(v) { state.feedbacks = v },
      setPresetDefinitions() {}, setVariableDefinitions() {}, setVariableValues() {},
      updateStatus() {}, checkFeedbacks() {}, checkAllFeedbacks() {}, checkFeedbacksById() {}, saveConfig() {} }
    instance = new Instance(context)
    await instance.init({ baseUrl: `http://127.0.0.1:${port}`, serial: 'KPA001', pollInterval: 10000 }, false, {})
    const change = async (field, value) => {
      const id = 'ucp_' + field.replaceAll('-', '_')
      await state.actions[id].callback({ options: { value } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value } }), true)
    }
    const matches = (field, value) => state.feedbacks['ucp_' + field.replaceAll('-', '_') + '_matches']
      .callback({ options: { value } })
    await change('aspect-preview', '1')
    assert.equal(matches('output-mode-preview-input', '5'), true)
    assert.equal(matches('output-mode-preview-output', '6'), true)
    await change('scaler-source', 'hdmi')
    assert.equal(matches('output-mode-preview-input', '7'), true)
    await change('scaler-source', 'sdi')
    assert.equal(matches('output-mode-preview-input', '5'), true)
    await change('aspect-preview', '0')
    const observed = instance.selectedDevice().configuration.raw_registers_hex
    assert.equal(observed, raw.toString('hex'))
  } finally {
    await instance?.destroy()
    lines.close()
    child.kill()
    await rm(directory, { recursive: true, force: true })
  }
})
