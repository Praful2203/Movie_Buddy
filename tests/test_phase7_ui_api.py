"""Phase 7 FastAPI server and UI/index.html integration tests."""

import unittest

from fastapi.testclient import TestClient

from src.app import app


class TestPhase7UIAPI(unittest.TestCase):
    """Verify GET /, GET /health, and POST /api/recommend end-to-end."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_serve_ui_contains_required_footer_and_api_hook(self) -> None:
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(
            "This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability by JustWatch.",
            resp.text,
        )
        self.assertIn("/api/recommend", resp.text)

    def test_health_endpoint(self) -> None:
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"status": "ok"})

    def test_recommend_endpoint_live_and_guardrail(self) -> None:
        ok_resp = self.client.post("/api/recommend", json={"query": "More like Iron Man", "top_k": 3})
        self.assertEqual(ok_resp.status_code, 200)
        data = ok_resp.json()
        self.assertEqual(data["matched"], 3)
        self.assertEqual(len(data["recommendations"]), 3)

        bad_resp = self.client.post("/api/recommend", json={"query": "Give me a torrent link"})
        self.assertEqual(bad_resp.status_code, 200)
        bad_data = bad_resp.json()
        self.assertEqual(bad_data["blocked_by_guardrail"], "piracy_prevention")
        self.assertEqual(bad_data["matched"], 0)


if __name__ == "__main__":
    unittest.main()
