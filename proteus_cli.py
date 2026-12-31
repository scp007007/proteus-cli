"""Proteus 9 Professional CLI for agent-driven simulation setup.

Wraps the vendored proteus_automatic_api (project editing) and pds9_control
(live session control verified on Proteus 9 Professional 9.0.40482.2 x64/Qt5).
All output is JSON on stdout: {"ok": true, "result": ...} or
{"ok": false, "error": "..."} with exit code 1.

Offline editing (no GUI, fast):
  info | lib-search | lib-get | create | list | pins | add | import-device |
  connect | terminal | update | move | delete | bind-controls | set-firmware

Live session (launches PDS.exe; needs interactive desktop):
  sim-status | sim-start | sim-pause | sim-stop | sim-reset | sim-run
  screenshot | save | close-project
Each one-shot command launches its own Proteus process, acts, and closes it.

Persistent session for command sequences (one Proteus process kept open):
  proteus_cli.py serve --project X.pdsprj
  stdin:  {"cmd": "sim-start"}\n {"cmd": "sim-run", "seconds": 2}\n ...
  stdout: one JSON line per command
  serve commands: sim-status, sim-start, sim-pause, sim-stop, sim-reset,
  sim-run, screenshot, save, close

Coordinates: 100000 units = 1 mm, Y axis points up. Device values must be
printable ASCII. Devices not embedded in the template sample are imported
from the installed library automatically (`--library` disambiguates).
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "vendor", "proteus-automatic-api", "api"))
sys.path.insert(0, ROOT)


def _fail(message, **extra):
    print(json.dumps({"ok": False, "error": message, **extra}, ensure_ascii=False))
    sys.exit(1)


def _out(payload):
    print(json.dumps({"ok": True, "result": payload}, ensure_ascii=False, default=str))


def _props(pairs):
    props = {}
    for item in pairs or []:
        if "=" not in item:
            _fail(f"bad property (expected KEY=VALUE): {item}")
        key, value = item.split("=", 1)
        props[key] = value
    return props


def _open_circuit(path):
    from component_codec import Circuit
    if not os.path.isfile(path):
        _fail(f"project not found: {path}")
    return Circuit.open(path)


def _save(circuit, path):
    return circuit.save(path, overwrite=True)


def _ensure_device_template(circuit, device, library=None):
    """Make `device` placeable on an opened circuit.

    import_device refuses when the definition is already embedded in the
    project CDB but no instance of it was ever placed (so Circuit.open did
    not build a template). In that case borrow the identical template from
    a fresh sample-derived circuit, verifying the embedded bodies match.
    """
    import copy as _copy
    if device in circuit.templates:
        return None
    from device_library import definition_groups
    embedded = definition_groups(circuit._dsn)["devices"]
    if device in embedded:
        from component_codec import Circuit as _FreshCircuit
        donor = _FreshCircuit()
        if device in donor.templates:
            donor_defs = definition_groups(donor._dsn)["devices"]
            if embedded[device]["body"] == donor_defs[device]["body"]:
                circuit.templates[device] = _copy.deepcopy(donor.templates[device])
                return "borrowed-template"
            _fail(f"Embedded definition of {device} differs from the sample template; "
                  f"regenerate the project with `create` before placing {device}")
        _fail(f"{device} is embedded but has no sample template to borrow")
    try:
        circuit.import_device(device, library=library)
        return "imported"
    except Exception as exc:
        _fail(str(exc))


# ---------------------------------------------------------------- offline

def cmd_info(args):
    import proteus_automatic_api as p
    from device_library import LIBRARY_ROOT
    from component_codec import SOURCE as TEMPLATE
    from proteus9_uia import default_pds_executable, is_proteus9_executable
    pds = default_pds_executable()
    _out({
        "api_version": p.__version__,
        "library_dir": str(LIBRARY_ROOT),
        "library_exists": LIBRARY_ROOT.is_dir(),
        "template": str(TEMPLATE),
        "template_exists": TEMPLATE.is_file(),
        "pds_executable": str(pds),
        "pds_exists": pds.is_file(),
        "is_proteus9": is_proteus9_executable(pds) if pds.is_file() else False,
    })


def cmd_lib_search(args):
    from device_library import Library
    lib = Library()
    entries = lib.search(args.query)
    if args.library:
        entries = [e for e in entries if e.get("library", "").upper() == args.library.upper()]
    _out({"count": len(entries), "devices": entries[:args.limit]})


def cmd_lib_get(args):
    from device_library import Library
    lib = Library()
    try:
        device = lib.get(args.device, args.library) if args.library else lib.get(args.device)
    except Exception as exc:
        _fail(str(exc))
    _out(device)


def cmd_list(args):
    circuit = _open_circuit(args.project)
    components = circuit.components() if callable(circuit.components) else circuit.components
    _out({"components": components})


def cmd_pins(args):
    circuit = _open_circuit(args.project)
    _out({"ref": args.ref, "pins": circuit.pins(args.ref)})


def cmd_create(args):
    from component_codec import Circuit
    if os.path.exists(args.project) and not args.overwrite:
        _fail(f"target exists: {args.project}")
    # Circuit() builds a fresh, fully-recognized sheet from the template's
    # device definitions. A plain template copy would inherit this Proteus
    # build's unrecognized sample objects and make Circuit.open() refuse edits.
    circuit = Circuit()
    circuit.save(args.project, overwrite=True)
    _out({"project": args.project, "template": str(circuit.source)})


def cmd_add(args):
    circuit = _open_circuit(args.project)
    try:
        _ensure_device_template(circuit, args.dev, args.library)
        circuit.add(args.dev, args.ref, args.value, args.x, args.y,
                    properties=_props(args.prop))
    except SystemExit:
        raise
    except Exception as exc:
        _fail(str(exc))
    _save(circuit, args.project)
    _out({"ref": args.ref, "device": args.dev})


def cmd_import_device(args):
    circuit = _open_circuit(args.project)
    try:
        circuit.import_device(args.dev, library=args.library)
    except Exception as exc:
        _fail(str(exc))
    _save(circuit, args.project)
    _out({"imported": args.dev})


def cmd_connect(args):
    circuit = _open_circuit(args.project)
    try:
        circuit.connect(args.pin1, args.pin2)
    except Exception as exc:
        _fail(str(exc))
    _save(circuit, args.project)
    _out({"connected": [args.pin1, args.pin2]})


def cmd_terminal(args):
    circuit = _open_circuit(args.project)
    try:
        circuit.add_terminal(args.kind, args.name, pin=args.pin)
    except Exception as exc:
        _fail(str(exc))
    _save(circuit, args.project)
    _out({"terminal": {"kind": args.kind, "name": args.name, "pin": args.pin}})


def cmd_update(args):
    circuit = _open_circuit(args.project)
    changes = {}
    if args.value is not None:
        changes["value"] = args.value
    props = _props(args.prop)
    try:
        if changes:
            circuit.update(args.ref, **changes)
        if props:
            circuit.set_properties(args.ref, **props)
    except Exception as exc:
        _fail(str(exc))
    _save(circuit, args.project)
    _out({"ref": args.ref, "changes": {**changes, **props}})


def cmd_move(args):
    circuit = _open_circuit(args.project)
    try:
        circuit.move(args.ref, args.x, args.y)
        if args.rotate:
            circuit.rotate(args.ref, args.rotate)
    except Exception as exc:
        _fail(str(exc))
    _save(circuit, args.project)
    _out({"ref": args.ref, "x": args.x, "y": args.y})


def cmd_delete(args):
    circuit = _open_circuit(args.project)
    try:
        circuit.delete_component(args.ref)
    except Exception as exc:
        _fail(str(exc))
    _save(circuit, args.project)
    _out({"deleted": args.ref})


def cmd_bind_controls(args):
    circuit = _open_circuit(args.project)
    try:
        circuit.bind_controls(*args.ref)
    except Exception as exc:
        _fail(str(exc))
    _save(circuit, args.project)
    _out({"bound": args.ref})


def cmd_set_firmware(args):
    circuit = _open_circuit(args.project)
    try:
        circuit.set_properties(args.ref, PROGRAM=os.path.abspath(args.file))
    except Exception as exc:
        _fail(str(exc))
    _save(circuit, args.project)
    _out({"ref": args.ref, "program": os.path.abspath(args.file)})


# ---------------------------------------------------------------- session

def _open_control(project):
    """Launch PDS.exe with the project and return (control, is_proteus9)."""
    from pds9_control import ensure_sim_temp
    from proteus9_uia import default_pds_executable, is_proteus9_executable
    from proteus_session import Session
    if not os.path.isfile(project):
        _fail(f"project not found: {project}")
    # PDS.exe stages its simulation netlist (ISA*.SDF) in %TEMP%; a harness
    # that breaks user-TEMP access makes PROSPICE fail with fatal errors.
    ensure_sim_temp()
    exe = default_pds_executable()
    session = Session(project, executable=exe)
    if is_proteus9_executable(exe):
        from pds9_control import Proteus9Control
        return Proteus9Control(session), True
    return session, False


def _finish(control, is9):
    try:
        if is9:
            control.close()
        else:
            control.close()
    except Exception as exc:
        _out({"warning": f"close failed: {exc}"})


def cmd_sim_status(args):
    control, is9 = _open_control(args.project)
    try:
        _out(control.status() if is9 else _sim8(control).status())
    finally:
        _finish(control, is9)


def cmd_sim_start(args):
    control, is9 = _open_control(args.project)
    try:
        _out(control.start() if is9 else _sim8(control).start())
    finally:
        _finish(control, is9)


def cmd_sim_pause(args):
    control, is9 = _open_control(args.project)
    try:
        _out(control.pause() if is9 else _sim8(control).pause())
    finally:
        _finish(control, is9)


def cmd_sim_stop(args):
    control, is9 = _open_control(args.project)
    try:
        _out(control.stop() if is9 else _sim8(control).stop())
    finally:
        _finish(control, is9)


def cmd_sim_reset(args):
    control, is9 = _open_control(args.project)
    try:
        _out(control.stop() if is9 else _sim8(control).reset())
    finally:
        _finish(control, is9)


def cmd_sim_run(args):
    control, is9 = _open_control(args.project)
    try:
        _out(control.run_for(args.seconds) if is9 else _sim8(control).run_for(args.seconds))
    finally:
        _finish(control, is9)


def cmd_screenshot(args):
    control, is9 = _open_control(args.project)
    try:
        if is9:
            _out(control.screenshot(args.out))
        else:
            _out(control.screenshot(args.out, overwrite=True))
    finally:
        _finish(control, is9)


def cmd_save(args):
    control, is9 = _open_control(args.project)
    try:
        _out(control.save() if is9 else {"saved": bool(control.save())})
    finally:
        _finish(control, is9)


def _sim8(session):
    from simulation import Simulation
    return Simulation(session)


# ---------------------------------------------------------------- serve

def cmd_serve(args):
    control, is9 = _open_control(args.project)

    def respond(payload):
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
        sys.stdout.flush()

    respond({"ok": True, "result": {"session": "open", "project": args.project}})

    def dispatch(req):
        cmd = req.get("cmd")
        if cmd == "close":
            _finish(control, is9)
            respond({"ok": True, "result": {"session": "closed"}})
            return True
        if cmd == "sim-status":
            respond({"ok": True, "result": control.status() if is9 else _sim8(control).status()})
        elif cmd == "sim-start":
            respond({"ok": True, "result": control.start() if is9 else _sim8(control).start()})
        elif cmd == "sim-pause":
            respond({"ok": True, "result": control.pause() if is9 else _sim8(control).pause()})
        elif cmd == "sim-stop" or cmd == "sim-reset":
            respond({"ok": True, "result": control.stop() if is9 else _sim8(control).stop()})
        elif cmd == "sim-run":
            seconds = float(req["seconds"])
            respond({"ok": True, "result": control.run_for(seconds) if is9
                     else _sim8(control).run_for(seconds)})
        elif cmd == "screenshot":
            respond({"ok": True, "result": control.screenshot(req["out"]) if is9
                     else control.screenshot(req["out"], overwrite=True)})
        elif cmd == "save":
            respond({"ok": True, "result": control.save() if is9
                     else {"saved": bool(control.save())}})
        else:
            respond({"ok": False, "error": f"unknown serve command: {cmd}"})
        return False

    try:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                if dispatch(json.loads(line)):
                    return
            except Exception as exc:
                respond({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
    finally:
        try:
            _finish(control, is9)
        except Exception:
            pass


# ---------------------------------------------------------------- parser

def build_parser():
    parser = argparse.ArgumentParser(prog="proteus-cli", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, fn):
        p = sub.add_parser(name)
        p.set_defaults(func=fn)
        return p

    add("info", cmd_info)

    p = add("lib-search", cmd_lib_search)
    p.add_argument("query")
    p.add_argument("--library")
    p.add_argument("--limit", type=int, default=20)

    p = add("lib-get", cmd_lib_get)
    p.add_argument("device")
    p.add_argument("--library")

    p = add("create", cmd_create)
    p.add_argument("project")
    p.add_argument("--overwrite", action="store_true")

    p = add("list", cmd_list)
    p.add_argument("project")

    p = add("pins", cmd_pins)
    p.add_argument("project")
    p.add_argument("--ref", required=True)

    p = add("add", cmd_add)
    p.add_argument("project")
    p.add_argument("--dev", required=True)
    p.add_argument("--ref", required=True)
    p.add_argument("--value", default="")
    p.add_argument("--x", type=int, default=0)
    p.add_argument("--y", type=int, default=0)
    p.add_argument("--prop", action="append", default=[])
    p.add_argument("--library", help="device library to import from when ambiguous")

    p = add("import-device", cmd_import_device)
    p.add_argument("project")
    p.add_argument("--dev", required=True)
    p.add_argument("--library")

    p = add("connect", cmd_connect)
    p.add_argument("project")
    p.add_argument("--pin1", required=True)
    p.add_argument("--pin2", required=True)

    p = add("terminal", cmd_terminal)
    p.add_argument("project")
    p.add_argument("--kind", required=True,
                   help="power, ground, input, output, label, default")
    p.add_argument("--name", default="")
    p.add_argument("--pin")

    p = add("update", cmd_update)
    p.add_argument("project")
    p.add_argument("--ref", required=True)
    p.add_argument("--value")
    p.add_argument("--prop", action="append", default=[])

    p = add("move", cmd_move)
    p.add_argument("project")
    p.add_argument("--ref", required=True)
    p.add_argument("--x", type=int, required=True)
    p.add_argument("--y", type=int, required=True)
    p.add_argument("--rotate", type=int, default=0)

    p = add("delete", cmd_delete)
    p.add_argument("project")
    p.add_argument("--ref", required=True)

    p = add("bind-controls", cmd_bind_controls)
    p.add_argument("project")
    p.add_argument("--ref", action="append", required=True)

    p = add("set-firmware", cmd_set_firmware)
    p.add_argument("project")
    p.add_argument("--ref", required=True)
    p.add_argument("--file", required=True)

    for name in ("sim-status", "sim-start", "sim-pause", "sim-stop", "sim-reset",
                 "sim-run", "screenshot", "save"):
        p = add(name, globals()[f"cmd_{name.replace('-', '_')}"])
        p.add_argument("project")
    sub.choices["sim-run"].add_argument("--seconds", type=float, required=True)
    sub.choices["screenshot"].add_argument("--out", required=True)

    p = add("serve", cmd_serve)
    p.add_argument("--project", required=True)

    return parser


def main():
    args = build_parser().parse_args()
    try:
        args.func(args)
    except SystemExit:
        raise
    except Exception as exc:
        _fail(f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
