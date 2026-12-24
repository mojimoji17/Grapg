import unittest

from grapg.context import build_context


def graph_fixture():
    unknown = {"required": [], "evidence": []}
    return {
        "schema_version": "1.0.0",
        "source_commit": None,
        "nodes": [
            {"id": "file.a", "kind": "file", "name": "a.py", "path": "a.py", "verification": unknown},
            {"id": "fn.a", "kind": "function", "name": "run", "symbol": "run", "path": "a.py",
             "locator": {"start_line": 3}, "verification": unknown},
            {"id": "file.b", "kind": "file", "name": "b.py", "path": "b.py", "verification": unknown},
        ],
        "edges": [
            {"id": "owns.a", "type": "owns", "from": "file.a", "to": "fn.a", "verification": unknown},
            {"id": "imports.ab", "type": "imports", "from": "file.a", "to": "file.b", "verification": unknown},
        ],
    }


class ContextTests(unittest.TestCase):
    def test_symbol_query_returns_bounded_neighbors_and_locators(self):
        result = build_context(graph_fixture(), symbol="run", hops=1)
        self.assertEqual(result["matched_node_ids"], ["fn.a"])
        self.assertEqual({node["id"] for node in result["nodes"]}, {"file.a", "fn.a"})
        function_node = next(node for node in result["nodes"] if node["id"] == "fn.a")
        self.assertEqual(function_node["locator"], {"start_line": 3})

    def test_path_query_with_zero_hops_returns_only_match(self):
        result = build_context(graph_fixture(), path="b.py", hops=0)
        self.assertEqual([node["id"] for node in result["nodes"]], ["file.b"])
        self.assertEqual(result["edges"], [])

    def test_rejects_ambiguous_query(self):
        with self.assertRaises(ValueError):
            build_context(graph_fixture(), path="a.py", symbol="run")

    def test_node_limit_is_explicitly_reported(self):
        result = build_context(graph_fixture(), path="a.py", hops=3, max_nodes=1)
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["nodes"]), 1)


if __name__ == "__main__":
    unittest.main()
