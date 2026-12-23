import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdtemp, writeFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import { pathToFileURL } from 'node:url'
import test from 'node:test'

test('Companion applies and restores a uniform offline graticule preset', {
  skip: !process.env.UCP_PYTHON || !process.env.UCP_COMPANION_ENTRY, timeout: 30000,
}, async () => {
  const { default: Instance } = await import(pathToFileURL(process.env.UCP_COMPANION_ENTRY).href)
  const directory = await mkdtemp(join(tmpdir(), 'ucp-graticule-'))
  const image = join(directory, 'registers.bin')
  const raw = Buffer.alloc(512)
  raw.write('GW')
  const geometry = Buffer.from('0a0abebe1414b4b4', 'hex')
  for (let i = 0; i < 4; i++) geometry.copy(raw, 0x80 + 8*i)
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
    const windowId = 'ucp_window_4_graticule_preset'
    assert.deepEqual(state.actions[windowId].options[0].choices.map(x => x.label),
      ['Anamorphic', '16:9 LB on 4:3', '4:3 PB on 16:9'])
    await state.actions[windowId].callback({ options: { value: 'letterbox' } })
    assert.equal(state.feedbacks[windowId + '_matches'].callback({ options: { value: 'letterbox' } }), true)
    let windowBytes = Buffer.from(instance.selectedDevice().configuration.raw_registers_hex, 'hex')
    assert.deepEqual(windowBytes.subarray(0, 0x98), raw.subarray(0, 0x98))
    assert.deepEqual(windowBytes.subarray(0xa0), raw.subarray(0xa0))
    await state.actions[windowId].callback({ options: { value: 'anamorphic' } })
    assert.equal(instance.selectedDevice().configuration.raw_registers_hex, raw.toString('hex'))
    const id = 'ucp_graticule_all_preset'
    for (const value of ['letterbox', 'pillarbox', 'anamorphic']) {
      await state.actions[id].callback({ options: { value } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value } }), true)
      const observed = Buffer.from(instance.selectedDevice().configuration.raw_registers_hex, 'hex')
      assert.deepEqual(observed.subarray(0, 0x80), raw.subarray(0, 0x80))
      assert.deepEqual(observed.subarray(0xa0), raw.subarray(0xa0))
    }
    assert.equal(instance.selectedDevice().configuration.raw_registers_hex, raw.toString('hex'))
  } finally {
    await instance?.destroy()
    lines.close()
    child.kill()
    await rm(directory, { recursive: true, force: true })
  }
})

test('Companion restores custom graticule geometry on converter and multiview fixtures', {
  skip: !process.env.UCP_PYTHON || !process.env.UCP_COMPANION_ENTRY, timeout: 30000,
}, async () => {
  const { default: Instance } = await import(pathToFileURL(process.env.UCP_COMPANION_ENTRY).href)
  const directory = await mkdtemp(join(tmpdir(), 'ucp-converter-graticule-'))
  try {
    for (const prefix of ['CPA', 'KPA', 'MQD']) {
      const image = join(directory, prefix + '.bin')
      const raw = Buffer.alloc(512, 0xa5)
      raw.write('GW')
      const multiview = prefix === 'MQD'
      if (multiview) Buffer.from([12, 14, 180, 182, 22, 24, 170, 172]).copy(raw, 0x80)
      else {
        Buffer.from([12, 14, 180, 182]).copy(raw, 0x51)
        Buffer.from([22, 24, 170, 172]).copy(raw, 0x56)
      }
      await writeFile(image, raw)
      const child = spawn(process.env.UCP_PYTHON, ['-m', 'decimator_net.ucp_fixture',
        '--image', `${prefix}001=${image}`, '--port', '0'], { stdio: ['ignore', 'pipe', 'inherit'] })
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
        await instance.init({ baseUrl: `http://127.0.0.1:${port}`, serial: prefix + '001', pollInterval: 10000 }, false, {})
        const id = multiview ? 'ucp_window_1_graticule_preset' : 'ucp_graticule_preset'
        const labels = state.actions[id].options[0].choices.map(x => x.label)
        assert.equal(labels.at(-1), 'Restore initial local geometry')
        assert.equal(labels.length, 4)
        for (const value of ['letterbox', 'pillarbox', 'anamorphic', 'local-baseline']) {
          await state.actions[id].callback({ options: { value } })
          assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value } }), true)
          const observed = Buffer.from(instance.selectedDevice().configuration.raw_registers_hex, 'hex')
          const ranges = multiview ? [[0x80, 0x88]] : [[0x51, 0x55], [0x56, 0x5a]]
          const untouched = Buffer.from(observed)
          for (const [start, end] of ranges) raw.copy(untouched, start, start, end)
          assert.deepEqual(untouched, raw)
        }
        assert.equal(instance.selectedDevice().configuration.raw_registers_hex, raw.toString('hex'))
      } finally {
        await instance?.destroy()
        lines.close()
        child.kill()
      }
    }
  } finally {
    await rm(directory, { recursive: true, force: true })
  }
})
