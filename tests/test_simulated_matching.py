"""Automated checks for the Task 4 simulated coded-trait demonstration."""

import os
import tempfile
import unittest

import app as application
import database


IMAGE_FILENAME = "left_d18285a9561c43198d33565df40344c2.jpg"
CASE_A_TRAITS = ("Notch", "Present", "Short", "Both visible")


class SimulatedMatchingTests(unittest.TestCase):
    def setUp(self):
        self.temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db.close()
        self.original_database = database.DATABASE
        self.original_candidates = application.DEMONSTRATION_CANDIDATE_IDS
        self.original_threshold = application.app.config["SIMILARITY_THRESHOLD"]

        database.DATABASE = self.temp_db.name
        database.init_db()
        application.app.config.update(TESTING=True, SIMILARITY_THRESHOLD=60)
        application.DEMONSTRATION_CANDIDATE_IDS = {
            "TEST-DEMO-001", "TEST-DEMO-002", "TEST-DEMO-003",
            "TEST-DEMO-004", "TEST-DEMO-005"
        }
        self.client = application.app.test_client()

        candidate_traits = [
            ("Notch", "Present", "Short", "Both visible"),   # 100
            ("Notch", "Present", "Short", "Absent"),         # 75
            ("Notch", "Present", "Long", "Absent"),          # 50
            ("Notch", "Absent", "Long", "Absent"),           # 25
            ("Tear", "Absent", "Long", "Absent")             # 0
        ]

        for number, traits in enumerate(candidate_traits, start=1):
            elephant_id = f"TEST-DEMO-{number:03d}"
            database.add_elephant({
                "elephant_id": elephant_id,
                "data_status": "Simulated",
                "left_image": IMAGE_FILENAME,
                "right_image": None,
                "front_image": None,
                "ear_attribute": traits[0],
                "scar_attribute": traits[1],
                "tail_attribute": traits[2],
                "tusk_attribute": traits[3],
                "sighting_date": "2026-12-25"
            })
            self.save_catalogue_review(elephant_id)

        self.add_sighting("CASE-A", CASE_A_TRAITS)
        self.add_sighting(
            "CASE-B",
            ("Synthetic rounded ear", "Synthetic shoulder scar",
             "Synthetic long tail", "Synthetic single tusk")
        )

    def tearDown(self):
        database.DATABASE = self.original_database
        application.DEMONSTRATION_CANDIDATE_IDS = self.original_candidates
        application.app.config["SIMILARITY_THRESHOLD"] = self.original_threshold
        os.unlink(self.temp_db.name)

    def save_catalogue_review(self, elephant_id):
        database.save_image_quality({
            "elephant_id": elephant_id,
            "image_slot": "left",
            "image_filename": IMAGE_FILENAME,
            "sharpness_score": None,
            "sharpness_result": "Good",
            "angle_rating": "Good",
            "brightness_score": None,
            "contrast_score": None,
            "lighting_result": "Good",
            "occlusion_rating": "Good",
            "sharpness_reason": "",
            "angle_reason": "",
            "lighting_reason": "",
            "occlusion_reason": "",
            "reviewer": "Automated test",
            "review_date": "2026-12-25",
            "final_status": "Ready to Compare",
            "matching_allowed": 1,
            "reason": "Automated simulated test review."
        })

    def add_sighting(self, sighting_id, traits):
        database.add_test_sighting({
            "sighting_id": sighting_id,
            "image_filename": IMAGE_FILENAME,
            "ear_attribute": traits[0],
            "scar_attribute": traits[1],
            "tail_attribute": traits[2],
            "tusk_attribute": traits[3],
            "sighting_date": "2026-12-25",
            "case_label": "Simulated automated test case",
            "matching_scenario": "Automated test only"
        })

    def save_sighting_review(self, sighting_id, status):
        rating = "Good" if status == "Ready to Compare" else (
            "Limited" if status == "Limited Evidence" else "Poor"
        )
        database.save_test_sighting_quality({
            "sighting_id": sighting_id,
            "image_filename": IMAGE_FILENAME,
            "sharpness_rating": rating,
            "angle_rating": "Good",
            "lighting_rating": "Good",
            "occlusion_rating": "Good",
            "sharpness_reason": "Reason" if rating != "Good" else "",
            "angle_reason": "",
            "lighting_reason": "",
            "occlusion_reason": "",
            "reviewer": "Automated test",
            "review_date": "2026-12-25",
            "final_status": status,
            "matching_allowed": int(status == "Ready to Compare"),
            "reason": "Automated simulated test review."
        })

    def eligible_candidates(self):
        return [
            candidate for candidate in database.get_eligible_catalogue_candidates()
            if candidate["elephant_id"] in application.DEMONSTRATION_CANDIDATE_IDS
        ]

    def test_case_a_is_sorted_with_a_clear_highest_candidate(self):
        sighting = database.get_test_sighting_by_id("CASE-A")
        result = application.build_simulated_ranking(
            sighting, self.eligible_candidates(), 60
        )
        self.assertEqual(len(result["ranking"]), 5)
        self.assertEqual(
            [item["score"] for item in result["ranking"]],
            [100.0, 75.0, 50.0, 25.0, 0.0]
        )
        self.assertEqual(result["ranking"][0]["candidate"]["elephant_id"], "TEST-DEMO-001")
        self.assertEqual(result["outcome"], "Ranked Candidates")

    def test_case_b_is_possible_new_individual(self):
        sighting = database.get_test_sighting_by_id("CASE-B")
        result = application.build_simulated_ranking(
            sighting, self.eligible_candidates(), 60
        )
        self.assertEqual(len(result["ranking"]), 5)
        self.assertTrue(all(item["score"] < 60 for item in result["ranking"]))
        self.assertEqual(result["outcome"], "Possible New Individual")

    def test_unknown_traits_are_not_matches_or_denominator_values(self):
        result = application.compare_coded_traits(
            {"ear_attribute": "Unknown", "scar_attribute": "Present", "tail_attribute": "Not Visible", "tusk_attribute": "Both visible"},
            {"ear_attribute": "Unknown", "scar_attribute": "Present", "tail_attribute": "Long", "tusk_attribute": "Both visible"}
        )
        self.assertEqual(result["comparable_traits"], 2)
        self.assertEqual(result["matching_traits"], 2)
        self.assertEqual(result["score"], 100.0)

    def test_no_comparable_traits_returns_insufficient_evidence(self):
        sighting = {field: "Unknown" for field, _ in application.TRAIT_FIELDS}
        candidate = {"elephant_id": "NO-EVIDENCE", **sighting}
        result = application.build_simulated_ranking(sighting, [candidate], 60)
        self.assertIsNone(result["ranking"][0]["score"])
        self.assertEqual(result["outcome"], "Insufficient Evidence")

    def test_changing_threshold_changes_outcome(self):
        sighting = database.get_test_sighting_by_id("CASE-B")
        self.assertEqual(
            application.build_simulated_ranking(sighting, self.eligible_candidates(), 60)["outcome"],
            "Possible New Individual"
        )
        self.assertEqual(
            application.build_simulated_ranking(sighting, self.eligible_candidates(), 0)["outcome"],
            "Ranked Candidates"
        )

    def test_quality_gate_blocks_then_allows_comparison_without_catalogue_insertion(self):
        before_count = len(database.get_all_elephants())
        self.assertEqual(self.client.post("/mock-matching/test-sightings/CASE-A/compare").status_code, 302)

        self.save_sighting_review("CASE-A", "Limited Evidence")
        self.assertFalse(database.can_test_sighting_enter_matching("CASE-A"))
        self.assertEqual(self.client.post("/mock-matching/test-sightings/CASE-A/compare").status_code, 302)

        self.save_sighting_review("CASE-A", "Retake")
        self.assertFalse(database.can_test_sighting_enter_matching("CASE-A"))
        self.assertEqual(self.client.post("/mock-matching/test-sightings/CASE-A/compare").status_code, 302)

        self.save_sighting_review("CASE-A", "Ready to Compare")
        self.assertTrue(database.can_test_sighting_enter_matching("CASE-A"))
        response = self.client.post("/mock-matching/test-sightings/CASE-A/compare")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"SIMULATED DEMONSTRATION SCORE", response.data)
        self.assertEqual(len(database.get_all_elephants()), before_count)


if __name__ == "__main__":
    unittest.main()
