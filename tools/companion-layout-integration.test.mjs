// Run with UCP_PYTHON and UCP_COMPANION_ENTRY against an installed wheel.
import assert from 'node:assert/strict'
import { spawn, execFileSync } from 'node:child_process'
import { mkdtemp, writeFile, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createInterface } from 'node:readline'
import { fileURLToPath, pathToFileURL } from 'node:url'
import test from 'node:test'

test('Companion edits and restores a buffered layout fixture', {
  skip: !process.env.UCP_PYTHON || !process.env.UCP_COMPANION_ENTRY, timeout: 30000,
}, async () => {
  const { default: Instance } = await import(pathToFileURL(process.env.UCP_COMPANION_ENTRY).href)
  const directory = await mkdtemp(join(tmpdir(), 'ucp-layout-'))
  const image = join(directory, 'registers.bin')
  const payload = fileURLToPath(new URL('../tests/fixtures/synthetic-layout-4windows.bin', import.meta.url))
  const original = await readFile(payload)
  // Use a synthetic, normalized copy for reversible column action tests.
  const normalized = execFileSync(process.env.UCP_PYTHON, ['-c', `
import sys
from decimator_net.layout import encode_layout_fields
raw = sys.stdin.buffer.read()
fields = {'window-4c': 100, 'window-50': 400, 'window-54': 70, 'window-58': 6, 'window-59': 7}
sys.stdout.buffer.write(encode_layout_fields(raw, 4, {i: fields for i in range(4)}))
`], { input: original })
  await writeFile(join(directory, 'primary.bin'), normalized)
  const alternate = Buffer.from(normalized)
  alternate[0] = 1
  await writeFile(join(directory, 'alternate.bin'), alternate)
  const catalog = join(directory, 'catalog.json')
  await writeFile(catalog, JSON.stringify({ selected: [3, 4, 1], layouts: [
    { key: [3, 4, 1], payload: 'primary.bin' }, { key: [3, 4, 2], payload: 'alternate.bin' },
  ] }))
  const raw = Buffer.alloc(512)
  raw.write('GW')
  await writeFile(image, raw)
  const child = spawn(process.env.UCP_PYTHON, ['-m', 'decimator_net.ucp_fixture',
    '--image', `MQD001=${image}`, '--layout-catalog', `MQD001=${catalog}`, '--port', '0'],
  { stdio: ['ignore', 'pipe', 'inherit'] })
  const lines = createInterface({ input: child.stdout })
  let instance
  try {
    const line = await new Promise((resolve, reject) => {
      lines.once('line', resolve)
      child.once('error', reject)
      child.once('exit', code => reject(new Error(`Fixture exited ${code}`)))
    })
    const { port } = JSON.parse(line)
    const state = { actions: {}, feedbacks: {} }
    const context = { id: 'test', label: 'test', _isInstanceContext: true,
      setActionDefinitions(v) { state.actions = v }, setFeedbackDefinitions(v) { state.feedbacks = v },
      setPresetDefinitions() {}, setVariableDefinitions() {}, setVariableValues() {},
      updateStatus() {}, checkFeedbacks() {}, checkAllFeedbacks() {}, checkFeedbacksById() {}, saveConfig() {} }
    instance = new Instance(context)
    await instance.init({ baseUrl: `http://127.0.0.1:${port}`, serial: 'MQD001', pollInterval: 10000 }, false, {})
    for (let index = 1; index <= 4; index++) {
      for (const suffix of ['1c', '20', '24', '28', '2c', '30', '54', '59']) {
        const id = `ucp_layout_window_${index}_unlabeled_${suffix}`
        const row = instance.selectedDevice().configuration.ucp_controls
          .find(item => item.field === `layout-window-${index}-unlabeled-${suffix}`)
        assert.equal(state.actions[id], undefined)
        assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: row.value } }), true)
      }
    }
    const expectedOverlaps = JSON.parse(execFileSync(process.env.UCP_PYTHON, ['-c', `
import json, sys
from decimator_net.layout import overlay_overlap_flags
print(json.dumps(overlay_overlap_flags(sys.stdin.buffer.read(), 4)))
`], { input: normalized, encoding: 'utf8' }))
    for (const [window, flags] of expectedOverlaps.entries()) {
      for (const [overlay, flag] of flags.entries()) {
        const id = `ucp_layout_window_${window + 1}_overlay_${overlay + 1}_overlap`
        assert.equal(state.actions[id], undefined)
        assert.equal(state.feedbacks[id + '_matches'].callback({
          options: { value: flag ? 'overlap' : 'clear' },
        }), true)
      }
    }
    for (const field of ['meter_y', 'meter_span']) {
      const id = 'ucp_layout_window_2_' + field
      const row = instance.selectedDevice().configuration.ucp_controls
        .find(item => item.field === 'layout-window-2-' + field.replaceAll('_', '-'))
      const baseline = row.value
      const alternate = field === 'meter_y' ? '1' : (baseline === '0' ? '1' : '0')
      await state.actions[id].callback({ options: { value: alternate } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: alternate } }), true)
      await state.actions[id].callback({ options: { value: baseline } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: baseline } }), true)
    }
    for (const field of ['umd_x', 'umd_y', 'status_x', 'status_y']) {
      const id = 'ucp_layout_window_2_' + field
      const row = instance.selectedDevice().configuration.ucp_controls
        .find(item => item.field === 'layout-window-2-' + field.replaceAll('_', '-'))
      const baseline = row.value
      const alternate = baseline === '100' ? '101' : '100'
      await state.actions[id].callback({ options: { value: alternate } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: alternate } }), true)
      await state.actions[id].callback({ options: { value: baseline } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: baseline } }), true)
    }
    for (const field of ['umd_size', 'status_size']) {
      const id = 'ucp_layout_window_2_' + field
      const row = instance.selectedDevice().configuration.ucp_controls
        .find(item => item.field === 'layout-window-2-' + field.replaceAll('_', '-'))
      assert.equal(row.ucp_label, 'Size')
      const baseline = row.value
      const alternate = baseline === '1' ? '2' : '1'
      await state.actions[id].callback({ options: { value: alternate } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: alternate } }), true)
      await state.actions[id].callback({ options: { value: baseline } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: baseline } }), true)
    }
    for (const [field, alternate] of [['hd_in_aspect', '1'], ['sd_in_aspect', '1']]) {
      const id = 'ucp_layout_window_2_' + field
      const row = instance.selectedDevice().configuration.ucp_controls
        .find(row => row.field === 'layout-window-2-' + field.replaceAll('_', '-'))
      const baseline = row.value
      await state.actions[id].callback({ options: { value: alternate } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: alternate } }), true)
      await state.actions[id].callback({ options: { value: baseline } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: baseline } }), true)
    }
    const leftMatches = value => state.feedbacks.ucp_layout_window_1_left_matches.callback({ options: { value } })
    assert.equal(leftMatches('0'), true)
    await state.actions.ucp_layout_slot.callback({ options: { value: '2' } })
    assert.equal(leftMatches('1'), true)
    await state.actions.ucp_layout_slot.callback({ options: { value: '1' } })
    assert.equal(leftMatches('0'), true)
    const inputAspect = 'ucp_layout_show_input_aspect'
    for (const value of ['sd', 'hd']) {
      await state.actions[inputAspect].callback({ options: { value } })
      assert.equal(state.feedbacks[inputAspect + '_matches'].callback({ options: { value } }), true)
      assert.equal(instance.selectedDevice().configuration.layout_preview.settings['layout-show-input-aspect'], value)
    }
    for (const field of ['layout_show_border', 'layout_show_aspect']) {
      const id = 'ucp_' + field
      await state.actions[id].callback({ options: { value: '1' } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: '1' } }), true)
      assert.match(instance.selectedDevice().configuration.layout_preview.svg, field.endsWith('border') ? /stroke=/ : /<text /)
      await state.actions[id].callback({ options: { value: '0' } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: '0' } }), true)
    }
    for (const field of ['left_x', 'right_x', 'bar_width']) {
      const id = 'ucp_layout_window_2_' + field
      const row = instance.selectedDevice().configuration.ucp_controls
        .find(row => row.field === 'layout-window-2-' + field.replaceAll('_', '-'))
      const baseline = row.value
      const changed = String(Number(baseline) + (field === 'bar_width' ? -1 : 1))
      await state.actions[id].callback({ options: { value: changed } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: changed } }), true)
      await state.actions[id].callback({ options: { value: baseline } })
      assert.equal(state.feedbacks[id + '_matches'].callback({ options: { value: baseline } }), true)
    }
    const id = 'ucp_layout_window_1_right_inclusive'
    const matches = value => state.feedbacks[id + '_matches'].callback({ options: { value } })
    assert.equal(matches('959'), true)
    await state.actions[id].callback({ options: { value: '950' } })
    assert.equal(matches('950'), true)
    await state.actions[id].callback({ options: { value: '959' } })
    assert.equal(matches('959'), true)
    for (const field of ['x', 'y', 'width', 'height', 'border_x', 'border_y']) {
      const action = 'ucp_layout_window_1_' + field
      const row = instance.selectedDevice().configuration.ucp_controls
        .find(row => row.field === 'layout-window-1-' + field.replaceAll('_', '-'))
      const baseline = row.value
      const alternate = String(Number(baseline) + 1)
      await state.actions[action].callback({ options: { value: alternate } })
      assert.equal(state.feedbacks[action + '_matches'].callback({ options: { value: alternate } }), true)
      await state.actions[action].callback({ options: { value: baseline } })
      assert.equal(state.feedbacks[action + '_matches'].callback({ options: { value: baseline } }), true)
    }
    for (const axis of ['x', 'y']) {
      const action = 'ucp_layout_window_2_tally_' + axis
      const row = instance.selectedDevice().configuration.ucp_controls
        .find(row => row.field === 'layout-window-2-tally-' + axis)
      const baseline = row.value
      const alternate = String((Number(baseline) + 1) % 2048)
      await state.actions[action].callback({ options: { value: alternate } })
      assert.equal(state.feedbacks[action + '_matches'].callback({ options: { value: alternate } }), true)
      await state.actions[action].callback({ options: { value: baseline } })
      assert.equal(state.feedbacks[action + '_matches'].callback({ options: { value: baseline } }), true)
    }
    const tally = 'ucp_layout_window_2_tally_size_code'
    const baseline = instance.selectedDevice().configuration.ucp_controls
      .find(row => row.field === 'layout-window-2-tally-size-code').value
    const alternate = String((Number(baseline) + 1) % 64)
    await state.actions[tally].callback({ options: { value: alternate } })
    await state.actions[tally].callback({ options: { value: baseline } })
    assert.equal(state.feedbacks[tally + '_matches'].callback({ options: { value: baseline } }), true)
    const size = 'ucp_layout_window_2_tally_size'
    const displayed = String(Number(baseline) + 1)
    const otherSize = displayed === '64' ? '1' : '64'
    assert.equal(state.feedbacks[size + '_matches'].callback({ options: { value: displayed } }), true)
    await state.actions[size].callback({ options: { value: otherSize } })
    assert.equal(state.feedbacks[size + '_matches'].callback({ options: { value: otherSize } }), true)
    await state.actions[size].callback({ options: { value: displayed } })
    assert.equal(state.feedbacks[size + '_matches'].callback({ options: { value: displayed } }), true)
    assert.deepEqual(await readFile(payload), original)
  } finally {
    await instance?.destroy()
    lines.close()
    child.kill()
    await rm(directory, { recursive: true, force: true })
  }
})
