import ast
import json
from pathlib import Path
import sys

import numpy as np
import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLES_DIR = REPO_ROOT / "examples"


def _iter_code_cells(notebook_path):
    notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            yield "".join(cell["source"])


def _references_py3d_engine(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(
                alias.name == "py3d_engine" or alias.name.startswith("py3d_engine.")
                for alias in node.names
            ):
                return True
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == "py3d_engine" or module.startswith("py3d_engine."):
                return True
    return False


def _defines_py3d_helpers(tree):
    names = {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    }
    return "OrbitCamera" in names or "project_vector" in names


@pytest.mark.parametrize("notebook_name", ["18.plot3d.ipynb", "19.3d_monkey.ipynb"])
def test_3d_example_notebook_has_no_py3d_engine_dependency(
    notebook_name, monkeypatch, tmp_path
):
    notebook_path = EXAMPLES_DIR / notebook_name
    code_cells = list(_iter_code_cells(notebook_path))

    trees = [(src, ast.parse(src)) for src in code_cells if src.strip()]
    for _, tree in trees:
        assert not _references_py3d_engine(tree)

    helper_cells = [src for src, tree in trees if _defines_py3d_helpers(tree)]
    assert helper_cells, f"{notebook_name} must define 3D helpers inline"

    filtered_path = [
        entry for entry in sys.path if Path(entry).resolve() != EXAMPLES_DIR.resolve()
    ]
    monkeypatch.setattr(sys, "path", filtered_path)
    monkeypatch.delitem(sys.modules, "py3d_engine", raising=False)
    monkeypatch.chdir(tmp_path)

    namespace = {}
    for src in helper_cells:
        exec(compile(src, f"{notebook_name}", "exec"), namespace)

    OrbitCamera = namespace["OrbitCamera"]
    project_vector = namespace["project_vector"]

    camera = OrbitCamera(10, [0, 0, 0], 1.0)
    assert camera.matrix.shape == (4, 4)
    np.testing.assert_array_equal(camera.up, np.array([0, 0, 1]))

    x = np.array([-0.5, 0.0, 0.5])
    y = np.array([0.25, -0.25, 0.0])
    z = np.array([0.0, 0.5, -0.5])
    px, py, pz = project_vector(x, y, z, camera.matrix)
    assert px.shape == x.shape
    assert py.shape == y.shape
    assert pz.shape == z.shape
    assert np.all(np.isfinite(px))
    assert np.all(np.isfinite(py))
    assert np.all(np.isfinite(pz))

    camera.update_position(100, 30)
    np.testing.assert_array_equal(camera.up, np.array([0, 0, -1]))
