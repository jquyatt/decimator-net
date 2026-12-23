
const ucpWindow = new Map();
function genericPanel(device) {
  if (device?.web_ucp) return device.web_ucp;
  if (!device || ['MD-HX','MD-LX'].includes(device.model)) return null;
  return {tabs:['Status'], rows:[], mode:'read-only', prefix:device.serial.slice(0,3)};
}
function renderUcp(panel, device, model) {
  const fixture = model.mode === 'fixture' && state.snapshot.source === 'ucp-offline-fixture';
  const banner = element('div','ucp-scope');
  banner.append(element('strong', fixture ? 'ucp-badge fixture' : 'ucp-badge',
    fixture ? 'OFFLINE FIXTURE · NO USB' : state.snapshot.source === 'fixture' ? 'JSON FIXTURE · READ ONLY' : 'LIVE STATUS · READ ONLY'));
  banner.append(element('span','', fixture ?
    'In-memory changes only. Adjust a control to change its value, select or enter its previous value to restore.' :
    'Physical controls are disabled for this model; no generic USB writes.'));
  panel.append(banner);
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
    const canEdit=fixture && device.online && row.editable && row.fixture_testable;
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
      input.addEventListener('change', () => {
        if (input.value !== String(row.value)) changeUcp(device,row,input.value);
      });
      if (input.tagName === 'INPUT') input.addEventListener('keydown', event => {
        if (event.key === 'Enter') { event.preventDefault(); input.blur(); }
      });
    } else {
      input.title = row.unavailable ? 'Not decoded / unsupported' : row.value == null ? 'Unknown / unavailable' : 'Read only';
      input.setAttribute('aria-description', input.title);
    }
    grid.append(box);
  }
  panel.append(grid);
}
async function changeUcp(device,row,value) {
  if(state.writing || state.transportError || state.snapshot?.source !== 'ucp-offline-fixture' || !device.online || !row.editable || !row.fixture_testable) return;
  state.writing=true;
  byId('read-state').textContent='Changing fixture control…';
  for (const input of document.querySelectorAll('.ucp-value input, .ucp-value select')) input.disabled=true;
  try {
    const response=await apiFetch('/api/ucp/fixture/control',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({serial:device.serial,field:row.field,value:String(value)})});
    const result=await response.json();
    if(!response.ok) throw new Error(result.error||'HTTP '+response.status);
    const next=await apiFetch('/api/status',{cache:'no-store'});
    if(!next.ok) throw new Error('Refresh failed: '+next.status);
    state.snapshot=await next.json();
    const observed=state.snapshot.devices.find(d=>d.serial===device.serial)?.web_ucp?.rows.find(r=>r.field===row.field)?.value;
    if(String(observed)!==String(result.value)) throw new Error('Fixture readback mismatch; actual value '+String(observed));
    state.writing=false;render();
    byId('read-state').textContent='Fixture changed; reread '+row.field+': '+observed;
  } catch(error) {
    // The backend may have accepted the edit before the response was lost.
    try { const current=await apiFetch('/api/status',{cache:'no-store'}); if(current.ok) state.snapshot=await current.json(); } catch {}
    state.writing=false;
    render();
    byId('read-state').textContent='Fixture change failed: '+error.message;
  }
}
