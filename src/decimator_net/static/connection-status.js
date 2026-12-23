
/* Browser-only presentation; never probes USB or offers new write permission. */
function describeConnection(snapshot, device, transportError) {
  const failure = (code, title, message) => ({ code, title, message, tone: 'error' });
  const warning = (code, title, message) => ({ code, title, message, tone: 'warning' });
  const good = (code, title, message) => ({ code, title, message, tone: 'good' });
  const classify = (raw, scope) => {
    const message = String(raw || 'No additional details reported.');
    if (/LibraryMissingError|(?:libftdi|libusb) library not found/i.test(message))
      return failure('native-library', 'USB library missing', 'Install matching-architecture libftdi1 and libusb; check the library search path. ' + message);
    if (/LIBUSB_ERROR_ACCESS|PermissionError|permission denied|operation not permitted|access denied/i.test(message))
      return failure('usb-permission', 'USB access denied', 'Check permissions for the USB device or the service account. ' + message);
    if (/LIBUSB_ERROR_BUSY|device (?:is )?busy|resource busy|interface (?:is )?busy/i.test(message))
      return failure('usb-busy', 'USB device busy', 'Close competing USB controllers or forwarding clients. ' + message);
    if (/USB device not found/i.test(message))
      return warning('device-missing', 'Selected device disconnected', 'Reconnect the device or select another. ' + message);
    return failure(scope === 'discovery' ? 'discovery-error' : 'device-read-error',
      scope === 'discovery' ? 'USB discovery failed' : 'Device status unavailable',
      'Check the cable, USB ownership and reported error. ' + message);
  };
  if (transportError) {
    if (transportError.status === 401)
      return warning('auth-required', 'Access passphrase required', 'Enter the gateway access passphrase above and save it for this session.');
    return failure('gateway-unreachable', 'Gateway connection lost', 'Check that the local service is running and the address is correct. ' + transportError.message);
  }
  if (!snapshot) return warning('connecting', 'Connecting to gateway…', 'Waiting for the first response.');
  const count = snapshot.devices?.length || 0;
  const online = (snapshot.devices || []).filter(d => d.online).length;
  const fixture = snapshot.source === 'ucp-offline-fixture';
  if (fixture) return good('offline-fixture', 'Offline demo · no USB', count + ' simulated device' + (count===1?'':'s') + '. Changes stay in memory.');
  if (snapshot.source === 'fixture') return good('snapshot-fixture', 'Saved snapshot · read only', 'No physical USB device is being controlled.');
  if (snapshot.discovery_error) return classify(snapshot.discovery_error, 'discovery');
  if (!count) return warning('no-device', 'No supported USB devices detected', 'Gateway is running. Connect a supported Decimator, check the cable, and close other USB control software.');
  if (!device) return warning('no-selection', 'Select a device', count + ' discovered; ' + online + ' readable.');
  if (device.fleet_status === 'identity_only') return warning('identity-only', 'Recognized · status not supported', 'This device prefix has no register reader in the installed driver.');
  if (!device.online) return classify(device.error, 'read');
  if(device.web_ucp?.mode==='hardware-beta') return warning('hardware-beta','Hardware beta · physical writes enabled','Selected serial only. Candidate controls are not hardware-certified. Off-air testing and restoration only.');
  return good('usb-readable', 'USB device connected', (device.web_ucp?.mode === 'read-only' ? 'Selected model is read-only. ' : 'Selected device status readable. ') + online + ' of ' + count + ' discovered device' + (count===1?'':'s') + ' readable.');
}

function updateConnectionIndicator(snapshot, device, transportError) {
  const value = describeConnection(snapshot, device, transportError);
  const node = document.getElementById('connection-indicator');
  node.dataset.state = value.code;
  node.dataset.tone = value.tone;
  const heading = document.getElementById('connection-heading');
  const detail = document.getElementById('connection-detail');
  if (heading.textContent !== value.title) heading.textContent = value.title;
  if (detail.textContent !== value.message) detail.textContent = value.message;
}
