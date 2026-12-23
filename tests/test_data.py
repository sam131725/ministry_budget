"""Offline checks on the built database. Run: python -m unittest -v"""
import unittest

from ministry_budget import db, graph_rag, vectors

RECONCILE = """
SELECT a.demand_no, a.department, a.total_cr, ROUND(COALESCE(SUM(h.amount_cr), 0), 2)
FROM india_ministry_allocation a
LEFT JOIN india_head_expenditure h ON h.demand_no = a.demand_no
  AND h.fiscal_year = '2026-27' AND h.estimate_type = 'budget_estimate'
GROUP BY a.demand_no, a.department, a.total_cr
HAVING ABS(a.total_cr - COALESCE(SUM(h.amount_cr), 0)) > 1
"""


class DataTests(unittest.TestCase):
    def test_heads_reconcile_with_published_totals(self):
        self.assertEqual(db.run_sql(RECONCILE)["rows"], [])

    def test_all_demands_loaded(self):
        rows = db.run_sql("SELECT COUNT(DISTINCT demand_no) FROM india_ministry_allocation")["rows"]
        self.assertEqual(rows[0][0], 102)

    def test_writes_are_refused(self):
        for sql in ("DELETE FROM india_summary", "DROP TABLE world_indicator",
                    "ATTACH DATABASE 'x.db' AS x", "PRAGMA table_info(india_summary)"):
            with self.subTest(sql=sql), self.assertRaises(db.SQLError):
                db.run_sql(sql)

    def test_document_search(self):
        self.assertTrue(db.search_documents("capital expenditure"))

    def test_hybrid_search(self):
        results = vectors.hybrid_search("support for chip manufacturing")
        self.assertIn("semiconductor", " ".join(r["text"].lower() for r in results))

    def test_graph_matches_database(self):
        found = graph_rag.explore("Defence")
        self.assertEqual(found["ministry"], "Ministry of Defence")
        self.assertEqual(round(sum(d["total_cr"] for d in found["departments"])), 784678)


if __name__ == "__main__":
    unittest.main()
