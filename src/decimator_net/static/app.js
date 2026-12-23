const HX_TABS = ["Status", "Control", "Scaling/TPG", "Aspect", "Audio", "Audio Meters", "Graticules", "Text Overlays", "Setup"];
const LX_TABS = ["Status", "Control", "Setup"];
const state = { snapshot: null, serial: null, tab: "Status", writing: false, aspectPreview: true, openSelectMenu: null };
const EDITABLE_SELECTOR = 'input, select, textarea, [contenteditable="true"]';
const STATUS_REFRESH_INTERVAL_MS = 250;
const profileDrafts = new Map();
const profileResults = new Map();
const byId = id => document.getElementById(id);

function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = sessionStorage.getItem("decimator-net-api-token");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  return fetch(url, { ...options, headers });
}

function element(tag, className, value) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (value !== undefined && value !== null) node.textContent = String(value);
  return node;
}

function field(grid, label, value, select = false) {
  grid.append(element("div", "field-label", label));
  const text = value === null || value === undefined || value === "" ? "—" : value;
  grid.append(element("div", `control-value${select ? " select-like" : ""}${text === "—" ? " unknown" : ""}`, text));
}
function umdDiagnostics(configuration) {
  const registers = String(configuration.raw_registers_hex ?? "");
  if (registers.length < 0xd0 * 2 || !/^[0-9a-f]+$/i.test(registers)) return { bytes: "", text: "" };
  const bytes = registers.slice(0xc0 * 2, 0xd0 * 2).match(/.{2}/g)?.map(byte => Number.parseInt(byte, 16)) ?? [];
  if (bytes.length !== 16) return { bytes: "", text: "" };
  let length = bytes.length;
  while (length > 0 && bytes[length - 1] === 0x20) length -= 1;
  const text = bytes.slice(0, length).map(byte => {
    if (byte === 0x5c) return "\\\\";
    if (byte >= 0x20 && byte <= 0x7e) return String.fromCharCode(byte);
    return `\\x${byte.toString(16).padStart(2, "0").toUpperCase()}`;
  }).join("");
  return { bytes: bytes.map(byte => byte.toString(16).padStart(2, "0").toUpperCase()).join(" "), text };
}
const LX_MODES = ["Auto Select", "SDI to HDMI / HDMI to SDI", "SDI to HDMI and SDI", "HDMI to HDMI and SDI"];
const HX_SOURCES = ["sdi_input", "hdmi_input", "scaler"];
const HX_SOURCE_LABELS = ["SDI IN", "HDMI IN", "Scaler/TPG"];
const HX_HDMI_TYPE_CODES = ["DVI_RGB_444", "HDMI_RGB_444_2ch", "HDMI_YCbCr_444_2ch", "HDMI_YCbCr_422_2ch", "HDMI_RGB_444_8ch", "HDMI_YCbCr_444_8ch", "HDMI_YCbCr_422_8ch"];
const HX_HDMI_TYPE_LABELS = ["DVI RGB 4:4:4", "HDMI RGB 4:4:4, 2 channels", "HDMI YCbCr 4:4:4, 2 channels", "HDMI YCbCr 4:2:2, 2 channels", "HDMI RGB 4:4:4, 8 channels", "HDMI YCbCr 4:4:4, 8 channels", "HDMI YCbCr 4:2:2, 8 channels"];
const HX_SCALER_REFERENCES = ["source", "free_run", "sdi_input", "hdmi_input"];
const HX_SCALER_REFERENCE_LABELS = ["Source", "Free Run", "SDI IN", "HDMI IN"];
const HX_LCD_OFF_TIMES = ["5 seconds", "15 seconds", "30 seconds", "1 minute", "5 minutes", "10 minutes", "30 minutes", "NEVER"];
const HX_LCD_OFF_CODES = ["T_5s", "T_15s", "T_30s", "T_1m", "T_5m", "T_10m", "T_30m", "NEVER"];
const HX_OVERLAY_TARGETS = ["sdi_input", "hdmi_input", "scaler", "none"];
const HX_OVERLAY_TARGET_LABELS = ["SDI IN", "HDMI IN", "Scaler/TPG", "None"];
const LEGACY_BACKGROUND_CODES = [0, ...Array.from({length: 17}, (_, index) => index + 8)];
function backgroundMenuIndex(config, optionKey, rawKey) {
  const optionCode = config[optionKey];
  if (Number.isInteger(optionCode)) return optionCode;
  const rawCode = Number(config[rawKey]);
  if (rawCode === 0) return 0;
  return rawCode >= 8 && rawCode <= 31 ? rawCode - 7 : -1;
}
function selectField(grid, labelText, id, options, currentIndex, device, url, key, success, extraPayload = {}, valueCodes = null) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  grid.append(label);
  const select = element("select", "editable-select");
  select.id = id;
  for (const [index, option] of options.entries()) select.append(new Option(option, String(index)));
  if (currentIndex < 0) select.append(new Option("Unknown", "-1"));
  select.value = String(currentIndex);
  select.disabled = state.snapshot?.source === "fixture" || currentIndex < 0;
  select.onchange = async () => {
      const menuIndex = Number(select.value);
      const requested = valueCodes ? valueCodes[menuIndex] : menuIndex;
    state.writing = true;
    select.disabled = true;
    byId("read-state").textContent = `Writing ${labelText}…`;
    try {
      const response = await apiFetch(url, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, ...(url === "/api/hx/test-audio" ? {output: id.includes("sdi") ? "sdi" : "hdmi"} : {}), ...extraPayload, [key]: requested})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      state.snapshot.devices[position] = result;
      state.writing = false;
      render();
      byId("read-state").textContent = `${success} verified`;
    } catch (error) {
      select.value = String(currentIndex);
      byId("read-state").textContent = `Write failed: ${error.message}`;
    } finally { state.writing = false; select.disabled = false; }
  };
  grid.append(select);
}
function numberField(grid, labelText, id, currentValue, minimum, maximum, device, url, key, success, step = 1) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  grid.append(label);
  const input = element("input", "editable-select");
  input.type = "number";
  input.id = id;
  input.min = String(minimum);
  input.max = String(maximum);
  input.step = String(step);
  input.value = String(currentValue);
  input.disabled = state.snapshot?.source === "fixture" || currentValue === null || currentValue === undefined;
  input.onchange = async () => {
    const requested = Number(input.value);
    const stepsFromMinimum = (requested - minimum) / step;
    if (!Number.isFinite(requested) || requested < minimum || requested > maximum
        || Math.abs(stepsFromMinimum - Math.round(stepsFromMinimum)) > 1e-8) {
      input.value = String(currentValue);
      return;
    }
    state.writing = true;
    input.disabled = true;
    byId("read-state").textContent = `Writing ${labelText}…`;
    try {
      const response = await apiFetch(url, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, [key]: requested})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      state.snapshot.devices[position] = result;
      state.writing = false;
      render();
      byId("read-state").textContent = `${success} verified`;
    } catch (error) {
      input.value = String(currentValue);
      byId("read-state").textContent = `Write failed: ${error.message}`;
    } finally { state.writing = false; input.disabled = false; }
  };
  grid.append(input);
}
function actionButtonField(grid, labelText, id, device, url, success) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  grid.append(label);
  const button = element("button", "editable-select", "Apply preset");
  button.id = id;
  button.type = "button";
  button.disabled = state.snapshot?.source === "fixture" || state.writing;
  button.onclick = async () => {
    state.writing = true;
    button.disabled = true;
    byId("read-state").textContent = `Applying ${labelText}…`;
    try {
      const response = await apiFetch(url, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      state.snapshot.devices[position] = result;
      state.writing = false;
      render();
      byId("read-state").textContent = `${success} verified`;
    } catch (error) {
      byId("read-state").textContent = `Write failed: ${error.message}`;
    } finally { state.writing = false; button.disabled = false; }
  };
  grid.append(button);
}
function textInputField(grid, labelText, id, currentValue, device, url, success) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  grid.append(label);
  const controls = element("div", "text-input-row");
  const input = element("input", "editable-select");
  input.type = "text";
  input.id = id;
  input.maxLength = 16;
  input.minLength = 0;
  input.pattern = "[ -~]{0,16}";
  input.value = String(currentValue ?? "");
  input.disabled = state.snapshot?.source === "fixture" || state.writing;
  const button = element("button", "editable-select", "Save text");
  button.type = "button";
  button.disabled = input.disabled;
  button.onclick = async () => {
    const requested = input.value;
    if (requested.length > 16 || /[^ -~]/.test(requested)) {
      byId("read-state").textContent = "UMD text must be at most 16 printable ASCII characters";
      return;
    }
    state.writing = true;
    input.disabled = true;
    button.disabled = true;
    byId("read-state").textContent = "Writing HX UMD text…";
    try {
      const response = await apiFetch(url, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, text: requested})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      state.snapshot.devices[position] = result;
      state.writing = false;
      render();
      byId("read-state").textContent = `${success} verified`;
    } catch (error) {
      byId("read-state").textContent = `Write failed: ${error.message}`;
    } finally { state.writing = false; input.disabled = false; button.disabled = false; }
  };
  controls.append(input, button);
  grid.append(controls);
}
function audioMeterSelectField(grid, labelText, id, labels, values, currentValue, device, setting, success) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  grid.append(label);
  const select = element("select", "editable-select");
  select.id = id;
  for (const [index, option] of labels.entries()) select.append(new Option(option, String(index)));
  const currentIndex = values.findIndex(value => value === currentValue);
  if (currentIndex < 0) select.append(new Option("Unknown", "-1"));
  select.value = String(currentIndex);
  select.disabled = state.snapshot?.source === "fixture" || currentIndex < 0;
  select.onchange = async () => {
    const requestedIndex = Number(select.value);
    const requested = values[requestedIndex];
    if (requested === undefined) return;
    state.writing = true;
    select.disabled = true;
    byId("read-state").textContent = `Writing ${labelText}…`;
    try {
      const response = await apiFetch("/api/hx/audio-meters", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, field: setting, value: requested})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      state.snapshot.devices[position] = result;
      state.writing = false;
      render();
      byId("read-state").textContent = `${success} verified`;
    } catch (error) {
      select.value = String(currentIndex);
      byId("read-state").textContent = `Write failed: ${error.message}`;
    } finally { state.writing = false; select.disabled = false; }
  };
  grid.append(select);
}
function audioMeterNumberField(grid, labelText, id, currentValue, minimum, maximum, step, device, setting, success) {
  const label = element("label", "field-label", labelText);
  label.htmlFor = id;
  grid.append(label);
  const input = element("input", "editable-select");
  input.type = "number";
  input.id = id;
  input.min = String(minimum);
  input.max = String(maximum);
  input.step = String(step);
  input.value = String(currentValue);
  input.disabled = state.snapshot?.source === "fixture" || currentValue === null || currentValue === undefined;
  input.onchange = async () => {
    const requested = Number(input.value);
    const stepPosition = (requested - minimum) / step;
    if (!Number.isFinite(requested) || requested < minimum || requested > maximum
        || Math.abs(stepPosition - Math.round(stepPosition)) > 1e-8) {
      input.value = String(currentValue);
      return;
    }
    state.writing = true;
    input.disabled = true;
    byId("read-state").textContent = `Writing ${labelText}…`;
    try {
      const response = await apiFetch("/api/hx/audio-meters", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, field: setting, value: requested})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
      const position = state.snapshot.devices.findIndex(item => item.serial === device.serial);
      state.snapshot.devices[position] = result;
      state.writing = false;
      render();
      byId("read-state").textContent = `${success} verified`;
    } catch (error) {
      input.value = String(currentValue);
      byId("read-state").textContent = `Write failed: ${error.message}`;
    } finally { state.writing = false; input.disabled = false; }
  };
  grid.append(input);
}
function lxModeField(grid, device) {
  selectField(grid, "Output", "lx-output-mode", LX_MODES,
    LX_MODES.indexOf(device.configuration?.output_mode), device,
    "/api/lx/output-mode", "mode", "MD-LX output mode");
}

function heading(grid, name) { grid.append(element("h2", "section-heading", name)); }
function note(grid, text) { grid.append(element("p", "note", text)); }
function currentDevice() { return state.snapshot?.devices?.find(d => d.serial === state.serial) || null; }
function display(input) { return input?.display ?? "—"; }
function titleCase(value) { return value ? value.replaceAll("_", " ").replace(/\b\w/g, c => c.toUpperCase()).replace(/\bHdmi\b/g, "HDMI").replace(/\bSdi\b/g, "SDI") : null; }

function renderStatus(panel, device) {
  const grid = element("div", "form-grid");
  field(grid, "Custom Name", device.custom_name || "");
  field(grid, "Firmware Version", device.firmware);
  field(grid, "SDI Input Status", display(device.inputs?.sdi));
  field(grid, "HDMI Input Status", display(device.inputs?.hdmi));
  panel.append(grid);
  if (device.model === "MD-HX") {
    const summary = element("section", "signal-summary");
    summary.append(element("h2", "", "Observed signal path"));
    const hx = device.inputs?.hdmi?.display || "unknown";
    const lx = state.snapshot?.devices?.find(d => d.model === "MD-LX");
    summary.append(element("p", "", `HX HDMI input: ${hx}. ${lx?.online ? `LX HDMI input: ${display(lx.inputs?.hdmi)}.` : "LX status unavailable."} These are measured inputs; output routing is shown under Control.`));
    panel.append(summary);
  }
}

function renderControl(panel, device) {
  const grid = element("div", "form-grid");
  const config = device.configuration || {};
  if (device.model === "MD-HX") {
    heading(grid, "Output Routing");
    selectField(grid, "SDI Output Source", "hx-sdi-source", HX_SOURCE_LABELS,
      HX_SOURCES.indexOf(config.sdi_output_source), device,
      "/api/hx/sdi-output-source", "source", "MD-HX SDI route");
    selectField(grid, "HDMI Output Source", "hx-hdmi-source", HX_SOURCE_LABELS,
      HX_SOURCES.indexOf(config.hdmi_output_source), device,
      "/api/hx/hdmi-output-source", "source", "MD-HX HDMI route");
    selectField(grid, "Scaler Source", "hx-scaler-source", HX_SOURCE_LABELS.slice(0, 2),
      HX_SOURCES.slice(0, 2).indexOf(config.scaler_source), device,
      "/api/hx/scaler-source", "source", "MD-HX scaler source");
    selectField(grid, "Scaler Reference", "hx-scaler-reference", HX_SCALER_REFERENCE_LABELS,
      HX_SCALER_REFERENCES.indexOf(config.scaler_reference), device,
      "/api/hx/scaler-reference", "reference", "MD-HX scaler reference");
    selectField(grid, "Apply Overlays To", "hx-overlay-target", HX_OVERLAY_TARGET_LABELS,
      HX_OVERLAY_TARGETS.indexOf(config.overlay_target), device,
      "/api/hx/overlay-target", "target", "MD-HX overlay target");
    heading(grid, "Output Settings");
    selectField(grid, "HDMI Output Type", "hx-hdmi-type", HX_HDMI_TYPE_LABELS,
      HX_HDMI_TYPE_CODES.indexOf(config.hdmi_output_type), device,
      "/api/hx/hdmi-output-type", "code", "MD-HX HDMI output type");
    selectField(grid, "3G-SDI Output Level", "hx-output-3g-b", ["A", "B"],
      Number(Boolean(config.output_3g_b)), device,
      "/api/hx/output-3g-b", "level", "MD-HX 3G-SDI output level");
    selectField(grid, "Output 1 Loop Enable", "hx-output-1-loop", ["Off", "On"],
      Number(Boolean(config.loop_enable)), device,
      "/api/hx/output-1-loop", "enabled", "MD-HX Output 1 loop");
    note(grid, "HX V2 output routing uses corrected register offsets. HDMI and SDI routes were checked against the LX inputs and restored. Overlay destination and UMD enable were checked visually through the scaler output.");
  } else {
    heading(grid, "Output Routing");
    lxModeField(grid, device);
    note(grid, "Auto Select is a configured mode. Its active route depends on the available input signal.");
  }
  panel.append(grid);
}

function renderScaling(panel, device) {
  const grid = element("div", "form-grid");
  heading(grid, "Scaling");
  const config = device.configuration || {};
  const formats = config.scaler_output_format_options || [];
  if (formats.length) selectField(grid, "Output Format", "hx-scaler-format", formats,
    formats.indexOf(config.scaler_output_format), device,
    "/api/hx/scaler-output-format", "code", "MD-HX scaler format");
  else field(grid, "Output Format", config.scaler_output_format, true);
  selectField(grid, "1080i Input as 1080psf", "hx-1080i-as-psf", ["Off", "On"],
    Number(Boolean(config.psf_in_enable)), device,
    "/api/hx/1080i-as-psf", "enabled", "MD-HX 1080i/PSF setting");
  const filterOptions = config.horizontal_filter_options || [];
  if (filterOptions.length) selectField(grid, "Horizontal Filter", "hx-horizontal-filter", filterOptions,
    filterOptions.indexOf(config.horizontal_filter), device,
    "/api/hx/horizontal-filter", "code", "MD-HX horizontal filter");
  else field(grid, "Horizontal Filter", titleCase(config.horizontal_filter));
  numberField(grid, "Motion Detect Level (0–1023)", "hx-motion-detect-level", config.motion_detect_level,
    0, 1023, device, "/api/hx/motion-detect-level", "level", "MD-HX motion detect level");
  field(grid, "Scaler Routed to an Output", device.configuration?.scaler_routed === undefined ? null : device.configuration.scaler_routed ? "Yes" : "No");
  selectField(grid, "Horizontal Flip", "hx-horizontal-flip", ["Off", "On"],
    Number(Boolean(config.horizontal_flip)), device,
    "/api/hx/horizontal-flip", "enabled", "MD-HX horizontal flip");
  selectField(grid, "Vertical Flip", "hx-vertical-flip", ["Off", "On"],
    Number(Boolean(config.vertical_flip)), device,
    "/api/hx/vertical-flip", "enabled", "MD-HX vertical flip");
  note(grid, "Horizontal Filter was changed to High and restored to Auto. Motion Detect Level was tested at 0 and 1023 during moving HDMI playback, then restored to 32. Readbacks passed and the input stayed locked, though single frames did not establish a clear threshold-specific picture change. Both controls use fresh register readback. Horizontal and vertical flips were checked visibly and restored Off. The configured scaler format does not establish the actual format on either output.");
  heading(grid, "Test Pattern Generator");
  selectField(grid, "Enabled", "hx-tpg-enabled", ["Off", "On"],
    Number(Boolean(config.tpg_enabled)), device,
    "/api/hx/tpg-enabled", "enabled", "MD-HX test pattern generator");
  if (config.tpg_pattern_options?.length) selectField(grid, "Pattern", "hx-tpg-pattern",
    config.tpg_pattern_options, config.tpg_pattern_code, device,
    "/api/hx/tpg-pattern", "code", "MD-HX test pattern");
  else field(grid, "Pattern", config.tpg_pattern);
  const audioOptions = config.test_audio_options || [];
  selectField(grid, "SDI Test Audio", "hx-sdi-test-audio", audioOptions,
    audioOptions.indexOf(config.sdi_test_audio), device,
    "/api/hx/test-audio", "code", "SDI test audio");
  selectField(grid, "HDMI Test Audio", "hx-hdmi-test-audio", audioOptions,
    audioOptions.indexOf(config.hdmi_test_audio), device,
    "/api/hx/test-audio", "code", "HDMI test audio");
  note(grid, "TPG On/Off and the Black pattern were checked on the capture card. Other pattern names follow the MD-HX manual menu order; their pictures have not been checked individually.");
  panel.append(grid);
}
function renderSetup(panel, device) {
  const grid = element("div", "form-grid");
  heading(grid, "Device");
  field(grid, "Model", device.model);
  field(grid, "Serial", device.serial);
  field(grid, "Firmware Version", device.firmware);
  if (device.model === "MD-HX") {
    selectField(grid, "Auto Save Settings Enable", "hx-auto-save", ["Off", "On"],
      Number(Boolean(device.configuration?.auto_save)), device,
      "/api/hx/auto-save", "enabled", "MD-HX Auto Save setting");
    const lcdCode = HX_LCD_OFF_CODES.indexOf(device.configuration?.lcd_off_time);
    selectField(grid, "LCD Off Time", "hx-lcd-off-time", HX_LCD_OFF_TIMES,
      lcdCode, device, "/api/hx/lcd-off-time", "code", "MD-HX LCD off time");
    selectField(grid, "Back to Status Time", "hx-return-to-status-time",
      device.configuration?.return_to_status_time_options || HX_LCD_OFF_TIMES,
      Number(device.configuration?.return_to_status_time_code ?? 0), device,
      "/api/hx/return-to-status-time", "code", "MD-HX Back to Status time");
    note(grid, "These settings are written to the HX and verified by a fresh register read. LCD Off Time controls the front panel backlight timeout.");
  }
  heading(grid, "Configuration Profile");
  const profileLabel = element("label", "field-label", "Profile JSON");
  profileLabel.htmlFor = "device-profile-json";
  grid.append(profileLabel);
  const profileArea = element("textarea", "editable-select");
  profileArea.id = "device-profile-json";
  profileArea.rows = 10;
  profileArea.spellcheck = false;
  profileArea.value = profileDrafts.get(device.serial) ?? "";
  profileArea.oninput = () => profileDrafts.set(device.serial, profileArea.value);
  function setProfileDraft(json) {
    profileDrafts.set(device.serial, json);
    if (state.serial === device.serial) {
      const editor = byId("device-profile-json");
      if (editor) editor.value = json;
    }
  }
  profileArea.placeholder = JSON.stringify({
    format: "decimator-net-profile", version: 1, model: device.model, name: "My setup",
    steps: [{ control: device.model === "MD-LX" ? "/api/lx/output-mode" : "/api/hx/hdmi-output-source",
      payload: device.model === "MD-LX" ? { mode: 3 } : { source: 2 } }],
  }, null, 2);
  grid.append(profileArea);
  let builtInProfileButton = null;
  const builtInProfiles = {
    "MD-HX": {
      path: "/md-hx-observed-defaults.json",
      note: "This profile records mapped MD-HX settings read after UCP Load Defaults on 2026-11-14. It replays those mapped values; it is not a native reset and does not change unmapped settings. Loading only fills the editor. Review the JSON and click Apply profile to write settings.",
    },
    "MD-LX": {
      path: "/md-lx-observed-defaults.json",
      note: "This profile records the MD-LX output mode read after UCP Load Defaults on 2026-11-18. Output mode is the only mapped MD-LX setting in this profile. Loading only fills the editor. Review the JSON and click Apply profile to write settings.",
    },
  };
  const builtInProfile = builtInProfiles[device.model];
  if (builtInProfile) {
    const builtInLabel = element("label", "field-label", `Built-in ${device.model} Profile`);
    grid.append(builtInLabel);
    builtInProfileButton = element("button", "editable-select", "Load observed defaults into editor");
    builtInProfileButton.type = "button";
    builtInProfileButton.onclick = async () => {
      builtInProfileButton.disabled = true;
      try {
        const response = await fetch(builtInProfile.path, {cache: "no-store"});
        const profile = await response.json();
        if (!response.ok) throw new Error(profile.error || `HTTP ${response.status}`);
        if (profile.model !== device.model || !Array.isArray(profile.steps)) {
          throw new Error(`The built-in profile does not match this ${device.model}`);
        }
        setProfileDraft(JSON.stringify(profile, null, 2));
        showProfileResult(`Loaded ${profile.steps.length} mapped settings into the editor. Review them, then click Apply profile to write them.`);
      } catch (error) {
        showProfileResult(`Could not load built-in profile: ${error.message}`);
      } finally {
        builtInProfileButton.disabled = state.writing;
      }
    };
    grid.append(builtInProfileButton);
    note(grid, builtInProfile.note);
  }
  const fileLabel = element("label", "field-label", "Load Profile File");
  fileLabel.htmlFor = "device-profile-file";
  grid.append(fileLabel);
  const fileInput = element("input", "editable-select");
  fileInput.type = "file";
  fileInput.id = "device-profile-file";
  fileInput.accept = ".json,application/json";
  fileInput.disabled = state.snapshot?.source === "fixture" || state.writing;
  fileInput.onchange = async () => {
    const file = fileInput.files?.[0];
    if (file) setProfileDraft(await file.text());
  };
  grid.append(fileInput);
  const exportLabel = element("label", "field-label", "Export Current Settings");
  grid.append(exportLabel);
  const exportButton = element("button", "editable-select", "Export profile JSON");
  exportButton.type = "button";
  exportButton.disabled = state.snapshot?.source === "fixture" || state.writing;
  exportButton.onclick = async () => {
    exportButton.disabled = true;
    byId("read-state").textContent = `Exporting profile for ${device.serial}…`;
    try {
      const response = await apiFetch(`/api/profile/export?serial=${encodeURIComponent(device.serial)}`, { cache: "no-store" });
      const profile = await response.json();
      if (!response.ok) throw new Error(profile.error || `HTTP ${response.status}`);
      const json = JSON.stringify(profile, null, 2);
      setProfileDraft(json);
      const blob = new Blob([json], {type: "application/json"});
      const url = URL.createObjectURL(blob);
      const link = element("a");
      link.href = url;
      link.download = `${device.model}-${device.serial}-profile.json`;
      link.click();
      URL.revokeObjectURL(url);
      byId("read-state").textContent = `Exported ${profile.steps.length} mapped settings${profile.warnings?.length ? `; ${profile.warnings.join("; ")}` : ""}`;
    } catch (error) {
      byId("read-state").textContent = `Profile export failed: ${error.message}`;
    } finally { exportButton.disabled = false; }
  };
  grid.append(exportButton);
  const applyLabel = element("label", "field-label", "Apply to Selected Device");
  grid.append(applyLabel);
  const applyButton = element("button", "editable-select", "Apply profile");
  applyButton.type = "button";
  applyButton.disabled = state.snapshot?.source === "fixture" || state.writing;
  const profileResult = element("div", "control-value", profileResults.get(device.serial) ?? "No profile applied");
  profileResult.id = "device-profile-result";
  function showProfileResult(message) {
    profileResults.set(device.serial, message);
    if (state.serial === device.serial) {
      const currentResult = byId("device-profile-result");
      if (currentResult) currentResult.textContent = message;
    }
  }
  applyButton.onclick = async () => {
    if (state.writing) return;
    let profile;
    try { profile = JSON.parse(profileArea.value); }
    catch { showProfileResult("Profile is not valid JSON"); return; }
    state.writing = true;
    applyButton.disabled = true;
    fileInput.disabled = true;
    if (builtInProfileButton) builtInProfileButton.disabled = true;
    showProfileResult(`Applying profile to ${device.serial}…`);
    try {
      const response = await apiFetch("/api/profile/apply", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({serial: device.serial, profile}),
      });
      const result = await response.json();
      if (!response.ok || !result.ok) {
        const step = Number.isInteger(result.failed_step) ? ` at step ${result.failed_step + 1}` : "";
        const completed = Array.isArray(result.applied) ? ` (${result.applied.length} steps applied)` : "";
        showProfileResult(`Profile failed${step}${completed}: ${result.error || `HTTP ${response.status}`}`);
      } else {
        const count = result.applied.length;
        showProfileResult(`Applied ${count} profile ${count === 1 ? "step" : "steps"} to ${device.serial}.`);
      }
    } catch (error) {
      showProfileResult(`Could not confirm profile result: ${error.message}`);
    } finally {
      state.writing = false;
      applyButton.disabled = false;
      fileInput.disabled = false;
      if (builtInProfileButton) builtInProfileButton.disabled = false;
      await refresh();
    }
  };
  grid.append(applyButton);
  grid.append(element("div", "field-label", "Profile Result"), profileResult);
  note(grid, "Profiles apply ordered control steps through existing read-back setters. A failure stops later steps; earlier successful writes remain applied. Match the profile model to the selected device before applying.");
  panel.append(grid);
}
function renderAspect(panel, device) {
  const grid = element("div", "form-grid");
  heading(grid, "Aspect Conversion");
  const sdOptions = device.configuration?.sd_in_aspect_options || ["4:3", "14:9", "16:9"];
  const sdOutOptions = device.configuration?.sd_out_aspect_options || ["4:3", "14:9", "16:9"];
  selectField(grid, "SD IN ASPECT", "hx-aspect-sd-in", sdOptions,
    Number(device.configuration?.sd_in_aspect_code), device,
    "/api/hx/aspect-sd-in", "code", "MD-HX SD IN ASPECT");
  selectField(grid, "SD OUT ASPECT", "hx-aspect-sd-out", sdOutOptions,
    Number(device.configuration?.sd_out_aspect_code), device,
    "/api/hx/aspect-sd-out", "code", "MD-HX SD OUT ASPECT");
  const imageOptions = device.configuration?.in_image_aspect_options || [];
  selectField(grid, "IN IMAGE ASPECT", "hx-aspect-image-in", imageOptions,
    Number(device.configuration?.in_image_aspect_code), device,
    "/api/hx/aspect-image-in", "code", "MD-HX IN IMAGE ASPECT");
  const outputImageOptions = device.configuration?.out_image_aspect_options || [];
  // UCP uses a descriptive label for the first output-aspect choice, while
  // decimctl exposes its shorter front-panel label. The code ordering is the
  // same, so this changes only the visible text, not the value sent to device.
  const outputImageDisplayOptions = outputImageOptions.map((label, index) =>
    index === 0 ? "Fit (Letter/Pillar Box or Anamorphic)" : label);
  selectField(grid, "OUT IMAGE ASPECT", "hx-aspect-image-out", outputImageDisplayOptions,
    Number(device.configuration?.out_image_aspect_code), device,
    "/api/hx/aspect-image-out", "code", "MD-HX OUT IMAGE ASPECT");
  panel.append(grid);

  const configuration = device.configuration || {};
  const inputSource = configuration.scaler_source === "sdi_input" ? "sdi" : "hdmi";
  const input = device.inputs?.[inputSource];
  const inputMode = input?.locked ? input.format : null;
  const inputFrame = aspectFromMode(inputMode, sdOptions[Number(configuration.sd_in_aspect_code)]);
  const outputMode = configuration.scaler_output_format || null;
  const outputFrame = aspectFromMode(outputMode, sdOutOptions[Number(configuration.sd_out_aspect_code)]);
  const inChoice = imageAspectChoice(imageOptions[Number(configuration.in_image_aspect_code)], inputFrame.ratio);
  const outCode = Number(configuration.out_image_aspect_code);
  const outChoice = outputImageDisplayOptions[outCode] || "Unknown";
  const outBehavior = aspectOutputBehavior(outCode, inChoice.ratio, outputFrame.ratio);

  const previewSection = element("section", "aspect-demo");
  const previewHeading = element("div", "aspect-demo-heading");
  previewHeading.append(element("h2", "section-heading", "Aspect Demonstration"));
  const previewLabel = element("label", "aspect-preview-toggle");
  const previewToggle = element("input");
  previewToggle.type = "checkbox";
  previewToggle.checked = state.aspectPreview;
  previewToggle.setAttribute("aria-label", "Show aspect preview");
  previewToggle.addEventListener("change", () => {
    state.aspectPreview = previewToggle.checked;
    previewSection.classList.toggle("preview-hidden", !state.aspectPreview);
  });
  previewLabel.append(previewToggle, element("span", "", "Preview"));
  previewHeading.append(previewLabel);
  previewSection.append(previewHeading);

  const previews = element("div", "aspect-previews");
  previews.append(aspectPreviewCard("INPUT", inputMode || "Input signal unavailable",
    inputFrame.ratio, inChoice.ratio, inChoice.label, "input", "fit"));
  const flow = element("div", "aspect-preview-flow", "›");
  flow.setAttribute("aria-hidden", "true");
  previews.append(flow);
  previews.append(aspectPreviewCard("OUTPUT", outputMode || "Scaler output mode unavailable",
    outputFrame.ratio, outBehavior.contentRatio, outChoice, "output", outBehavior.kind,
    outBehavior.align, outBehavior.stretchX));
  previewSection.append(previews);
  note(previewSection, "Illustrative framing preview based on the detected input mode, scaler output mode, and selected image-aspect options. It is a diagram, not a live video monitor.");
  panel.append(previewSection);
}

function aspectFromMode(mode, sdAspect) {
  const match = String(mode || "").match(/(\d{3,4})\s*x\s*(\d{3,4})\s*([ip])?/i);
  if (match) {
    const width = Number(match[1]);
    const height = Number(match[2]);
    if (width > 0 && height > 0) {
      // SD raster dimensions do not express display aspect; use the device's
      // SD input/output aspect selection when it is available.
      if (width === 720 && (height === 480 || height === 576) && match[3]?.toLowerCase() === "i") {
        const ratio = aspectValue(sdAspect, 4 / 3);
        return {ratio, label: ratioText(ratio)};
      }
      return {ratio: width / height, label: `${width}×${height} (${ratioText(width / height)})`};
    }
  }
  const ratio = 16 / 9;
  return {ratio, label: `${ratioText(ratio)} (estimated)`};
}

function aspectValue(value, fallback = 16 / 9) {
  if (typeof value === "number" && Number.isFinite(value) && value > 0) return value;
  const text = String(value || "");
  const decimal = text.match(/\(\s*(\d+(?:\.\d+)?)\s*\)/);
  if (decimal && Number(decimal[1]) > 0) return Number(decimal[1]);
  const ratio = text.match(/(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)/);
  if (ratio && Number(ratio[2]) > 0) return Number(ratio[1]) / Number(ratio[2]);
  const plain = text.match(/^\s*(\d+(?:\.\d+)?)\s*$/);
  return plain && Number(plain[1]) > 0 ? Number(plain[1]) : fallback;
}

function ratioText(value) {
  const known = [[4 / 3, "4:3"], [14 / 9, "14:9"], [16 / 9, "16:9"], [1, "1:1"], [2.057, "2.057:1"]];
  return known.find(([ratio]) => Math.abs(value - ratio) < 0.012)?.[1] || `${value.toFixed(3)}:1`;
}

function imageAspectChoice(label, inputRatio) {
  if (!label || label === "Input") return {ratio: inputRatio, label: label || "Unknown"};
  return {ratio: aspectValue(label, inputRatio), label};
}

function aspectOutputBehavior(code, contentRatio, outputRatio) {
  switch (code) {
    case 1: return {kind: "crop", align: "center", contentRatio: contentRatio};
    case 2: return {kind: "crop", align: "start", contentRatio};
    case 3: return {kind: "crop", align: "end", contentRatio};
    case 4: return {kind: "fit", contentRatio: 16 / 9};
    case 5:
      // Captures at 16:9 show Stretch matching the top or left crop,
      // with both narrower and wider input image overrides.
      if (outputRatio === 16 / 9) return {kind: "crop", align: "start", contentRatio};
      return {kind: "stretch", contentRatio: outputRatio, stretchX: outputRatio / contentRatio};
    default: return {kind: "fit", contentRatio};
  }
}

function aspectPreviewCard(title, mode, frameRatio, contentRatio, aspectLabel, side, fit, align = "center", stretchX = 1) {
  const card = element("section", `aspect-preview-card ${side}`);
  card.append(element("div", "aspect-preview-title", title));
  card.append(element("div", "aspect-preview-mode", mode));
  const stage = element("div", `aspect-stage ${fit === "crop" ? `crop-${align}` : ""}`);
  stage.style.setProperty("--frame-ratio", String(frameRatio));
  const content = element("div", `aspect-content ${fit === "stretch" ? "stretched" : ""}`);
  content.style.setProperty("--content-ratio", String(contentRatio));
  content.style.setProperty("--circle-stretch-x", String(Math.max(0.45, Math.min(2.2, stretchX))));
  let contentWidth = 100;
  let contentHeight = 100;
  if (fit === "fit") {
    if (contentRatio > frameRatio) contentHeight = frameRatio / contentRatio * 100;
    else contentWidth = contentRatio / frameRatio * 100;
  } else if (fit === "crop") {
    if (contentRatio > frameRatio) contentWidth = contentRatio / frameRatio * 100;
    else contentHeight = frameRatio / contentRatio * 100;
  }
  content.style.width = `${contentWidth}%`;
  content.style.height = `${contentHeight}%`;
  const circle = element("div", "aspect-circle");
  circle.setAttribute("aria-hidden", "true");
  content.append(circle);
  stage.append(content);
  stage.setAttribute("role", "img");
  stage.setAttribute("aria-label", `${title.toLowerCase()} frame ${ratioText(frameRatio)}, image aspect ${aspectLabel}`);
  card.append(stage);
  const footer = element("div", "aspect-preview-caption");
  footer.append(element("span", "", "Image aspect"), element("strong", "", aspectLabel));
  card.append(footer);
  return card;
}
function renderAudio(panel, device) {
  const grid = element("div", "form-grid");
  const pairs = device.configuration?.audio_pairs || {};
  const choices = (device.configuration?.audio_pair_options || []).map(titleCase);
  heading(grid, "HDMI Output Audio Pairs");
  for (const [index, value] of (pairs.hdmi || []).entries()) {
    selectField(grid, `Pair ${index + 1}`, `hx-hdmi-audio-pair-${index + 1}`, choices,
      (device.configuration?.audio_pair_options || []).indexOf(value), device, "/api/hx/audio-pair", "code",
      `MD-HX HDMI audio pair ${index + 1}`, {output: "hdmi", pair: index + 1});
  }
  heading(grid, "SDI Output Audio Pairs");
  for (const [index, value] of (pairs.sdi || []).entries()) {
    selectField(grid, `Pair ${index + 1}`, `hx-sdi-audio-pair-${index + 1}`, choices,
      (device.configuration?.audio_pair_options || []).indexOf(value), device, "/api/hx/audio-pair", "code",
      `MD-HX SDI audio pair ${index + 1}`, {output: "sdi", pair: index + 1});
  }
  note(grid, "Audio pairs route source pairs from embedded groups 1–4, or turn an output pair Off. MD-HX V2 writes use decimctl's masked register setter and fresh readback.");
  panel.append(grid);
}
function renderGraticules(panel, device) {
  const grid = element("div", "form-grid");
  heading(grid, "Graticules");
  heading(grid, "Aspect actions");
  actionButtonField(grid, "Anamorphic", "hx-graticule-anamorphic", device,
    "/api/hx/graticules/anamorphic", "Anamorphic graticule action");
  actionButtonField(grid, "16:9 LB on 4:3", "hx-graticule-16-9-lb-on-4-3", device,
    "/api/hx/graticules/16-9-lb-on-4-3", "16:9 LB on 4:3 preset");
  actionButtonField(grid, "4:3 PB on 16:9", "hx-graticule-4-3-pb-on-16-9", device,
    "/api/hx/graticules/4-3-pb-on-16-9", "4:3 PB on 16:9 preset");
  note(grid, "Anamorphic restores the observed default Safe Action and Safe Title bounds; the other actions set horizontal or vertical bounds.");
  const enabled = Boolean(device.configuration?.graticules?.safe_action_enabled);
  selectField(grid, "Safe Action", "hx-graticule-safe-action", ["Off", "On"],
    Number(enabled), device, "/api/hx/graticules/safe-action", "enabled",
    "MD-HX Safe Action graticule");
  const safeTitleEnabled = Boolean(device.configuration?.graticules?.safe_title_enabled);
  selectField(grid, "Safe Title", "hx-graticule-safe-title", ["Off", "On"],
    Number(safeTitleEnabled), device, "/api/hx/graticules/safe-title", "enabled",
    "MD-HX Safe Title graticule");
  const centreCrossEnabled = Boolean(device.configuration?.graticules?.centre_cross_enabled);
  selectField(grid, "Centre Cross", "hx-graticule-centre-cross", ["Off", "On"],
    Number(centreCrossEnabled), device, "/api/hx/graticules/centre-cross", "enabled",
    "MD-HX Centre Cross graticule");
  const safeActionColor = device.configuration?.graticules?.safe_action_color_code;
  const colorOptions = device.configuration?.graticules?.safe_action_color_options || [];
  selectField(grid, "SA Color", "hx-graticule-sa-color", colorOptions,
    safeActionColor, device, "/api/hx/graticules/safe-action-color", "code",
    "MD-HX Safe Action graticule colour");
  const safeTitleColor = device.configuration?.graticules?.safe_title_color_code;
  const safeTitleColorOptions = device.configuration?.graticules?.safe_title_color_options || [];
  selectField(grid, "ST Color", "hx-graticule-st-color", safeTitleColorOptions,
    safeTitleColor, device, "/api/hx/graticules/safe-title-color", "code",
    "MD-HX Safe Title graticule colour");
  const centreCrossColor = device.configuration?.graticules?.centre_cross_color_code;
  const centreCrossColorOptions = device.configuration?.graticules?.centre_cross_color_options || [];
  selectField(grid, "CC Color", "hx-graticule-cc-color", centreCrossColorOptions,
    centreCrossColor, device, "/api/hx/graticules/centre-cross-color", "code",
    "MD-HX Centre Cross graticule colour");
  const outsideSaColor = device.configuration?.graticules?.outside_safe_action_color_code;
  const outsideSaColorOptions = device.configuration?.graticules?.outside_safe_action_color_options || [];
  selectField(grid, "Outside SA Color", "hx-graticule-outside-sa-color", outsideSaColorOptions,
    outsideSaColor, device, "/api/hx/graticules/outside-safe-action-color", "code",
    "MD-HX Outside Safe Action graticule colour");
  numberField(grid, "SA Vert Start (%)", "hx-graticule-sa-vert-start", device.configuration?.graticules?.safe_action_vertical_start_percent,
    0, 100, device, "/api/hx/graticules/sa-vert-start", "value", "MD-HX Safe Action vertical start", 0.5);
  numberField(grid, "SA Horz Start (%)", "hx-graticule-sa-horz-start", device.configuration?.graticules?.safe_action_horizontal_start_percent,
    0, 100, device, "/api/hx/graticules/sa-horz-start", "value", "MD-HX Safe Action horizontal start", 0.5);
  numberField(grid, "SA Horz End (%)", "hx-graticule-sa-horz-end", device.configuration?.graticules?.safe_action_horizontal_end_percent,
    0, 100, device, "/api/hx/graticules/sa-horz-end", "value", "MD-HX Safe Action horizontal end", 0.5);
  numberField(grid, "SA Vert End (%)", "hx-graticule-sa-vert-end", device.configuration?.graticules?.safe_action_vertical_end_percent,
    0, 100, device, "/api/hx/graticules/sa-vert-end", "value", "MD-HX Safe Action vertical end", 0.5);
  numberField(grid, "ST Horz Start (%)", "hx-graticule-st-horz-start", device.configuration?.graticules?.safe_title_horizontal_start_percent,
    0, 100, device, "/api/hx/graticules/st-horz-start", "value", "MD-HX Safe Title horizontal start", 0.5);
  numberField(grid, "ST Horz End (%)", "hx-graticule-st-horz-end", device.configuration?.graticules?.safe_title_horizontal_end_percent,
    0, 100, device, "/api/hx/graticules/st-horz-end", "value", "MD-HX Safe Title horizontal end", 0.5);
  numberField(grid, "ST Vert Start (%)", "hx-graticule-st-vert-start", device.configuration?.graticules?.safe_title_vertical_start_percent,
    0, 100, device, "/api/hx/graticules/st-vert-start", "value", "MD-HX Safe Title vertical start", 0.5);
  numberField(grid, "ST Vert End (%)", "hx-graticule-st-vert-end", device.configuration?.graticules?.safe_title_vertical_end_percent,
    0, 100, device, "/api/hx/graticules/st-vert-end", "value", "MD-HX Safe Title vertical end", 0.5);
  note(grid, "Safe Action, Safe Title, and Centre Cross use bit 0 at bytes 0x50, 0x55, and 0x5a. Their colors use bits 1–5 at those bytes. Outside SA Color uses bits 0–4 at byte 0x5b: None is raw 0 and the remaining menu choices map to raw 8–31. SA geometry uses bytes 0x51–0x54; ST Horz Start, Vert Start, Horz End, and Vert End use bytes 0x56–0x59 in 0.5% units. Writes preserve other graticule fields.");
  panel.append(grid);
}

function renderAudioMeters(panel, device) {
  const grid = element("div", "form-grid");
  heading(grid, "Audio Meter Groups");
  const config = device.configuration?.audio_meters || {};
  const onOffLabels = ["Off", "On"];
  const onOffValues = [0, 1];
  for (const [index, enabled] of (config.groups_enabled || []).entries()) {
    audioMeterSelectField(grid, `Group ${index + 1}`, `hx-audio-meter-group-${index + 1}`,
      onOffLabels, onOffValues, Number(Boolean(enabled)), device, `group_${index + 1}`,
      `MD-HX Audio Meter Group ${index + 1}`);
  }
  audioMeterSelectField(grid, "Show Scale", "hx-audio-meter-scale", onOffLabels, onOffValues,
    Number(Boolean(config.scale_enabled)), device, "scale", "MD-HX Audio Meter scale");
  heading(grid, "Meter Display");
  const selectCode = (label, id, options, code, setting, success, codes = null) => {
    const values = codes || options.map((_, index) => index);
    audioMeterSelectField(grid, label, id, options, values, code, device, setting, success);
  };
  selectCode("Style", "hx-audio-meter-style", config.style_options || [], config.style_code,
    "style", "MD-HX Audio Meter style");
  selectCode("Combination", "hx-audio-meter-combination", config.combination_options || [], config.combination_code,
    "combination", "MD-HX Audio Meter combination");
  selectCode("Transparency", "hx-audio-meter-transparency", ["0%", "25%", "50%"], config.transparency_code,
    "transparency", "MD-HX Audio Meter transparency", [3, 2, 1]);
  selectCode("Bar Scale", "hx-audio-meter-bar-scale", config.bar_scale_options || [], config.bar_scale_code,
    "bar_scale", "MD-HX Audio Meter bar scale");
  selectCode("Bar Ballistics", "hx-audio-meter-bar-ballistics", config.ballistics_options || [], config.bar_ballistics_code,
    "bar_ballistics", "MD-HX Audio Meter bar ballistics");
  selectCode("Float Ballistics", "hx-audio-meter-float-ballistics", config.ballistics_options || [], config.float_ballistics_code,
    "float_ballistics", "MD-HX Audio Meter float ballistics");
  selectCode("Reference Level", "hx-audio-meter-reference-level", config.reference_level_options || [], config.reference_level_code,
    "reference_level", "MD-HX Audio Meter reference level");
  heading(grid, "Meter Geometry and Thresholds");
  audioMeterNumberField(grid, "Yellow Start (dBFS)", "hx-audio-meter-yellow-start", config.yellow_start_dbfs,
    -100, 0, 0.5, device, "yellow_start_dbfs", "MD-HX yellow threshold");
  audioMeterNumberField(grid, "Green Start (dBFS)", "hx-audio-meter-green-start", config.green_start_dbfs,
    -100, 0, 0.5, device, "green_start_dbfs", "MD-HX green threshold");
  selectCode("Bar Thickness", "hx-audio-meter-bar-thickness", Array.from({length: 12}, (_, i) => String((i + 1) * 2)),
    config.bar_thickness, "bar_thickness", "MD-HX bar thickness",
    Array.from({length: 12}, (_, i) => (i + 1) * 2));
  audioMeterNumberField(grid, "Margin (%)", "hx-audio-meter-margin", config.margin_percent,
    0, 25, 0.5, device, "margin_percent", "MD-HX meter margin");
  note(grid, "Thresholds and margin can be set in half steps.");
  panel.append(grid);
}

function renderTextOverlays(panel, device) {
  const grid = element("div", "form-grid");
  heading(grid, "Text Overlay");
  const config = device.configuration || {};
  const inputFormatOptions = config.input_format_overlay_options || [];
  if (inputFormatOptions.length) selectField(grid, "Input Format Status", "hx-input-format-overlay", inputFormatOptions,
    config.input_format_overlay_code, device,
    "/api/hx/input-format-overlay", "code", "MD-HX input-format overlay");
  const inputForegroundOptions = config.input_format_foreground_options || [];
  if (inputForegroundOptions.length) selectField(grid, "Input Format Foreground Colour", "hx-input-format-foreground", inputForegroundOptions,
    config.input_format_foreground_code, device,
    "/api/hx/input-format-foreground", "code", "MD-HX input-format foreground colour");
  const inputBackgroundOptions = config.input_format_background_options || [];
  if (inputBackgroundOptions.length) {
    const menuCodeAvailable = Number.isInteger(config.input_format_background_option_code);
    const options = menuCodeAvailable ? inputBackgroundOptions : inputBackgroundOptions.slice(0, LEGACY_BACKGROUND_CODES.length);
    selectField(grid, "Input Format Background Colour", "hx-input-format-background", options,
      backgroundMenuIndex(config, "input_format_background_option_code", "input_format_background_code"), device,
      "/api/hx/input-format-background", "code", "MD-HX input-format background colour", {},
      menuCodeAvailable ? null : LEGACY_BACKGROUND_CODES);
  }
  selectField(grid, "Text Overlay Enable", "hx-umd-enabled", ["Off", "On"],
    Number(Boolean(config.umd_enabled)), device,
    "/api/hx/umd-enabled", "enabled", "MD-HX text overlay enable");
  textInputField(grid, "UMD Text (up to 16 characters)", "hx-umd-text", config.umd_text, device,
    "/api/hx/umd-text", "MD-HX UMD text");
  const diagnostics = umdDiagnostics(config);
  field(grid, "Stored UMD Bytes (0xc0–0xcf)", diagnostics.bytes);
  field(grid, "Stored UMD Escaped Text", diagnostics.text);
  const foregroundOptions = config.umd_foreground_options || [];
  selectField(grid, "Text Foreground Colour", "hx-umd-foreground", foregroundOptions,
    config.umd_foreground_code, device,
    "/api/hx/umd-foreground", "code", "MD-HX UMD foreground colour");
  const backgroundOptions = config.umd_background_options || [];
  const menuCodeAvailable = Number.isInteger(config.umd_background_option_code);
  const options = menuCodeAvailable ? backgroundOptions : backgroundOptions.slice(0, LEGACY_BACKGROUND_CODES.length);
  selectField(grid, "Text Background Colour", "hx-umd-background", options,
    backgroundMenuIndex(config, "umd_background_option_code", "umd_background_code"), device,
    "/api/hx/umd-background", "code", "MD-HX UMD background colour", {},
    menuCodeAvailable ? null : LEGACY_BACKGROUND_CODES);
  const noSignalColors = config.no_signal_color_options || [];
  selectField(grid, "No Signal Foreground Colour", "hx-no-signal-foreground", noSignalColors,
    config.no_signal_foreground_code, device,
    "/api/hx/no-signal-foreground", "code", "MD-HX No Signal foreground colour");
  selectField(grid, "No Signal Background Colour", "hx-no-signal-background", noSignalColors,
    config.no_signal_background_code, device,
    "/api/hx/no-signal-background", "code", "MD-HX No Signal background colour");
  note(grid, "The editor accepts up to 16 printable ASCII characters. Stored bytes and escaped text are shown above. A front-panel test confirmed that NUL (\\x00) stops the rendered overlay while later bytes remain stored; each write is checked with a fresh register readback.");
  panel.append(grid);
}

function renderUnmapped(panel, name) {
  const box = element("div", "empty");
  box.append(element("h2", "", name));
  box.append(element("p", "", "This MD-HX hardware menu is listed in the operating manual, but its register fields are not yet mapped from the public manual and the open-source decimctl layout. Controls will appear here as those mappings are established."));
  panel.append(box);
}

function renderOffline(panel, device) {
  const box = element("div", "empty");
  box.append(element("h2", "", `${device.model} is offline`));
  box.append(element("p", "", device.error || "The USB status read did not complete."));
  if (device.last_seen_at) box.append(element("p", "", `Last seen: ${new Date(device.last_seen_at).toLocaleTimeString()}`));
  panel.append(box);
}

function render() {
  const devices = state.snapshot?.devices || [];
  byId("device-count").textContent = String(devices.length);
  if (!devices.some(d => d.serial === state.serial)) state.serial = devices[0]?.serial || null;
  const select = byId("device-select");
  select.replaceChildren();
  if (!devices.length) select.append(new Option("No devices found", ""));
  for (const device of devices) select.append(new Option(`${device.model} (${device.serial})${device.online ? "" : " — Offline"}`, device.serial));
  if (state.serial) select.value = state.serial;
  const device = currentDevice();
  updateConnectionIndicator(state.snapshot,device,state.transportError);
  const tabs = byId("tabs");
  tabs.replaceChildren();
  const modelPanel = genericPanel(device);
  const names = modelPanel ? modelPanel.tabs : device?.model === "MD-HX" ? HX_TABS : device?.model === "MD-LX" ? LX_TABS : [];
  if (!names.includes(state.tab)) state.tab = "Status";
  for (const name of names) {
    const button = element("button", "", name);
    button.type = "button";
    button.setAttribute("aria-selected", String(state.tab === name));
    button.onclick = () => { state.tab = name; render(); };
    tabs.append(button);
  }
  const panel = byId("panel");
  panel.replaceChildren();
  if (!device) { panel.append(element("h2", "", "No Decimator devices found")); panel.append(element("p", "", "Connect a supported USB device, or start explicit offline fixture mode.")); }
  else if (modelPanel) renderUcp(panel, device, modelPanel);
  else if (!device.online) renderOffline(panel, device);
  else if (state.tab === "Status") renderStatus(panel, device);
  else if (state.tab === "Control") renderControl(panel, device);
  else if (state.tab === "Scaling/TPG") renderScaling(panel, device);
  else if (state.tab === "Aspect") renderAspect(panel, device);
  else if (state.tab === "Audio") renderAudio(panel, device);
  else if (state.tab === "Audio Meters") renderAudioMeters(panel, device);
  else if (state.tab === "Graticules") renderGraticules(panel, device);
  else if (state.tab === "Text Overlays") renderTextOverlays(panel, device);
  else if (state.tab === "Setup") renderSetup(panel, device);
  else renderUnmapped(panel, state.tab);
  if(state.transportError) for(const input of panel.querySelectorAll("input,select,button,textarea")) input.disabled=true;
  const online = devices.filter(item => item.online).length;
  byId("read-state").textContent = state.snapshot?.discovery_error ? `USB discovery error: ${state.snapshot.discovery_error}` : state.snapshot?.source === "ucp-offline-fixture" ? "Offline UCP fixture · no USB" : state.snapshot?.source === "fixture" ? "Fixture preview" : !devices.length ? "No Decimator devices detected" : online < devices.length ? `${online} of ${devices.length} devices online` : "Read";
  byId("sample-time").textContent = state.snapshot?.sampled_at ? `Sampled ${new Date(state.snapshot.sampled_at).toLocaleTimeString()}` : "";
}

async function refresh() {
  if (state.writing) return;
  try {
    const response = await apiFetch("/api/status", { cache: "no-store" });
    if (response.status === 401) { const error = new Error("Network access passphrase required or rejected; enter it above and save for this session."); error.status = 401; throw error; }
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const snapshot = await response.json();
    if (state.writing) return;
    const hadTransportError=Boolean(state.transportError);
    state.transportError=null;
    const unchangedFixture = !hadTransportError && snapshot.source === "ucp-offline-fixture" && state.snapshot?.source === snapshot.source && JSON.stringify(snapshot.devices.map(d => [d.serial, d.configuration])) === JSON.stringify(state.snapshot.devices.map(d => [d.serial, d.configuration]));
    state.snapshot = snapshot;
    updateConnectionIndicator(snapshot,currentDevice(),null);
    if (unchangedFixture) return;
    // Do not rebuild the controls while the user is editing or choosing a
    // native menu option. The status poll would otherwise replace
    // focused text fields and dismiss dropdowns before the user can finish.
    if (!hadTransportError && (state.openSelectMenu || document.activeElement?.matches(EDITABLE_SELECTOR))) return;
    render();
  } catch (error) {
    state.transportError={status:error.status,message:error.message};
    updateConnectionIndicator(state.snapshot,currentDevice(),state.transportError);
    for(const input of byId("panel").querySelectorAll("input,select,button,textarea")) input.disabled=true;
    byId("read-state").textContent = `Connection error: ${error.message}`;
  }
}

byId("device-select").addEventListener("change", event => { state.serial = event.target.value; state.tab = "Status"; render(); });
byId("api-token").value = sessionStorage.getItem("decimator-net-api-token") || "";
byId("save-api-token").addEventListener("click", () => {
  const token = byId("api-token").value;
  if (token) sessionStorage.setItem("decimator-net-api-token", token);
  else sessionStorage.removeItem("decimator-net-api-token");
  refresh();
});
byId("clear-api-token").addEventListener("click", () => {
  sessionStorage.removeItem("decimator-net-api-token");
  byId("api-token").value = "";
  refresh();
});
document.addEventListener("focusout", event => {
  if (state.snapshot?.source !== "ucp-offline-fixture" && event.target?.matches(EDITABLE_SELECTOR) && !state.writing) setTimeout(() => {
    if (!state.openSelectMenu && !state.writing && !document.activeElement?.matches(EDITABLE_SELECTOR)) render();
  }, 250);
});
document.addEventListener("pointerdown", event => {
  state.openSelectMenu = event.target?.matches("select.editable-select") ? event.target : null;
});
document.addEventListener("change", event => {
  if (event.target === state.openSelectMenu) state.openSelectMenu = null;
});
document.addEventListener("keydown", event => {
  if (event.target === state.openSelectMenu && ["Escape", "Enter", "Tab"].includes(event.key)) {
    state.openSelectMenu = null;
  } else if (event.target?.matches("select.editable-select") && ["ArrowDown", "ArrowUp", " ", "Enter"].includes(event.key)) {
    state.openSelectMenu = event.target;
  }
});
refresh();
setInterval(refresh, STATUS_REFRESH_INTERVAL_MS);
