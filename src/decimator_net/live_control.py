"""Opt-in, compare-and-set hardware beta controls.

Only the stock-mapped reversible register fields are considered. Construct and
reverse the candidate transaction in memory before opening a write path. Never
expose an arbitrary FPGA address, bulk buffer, EEPROM, firmware or save command.
The caller must authorize one serial and hold its gateway USB-ownership lock.
"""
import re
from threading import RLock

from . import fleet
from .fixture import FixtureBackend
from .ucp_fixture import control_rows

# Extra lock guards direct Python calls as well as the server's polling lock.
# No existing public CLI route calls this module.
_LOCK = RLock()
_VERSION = re.compile(r"\d{1,3}\.\d{1,3}\Z")
_SERIAL = re.compile(r"[A-Z]{3}[A-Za-z0-9]{1,61}\Z")
# A status-only native decode, a redundant alias, an unresolved/hidden control,
# bulk operation, or persistence control must never be promoted from fixture.
_EXCLUDED = {
    "auto-save", "multiview", "graticule-preset", "graticule-all-preset",
    "demo-cycle-type", "demo-cycle-time"
}
# In some multiviewer firmware the selector's stock refresh uses only bit 0.
# Its three-way display aliases therefore need independent hardware evidence.
_QUALIFIED_TALLY = {"MQD", "MQC"}


class LiveControlError(ValueError):
    """A hardware beta attempt failed; report is a privacy-minimal result."""
    def __init__(self, message, report=None):
        super().__init__(message)
        self.report = dict(report or {}, error=message)


def _text(value):
    return value.decode("ascii", errors="strict") if isinstance(value, bytes) else str(value)


def _identity_layout(prefix):
    p = fleet.decimctl.protocol
    if prefix in fleet.VFA:
        return p.VFA_Registers
    if prefix == "CLD":
        return p.CPA_HX_V2_Registers
    if prefix in fleet.KPA_FAMILY:
        return p.KPA_Registers
    if prefix.startswith("LX"):
        return p.CPA_LX_Registers
    return p.CPA_Registers


def _valid_identity(serial, version):
    if not isinstance(serial, str) or not _SERIAL.fullmatch(serial) or serial[:3] not in fleet.MODELS:
        raise LiveControlError("unsupported or invalid serial")
    if serial[:3].encode() not in fleet.decimctl._SERIAL_PREFIX_TO_TYPE:
        raise LiveControlError("no pinned driver mapping for this model revision")
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise LiveControlError("a current firmware version is required")


def _check_snapshot(prefix, raw, version):
    if len(raw) != 512 or raw[:2] != b"GW":
        raise LiveControlError("invalid or truncated FPGA register snapshot")
    if fleet.ucp_register_version(raw) != version:
        raise LiveControlError("firmware version differs from the selected snapshot")
    address = fleet.AUTO_SAVE_REGISTERS.get(prefix)
    if address is not None and raw[address] & 1:
        raise LiveControlError("Auto Save is enabled; disable with stock UCP before testing")


def _check_device(device, serial, version):
    prefix = serial[:3]
    if _text(device.serial) != serial or _text(device.desc) != fleet.MODELS[prefix]:
        raise LiveControlError("opened USB identity does not match selected serial/model")
    registers = device.registers
    if type(registers) is not _identity_layout(prefix) or bytes(registers)[:2] != b"GW":
        raise LiveControlError("unexpected typed FPGA layout or signature")
    if fleet.ucp_register_version(bytes(registers)) != version:
        raise LiveControlError("typed FPGA firmware version changed")
    raw = fleet.register_snapshot(device, registers, 512)
    _check_snapshot(prefix, raw, version)
    return raw


def _reason(prefix, row):
    field = row["field"]
    if prefix == "CLD" and (field == "output-image-aspect" or
                            re.fullmatch(r"(?:sdi-input|hdmi-input|sdi-output|hdmi-output|tpg)-.*-colour(?:-use-always)?", field)
                            or field in ("hdmi-rgb-range", "hdmi-ycbcr-range")):
        return "legacy MD-HX uses a different aspect menu or lacks confirmed 12G colour/range support"
    if prefix == "CLD" and field == "converter-format" and row["value"] not in {
            str(i) for i in range(len(fleet.decimctl.protocol.CPA_HX_V2_OUTPUT_FORMATS))}:
        return "legacy MD-HX cannot restore this 6G/12G format code"
    if field in _EXCLUDED:
        return "persistence, buffered preset, alias or unattended cycling is not a beta write"
    if field == "tally-target" and prefix not in _QUALIFIED_TALLY:
        return "stock tally refresh is aliased or not present on this revision"
    if field.endswith("-all") or "-all-" in field or field.endswith("-preset"):
        return "bulk and preset operations are not beta writes"
    if not row["editable"]:
        return "unmapped, read-only, or non-restorable observed value"
    if field == "multiview-reference" and row["value"] not in ("free-run", "1"):
        return "this reference value has unconfirmed native menu visibility"
    if re.fullmatch(r"window-\d+-graticule-(?:anamorphic|letterbox|pillarbox)", field):
        return "graticule-enable column labels have unresolved native semantics"
    if field.startswith("window-") and prefix in fleet.VFA:
        suffix = re.fullmatch(r"window-\d+-(.+)", field)
        if suffix and suffix[1] in (
            "text", "source", "umd", "tsl", "flip-horizontal", "flip-vertical",
            "meter-left", "meter-right", *fleet.GRATICULE_GEOMETRY,
        ):
            # These controls use one indexed stock callback, independent of the
            # window. Later rows may not repeat the first site's source citation.
            return None
    if field == "psf-input" and prefix in fleet.SCALERS:
        return None  # Alias of recognise-psf, with a proven one-bit mask.
    if not row.get("ucp_site"):
        return "no stock control-site evidence in this model catalog"
    if field in ("output", "multiview-format", "tally-target", "motion-detect", "overlay-text"):
        return None
    mapped = fleet.fields_for(prefix).get(field)
    if mapped and prefix in mapped[0] and mapped[2] and 0x0a <= mapped[1] < 0x100:
        return None
    return "no individually mapped register transaction"


def _candidate_options(prefix, row):
    if prefix == "CLD" and row["field"] == "converter-format":
        return [i for i in row["options"] if int(i["value"]) < len(fleet.decimctl.protocol.CPA_HX_V2_OUTPUT_FORMATS)]
    if row["field"] == "multiview-reference":
        return [i for i in row["options"] if i["value"] in ("free-run", "1")]
    return row["options"]


def _plan(serial, row, raw, value):
    """Return (address, baseline, requested) from a reversible single-field plan.

    Reuse the exact fixture mapping and strict round-trip validation, then limit
    the resulting operation to one contiguous field. This cannot touch USB.
    """
    prefix, name = serial[:3], row["field"]
    reason = _reason(prefix, row)
    if reason:
        raise LiveControlError(reason)
    baseline = row["value"]
    if not isinstance(value, str):
        raise LiveControlError("value must be a mapped string")
    options = _candidate_options(prefix, row)
    if row["type"] == "text":
        if not (name == "overlay-text" or re.fullmatch(r"window-\d+-text", name)):
            raise LiveControlError("read-only text")
        if not re.fullmatch(r"[ -~]{0,16}", value):
            raise LiveControlError("expected up to 16 printable ASCII characters")
    elif value not in [option["value"] for option in options]:
        raise LiveControlError("unsupported candidate value")
    backend = FixtureBackend(serial, raw)
    try:
        fleet.set_control(serial, name, value, backend=backend)
        if fleet.decode_controls(prefix, backend.raw).get(name) != value:
            raise LiveControlError("candidate readback does not match request")
        writes = list(backend.writes)
        if not writes:
            return None
        if len(writes) != 1:
            raise LiveControlError("candidate requires more than one register transaction")
        address, requested = writes[0]
        # No signature/status/identity writes and no raw/bulk/whole-bank access.
        max_size = 16 if name.endswith("-text") else 2 if name == "motion-detect" else 1
        if not 0x0a <= address or not 1 <= len(requested) <= max_size or address + len(requested) > 512:
            raise LiveControlError("candidate exceeds the bounded individual field")
        before = bytes(raw[address:address+len(requested)])
        expected = bytes(raw[:address]) + requested + bytes(raw[address+len(requested):])
        if bytes(backend.raw) != expected:
            raise LiveControlError("candidate modifies unrelated bytes")
        fleet.set_control(serial, name, baseline, backend=backend)
        if bytes(backend.raw) != bytes(raw) or len(backend.writes) != 2:
            raise LiveControlError("candidate cannot restore the exact original bytes")
        if backend.writes[1] != (address, before):
            raise LiveControlError("restore requires a different transaction")
        return address, before, requested
    except LiveControlError:
        raise
    except (ValueError, RuntimeError, KeyError, IndexError) as exc:
        raise LiveControlError(str(exc)) from exc


def live_rows(serial, raw, register_version):
    """Mapped candidates and explicit reasons for disabled controls (no USB)."""
    prefix = serial[:3]
    rows = control_rows(prefix, raw) if len(raw) == 512 and raw[:2] == b"GW" else []
    global_reason = None
    try:
        _valid_identity(serial, register_version)
        _check_snapshot(prefix, raw, register_version)
    except LiveControlError as exc:
        global_reason = str(exc)
    result = []
    for row in rows:
        reason = global_reason or _reason(prefix, row)
        options = _candidate_options(prefix, row)
        if not reason:
            # Check at least one alternative on the image. The actual requested
            # alternative is separately round-tripped under the USB lock.
            values = (["UCP TEST" if row["value"] != "UCP TEST" else "UCP ALT"]
                      if row["type"] == "text" else
                      [i["value"] for i in options if i["value"] != row["value"]])
            probes = values if len(values) <= 4 else [values[0], values[-1], values[len(values)//2]]
            reason = "no reversible alternate value on the observed baseline"
            for value in probes:
                try:
                    if _plan(serial, row, raw, value):
                        reason = None
                        break
                except LiveControlError:
                    pass
        result.append(dict(row, options=options, editable=reason is None, fixture_testable=False,
                           live_testable=reason is None, live_block_reason=reason,
                           evidence="mapped-candidate" if reason is None else "read-only"))
    return result


def _row(prefix, raw, field):
    return next((r for r in control_rows(prefix, raw) if r["field"] == field), None)


def _report(serial, field, baseline, value, version):
    return {"model": fleet.MODELS.get(serial[:3]), "prefix": serial[:3],
            "register_version": version, "control": field, "baseline": baseline,
            "requested": value, "value": baseline, "readback": None,
            "changed": False, "write_attempted": False, "rollback_attempted": False,
            "restore_status": "not_attempted"}


def _restore(device, serial, field, baseline, version, address, before, requested, observed, report):
    """One guarded attempt, never write after changed identity or unsafe baseline."""
    if observed is None:
        report["restore_status"] = "unverified_readback"
        return
    current = observed[address:address+len(before)]
    if current == before:
        report.update(value=baseline, changed=False, restore_status="already_baseline")
        return
    try:
        row = _row(serial[:3], observed, field)
        if row is None:
            raise LiveControlError("current control no longer mapped")
        plan = _plan(serial, row, observed, baseline)
        if plan != (address, current, before):
            raise LiveControlError("restore would alter unrelated or ambiguous bits")
        # For partial or normalized writes, restore is attempted only if the
        # reverse plan restores the exact original field bytes. Adjacent bits
        # are preserved by the planner; a simultaneous outside change blocks it.
        report["rollback_attempted"] = True
        device.fpga_write_bytes(address, before)
        restored = _check_device(device, serial, version)
        if restored[address:address+len(before)] != before or fleet.decode_controls(serial[:3], restored).get(field) != baseline:
            report["restore_status"] = "failed_verification"
            return
        report.update(value=baseline, changed=False, restore_status="restored")
    except Exception:
        report["restore_status"] = "failed_or_unsafe"
        return


def change_live(serial, field, baseline, value, register_version, *, backend=None):
    """Compare-and-set exactly one mapped, reversible field; verify fresh readback.

    Server callers must hold their exclusive USB gateway lock and authorize this
    serial in explicit off-air hardware-beta mode before invoking this function.
    The baseline and firmware are the caller's most recently observed values.
    A successful change remains active for visual verification; restoring it
    is a new compare-and-set request using the observed value and old baseline.
    A failed write/readback is never reported as successful.
    """
    _valid_identity(serial, register_version)
    if not isinstance(field, str) or not isinstance(baseline, str) or not isinstance(value, str):
        raise LiveControlError("field, baseline and value must be strings")
    prefix = serial[:3]
    report = _report(serial, field, baseline, value, register_version)
    backend = backend if backend is not None else fleet.decimctl
    with _LOCK:
        try:
            matches = [(_text(mfr), _text(desc)) for mfr, desc, sn in backend.list_devices()
                       if _text(sn) == serial]
            if len(matches) != 1 or matches[0][1] != fleet.MODELS[prefix]:
                raise LiveControlError("expected exactly one matching discovered USB model/serial")
            with backend.Device(serial=serial) as device:
                raw = _check_device(device, serial, register_version)
                row = _row(prefix, raw, field)
                if row is None or row["value"] != baseline:
                    raise LiveControlError("stale or unmapped baseline; refresh before testing")
                plan = _plan(serial, row, raw, value)
                if plan is None:
                    report.update(readback=baseline, restore_status="not_needed")
                    return report
                address, before, requested = plan
                observed = None
                try:
                    report.update(write_attempted=True, changed=None)
                    device.fpga_write_bytes(address, requested)
                    observed = _check_device(device, serial, register_version)
                    actual = fleet.decode_controls(prefix, observed).get(field)
                    report.update(readback=actual, value=actual,
                                  changed=observed[address:address+len(before)] != before)
                    if observed[address:address+len(requested)] != requested or actual != value:
                        raise LiveControlError("register readback mismatch")
                    report.update(changed=True, restore_status="operator_restore_pending")
                    return report
                except Exception as exc:
                    # If a write or read threw, one fresh guarded read may still
                    # establish a safe reverse plan. Do not retry the write.
                    if observed is None:
                        try:
                            observed = _check_device(device, serial, register_version)
                            report["readback"] = fleet.decode_controls(prefix, observed).get(field)
                        except Exception:
                            pass
                    _restore(device, serial, field, baseline, register_version,
                             address, before, requested, observed, report)
                    raise LiveControlError(f"hardware beta write/readback failed: {type(exc).__name__}: {exc}",
                                           report) from exc
        except LiveControlError as exc:
            raise LiveControlError(str(exc), exc.report if "control" in exc.report else report) from exc
        except Exception as exc:
            raise LiveControlError(f"hardware beta preflight failed: {type(exc).__name__}: {exc}", report) from exc
