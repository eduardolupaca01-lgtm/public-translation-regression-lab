"""Unity R1 engine package.

The public package name is unity_r1. A temporary import alias keeps the
existing E1 test modules working while the product is migrated in place.
"""
import sys as _sys

_sys.modules.setdefault("unity_e1", _sys.modules[__name__])
