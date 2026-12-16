import tomllib
from importlib.metadata import distributions
from pathlib import Path
from runpy import run_path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


ROOT = Path(__file__).resolve().parents[1]


def test_version_matches_release_configuration():
    version = run_path(str(ROOT / "src" / "compas_framework" / "__init__.py"))["__version__"]
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    assert version == project["tool"]["bumpversion"]["current_version"]


def test_runtime_dependencies_are_published_versions():
    configuration = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    dependencies = [Requirement(value) for value in configuration["project"]["dependencies"]]

    assert {canonicalize_name(requirement.name) for requirement in dependencies} == {
        "compas",
        "compas-cgal",
        "compas-libigl",
        "compas-occt",
    }
    for requirement in dependencies:
        assert requirement.url is None
        assert requirement.marker is None
        assert not requirement.extras
        (specifier,) = requirement.specifier
        assert specifier.operator == "=="
        assert "*" not in specifier.version
    assert "sources" not in configuration["tool"].get("uv", {})


def test_development_environment_contains_only_tools():
    configuration = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    runtime = {canonicalize_name(Requirement(value).name) for value in configuration["project"]["dependencies"]}
    installed = {canonicalize_name(distribution.metadata["Name"]) for distribution in distributions()}

    assert not installed.intersection(runtime | {"compas-framework"})
