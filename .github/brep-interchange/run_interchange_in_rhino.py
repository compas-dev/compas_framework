#! python 3
# ruff: noqa: EXE001
"""Run the shared interchange regressions in Rhino's embedded Python."""

from importlib.util import module_from_spec
from importlib.util import spec_from_file_location
from pathlib import Path

if __name__ == "__main__":
    host_path = Path(__file__).resolve().with_name("run_in_rhino.py")
    spec = spec_from_file_location("_compas_interchange_rhino_host", host_path)
    host = module_from_spec(spec)
    spec.loader.exec_module(host)
    host.main(("export", "import"), "rhino-interchange-host-report.json")
