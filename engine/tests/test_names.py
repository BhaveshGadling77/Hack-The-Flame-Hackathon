"""One name, one thing: a second table or function of the same name would silently replace the first."""
import ast
from collections import Counter
from pathlib import Path

import pytest

FILES = sorted((Path(__file__).parent.parent / "flame").glob("*.py"))


@pytest.mark.parametrize("file", FILES, ids=lambda f: f.name)
def test_no_name_is_defined_twice(file):
    names = Counter()
    for node in ast.parse(file.read_text()).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names[node.name] += 1
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
        elif isinstance(node, ast.ImportFrom):
            names.update(a.asname or a.name for a in node.names)
    assert [n for n, times in names.items() if times > 1] == []
