"""Repository consistency: every metamodel module is registered and the synthetic case studies load."""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

from metamodel.core.Registry import Registry

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "metamodel"
CASES = sorted((ROOT / "tutorials").glob("0*_tutorial"))


def test_every_entity_and_relationship_module_is_registered():
    registry = Registry.load_default()
    registered = {c.__name__ for c in registry.get_entity_classes()} | {c.__name__ for c in registry.get_relationship_classes()}
    modules = {p.stem for d in ("organization", "infrastructure", "cyberThreat") for sub in ("entities", "rels")
               for p in (PACKAGE / d / sub).glob("*.py") if p.stem != "__init__"}
    assert modules - registered == set(), "unregistered (orphaned) modules"
    assert registered - modules == set()


@pytest.mark.parametrize("case", CASES, ids=lambda p: p.name)
def test_synthetic_case_study_python_and_yaml_agree(case):
    pytest.importorskip("yaml")
    from metamodel.io import loadModel

    spec = importlib.util.spec_from_file_location(f"case_{case.name}", case / "implementation.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    python_model = module.build_model()
    yaml_model = loadModel(case / "scenario.yaml")
    assert sorted(e.type for e in python_model.entities) == sorted(e.type for e in yaml_model.entities)
    assert sorted(r.type for r in python_model.relationships) == sorted(r.type for r in yaml_model.relationships)


def test_synthetic_readme_statistics_are_up_to_date():
    pytest.importorskip("yaml")
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "tutorial_report.py"), "--check"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
