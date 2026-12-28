"""Local Ask tests; no real Gemini or BigQuery credentials are used."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace, ModuleType
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from ai.config import PROJECT_ID
from ai.sql_safety import (MAX_BYTES_BILLED, UnsafeQueryError, validate_sql,
                           validate_dry_run, run_safe_query)
from ai.rag import ReviewScope, ReviewAnswer, normalize_scope, validate_citations, retrieval_sql
from ai.answer_service import answer_question, resolve_numeric_scope, needs_numeric_scope
from ai.router import Path as RoutePath, Route
from ai.text_to_sql import live_schema

APPROVED = SimpleNamespace(project=PROJECT_ID, dataset_id="fd_marts", table_id="mart_daily_gmv")

def dry_job(kind="SELECT", size=100, tables=None, fields=None):
    return SimpleNamespace(statement_type=kind, total_bytes_processed=size,
        referenced_tables=[APPROVED] if tables is None else tables, schema=fields or [])

class FakeResults(list):
    schema = [SimpleNamespace(name="gmv", field_type="NUMERIC")]
    total_rows = 1

class FakeBq:
    def __init__(self, job=None):
        self.calls = []
        self.dry = job if job is not None else dry_job()
    def query(self, sql, *, location, job_config):
        self.calls.append(job_config)
        if getattr(job_config, "dry_run", False):
            return self.dry
        return SimpleNamespace(result=lambda max_results: FakeResults([{"gmv":42}]))

def fake_bigquery_modules():
    google = ModuleType("google")
    cloud = ModuleType("google.cloud")
    bq = ModuleType("google.cloud.bigquery")
    bq.QueryJobConfig = SimpleNamespace
    cloud.bigquery = bq
    google.cloud = cloud
    return {"google":google, "google.cloud":cloud, "google.cloud.bigquery":bq}

def fake_genai_modules():
    google = ModuleType("google")
    genai = ModuleType("google.genai")
    t = SimpleNamespace(GenerateContentConfig=SimpleNamespace)
    genai.types = t
    google.genai = genai
    return {"google":google, "google.genai":genai}

class SafetyTests(unittest.TestCase):
    def test_approved_query(self):
        self.assertTrue(validate_sql("SELECT SUM(gmv) FROM mart_daily_gmv"))
        self.assertEqual(validate_dry_run(dry_job()),100)

    def test_blocks_nonselect_and_external(self):
        attempts = [
            "DROP TABLE fct_orders",
            "UPDATE fct_orders SET sales_amount=0",
            "SELECT gmv FROM mart_daily_gmv; DELETE FROM fct_orders",
            "SELECT EXTERNAL_QUERY('connection','select x')",
            "SELECT `remote-project.d.routine`(1) FROM mart_daily_gmv",
            "SELECT amount FROM fd_raw.orders",
            "SELECT user_id FROM fct_orders",
            "SELECT gmv, t.* FROM mart_daily_gmv t",
            "SELECT * FROM mart_daily_gmv",
            "SELECT --hidden\n gmv FROM mart_daily_gmv",
        ]
        for sql in attempts:
            with self.subTest(sql=sql), self.assertRaises(UnsafeQueryError):
                validate_sql(sql)

    def test_dry_run_fail_closed(self):
        for job in (
            dry_job(kind="SCRIPT"), dry_job(size=None), dry_job(size=MAX_BYTES_BILLED+1),
            dry_job(tables=[]),
            dry_job(tables=[SimpleNamespace(project="other",dataset_id="fd_marts",table_id="mart_daily_gmv")]),
            dry_job(tables=[SimpleNamespace(project=PROJECT_ID,dataset_id="fd_raw",table_id="orders")]),
            dry_job(tables=[SimpleNamespace(project=PROJECT_ID,dataset_id="fd_marts",table_id="other_table")]),
            dry_job(fields=[SimpleNamespace(name="private",field_type="RECORD")]),
        ):
            with self.subTest(job=job), self.assertRaises(UnsafeQueryError):
                validate_dry_run(job)

    def test_real_run_uses_cap_and_dryrun_first(self):
        client=FakeBq()
        with patch.dict(sys.modules,fake_bigquery_modules()):
            df=run_safe_query(client,"SELECT SUM(gmv) AS gmv FROM mart_daily_gmv")
        self.assertEqual(len(client.calls),2)
        self.assertTrue(client.calls[0].dry_run)
        self.assertEqual(client.calls[1].maximum_bytes_billed,MAX_BYTES_BILLED)
        self.assertEqual(df.gmv.iloc[0],42)

    def test_rejected_dry_run_never_executes(self):
        client=FakeBq(dry_job(size=MAX_BYTES_BILLED+1))
        with patch.dict(sys.modules,fake_bigquery_modules()), self.assertRaises(UnsafeQueryError):
            run_safe_query(client,"SELECT SUM(gmv) FROM mart_daily_gmv")
        self.assertEqual(len(client.calls),1)

class RagTests(unittest.TestCase):
    def test_scoped_retrieval_sql(self):
        sql=retrieval_sql()
        self.assertIn("mart_review_search_embeddings",sql)
        self.assertIn("VECTOR_SEARCH",sql)
        self.assertIn("PARTITION BY m.review_text",sql)
        self.assertIn("@restaurant",sql)
        self.assertIn("@city",sql)
        self.assertIn("@is_on_time",sql)

    def test_bad_scope(self):
        with self.assertRaises(ValueError):
            normalize_scope(ReviewScope(min_rating=5,max_rating=1))
        with self.assertRaises(ValueError):
            normalize_scope(ReviewScope(start_date="2025-12-31",end_date="2025-01-01"))
        with self.assertRaises(ValueError):
            normalize_scope(ReviewScope(city="Mumbai"),{"city":"Delhi"})

    def test_scope_from_numbers(self):
        self.assertEqual(normalize_scope(ReviewScope(),{"city":"Delhi"}).city,"Delhi")

    def test_grounded_citation(self):
        rows=[{"review_id":4,"review_text":"synthetic"}]
        text,sources=validate_citations(ReviewAnswer(supported=True,answer="A review [4].",
            cited_review_ids=["4"]),rows)
        self.assertIn("[4]",text)
        self.assertEqual(sources,rows)

    def test_reject_hallucinated_or_missing_citation(self):
        rows=[{"review_id":4}]
        for r in (
            ReviewAnswer(supported=True,answer="Unverified",cited_review_ids=["999"]),
            ReviewAnswer(supported=True,answer="Unverified [999]",cited_review_ids=["4"]),
            ReviewAnswer(supported=True,answer="No source",cited_review_ids=[]),
            ReviewAnswer(supported=False,answer="Unsupported",cited_review_ids=["4"]),
        ):
            self.assertEqual(validate_citations(r,rows),(None, []))

class RoutingAndIntegrationTests(unittest.TestCase):
    def test_router_structured_paths(self):
        from ai.router import route
        for path in RoutePath:
            fake=SimpleNamespace(models=SimpleNamespace(generate_content=lambda **k:
                SimpleNamespace(parsed=Route(path=path))))
            with patch.dict(sys.modules,fake_genai_modules()):
                self.assertEqual(route("a question",fake),path.value)

    @patch("ai.answer_service.answer_numbers")
    @patch("ai.answer_service.ask_reviews")
    def test_manual_numeric_bypasses_reviews(self,reviews,numbers):
        numbers.return_value=("GMV 10","summary","SELECT ...",pd.DataFrame({"gmv":[10]}))
        result=answer_question("GMV",None,None,"numbers")
        self.assertEqual(result.path,"numbers")
        self.assertEqual(result.numbers,"GMV 10")
        reviews.assert_not_called()

    @patch("ai.answer_service.answer_numbers")
    @patch("ai.answer_service.ask_reviews")
    def test_both_passes_verified_city(self,reviews,numbers):
        numbers.return_value=("Delhi","summary","SELECT ...",pd.DataFrame({"city":["Delhi"]}))
        reviews.return_value=("Some reviews",[])
        result=answer_question("Which city is slowest, and what do reviews say there?",None,None,"both")
        self.assertFalse(result.errors)
        reviews.assert_called_once()
        self.assertEqual(reviews.call_args.kwargs["resolved"],{"city":"Delhi"})

    @patch("ai.answer_service.answer_numbers")
    @patch("ai.answer_service.ask_reviews")
    def test_both_without_resolved_scope_does_not_broaden(self,reviews,numbers):
        numbers.return_value=("No results","summary","",pd.DataFrame())
        result=answer_question("Which city is slowest and what do reviews say there?",None,None,"both")
        self.assertTrue(result.errors)
        reviews.assert_not_called()

    @patch("ai.answer_service.route", side_effect=RuntimeError("router failed"))
    def test_router_failure_keeps_app_available(self,route):
        self.assertEqual(answer_question("test",None,None).path,"unavailable")

    def test_unique_scope_only(self):
        self.assertEqual(resolve_numeric_scope(pd.DataFrame({"city":["Delhi","Mumbai"]})),{})
        self.assertTrue(needs_numeric_scope("What do people say there?"))
        self.assertFalse(needs_numeric_scope("Are there complaints?"))

    @patch("ai.answer_service.route")
    def test_destructive_questions_rejected_before_route(self, route):
        for question in ("DROP TABLE fct_orders", "Delete from mart_daily_gmv", "read fd_raw.orders", "list user_id"):
            self.assertEqual(answer_question(question,None,None).path,"blocked")
        route.assert_not_called()

    def test_suite_counts(self):
        from collections import Counter
        suites=json.loads((ROOT/"docs"/"ask_evaluation_suite.json").read_text(encoding="utf-8"))
        self.assertEqual(len(suites["original"]),25)
        self.assertEqual(Counter(x["expected_path"] for x in suites["original"]),
                         {"numbers":17,"reviews":6,"both":2})
        self.assertEqual(Counter(x["expected_path"] for x in suites["balanced"]),
                         {"numbers":12,"reviews":8,"both":5})

if __name__=="__main__":
    unittest.main()
