"""Unity E1: independent Unity engine adapter core."""

__version__ = "0.1.0"

from .diagnostics import build_compatibility_report, build_session_diagnostics, diagnose_error

__all__ = ["__version__", "build_compatibility_report", "build_session_diagnostics", "diagnose_error"]
