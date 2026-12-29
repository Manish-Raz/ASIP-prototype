"""Task 4 Final Subtask: End-to-end integration tests.

Exercises the complete workflow from sighting input through quality gating,
simulated coded-trait comparison, independent reviewer decisions, and the
temporary new-animal workflow (including different-day second sighting and
explicit human confirmation/rejection).

All tests use isolated temporary databases and upload directories so the
project's real ``elephants.db`` and ``static/uploads`` are never modified.
"""

import io
import os
import shutil
import sqlite3
import tempfile
import unittest

import app as application
import database


REAL_DB_PATH = os.path.join(application.BASE_DIR, "elephants.db")
SAMPLE_IMAGE = "left_d18285a9561c43198d33565df40344c2.jpg"


def _fake_png(name="sample.png"):
    return (io.BytesIO(b"\x89PNG\r\n\x1a\nfake-e2e-image"), name)


def _save_cat_quality(elephant_id, slot, filename, status, reviewer="QA Reviewer"):
    rating = "Good" if status == "Ready to Compare" else (
        "Limited" if status == "Limited Evidence" else "Poor"
    )
    database.save_image_quality({
        "elephant_id": elephant_id,
        "image_slot": slot,
        "image_filename": filename,
        "sharpness_score": None,
        "sharpness_result": rating,
        "angle_rating": "Good",
        "brightness_score": None,
        "contrast_score": None,
        "lighting_result": "Good",
        "occlusion_rating": "Good",
        "sharpness_reason": f"Test reason for {status}" if rating != "Good" else "",
        "angle_reason": "",
        "lighting_reason": "",
        "occlusion_reason": "",
        "reviewer": reviewer,
        "review_date": "2026-12-29",
        "final_status": status,
        "matching_allowed": int(status == "Ready to Compare"),
        "reason": f"Quality review: {status}"
    })


class Task4EndToEndFlowTests(unittest.TestCase):
    """End-to-end tests using a clean isolated database and upload folder."""

    def setUp(self):
        self.temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db.close()
        self.temp_uploads = tempfile.mkdtemp(prefix="ele_e2e_uploads_")

        self.orig_db = database.DATABASE
        self.orig_uploads = application.app.config["UPLOAD_FOLDER"]
        self.orig_candidates = application.DEMONSTRATION_CANDIDATE_IDS
        self.orig_threshold = application.app.config["SIMILARITY_THRESHOLD"]

        database.DATABASE = self.temp_db.name
        database.init_db()
        application.app.config.update(
            TESTING=True,
            UPLOAD_FOLDER=self.temp_uploads,
            SIMILARITY_THRESHOLD=60.0
        )

        # Stage one real image into the isolated upload folder.
        src = os.path.join(self.orig_uploads, SAMPLE_IMAGE)
        shutil.copy2(src, os.path.join(self.temp_uploads, SAMPLE_IMAGE))

        application.DEMONSTRATION_CANDIDATE_IDS = {
            f"DEMO-{n:03d}" for n in range(1, 6)
        }
        self.client = application.app.test_client()

        demo_specs = [
            ("DEMO-001", ("Notch", "Present", "Short", "Both visible")),   # 100.0
            ("DEMO-002", ("Notch", "Present", "Short", "Absent")),         # 75.0
            ("DEMO-003", ("Notch", "Present", "Long", "Absent")),          # 50.0
            ("DEMO-004", ("Notch", "Absent", "Long", "Absent")),           # 25.0
            ("DEMO-005", ("Tear", "Absent", "Long", "Absent")),            # 0.0
        ]
        for eid, traits in demo_specs:
            database.add_elephant({
                "elephant_id": eid,
                "data_status": "Simulated",
                "left_image": SAMPLE_IMAGE,
                "right_image": SAMPLE_IMAGE,
                "front_image": None,
                "ear_attribute": traits[0],
                "scar_attribute": traits[1],
                "tail_attribute": traits[2],
                "tusk_attribute": traits[3],
                "sighting_date": "2026-12-25"
            })
            _save_cat_quality(eid, "left", SAMPLE_IMAGE, "Ready to Compare")

        # Extra non-eligible catalogue records to verify quality filtering.
        for bad_id, status in (("BAD-LIM-001", "Limited Evidence"), ("BAD-RET-001", "Retake")):
            database.add_elephant({
                "elephant_id": bad_id,
                "data_status": "Simulated",
                "left_image": SAMPLE_IMAGE,
                "right_image": None,
                "front_image": None,
                "ear_attribute": "Notch",
                "scar_attribute": "Present",
                "tail_attribute": "Short",
                "tusk_attribute": "Both visible",
                "sighting_date": "2026-12-25"
            })
            _save_cat_quality(bad_id, "left", SAMPLE_IMAGE, status)

        # Downgraded slot test: DEMO-002 right slot is Limited Evidence, left stays Ready.
        _save_cat_quality("DEMO-002", "right", SAMPLE_IMAGE, "Limited Evidence")
        # DEMO-003 left was Ready, now mark left Retake and right Ready to prove latest wins.
        _save_cat_quality("DEMO-003", "left", SAMPLE_IMAGE, "Retake")
        _save_cat_quality("DEMO-003", "right", SAMPLE_IMAGE, "Ready to Compare")

    def tearDown(self):
        database.DATABASE = self.orig_db
        application.app.config["UPLOAD_FOLDER"] = self.orig_uploads
        application.DEMONSTRATION_CANDIDATE_IDS = self.orig_candidates
        application.app.config["SIMILARITY_THRESHOLD"] = self.orig_threshold
        os.unlink(self.temp_db.name)
        shutil.rmtree(self.temp_uploads, ignore_errors=True)

    def _add_sighting_via_http(self, sighting_id, case_label, traits, date_str="2026-12-25"):
        return self.client.post(
            "/add-test-sighting",
            data={
                "sighting_id": sighting_id,
                "sighting_date": date_str,
                "case_label": case_label,
                "ear_attribute": traits[0],
                "scar_attribute": traits[1],
                "tail_attribute": traits[2],
                "tusk_attribute": traits[3],
                "sighting_image": _fake_png(f"{sighting_id}.png")
            },
            content_type="multipart/form-data",
            follow_redirects=True
        )

    def _review_sighting_via_http(self, sighting_id, sharpness, angle="Good", lighting="Good", occlusion="Good", reason="Issue"):
        return self.client.post(
            f"/test-sightings/{sighting_id}/quality-check",
            data={
                "reviewer": "E2E Quality Reviewer",
                "sharpness_rating": sharpness,
                "angle_rating": angle,
                "lighting_rating": lighting,
                "occlusion_rating": occlusion,
                "sharpness_reason": reason if sharpness != "Good" else "",
                "angle_reason": reason if angle != "Good" else "",
                "lighting_reason": reason if lighting != "Good" else "",
                "occlusion_reason": reason if occlusion != "Good" else ""
            },
            follow_redirects=True
        )

    # --- Test 1: Sighting input -> quality gate -> ranked candidates ---

    def test_e2e_1_ranked_candidates_full_flow_and_labels(self):
        before_elephants = len(database.get_all_elephants())

        # Step 1: Add Case A sighting via HTTP form.
        add_resp = self._add_sighting_via_http(
            "E2E-CASE-A",
            "Case A: Clear candidate-ranking demonstration",
            ("Notch", "Present", "Short", "Both visible")
        )
        self.assertEqual(add_resp.status_code, 200)
        self.assertIn(b"E2E-CASE-A", add_resp.data)

        # Unreviewed sighting cannot enter matching.
        blocked_unrev = self.client.post(
            "/mock-matching/test-sightings/E2E-CASE-A/compare",
            follow_redirects=True
        )
        self.assertIn(b"Matching blocked", blocked_unrev.data)

        # Step 2: Rate Good across all four checks -> Ready to Compare.
        rev_resp = self._review_sighting_via_http("E2E-CASE-A", "Good")
        self.assertEqual(rev_resp.status_code, 200)
        self.assertIn(b"Ready to Compare", rev_resp.data)

        # Step 3: Verify only eligible Ready-to-Compare catalogue images participate.
        eligible_ids = {c["elephant_id"] for c in database.get_eligible_catalogue_candidates()}
        self.assertNotIn("BAD-LIM-001", eligible_ids)
        self.assertNotIn("BAD-RET-001", eligible_ids)
        eligible_by_id = {c["elephant_id"]: c for c in database.get_eligible_catalogue_candidates()}
        self.assertEqual(eligible_by_id["DEMO-002"]["reference_image_slot"], "left")
        self.assertEqual(eligible_by_id["DEMO-003"]["reference_image_slot"], "right")

        # Step 4: Run simulated trait comparison via HTTP POST.
        cmp_resp = self.client.post("/mock-matching/test-sightings/E2E-CASE-A/compare")
        self.assertEqual(cmp_resp.status_code, 200)
        body = cmp_resp.data.decode("utf-8")

        # Simulated labels & outcome visible.
        self.assertIn("SIMULATED DEMONSTRATION SCORE", body)
        self.assertIn("NOT A VALIDATED IDENTIFICATION RESULT", body)
        self.assertIn("RANKED CANDIDATES", body)
        self.assertIn("Simulated threshold: 60.0%", body)
        self.assertIn("Data status: Simulated", body)
        # Ranked candidates appear in descending score order.
        positions = [
            body.index("DEMO-001"),
            body.index("DEMO-002"),
            body.index("DEMO-003"),
            body.index("DEMO-004"),
            body.index("DEMO-005"),
        ]
        self.assertEqual(positions, sorted(positions))
        for expected_score in ("100.0%", "75.0%", "50.0%", "25.0%", "0.0%"):
            self.assertIn(expected_score, body)
        # Temporary animal creation button MUST NOT appear for Ranked Candidates.
        self.assertNotIn("Create Temporary Animal Record", body)
        # Non-eligible records never appear and catalogue count unchanged.
        self.assertNotIn("BAD-LIM-001", body)
        self.assertNotIn("BAD-RET-001", body)
        self.assertEqual(len(database.get_all_elephants()), before_elephants)

    # --- Test 2: Low-score result (CASE-B-SIM-001) ---

    def test_e2e_2_case_b_low_score_possible_new_individual(self):
        before_elephants = len(database.get_all_elephants())

        self._add_sighting_via_http(
            "CASE-B-SIM-001",
            "Case B: Possible new individual demonstration",
            ("Synthetic rounded ear", "Synthetic shoulder scar",
             "Synthetic long tail", "Synthetic single tusk")
        )
        self._review_sighting_via_http("CASE-B-SIM-001", "Good")

        cmp_resp = self.client.post("/mock-matching/test-sightings/CASE-B-SIM-001/compare")
        self.assertEqual(cmp_resp.status_code, 200)
        body = cmp_resp.data.decode("utf-8")

        self.assertIn("SIMULATED DEMONSTRATION SCORE", body)
        self.assertIn("POSSIBLE NEW INDIVIDUAL", body)
        self.assertIn("Create Temporary Animal Record", body)
        # No automatic catalogue or temporary record created.
        self.assertEqual(len(database.get_all_elephants()), before_elephants)
        self.assertEqual(database.get_all_temporary_animals(), [])

    # --- Test 3: Separate reviewer decisions ---

    def test_e2e_3_reviewer_decisions_pending_confirmed_duplicate_and_rejected(self):
        self._add_sighting_via_http(
            "E2E-REV-A",
            "Case A: Clear candidate-ranking demonstration",
            ("Notch", "Present", "Short", "Both visible")
        )
        self._review_sighting_via_http("E2E-REV-A", "Good")

        url_c1 = "/api/test-sightings/E2E-REV-A/candidates/DEMO-001/decisions"
        url_c2 = "/api/test-sightings/E2E-REV-A/candidates/DEMO-002/decisions"

        # Single Confirm -> Pending second reviewer.
        r1 = self.client.post(url_c1, json={
            "reviewer": "Reviewer One",
            "decision": "Confirm",
            "comment": "Ear notch and scar match."
        })
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r1.get_json()["status"], "Pending second reviewer")

        # Persisted on results page reload while pending.
        page_pending = self.client.get("/mock-matching/test-sightings/E2E-REV-A/compare")
        self.assertEqual(page_pending.status_code, 200)
        self.assertIn(b"Pending second reviewer", page_pending.data)

        # Duplicate reviewer (case + whitespace variant) -> 409 rejected.
        dup = self.client.post(url_c1, json={
            "reviewer": "  reviewer   one ",
            "decision": "Confirm"
        })
        self.assertEqual(dup.status_code, 409)

        # Second different reviewer Confirm -> Confirmed.
        r2 = self.client.post(url_c1, json={
            "reviewer": "Reviewer Two",
            "decision": "Confirm",
            "comment": "Agreed on visible traits."
        })
        self.assertEqual(r2.status_code, 201)
        self.assertEqual(r2.get_json()["status"], "Confirmed")
        self.assertEqual(r2.get_json()["decision_count"], 2)

        # Confirm + Reject on DEMO-002 -> Not confirmed.
        self.client.post(url_c2, json={"reviewer": "Reviewer One", "decision": "Confirm"})
        r_rej = self.client.post(url_c2, json={
            "reviewer": "Reviewer Two",
            "decision": "Reject",
            "comment": "Tusk trait differs."
        })
        self.assertEqual(r_rej.status_code, 201)
        self.assertEqual(r_rej.get_json()["status"], "Not confirmed")

        # Reload verifies independence & persistence on comparison results page.
        page_final = self.client.get("/mock-matching/test-sightings/E2E-REV-A/compare")
        body = page_final.data.decode("utf-8")
        self.assertIn("Confirmed", body)
        self.assertIn("Not confirmed", body)
        self.assertIn("Reviewer One — Confirm", body)
        self.assertIn("Reviewer Two — Confirm", body)
        self.assertIn("Reviewer Two — Reject", body)

    # --- Test 4: Temporary animal workflow & catalogue isolation ---

    def test_e2e_4_temporary_animal_workflow_end_to_end(self):
        before_elephants = len(database.get_all_elephants())
        self._add_sighting_via_http(
            "CASE-B-SIM-001",
            "Case B: Possible new individual demonstration",
            ("Synthetic rounded ear", "Synthetic shoulder scar",
             "Synthetic long tail", "Synthetic single tusk"),
            date_str="2026-12-25"
        )
        self._review_sighting_via_http("CASE-B-SIM-001", "Good")

        # Missing photographs (0 photos and 2 photos) rejected without orphaned files.
        files_before = set(os.listdir(self.temp_uploads))
        resp_zero = self.client.post(
            "/temporary-animals/create/CASE-B-SIM-001",
            data={"first_sighting_date": "2026-12-25", "data_status": "SIMULATED"},
            content_type="multipart/form-data"
        )
        self.assertEqual(resp_zero.status_code, 400)
        self.assertEqual(set(os.listdir(self.temp_uploads)), files_before)

        resp_invalid_ext = self.client.post(
            "/temporary-animals/create/CASE-B-SIM-001",
            data={
                "first_sighting_date": "2026-12-25",
                "data_status": "SIMULATED",
                "photo_1": _fake_png("p1.png"),
                "photo_2": _fake_png("p2.png"),
                "photo_3": (io.BytesIO(b"not-an-image"), "notes.txt")
            },
            content_type="multipart/form-data"
        )
        self.assertEqual(resp_invalid_ext.status_code, 400)
        self.assertEqual(set(os.listdir(self.temp_uploads)), files_before)

        # Valid creation with 3 photos -> Pending confirmation.
        create_resp = self.client.post(
            "/temporary-animals/create/CASE-B-SIM-001",
            data={
                "first_sighting_date": "2026-12-25",
                "data_status": "SIMULATED",
                "photo_1": _fake_png("f1.png"),
                "photo_2": _fake_png("f2.png"),
                "photo_3": _fake_png("f3.png")
            },
            content_type="multipart/form-data",
            follow_redirects=True
        )
        self.assertEqual(create_resp.status_code, 200)
        self.assertIn(b"TEMP-001", create_resp.data)
        self.assertIn(b"Pending confirmation", create_resp.data)

        # Confirmation MUST be blocked before a valid later-day sighting (API + HTML).
        api_premature = self.client.post(
            "/api/temporary-animals/TEMP-001/confirm",
            json={"decision": "Confirm", "reviewer": "Reviewer A"}
        )
        self.assertEqual(api_premature.status_code, 400)
        self.assertIn("later calendar day", api_premature.get_json()["error"])

        html_premature_get = self.client.get("/temporary-animals/TEMP-001/confirm")
        self.assertEqual(html_premature_get.status_code, 200)
        self.assertIn(b"Human confirmation is blocked", html_premature_get.data)
        self.assertNotIn(b"Confirm Temporary Identity", html_premature_get.data)

        html_premature_post = self.client.post(
            "/temporary-animals/TEMP-001/confirm",
            data={"decision": "Confirm", "reviewer": "Reviewer A"}
        )
        self.assertEqual(html_premature_post.status_code, 400)
        self.assertIn(b"later calendar day", html_premature_post.data)

        # Same-day & earlier-day second sightings rejected AND no orphan uploads remain.
        files_after_create = set(os.listdir(self.temp_uploads))
        for bad_date, expected_text in (
            ("2026-12-25", b"same calendar day"),
            ("2026-12-24", b"earlier")
        ):
            bad_resp = self.client.post(
                "/temporary-animals/TEMP-001/add-sighting",
                data={
                    "sighting_date": bad_date,
                    "data_status": "SIMULATED",
                    "photo_1": _fake_png("s1.png"),
                    "photo_2": _fake_png("s2.png"),
                    "photo_3": _fake_png("s3.png")
                },
                content_type="multipart/form-data"
            )
            self.assertEqual(bad_resp.status_code, 400)
            self.assertIn(expected_text, bad_resp.data)
            self.assertEqual(set(os.listdir(self.temp_uploads)), files_after_create)

        # Confirm still blocked after rejected second sightings.
        still_pending = database.get_temporary_animal_by_code("TEMP-001")
        self.assertEqual(still_pending["confirmation_status"], "Pending confirmation")
        self.assertEqual(len(database.get_temporary_animal_sightings("TEMP-001")), 0)

        # Valid later-day second sighting with 3 photos -> Eligible for Human Confirmation.
        ok_second = self.client.post(
            "/temporary-animals/TEMP-001/add-sighting",
            data={
                "sighting_date": "2026-12-27",
                "data_status": "SIMULATED",
                "photo_1": _fake_png("l1.png"),
                "photo_2": _fake_png("l2.png"),
                "photo_3": _fake_png("l3.png")
            },
            content_type="multipart/form-data",
            follow_redirects=True
        )
        self.assertEqual(ok_second.status_code, 200)
        self.assertIn(b"Eligible for Human Confirmation", ok_second.data)

        # Explicit human confirmation.
        confirmed = self.client.post(
            "/temporary-animals/TEMP-001/confirm",
            data={
                "decision": "Confirm",
                "reviewer": "E2E Confirmer",
                "note": "Different-day second sighting reviewed."
            },
            follow_redirects=True
        )
        self.assertEqual(confirmed.status_code, 200)
        self.assertIn(b"Explicitly Confirmed Temporary Identity", confirmed.data)

        # Remains completely separate from the confirmed elephants catalogue.
        self.assertEqual(len(database.get_all_elephants()), before_elephants)
        self.assertIsNone(database.get_elephant_by_id("TEMP-001"))
        dashboard = self.client.get("/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertNotIn(b"TEMP-001", dashboard.data)

    # --- Failed-rule checks ---

    def test_failed_rule_1_limited_and_retake_cannot_enter_matching(self):
        self._add_sighting_via_http(
            "E2E-GATE-FAIL",
            "Case A: Clear candidate-ranking demonstration",
            ("Notch", "Present", "Short", "Both visible")
        )
        # Limited Evidence blocked.
        self._review_sighting_via_http("E2E-GATE-FAIL", "Limited", reason="Slight blur")
        res_lim = self.client.post(
            "/mock-matching/test-sightings/E2E-GATE-FAIL/compare",
            follow_redirects=True
        )
        self.assertIn(b"Matching blocked", res_lim.data)
        self.assertFalse(database.can_test_sighting_enter_matching("E2E-GATE-FAIL"))

        # Retake blocked.
        self._review_sighting_via_http("E2E-GATE-FAIL", "Poor", reason="Severe blur")
        res_ret = self.client.post(
            "/mock-matching/test-sightings/E2E-GATE-FAIL/compare",
            follow_redirects=True
        )
        self.assertIn(b"Matching blocked", res_ret.data)
        self.assertFalse(database.can_test_sighting_enter_matching("E2E-GATE-FAIL"))

        # Catalogue image downgrade to Retake also blocks comparison (<5 eligible refs).
        _save_cat_quality("DEMO-001", "left", SAMPLE_IMAGE, "Retake")
        self._review_sighting_via_http("E2E-GATE-FAIL", "Good")
        res_cat = self.client.post(
            "/mock-matching/test-sightings/E2E-GATE-FAIL/compare",
            follow_redirects=True
        )
        self.assertIn(b"fewer than five eligible demonstration", res_cat.data)

        # Catalogue mock-matching start route also rejects Limited Evidence & Retake.
        for cat_id in ("BAD-LIM-001", "BAD-RET-001"):
            check_id = database.get_quality_checks(cat_id)[0]["id"]
            r = self.client.post(f"/mock-matching/{check_id}/start", follow_redirects=True)
            self.assertIn(b"Matching blocked", r.data)

    def test_failed_rule_4_temporary_record_blocked_for_ranked_candidates_and_non_ready(self):
        self._add_sighting_via_http(
            "E2E-RANKED",
            "Case A: Clear candidate-ranking demonstration",
            ("Notch", "Present", "Short", "Both visible")
        )
        # Non-Ready sighting blocked with 403 via API.
        non_ready = self.client.post("/api/temporary-animals", json={
            "source_sighting_id": "E2E-RANKED",
            "first_sighting_date": "2026-12-25",
            "photos": ["a.png", "b.png", "c.png"],
            "data_status": "SIMULATED"
        })
        self.assertEqual(non_ready.status_code, 403)

        # Ready Ranked Candidates sighting blocked with 400 via API and redirect via HTML.
        self._review_sighting_via_http("E2E-RANKED", "Good")
        ranked_api = self.client.post("/api/temporary-animals", json={
            "source_sighting_id": "E2E-RANKED",
            "first_sighting_date": "2026-12-25",
            "photos": ["a.png", "b.png", "c.png"],
            "data_status": "SIMULATED"
        })
        self.assertEqual(ranked_api.status_code, 400)
        self.assertEqual(ranked_api.get_json()["outcome"], "Ranked Candidates")

        ranked_html = self.client.get(
            "/temporary-animals/create/E2E-RANKED",
            follow_redirects=True
        )
        self.assertEqual(ranked_html.status_code, 200)
        self.assertIn(b"Possible New Individual", ranked_html.data)
        self.assertEqual(database.get_all_temporary_animals(), [])

    def test_failed_rule_candidate_not_ready_blocked_by_decision_api(self):
        self._add_sighting_via_http(
            "E2E-CAND-GATE",
            "Case A: Clear candidate-ranking demonstration",
            ("Notch", "Present", "Short", "Both visible")
        )
        self._review_sighting_via_http("E2E-CAND-GATE", "Good")

        # Add an unreviewed candidate elephant (no quality check row yet).
        database.add_elephant({
            "elephant_id": "CAND-UNREV-001",
            "data_status": "Simulated",
            "left_image": SAMPLE_IMAGE,
            "right_image": SAMPLE_IMAGE,
            "front_image": None,
            "ear_attribute": "Notch",
            "scar_attribute": "Present",
            "tail_attribute": "Short",
            "tusk_attribute": "Both visible",
            "sighting_date": "2026-12-25"
        })

        for cand_id, expected_status in (
            ("CAND-UNREV-001", "Not reviewed"),
            ("BAD-LIM-001", "Limited Evidence"),
            ("BAD-RET-001", "Retake"),
        ):
            url = f"/api/test-sightings/E2E-CAND-GATE/candidates/{cand_id}/decisions"
            get_resp = self.client.get(url)
            self.assertEqual(get_resp.status_code, 200)
            get_json = get_resp.get_json()
            self.assertTrue(get_json["quality_gate_passed"])
            self.assertFalse(get_json["candidate_quality_gate_passed"])
            self.assertEqual(get_json["candidate_quality_status"], expected_status)

            post_resp = self.client.post(url, json={
                "reviewer": "Reviewer A",
                "decision": "Confirm"
            })
            self.assertEqual(post_resp.status_code, 403)
            post_json = post_resp.get_json()
            self.assertFalse(post_json["candidate_quality_gate_passed"])
            self.assertEqual(post_json["candidate_quality_status"], expected_status)
            self.assertEqual(database.get_reviewer_decisions("E2E-CAND-GATE", cand_id), [])

        # Downgrading a previously Ready candidate's only Ready slot to Retake blocks POST.
        _save_cat_quality("DEMO-001", "left", SAMPLE_IMAGE, "Retake")
        downgraded_url = "/api/test-sightings/E2E-CAND-GATE/candidates/DEMO-001/decisions"
        downgraded = self.client.post(downgraded_url, json={
            "reviewer": "Reviewer A",
            "decision": "Confirm"
        })
        self.assertEqual(downgraded.status_code, 403)
        self.assertFalse(downgraded.get_json()["candidate_quality_gate_passed"])
        self.assertEqual(downgraded.get_json()["candidate_quality_status"], "Retake")
        self.assertEqual(database.get_reviewer_decisions("E2E-CAND-GATE", "DEMO-001"), [])

        # Candidate with another eligible Ready-to-Compare slot (DEMO-002 left) is still allowed.
        ok_resp = self.client.post(
            "/api/test-sightings/E2E-CAND-GATE/candidates/DEMO-002/decisions",
            json={"reviewer": "Reviewer A", "decision": "Confirm"}
        )
        self.assertEqual(ok_resp.status_code, 201)
        self.assertTrue(ok_resp.get_json()["candidate_quality_gate_passed"])
        self.assertEqual(ok_resp.get_json()["candidate_quality_status"], "Ready to Compare")

    def test_test_sighting_quality_check_includes_temporary_animals_nav_link(self):
        self._add_sighting_via_http(
            "E2E-NAV-001",
            "Case A: Clear candidate-ranking demonstration",
            ("Notch", "Present", "Short", "Both visible")
        )
        page = self.client.get("/test-sightings/E2E-NAV-001/quality-check")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'href="/temporary-animals">Temporary Animals</a>', page.data)


class SnapshotDatabaseVerificationTests(unittest.TestCase):
    """Verify the actual seeded records using a temporary copy of elephants.db."""

    def setUp(self):
        self.temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db.close()
        shutil.copy2(REAL_DB_PATH, self.temp_db.name)

        self.orig_db = database.DATABASE
        database.DATABASE = self.temp_db.name
        application.app.config.update(TESTING=True, SIMILARITY_THRESHOLD=60.0)
        self.client = application.app.test_client()

    def tearDown(self):
        database.DATABASE = self.orig_db
        os.unlink(self.temp_db.name)

    def test_snapshot_sight_001_ranked_and_non_eligible_excluded(self):
        eligible = {c["elephant_id"]: c for c in database.get_eligible_catalogue_candidates()}
        # Only Ready-to-Compare latest slots qualify; ELE-TEST-001 and ELE-TEST-003 excluded.
        self.assertNotIn("ELE-TEST-001", eligible)
        self.assertNotIn("ELE-TEST-003", eligible)
        for cid in ("DEMO-001", "DEMO-002", "DEMO-003", "DEMO-004", "DEMO-005"):
            self.assertIn(cid, eligible)
        self.assertEqual(eligible["DEMO-002"]["reference_image_slot"], "left")
        self.assertEqual(eligible["DEMO-003"]["reference_image_slot"], "right")

        resp = self.client.post("/mock-matching/test-sightings/SIGHT-001/compare")
        self.assertEqual(resp.status_code, 200)
        body = resp.data.decode("utf-8")
        self.assertIn("SIMULATED DEMONSTRATION SCORE", body)
        self.assertIn("RANKED CANDIDATES", body)
        self.assertIn("100.0%", body)
        self.assertIn("75.0%", body)
        self.assertIn("50.0%", body)
        self.assertIn("25.0%", body)
        self.assertIn("0.0%", body)
        self.assertNotIn("ELE-TEST-001", body)
        self.assertNotIn("ELE-TEST-003", body)
        self.assertNotIn("Create Temporary Animal Record", body)

    def test_snapshot_case_b_sim_001_possible_new_individual_and_isolation(self):
        before_count = len(database.get_all_elephants())
        resp = self.client.post("/mock-matching/test-sightings/CASE-B-SIM-001/compare")
        self.assertEqual(resp.status_code, 200)
        body = resp.data.decode("utf-8")
        self.assertIn("SIMULATED DEMONSTRATION SCORE", body)
        self.assertIn("POSSIBLE NEW INDIVIDUAL", body)
        self.assertIn("Create Temporary Animal Record", body)
        self.assertEqual(len(database.get_all_elephants()), before_count)
        # Existing TEMP-001 in snapshot is Confirmed yet NOT in main elephants table.
        temp1 = database.get_temporary_animal_by_code("TEMP-001")
        self.assertIsNotNone(temp1)
        self.assertEqual(temp1["confirmation_status"], "Confirmed")
        self.assertIsNone(database.get_elephant_by_id("TEMP-001"))


if __name__ == "__main__":
    unittest.main()
