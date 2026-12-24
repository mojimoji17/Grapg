import unittest

from grapg.impact import calculate_impact
from grapg.model import Graph, Verification, Evidence, VerificationStatus
from grapg.validation import validate


def snapshot():
    unknown = {"required": [], "evidence": []}
    return {
        "schema_version": "1.0.0",
        "source_commit": None,
        "nodes": [
            {"id": "a", "kind": "module", "name": "A", "verification": unknown},
            {"id": "b", "kind": "module", "name": "B", "verification": unknown},
            {"id": "c", "kind": "module", "name": "C", "verification": unknown},
        ],
        "edges": [
            {"id": "ab", "type": "calls", "from": "a", "to": "b", "verification": unknown},
            {"id": "bc", "type": "writes", "from": "b", "to": "c", "verification": unknown},
        ],
    }


class GraphValidationTests(unittest.TestCase):
    def test_empty_bootstrap_graph_is_valid(self):
        self.assertEqual(validate({"schema_version": "1.0.0", "source_commit": None, "nodes": [], "edges": []}), [])

    def test_rejects_duplicate_ids(self):
        raw = snapshot()
        raw["nodes"].append(dict(raw["nodes"][0]))
        self.assertTrue(any("duplicate node id" in error for error in validate(raw)))

    def test_rejects_dangling_edge(self):
        raw = snapshot()
        raw["edges"][0]["to"] = "missing"
        self.assertTrue(any("references missing node" in error for error in validate(raw)))

    def test_rejects_path_traversal(self):
        raw = snapshot()
        raw["nodes"][0]["path"] = "../outside"
        self.assertTrue(any("normalized repository-relative" in error for error in validate(raw)))


class ImpactTests(unittest.TestCase):
    def setUp(self):
        self.graph = Graph.from_dict(snapshot())

    def test_downstream_impact_contains_explainable_path(self):
        result = calculate_impact(self.graph, {"a"}, "downstream")
        self.assertEqual([(x.node_id, x.distance) for x in result], [("a", 0), ("b", 1), ("c", 2)])
        self.assertEqual(result[2].via_edges, ("ab", "bc"))

    def test_upstream_impact(self):
        result = calculate_impact(self.graph, {"c"}, "upstream")
        self.assertEqual({x.node_id for x in result}, {"a", "b", "c"})

    def test_depth_limit(self):
        result = calculate_impact(self.graph, {"a"}, "downstream", max_depth=1)
        self.assertEqual({x.node_id for x in result}, {"a", "b"})

    def test_unknown_start_node_fails_closed(self):
        with self.assertRaises(ValueError):
            calculate_impact(self.graph, {"not-in-graph"})


class VerificationTests(unittest.TestCase):
    def test_no_required_gates_is_unknown_not_green(self):
        self.assertEqual(Verification().derive("abcdef1234567"), VerificationStatus.UNKNOWN)

    def test_all_required_current_commit_evidence_is_verified(self):
        v = Verification(
            required=["unit", "integration"],
            evidence=[
                Evidence("unit", "test_a", "abcdef1234567", "passed"),
                Evidence("integration", "test_b", "abcdef1234567", "passed"),
            ],
        )
        self.assertEqual(v.derive("abcdef1234567"), VerificationStatus.VERIFIED)

    def test_failed_current_commit_evidence_is_broken(self):
        v = Verification(["unit"], [Evidence("unit", "test_a", "abcdef1234567", "failed")])
        self.assertEqual(v.derive("abcdef1234567"), VerificationStatus.BROKEN)

    def test_old_evidence_is_stale(self):
        v = Verification(["unit"], [Evidence("unit", "test_a", "1111111111111", "passed")])
        self.assertEqual(v.derive("abcdef1234567"), VerificationStatus.STALE)

    def test_current_pass_supersedes_older_evidence_for_same_gate(self):
        v = Verification(["unit"], [
            Evidence("unit", "old_run", "1111111111111", "passed"),
            Evidence("unit", "current_run", "abcdef1234567", "passed"),
        ])
        self.assertEqual(v.derive("abcdef1234567"), VerificationStatus.VERIFIED)

    def test_graph_loader_preserves_source_locators(self):
        raw = snapshot()
        raw["nodes"][0]["locator"] = {"start_line": 4, "start_column": 2}
        raw["edges"][0]["locator"] = {"start_line": 8, "start_column": 4}
        raw["edges"][0]["confidence"] = 0.85
        graph = Graph.from_dict(raw)
        self.assertEqual(graph.nodes["a"].locator["start_line"], 4)
        self.assertEqual(graph.edges["ab"].locator["start_line"], 8)
        self.assertEqual(graph.edges["ab"].confidence, 0.85)

    def test_graph_loader_ignores_serialized_verification_metadata_on_node_constructor(self):
        graph = Graph.from_dict(snapshot())
        self.assertEqual(set(graph.nodes), {"a", "b", "c"})
        self.assertIn("a", graph.node_verification)


if __name__ == "__main__":
    unittest.main()
