"""Exercise separate browser sessions without a server or model credentials."""

from copy import deepcopy
import os
import unittest
from unittest.mock import patch

with patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}):
    import server


class CatalogScoresTest(unittest.TestCase):
    def test_profile_and_random_scores_are_request_local(self):
        for request_data in (
            {"category": "lipstick", "face_profile": {"skin_type": "dry"}},
            {"category": "foundation"},
            {"category": "other", "face_profile": {"skin_type": "oily"}},
        ):
            with self.subTest(request_data=request_data):
                catalog = deepcopy(server.PRODUCTS)
                first = server.app.test_client()
                response = first.post("/api/thinking-data", json=request_data)
                self.assertEqual(response.status_code, 200)
                selected = response.get_json()["contestants"]
                self.assertEqual(len(selected), 4)
                scores = [product["match_score"] for product in selected]
                if "face_profile" in request_data:
                    self.assertEqual(scores, sorted(scores, reverse=True))
                else:
                    self.assertTrue(all(70 <= score <= 95 for score in scores))
                self.assertEqual(catalog, server.PRODUCTS)

                other = server.app.test_client()
                fighters = other.post("/api/battles", json=request_data).get_json()["fighters"]
                result = other.post("/api/result", json={"rounds": [{
                    "winner_id": selected[0]["id"], "loser_id": selected[1]["id"]
                }]})
                for product in fighters + [result.get_json()["champion"]]:
                    self.assertNotIn("match_score", product)
                    self.assertNotIn("_match_score", product)
