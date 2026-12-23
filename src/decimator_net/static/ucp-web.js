
const ucpWindow = new Map();
function genericPanel(device) {
  if (device?.web_ucp) return device.web_ucp;
  if (!device || ['MD-HX','MD-LX'].includes(device.model)) return null;
  return {tabs:['Status'], rows:[], mode:'read-only', prefix:device.serial.slice(0,3)};
}
function renderUcp(panel, device, model) {
  const fixture = model.mode === 'fixture' && state.snapshot.source === 'ucp-offline-fixture';
  const hardware = model.mode === 'hardware-beta' && state.snapshot.hardware_beta && state.snapshot.hardware_beta_serial === device.serial;
  const banner = element('div','ucp-scope');
  banner.append(element('strong', fixture ? 'ucp-badge fixture' : hardware ? 'ucp-badge hardware' : 'ucp-badge',
    fixture ? 'OFFLINE FIXTURE · NO USB' : hardware ? 'HARDWARE BETA · PHYSICAL USB WRITES' : state.snapshot.source === 'fixture' ? 'JSON FIXTURE · READ ONLY' : 'LIVE STATUS · READ ONLY'));
  banner.append(element('span','', fixture ?
    'In-memory changes only. Adjust a control to change its value, select or enter its previous value to restore.' :
    hardware ? 'Authorized off-air equipment only. Green-enabled fields are candidate mappings, not hardware-certified. Record the value before editing; restore the original value afterward. Stop on any readback or restoration failure.' :
    'Physical controls are disabled for this model; launch the serial-specific hardware beta to test candidate mappings.'));
  panel.append(banner);
  if(state.snapshot.hardware_beta_serial===device.serial && state.snapshot.hardware_beta_hold) {
    panel.append(element("p","ucp-badge hardware","HARDWARE BETA HELD · restoration could not be verified. Stop testing; inspect the device before restarting the gateway."));
  }
  if(hardware && Object.keys(state.snapshot.hardware_beta_pending||{}).length) {
    const entries=Object.entries(state.snapshot.hardware_beta_pending).map(([field,value])=>field+': '+value);
    panel.append(element('p','ucp-note','Original field baselines awaiting operator restoration: '+entries.join(' · ')));
  }
  if(state.snapshot.hardware_beta_serial===device.serial && state.snapshot.last_live_report) {
    const evidence=element("details","ucp-note");
    evidence.append(element("summary","","Last hardware beta readback / restoration report"));
    evidence.append(element("pre","",JSON.stringify(state.snapshot.last_live_report,null,2)));
    panel.append(evidence);
  }
  panel.append(element('h2','',device.model + ' · ' + state.tab));
  if (state.tab === 'Status') {
    const overview=element('div','ucp-overview');
    field(overview,'Serial / prefix',device.serial+' / '+model.prefix);
    field(overview,'Connection', device.online ? (fixture ? 'Simulated online' : 'USB read') : (device.fleet_status || 'Offline'));
    if(device.error) field(overview,'Read status',device.error);
    if(!device.online && device.last_seen_at) field(overview,'Last successful read',device.last_seen_at);
    if(device.firmware && !model.rows.some(r=>r.field==='firmware-version')) field(overview,'Register version',device.firmware);
    panel.append(overview);
  }
  if(!device.online) panel.append(element('p','ucp-note','Device offline or registers unavailable. Any visible decoded values are from the last successful read.'));
  let rows=model.rows.filter(r=>r.tab===state.tab);
  if (state.tab === 'Layouts' || state.tab === 'Aspect') {
    const preview=device.configuration?.[state.tab === 'Layouts' ? 'layout_preview' : 'converter_preview'];
    if(preview?.svg) {
      const box=element('section','ucp-preview');
      box.append(element('h3','','Local fixture preview (not physical video)'));
      if(state.tab==='Layouts') box.append(element('p','ucp-note','Enable Show Border or Show Aspect to draw the window outlines or dimensions.'));
      const image=element('img',''); image.alt='Illustrative fixture geometry'; image.src='data:image/svg+xml,'+encodeURIComponent(preview.svg);
      box.append(image); panel.append(box);
    } else if(state.tab==='Layouts') panel.append(element('p','ucp-note','No local layout payload supplied. Geometry, selectors and preview are unavailable.'));
  }
  const getWindow=r=>r.field.match(/^(?:layout-)?window-(\d+)-/)?.[1];
  const windows=[...new Set(rows.map(getWindow).filter(Boolean))].sort((a,b)=>Number(a)-Number(b));
  if(windows.length>1) {
    const bar=element('div','ucp-window');
    const label=element('label','','Window');label.htmlFor='ucp-window-select';bar.append(label);
    const choice=element('select','editable-select');choice.id='ucp-window-select';
    for(const n of windows) choice.append(new Option('Window '+n,n));
    choice.value=windows.includes(ucpWindow.get(device.serial))?ucpWindow.get(device.serial):windows[0];
    choice.onchange=()=>{ucpWindow.set(device.serial,choice.value);render();};bar.append(choice);
    panel.append(bar);
    rows=rows.filter(r=>!getWindow(r)||getWindow(r)===choice.value);
  }
  if(!rows.length) {
    panel.append(element('p','ucp-note','No decoded rows available for this tab. Unsupported or unobserved controls are not actionable.'));
    return;
  }
  const grid=element('div','ucp-grid');
  for(const row of rows) {
    const label=element('label','field-label',row.label);
    const id='ucp-'+row.field;
    label.htmlFor=id;grid.append(label);
    const box=element('div','ucp-value');
    const options=row.options||[];
    const canEdit=device.online && row.editable && ((fixture && row.fixture_testable) || (hardware && row.live_testable));
    let input;
    if(options.length) {
      input=element('select','editable-select');
      for(const option of options) input.append(new Option(option.label,option.value));
      if(!options.some(o=>o.value===row.value)) input.append(new Option('Unknown / not decoded',''));
      input.value=options.some(o=>o.value===row.value)?row.value:'';
    } else {
      input=element('input','');input.type='text';input.value=row.value??'Unavailable';
    }
    input.id=id;input.dataset.field=row.field;input.disabled=!canEdit;
    box.append(input);
    if (canEdit) {
      if(hardware){ input.title='Mapped hardware beta, not verified on this firmware: '+(row.evidence || 'candidate'); label.classList.add('hardware-editable'); }
      input.addEventListener('change', () => {
        if (input.value !== String(row.value)) changeUcp(device,row,input.value);
      });
      if (input.tagName === 'INPUT') input.addEventListener('keydown', event => {
        if (event.key === 'Enter') { event.preventDefault(); input.blur(); }
      });
    } else {
      input.title = row.unavailable ? 'Not decoded / unsupported' : row.value == null ? 'Unknown / unavailable' : row.live_block_reason || 'Read only';
      input.setAttribute('aria-description', input.title);
    }
    grid.append(box);
  }
  panel.append(grid);
}
async function changeUcp(device,row,value) {
  const fixture=state.snapshot?.source==='ucp-offline-fixture'&&row.fixture_testable;
  const hardware=state.snapshot?.hardware_beta&&state.snapshot.hardware_beta_serial===device.serial&&device.web_ucp?.mode==='hardware-beta'&&row.live_testable;
  if(state.writing || state.transportError || !(fixture||hardware) || !device.online || !row.editable) return;
  const label=hardware?'Hardware beta':'Fixture';
  if(hardware&&!confirm('PHYSICAL USB WRITE: '+row.label+' from '+row.value+' to '+value+'. Confirm this is authorized off-air hardware and record the original value for restoration.')) { render(); return; }
  state.writing=true;
  byId('read-state').textContent=label+' write in progress…';
  for (const input of document.querySelectorAll('.ucp-value input, .ucp-value select')) input.disabled=true;
  try {
    const response=await apiFetch(hardware?'/api/ucp/live/control':'/api/ucp/fixture/control',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({serial:device.serial,field:row.field,value:String(value),...(hardware?{baseline:String(row.value),register_version:String(device.register_version)}:{})})});
    const result=await response.json();
    if(!response.ok) throw new Error((result.error||'HTTP '+response.status)+(result.report?' · '+JSON.stringify(result.report):''));
    const next=await apiFetch('/api/status',{cache:'no-store'});
    if(!next.ok) throw new Error('Refresh failed: '+next.status);
    state.snapshot=await next.json();
    const observed=state.snapshot.devices.find(d=>d.serial===device.serial)?.web_ucp?.rows.find(r=>r.field===row.field)?.value;
    if(String(observed)!==String(result.value)) throw new Error(label+' readback mismatch; actual value '+String(observed));
    state.writing=false;render();
    byId('read-state').textContent=label+' changed; reread '+row.field+': '+observed+(hardware&&result.restore_status!=='operator_restored_field'?' (restore '+(result.original_baseline??row.value)+' afterward)':'');
  } catch(error) {
    // The backend may have accepted the edit before the response was lost.
    try { const current=await apiFetch('/api/status',{cache:'no-store'}); if(current.ok) state.snapshot=await current.json(); } catch {}
    state.writing=false;
    render();
    byId('read-state').textContent=label+' change failed: '+error.message;
  }
}
