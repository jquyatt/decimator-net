import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdtemp, writeFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import { pathToFileURL } from 'node:url'
import test from 'node:test'

test('Companion selects stock layout labels and restores the exact selector byte', {
  skip: !process.env.UCP_PYTHON || !process.env.UCP_COMPANION_ENTRY, timeout: 30000,
}, async () => {
  const { default: Instance } = await import(pathToFileURL(process.env.UCP_COMPANION_ENTRY).href)
  const directory = await mkdtemp(join(tmpdir(), 'ucp-layout-menu-'))
  const image = join(directory, 'registers.bin')
  const raw = Buffer.alloc(512)
  raw.write('GW')
  raw[0x36] = 0xe0
  await writeFile(image, raw)
  const child = spawn(process.env.UCP_PYTHON, ['-m', 'decimator_net.ucp_fixture',
    '--image', `MQD001=${image}`, '--port', '0'], { stdio: ['ignore', 'pipe', 'inherit'] })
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
    await instance.init({ baseUrl: `http://127.0.0.1:${port}`, serial: 'MQD001', pollInterval: 10000 }, false, {})
    const id = 'ucp_layout'
    const choices = state.actions[id].options[0].choices
    assert.equal(choices.length, 32)
    assert.equal(choices[0].label, '1 - 100% no Border')
    assert.equal(choices[8].label, '9 - Custom')
    assert.equal(choices[31].label, '32 - Left to Right')
    for (const value of ['9', '32', '1']) {
      await state.actions[id].callback({ options: { value } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value } }), true)
      const expected = Buffer.from(raw)
      expected[0x36] |= Number(value) - 1
      assert.equal(instance.selectedDevice().configuration.raw_registers_hex, expected.toString('hex'))
    }
  } finally {
    await instance?.destroy()
    lines.close()
    child.kill()
    await rm(directory, { recursive: true, force: true })
  }
})
