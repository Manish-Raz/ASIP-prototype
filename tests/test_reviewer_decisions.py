"""Automated tests for Task 4 Phase 1 independent reviewer decisions backend."""

import os
import sqlite3
import tempfile
import unittest

import app as application
import database


IMAGE_FILENAME = "left_d18285a9561c43198d33565df40344c2.jpg"


class ReviewerDecisionBackendTests(unittest.TestCase):
    def setUp(self):
        self.temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db.close()
        self.original_database = database.DATABASE
        self.original_candidates = application.DEMONSTRATION_CANDIDATE_IDS

        database.DATABASE = self.temp_db.name
        database.init_db()
        application.app.config.update(TESTING=True)
        self.client = application.app.test_client()

        for candidate_id in ("CAND-001", "CAND-002"):
            database.add_elephant({
                "elephant_id": candidate_id,
                "data_status": "Simulated",
                "left_image": IMAGE_FILENAME,
                "right_image": None,
                "front_image": None,
                "ear_attribute": "Notch",
                "scar_attribute": "Present",
                "tail_attribute": "Short",
                "tusk_attribute": "Both visible",
                "sighting_date": "2026-12-26"
            })

        database.add_test_sighting({
            "sighting_id": "SIGHT-TEST-001",
            "image_filename": IMAGE_FILENAME,
            "ear_attribute": "Notch",
            "scar_attribute": "Present",
            "tail_attribute": "Short",
            "tusk_attribute": "Both visible",
            "sighting_date": "2026-12-26",
            "case_label": "Case A: Clear candidate-ranking demonstration",
            "matching_scenario": "Automated test only"
        })

    def tearDown(self):
        database.DATABASE = self.original_database
        application.DEMONSTRATION_CANDIDATE_IDS = self.original_candidates
        os.unlink(self.temp_db.name)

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
            "sharpness_reason": "Issue noted" if rating != "Good" else "",
            "angle_reason": "",
            "lighting_reason": "",
            "occlusion_reason": "",
            "reviewer": "Quality Reviewer",
            "review_date": "2026-12-26",
            "final_status": status,
            "matching_allowed": int(status == "Ready to Compare"),
            "reason": f"Test review status: {status}"
        })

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
            "reviewer": "Quality Reviewer",
            "review_date": "2026-12-26",
            "final_status": "Ready to Compare",
            "matching_allowed": 1,
            "reason": "Ready for simulated comparison."
        })

    def test_1_first_reviewer_confirm_is_pending_second_reviewer(self):
        saved = database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Reviewer A", "Confirm", "Ear notch matches."
        )
        self.assertIsNotNone(saved["id"])
        self.assertEqual(saved["reviewer"], "Reviewer A")
        self.assertEqual(saved["decision"], "Confirm")
        self.assertEqual(saved["comment"], "Ear notch matches.")
        self.assertTrue(saved["submitted_at"])

        summary = database.get_reviewer_decision_summary("SIGHT-TEST-001", "CAND-001")
        self.assertEqual(summary["status"], "Pending second reviewer")
        self.assertEqual(summary["decision_count"], 1)

    def test_2_second_different_reviewer_confirm_is_confirmed(self):
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Reviewer A", "Confirm"
        )
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Reviewer B", "Confirm"
        )

        summary = database.get_reviewer_decision_summary("SIGHT-TEST-001", "CAND-001")
        self.assertEqual(summary["status"], "Confirmed")
        self.assertEqual(summary["decision_count"], 2)

    def test_3_same_reviewer_second_submission_blocked(self):
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Reviewer A", "Confirm", "First comment"
        )
        self.assertTrue(
            database.has_reviewer_decided("SIGHT-TEST-001", "CAND-001", "reviewer a")
        )

        with self.assertRaises(sqlite3.IntegrityError):
            database.save_reviewer_decision(
                "SIGHT-TEST-001", "CAND-001", "Reviewer A", "Reject", "Attempt overwrite"
            )

        with self.assertRaises(sqlite3.IntegrityError):
            database.save_reviewer_decision(
                "SIGHT-TEST-001", "CAND-001", "  reviewer   a  ", "Confirm"
            )

        # Original decision must remain untouched and status still pending.
        summary = database.get_reviewer_decision_summary("SIGHT-TEST-001", "CAND-001")
        self.assertEqual(summary["decision_count"], 1)
        self.assertEqual(len(summary["decisions"]), 1)
        self.assertEqual(summary["decisions"][0]["decision"], "Confirm")
        self.assertEqual(summary["decisions"][0]["comment"], "First comment")
        self.assertEqual(summary["status"], "Pending second reviewer")

    def test_4_confirm_and_reject_is_not_confirmed(self):
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Reviewer A", "Confirm"
        )
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Reviewer B", "Reject", "Tail length differs"
        )

        summary = database.get_reviewer_decision_summary("SIGHT-TEST-001", "CAND-001")
        self.assertEqual(summary["status"], "Not confirmed")

    def test_5_confirm_and_cant_decide_is_inconclusive(self):
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Reviewer A", "Confirm"
        )
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Reviewer B", "Can't decide", "Ear shadow unclear"
        )

        summary = database.get_reviewer_decision_summary("SIGHT-TEST-001", "CAND-001")
        self.assertEqual(summary["status"], "Inconclusive")

    def test_6_two_reject_decisions_is_not_confirmed(self):
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Reviewer A", "Reject"
        )
        # Second reviewer must still be allowed after a Reject.
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Reviewer B", "Reject"
        )

        summary = database.get_reviewer_decision_summary("SIGHT-TEST-001", "CAND-001")
        self.assertEqual(summary["status"], "Not confirmed")
        self.assertEqual(summary["decision_count"], 2)

    def test_7_decision_history_preserves_both_reviewers(self):
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Alice", "Reject", "Scar mismatch"
        )
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Bob", "Can't decide", "Angle too steep"
        )

        decisions = database.get_reviewer_decisions("SIGHT-TEST-001", "CAND-001")
        self.assertEqual(len(decisions), 2)
        self.assertEqual(decisions[0]["reviewer"], "Alice")
        self.assertEqual(decisions[0]["decision"], "Reject")
        self.assertEqual(decisions[0]["comment"], "Scar mismatch")
        self.assertEqual(decisions[1]["reviewer"], "Bob")
        self.assertEqual(decisions[1]["decision"], "Can't decide")
        self.assertEqual(decisions[1]["comment"], "Angle too steep")
        self.assertEqual(
            database.calculate_decision_status(decisions),
            "Not confirmed"
        )

    def test_8_different_candidates_maintain_independent_decisions(self):
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Alice", "Confirm"
        )
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-001", "Bob", "Confirm"
        )
        database.save_reviewer_decision(
            "SIGHT-TEST-001", "CAND-002", "Alice", "Reject"
        )

        cand1 = database.get_reviewer_decision_summary("SIGHT-TEST-001", "CAND-001")
        cand2 = database.get_reviewer_decision_summary("SIGHT-TEST-001", "CAND-002")

        self.assertEqual(cand1["status"], "Confirmed")
        self.assertEqual(cand1["decision_count"], 2)
        self.assertEqual(cand2["status"], "Pending second reviewer")
        self.assertEqual(cand2["decision_count"], 1)

    def test_remaining_status_table_rules_and_duplicate_guard(self):
        self.assertEqual(database.calculate_decision_status([]), "Pending review")
        self.assertEqual(
            database.calculate_decision_status([
                {"reviewer": "Alice", "decision": "Can't decide"},
                {"reviewer": "Bob", "decision": "Can't decide"}
            ]),
            "Inconclusive"
        )
        self.assertEqual(
            database.calculate_decision_status([
                {"reviewer": "Alice", "decision": "Reject"},
                {"reviewer": "Bob", "decision": "Can't decide"}
            ]),
            "Not confirmed"
        )
        self.assertEqual(
            database.calculate_decision_status([
                {"reviewer": "Alice", "decision": "Confirm"},
                {"reviewer": "alice", "decision": "Confirm"}
            ]),
            "Pending second reviewer"
        )

    def test_validation_and_foreign_key_constraints(self):
        with self.assertRaises(ValueError):
            database.save_reviewer_decision(
                "SIGHT-TEST-001", "CAND-001", "", "Confirm"
            )
        with self.assertRaises(ValueError):
            database.save_reviewer_decision(
                "SIGHT-TEST-001", "CAND-001", "Alice", "Maybe"
            )
        with self.assertRaises(LookupError):
            database.save_reviewer_decision(
                "MISSING-SIGHTING", "CAND-001", "Alice", "Confirm"
            )
        with self.assertRaises(LookupError):
            database.save_reviewer_decision(
                "SIGHT-TEST-001", "MISSING-CAND", "Alice", "Confirm"
            )

        # Direct SQLite insert should still enforce UNIQUE and CHECK constraints.
        conn = database.get_connection()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("""
                    INSERT INTO reviewer_decisions (
                        sighting_id, candidate_elephant_id, reviewer, decision
                    ) VALUES (?, ?, ?, ?)
                """, ("SIGHT-TEST-001", "CAND-001", "Alice", "Invalid"))
        finally:
            conn.close()

    def test_backend_api_blocks_unreviewed_limited_and_retake_sightings(self):
        url = "/api/test-sightings/SIGHT-TEST-001/candidates/CAND-001/decisions"

        # Unreviewed sighting blocked
        unreviewed = self.client.post(url, json={
            "reviewer": "Alice",
            "decision": "Confirm"
        })
        self.assertEqual(unreviewed.status_code, 403)
        self.assertFalse(unreviewed.get_json()["quality_gate_passed"])
        self.assertEqual(unreviewed.get_json()["quality_status"], "Not reviewed")

        # Limited Evidence blocked
        self.save_sighting_review("SIGHT-TEST-001", "Limited Evidence")
        limited = self.client.post(url, json={
            "reviewer": "Alice",
            "decision": "Confirm"
        })
        self.assertEqual(limited.status_code, 403)
        self.assertEqual(limited.get_json()["quality_status"], "Limited Evidence")

        # Retake blocked
        self.save_sighting_review("SIGHT-TEST-001", "Retake")
        retake = self.client.post(url, json={
            "reviewer": "Alice",
            "decision": "Confirm"
        })
        self.assertEqual(retake.status_code, 403)
        self.assertEqual(retake.get_json()["quality_status"], "Retake")

        # Nothing must have been recorded while blocked.
        self.assertEqual(
            database.get_reviewer_decisions("SIGHT-TEST-001", "CAND-001"),
            []
        )

    def test_backend_api_records_blocks_duplicate_and_returns_status(self):
        url = "/api/test-sightings/SIGHT-TEST-001/candidates/CAND-001/decisions"
        self.save_sighting_review("SIGHT-TEST-001", "Ready to Compare")
        self.save_catalogue_review("CAND-001")

        res0 = self.client.get(url)
        self.assertEqual(res0.status_code, 200)
        self.assertEqual(res0.get_json()["status"], "Pending review")
        self.assertTrue(res0.get_json()["quality_gate_passed"])
        self.assertFalse(res0.get_json()["identity_verified"])

        res1 = self.client.post(url, json={
            "reviewer": "Alice",
            "decision": "Confirm",
            "comment": "Matches scar and ear"
        })
        self.assertEqual(res1.status_code, 201)
        self.assertEqual(res1.get_json()["status"], "Pending second reviewer")

        dup = self.client.post(url, json={
            "reviewer": "alice",
            "decision": "Reject"
        })
        self.assertEqual(dup.status_code, 409)

        res2 = self.client.post(url, json={
            "reviewer": "Bob",
            "decision": "Confirm"
        })
        self.assertEqual(res2.status_code, 201)
        data2 = res2.get_json()
        self.assertEqual(data2["status"], "Confirmed")
        self.assertEqual(data2["decision_count"], 2)
        self.assertEqual([d["reviewer"] for d in data2["decisions"]], ["Alice", "Bob"])

        invalid = self.client.post(url, json={
            "reviewer": "Carol",
            "decision": "Approve"
        })
        self.assertEqual(invalid.status_code, 400)

    def test_matching_results_page_renders_persisted_reviewer_history_and_other_pages_work(self):
        # Create 5 eligible demonstration candidates as required by compare_test_sighting.
        for number in range(1, 6):
            elephant_id = f"UI-DEMO-{number:03d}"
            database.add_elephant({
                "elephant_id": elephant_id,
                "data_status": "Simulated",
                "left_image": IMAGE_FILENAME,
                "right_image": None,
                "front_image": None,
                "ear_attribute": "Notch",
                "scar_attribute": "Present",
                "tail_attribute": "Short",
                "tusk_attribute": "Both visible",
                "sighting_date": "2026-12-26"
            })
            self.save_catalogue_review(elephant_id)

        application.DEMONSTRATION_CANDIDATE_IDS = {
            f"UI-DEMO-{number:03d}" for number in range(1, 6)
        }
        self.save_sighting_review("SIGHT-TEST-001", "Ready to Compare")

        # Record decisions across three candidates to cover Confirmed, Not confirmed, Inconclusive.
        self.client.post(
            "/api/test-sightings/SIGHT-TEST-001/candidates/UI-DEMO-001/decisions",
            json={"reviewer": "Alice", "decision": "Confirm", "comment": "Clear match"}
        )
        self.client.post(
            "/api/test-sightings/SIGHT-TEST-001/candidates/UI-DEMO-001/decisions",
            json={"reviewer": "Bob", "decision": "Confirm"}
        )
        self.client.post(
            "/api/test-sightings/SIGHT-TEST-001/candidates/UI-DEMO-002/decisions",
            json={"reviewer": "Alice", "decision": "Confirm"}
        )
        self.client.post(
            "/api/test-sightings/SIGHT-TEST-001/candidates/UI-DEMO-002/decisions",
            json={"reviewer": "Bob", "decision": "Reject", "comment": "Different scar"}
        )
        self.client.post(
            "/api/test-sightings/SIGHT-TEST-001/candidates/UI-DEMO-003/decisions",
            json={"reviewer": "Alice", "decision": "Confirm"}
        )
        self.client.post(
            "/api/test-sightings/SIGHT-TEST-001/candidates/UI-DEMO-003/decisions",
            json={"reviewer": "Bob", "decision": "Can't decide"}
        )

        # GET refresh renders all persisted history and exact status labels.
        page = self.client.get("/mock-matching/test-sightings/SIGHT-TEST-001/compare")
        self.assertEqual(page.status_code, 200)
        body = page.data.decode("utf-8")
        self.assertIn("Independent Reviewer Decisions", body)
        self.assertIn("Confirmed", body)
        self.assertIn("Not confirmed", body)
        self.assertIn("Inconclusive", body)
        self.assertIn("Pending review", body)
        self.assertIn("Alice — Confirm", body)
        self.assertIn("Bob — Reject", body)
        self.assertIn("Clear match", body)
        self.assertIn("Different scar", body)
        self.assertIn("Can&#39;t decide", body)

        # Existing pages continue working.
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/mock-matching").status_code, 200)


if __name__ == "__main__":
    unittest.main()
