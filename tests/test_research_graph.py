import json
import tempfile
import time
import unittest
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from threading import Event
from unittest.mock import patch
from zipfile import ZipFile

from fastapi.testclient import TestClient

from backend import main, report_answers, research_graph, research_store
from backend.research_sources import document_segments, fetch_public


URLS = ["https://example.com/report", "https://example.org/news"]


def discover(_connector, _query):
    return [{"url": url, "title": "Verified source", "connector": "web"} for url in URLS]


def scrape(source):
    return {
        **source, "kind": "web", "date": datetime.now(UTC).date().isoformat(),
        "segments": [{"label": "Passage 1", "text": "The study confirms competitor pricing."}],
    }


class ResearchGraphTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(research_store, "DATA_DIR", Path(folder)))
        self.enterContext(patch.multiple(main, OPENROUTER_API_KEY="test", SERPER_API_KEY="test",
                                         SUPABASE_URL=None, SUPABASE_SERVICE_ROLE_KEY=None,
                                         research_jobs={}, temporary_reports=[]))
        self.client = self.enterContext(TestClient(main.app))

    def wait(self, identifier, status):
        for _ in range(160):
            state = self.client.get(f"/research/jobs/{identifier}").json()
            if state["status"] in {status, "failed"}:
                self.assertEqual(state["status"], status, state)
                return state
            time.sleep(0.03)
        self.fail(f"Job did not reach {status}: {state}")

    def submit(self):
        response = self.client.post(
            "/research/jobs/with-documents",
            data={"request": json.dumps({"topic": "Acme vs Contoso", "companies": ["Acme", "Contoso"]})},
            files=[("files", ("brief.csv", b"Year,Revenue\n2025,500\n", "text/csv"))],
        )
        self.assertEqual(response.status_code, 202, response.text)
        return response.json()["id"]

    def clarify(self, identifier):
        state = self.wait(identifier, "waiting")
        self.assertEqual(state["pending"]["kind"], "clarification")
        response = self.client.patch(f"/research/jobs/{identifier}", json={
            "action": "clarify", "answers": {"region": "India", "audience": "B2B", "timeframe": "2025"},
        })
        self.assertEqual(response.status_code, 200, response.text)

    def test_graph_interrupts_upload_and_cache(self):
        review = {
            "claims": [{"claim": "Two sources corroborate the announcement.", "source_ids": [2, 3]}],
            "comparison": [{"company": "Acme", "pricing": {"text": "100 USD", "source_ids": [2]}}],
            "metrics": [
                {"series": "Quoted price", "label": "Acme", "value": 100, "unit": "USD", "source_ids": [2]},
                {"series": "Quoted price", "label": "Contoso", "value": 110, "unit": "USD", "source_ids": [3]},
            ],
        }
        report = ("# Market Analysis\n\n## Executive Summary\n\nVerified findings [2].\n\n"
                  "## SWOT Analysis\n\nPositioning [3].\n\n## Conclusion\n\n" + "Evidence " * 505)
        with patch.object(research_graph.SerperConnector, "discover", discover), \
                patch.object(research_graph, "scrape_source", side_effect=scrape), \
                patch.object(research_graph, "_call_openrouter_with_backoff",
                             side_effect=["Initial analysis", json.dumps(review), report]) as model:
            identifier = self.submit()
            self.clarify(identifier)
            state = self.wait(identifier, "waiting")
            self.assertEqual(state["pending"]["kind"], "approval")
            self.assertEqual(state["pending"]["documents"], ["brief.csv"])
            self.assertEqual(model.call_count, 0)

            main.research_jobs.pop(identifier)
            restored = self.client.get(f"/research/jobs/{identifier}").json()
            self.assertEqual(restored["pending"]["kind"], "approval")
            response = self.client.patch(f"/research/jobs/{identifier}", json={"action": "approve", "selected_urls": URLS})
            self.assertEqual(response.status_code, 200, response.text)
            finished = self.wait(identifier, "completed")["report"]
            self.assertIn("**High**", finished["report_content"])
            self.assertIn("| Criterion | Acme | Contoso |", finished["report_content"])
            self.assertIn("Revenue: 500", model.call_args_list[0].args[0][-1][1])
            self.assertEqual(finished["executive_brief"], "Verified findings [2](<https://example.com/report>).")
            rid = finished["id"]

            html = self.client.get(f"/reports/{rid}/download?format=html")
            self.assertEqual(html.status_code, 200)
            self.assertIn("<table>", html.text)
            self.assertIn("Quoted price", html.text)
            self.assertIn("https://example.com/report", html.text)
            brief = self.client.get(f"/reports/{rid}/download?format=brief")
            self.assertIn("Executive brief", brief.text)
            self.assertNotIn("SWOT", brief.text)
            self.assertEqual(self.client.post("/watchlist", json={"report_id": rid}).status_code, 422)

            duplicate = self.submit()
            self.clarify(duplicate)
            cached = self.wait(duplicate, "completed")["report"]
            self.assertEqual(cached["id"], rid)
            self.assertTrue(cached["reused"])
            self.assertEqual(model.call_count, 3)

    def test_public_only_source_fetch(self):
        with self.assertRaisesRegex(ValueError, "Only public"):
            fetch_public("http://127.0.0.1/")

    def test_pause_and_edit_discards_old_graph_revision(self):
        started, release = Event(), Event()
        old = "India 2025 industrial bicycle share pricing and market growth"
        new = "India 2025 electric scooter share pricing and market growth"

        def find_sources(_connector, query):
            if old in query:
                started.set()
                if not release.wait(4):
                    raise TimeoutError("Test did not release the old research call")
                url = URLS[0]
            else:
                url = URLS[1]
            return [{"url": url, "title": "Test source", "connector": "web"}]

        with patch.object(research_graph.SerperConnector, "discover", find_sources):
            identifier = self.client.post("/research/jobs", json={"topic": old}).json()["id"]
            path = f"/research/jobs/{identifier}"
            try:
                self.assertTrue(started.wait(4))
                paused = self.client.patch(path, json={"action": "pause"})
                self.assertEqual(paused.json()["status"], "paused")
                resumed = self.client.patch(path, json={"action": "resume", "topic": new})
                self.assertEqual(resumed.status_code, 200, resumed.text)
            finally:
                release.set()
            result = self.wait(identifier, "waiting")
            self.assertEqual(result["topic"], new)
            self.assertEqual([source["url"] for source in result["pending"]["sources"]], [URLS[1]])

    def test_pitch_deck_extracts_slide_text(self):
        deck = BytesIO()
        with ZipFile(deck, "w") as archive:
            archive.writestr("ppt/slides/slide1.xml", '<p:sld xmlns:p="urn:p" xmlns:a="urn:a"><a:t>Revenue rose 12%.</a:t></p:sld>')
        slides = document_segments("test.pptx", deck.getvalue())
        self.assertEqual(slides, [{"label": "Slide 1", "text": "Revenue rose 12%."}])

    def test_report_qa_has_exact_section_and_source(self):
        report = {"id": "cited-report", "topic": "Example", "report_content":
                  "## Pricing comparison\n\nThe entry plan costs 100 USD [1](<https://example.org/pricing>)."}
        research_store.save_local_report(report)
        with patch.object(report_answers, "_call_openrouter_with_backoff", return_value="The plan costs 100 USD [1]."):
            response = self.client.post("/reports/cited-report/questions", json={"question": "What does the plan cost?"})
        self.assertEqual(response.status_code, 200)
        citation = response.json()["citations"][0]
        self.assertEqual(citation["anchor"], "report-pricing-comparison")
        self.assertEqual(citation["urls"], ["https://example.org/pricing"])

    def test_watch_is_claimed_once_and_shows_diff(self):
        report = {
            "id": "graph-watch", "topic": "Acme", "report_content": "# Market", "can_watch": True,
            "approved_urls": URLS, "claims": ["Pricing is 100 USD."],
        }
        research_store.save_local_report(report)
        response = self.client.post("/watchlist", json={"report_id": report["id"], "hours": 24})
        self.assertEqual(response.status_code, 201)
        watch_id = response.json()["id"]
        with research_store.database() as db:
            db.execute("UPDATE watches SET next_run=0 WHERE id=?", (watch_id,))
        watch = research_store.claim_watch()
        self.assertIsNone(research_store.claim_watch())
        summary = main.watch_diff(report, {"claims": ["Pricing is 110 USD."]})
        research_store.finish_watch(watch, report["id"], summary)
        self.assertIn("110 USD", self.client.get("/watchlist").json()[0]["summary"])
        self.assertEqual(self.client.delete(f"/watchlist/{watch_id}").status_code, 204)


if __name__ == "__main__":
    unittest.main()
