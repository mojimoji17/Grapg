import tempfile
import unittest
from pathlib import Path

from grapg.indexer import build_snapshot
from grapg.cli import main
from grapg.validation import validate


class PythonIndexerTests(unittest.TestCase):
    def test_extracts_files_symbols_calls_and_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pkg").mkdir()
            (root / "pkg" / "__init__.py").write_text("from .service import run\n", encoding="utf-8")
            (root / "pkg" / "service.py").write_text(
                "def helper():\n    return 1\n\ndef run():\n    return helper()\n",
                encoding="utf-8",
            )
            snapshot, diagnostics = build_snapshot(root)
            kinds = {node["kind"] for node in snapshot["nodes"]}
            edge_types = {edge["type"] for edge in snapshot["edges"]}
            self.assertIn("file", kinds)
            self.assertIn("function", kinds)
            self.assertIn("calls", edge_types)
            self.assertIn("imports", edge_types)
            self.assertEqual(validate(snapshot), [])
            self.assertEqual(diagnostics["summary"]["files_indexed"], 2)

    def test_nested_function_and_class_method_calls_have_existing_endpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "service.py").write_text(
                "class Service:\n    def run(self):\n        def inner():\n            return 1\n        return inner()\n",
                encoding="utf-8",
            )
            snapshot, _ = build_snapshot(root)
            node_ids = {node["id"] for node in snapshot["nodes"]}
            for edge in snapshot["edges"]:
                self.assertIn(edge["from"], node_ids)
                self.assertIn(edge["to"], node_ids)
            self.assertIn("calls", {edge["type"] for edge in snapshot["edges"]})

    def test_ids_and_output_are_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
            first, first_diag = build_snapshot(root)
            second, second_diag = build_snapshot(root)
            self.assertEqual(first, second)
            self.assertEqual(first_diag, second_diag)

    def test_parse_error_is_diagnostic_not_a_fabricated_node(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "broken.py").write_text("def broken(:\n", encoding="utf-8")
            snapshot, diagnostics = build_snapshot(root)
            self.assertEqual(len(snapshot["nodes"]), 1)
            self.assertEqual(diagnostics["diagnostics"][0]["code"], "PYTHON_PARSE_ERROR")

    def test_cli_writes_graph_and_diagnostics_atomically(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "source"
            root.mkdir()
            (root / "app.py").write_text("def run():\\n    return 1\\n", encoding="utf-8")
            graph_path = Path(tmp) / "out" / "graph.json"
            diagnostics_path = Path(tmp) / "out" / "diagnostics.json"
            exit_code = main(["index", str(root), "--output", str(graph_path), "--diagnostics", str(diagnostics_path)])
            self.assertEqual(exit_code, 0)
            self.assertTrue(graph_path.exists())
            self.assertTrue(diagnostics_path.exists())

    def test_does_not_follow_symlinked_python_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            outside = Path(tmp) / "outside.py"
            outside.write_text("secret = True\\n", encoding="utf-8")
            (root / "linked.py").symlink_to(outside)
            snapshot, _ = build_snapshot(root)
            self.assertEqual(snapshot["nodes"], [])

    def test_ignores_virtualenv_and_hidden_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".venv").mkdir()
            (root / ".venv" / "ignored.py").write_text("x = 1\n", encoding="utf-8")
            (root / "visible.py").write_text("x = 2\n", encoding="utf-8")
            snapshot, _ = build_snapshot(root)
            self.assertEqual([n["path"] for n in snapshot["nodes"] if n["kind"] == "file"], ["visible.py"])


    def test_resolves_self_method_calls_to_the_current_class(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "service.py").write_text(
                "class Service:\\n"
                "    def run(self):\\n"
                "        return self.helper()\\n"
                "    def helper(self):\\n"
                "        return 1\\n",
                encoding="utf-8",
            )
            snapshot, _ = build_snapshot(root)
            nodes = {node["id"]: node for node in snapshot["nodes"]}
            calls = [edge for edge in snapshot["edges"] if edge["type"] == "calls"]
            self.assertEqual(len(calls), 1)
            self.assertEqual(nodes[calls[0]["to"]]["symbol"], "Service.helper")

    def test_does_not_resolve_imported_names_shadowed_by_parameters_or_locals(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pkg").mkdir()
            (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
            (root / "pkg" / "service.py").write_text(
                "def run():\n    return 1\n", encoding="utf-8"
            )
            (root / "app.py").write_text(
                "from pkg.service import run as execute\n"
                "def by_parameter(execute):\n"
                "    execute()\n"
                "def by_local():\n"
                "    execute = lambda: None\n"
                "    execute()\n"
                "def genuinely_imported():\n"
                "    execute()\n",
                encoding="utf-8",
            )
            snapshot, diagnostics = build_snapshot(root)
            nodes = {node["id"]: node for node in snapshot["nodes"]}
            calls = [edge for edge in snapshot["edges"] if edge["type"] == "calls"]
            imported_targets = [
                edge for edge in calls
                if nodes[edge["to"]]["path"] == "pkg/service.py"
            ]
            self.assertEqual(len(imported_targets), 1)
            unresolved = [
                item for item in diagnostics["diagnostics"]
                if item["code"] == "CALL_NOT_RESOLVED"
            ]
            self.assertEqual(len(unresolved), 2)

    def test_resolves_imported_function_aliases_and_module_alias_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pkg").mkdir()
            (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
            (root / "pkg" / "service.py").write_text(
                "def run():\n    return 1\n", encoding="utf-8"
            )
            (root / "app.py").write_text(
                "from pkg.service import run as execute\n"
                "import pkg.service as service\n"
                "def main():\n"
                "    execute()\n"
                "    service.run()\n",
                encoding="utf-8",
            )
            snapshot, _ = build_snapshot(root)
            nodes = {node["id"]: node for node in snapshot["nodes"]}
            calls = [edge for edge in snapshot["edges"] if edge["type"] == "calls"]
            self.assertEqual(len(calls), 2)
            self.assertTrue(all(nodes[edge["to"]]["path"] == "pkg/service.py" for edge in calls))
            self.assertTrue(all(nodes[edge["to"]]["symbol"] == "run" for edge in calls))


if __name__ == "__main__":
    unittest.main()
