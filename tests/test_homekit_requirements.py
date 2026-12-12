"""HomeKit's libraries come from the manifest, not from a runtime install.

Home Assistant resolves an integration's requirements together with the rest,
before setup; installing them from inside a running config entry with
async_process_requirements skipped that (HACS review, hacs/default#14889).
They are the libraries the core HomeKit integration pins, so the manifest asks
only for a minimum version: an exact pin or an upper bound would make Home
Assistant move the core's own copy (and hassfest rejects both).
The accessory module is still imported only when the option is on, inside the
try: a HAP-python the accessory cannot use turns HomeKit off, not the intercom.
"""
import ast
import json
from pathlib import Path

COMPONENT = Path(__file__).resolve().parents[1] / "custom_components" / "vimar_intercom"
HOMEKIT_LIBS = {"HAP-python", "PyQRCode", "base36"}


def _split(req):
    for op in (">=", "==", "<=", "~=", "!=", ">", "<"):
        if op in req:
            name, _, rest = req.partition(op)
            return name.strip(), op + rest
    return req.strip(), ""


def _manifest_requirements():
    return json.loads((COMPONENT / "manifest.json").read_text())["requirements"]


def test_the_manifest_lists_the_homekit_libraries():
    names = {_split(r)[0] for r in _manifest_requirements()}
    assert HOMEKIT_LIBS <= names


def test_the_homekit_libraries_have_only_a_minimum_version():
    for req in _manifest_requirements():
        name, spec = _split(req)
        if name in HOMEKIT_LIBS:
            assert spec.startswith(">="), req
            assert "," not in spec and "<" not in spec, req


def test_setup_does_not_install_requirements_at_runtime():
    source = (COMPONENT / "__init__.py").read_text()
    assert "async_process_requirements" not in source
    assert "HOMEKIT_REQUIREMENTS" not in (COMPONENT / "const.py").read_text()


def test_the_accessory_is_imported_only_inside_the_guarded_setup():
    tree = ast.parse((COMPONENT / "__init__.py").read_text())
    top = {n.module for n in tree.body if isinstance(n, ast.ImportFrom)}
    assert "homekit_accessory" not in top
    guarded = [n for n in ast.walk(tree) if isinstance(n, ast.Try)
               and any(isinstance(s, ast.ImportFrom) and s.module == "homekit_accessory"
                       for s in ast.walk(n))]
    assert guarded


def test_removing_an_entry_needs_no_pyhap():
    tree = ast.parse((COMPONENT / "homekit_files.py").read_text())
    imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not any("pyhap" in m or "homekit_accessory" in m for m in imported)
    assert "from .homekit_files import remove_homekit_files" in (COMPONENT / "__init__.py").read_text()
