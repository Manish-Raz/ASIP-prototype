"""Comprehensive tests for Task 4 Temporary New-Animal Flow (backend + UI)."""

import io
import os
import shutil
import sqlite3
import tempfile
import unittest

import app as application
import database

IMAGE_FILENAME = "left_d18285a9561c43198d33565df40344c2.jpg"
THREE_PHOTOS = ("photo_a.jpg", "photo_b.jpg", "photo_c.jpg")
SECOND_PHOTOS = ("second_a.jpg", "second_b.jpg", "second_c.jpg")


def _fake_image(name="sample.png"):
    return (io.BytesIO(b"\x89PNG\r\n\x1a\nfake-image-bytes"), name)


class TemporaryAnimalWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db.close()
        self.temp_uploads = tempfile.mkdtemp(prefix="ele_temp_uploads_")

        self.original_database = database.DATABASE
        self.original_upload_folder = application.app.config["UPLOAD_FOLDER"]
        self.original_candidates = application.DEMONSTRATION_CANDIDATE_IDS
        self.original_threshold = application.app.config["SIMILARITY_THRESHOLD"]

        database.DATABASE = self.temp_db.name
        database.init_db()
        application.app.config.update(
            TESTING=True,
            UPLOAD_FOLDER=self.temp_uploads,
            SIMILARITY_THRESHOLD=60
        )

        # Copy one existing real file into temp upload folder so os.path.isfile passes.
        src_img = os.path.join(self.original_upload_folder, IMAGE_FILENAME)
        shutil.copy2(src_img, os.path.join(self.temp_uploads, IMAGE_FILENAME))

        application.DEMONSTRATION_CANDIDATE_IDS = {
            f"TA-DEMO-{n:03d}" for n in range(1, 6)
        }
        self.client = application.app.test_client()

        candidate_traits = [
            ("Notch", "Present", "Short", "Both visible"),
            ("Notch", "Present", "Short", "Absent"),
            ("Notch", "Present", "Long", "Absent"),
            ("Notch", "Absent", "Long", "Absent"),
            ("Tear", "Absent", "Long", "Absent")
        ]
        for idx, traits in enumerate(candidate_traits, start=1):
            elephant_id = f"TA-DEMO-{idx:03d}"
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
                "sighting_date": "2026-12-20"
            })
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
                "review_date": "2026-12-20",
                "final_status": "Ready to Compare",
                "matching_allowed": 1,
                "reason": "Ready for simulated comparison."
            })

        # Case A -> Ranked Candidates (must NOT allow temporary animal creation).
        self._add_ready_sighting(
            "CASE-A-TEST",
            ("Notch", "Present", "Short", "Both visible"),
            "Case A: Clear candidate-ranking demonstration"
        )
        # Case B -> Possible New Individual (MUST allow temporary animal creation).
        self._add_ready_sighting(
            "CASE-B-TEST",
            ("Synthetic rounded ear", "Synthetic shoulder scar",
             "Synthetic long tail", "Synthetic single tusk"),
            "Case B: Possible new individual demonstration"
        )

    def tearDown(self):
        database.DATABASE = self.original_database
        application.app.config["UPLOAD_FOLDER"] = self.original_upload_folder
        application.DEMONSTRATION_CANDIDATE_IDS = self.original_candidates
        application.app.config["SIMILARITY_THRESHOLD"] = self.original_threshold
        os.unlink(self.temp_db.name)
        shutil.rmtree(self.temp_uploads, ignore_errors=True)

    def _add_ready_sighting(self, sighting_id, traits, case_label):
        database.add_test_sighting({
            "sighting_id": sighting_id,
            "image_filename": IMAGE_FILENAME,
            "ear_attribute": traits[0],
            "scar_attribute": traits[1],
            "tail_attribute": traits[2],
            "tusk_attribute": traits[3],
            "sighting_date": "2026-12-20",
            "case_label": case_label,
            "matching_scenario": "Automated test only"
        })
        database.save_test_sighting_quality({
            "sighting_id": sighting_id,
            "image_filename": IMAGE_FILENAME,
            "sharpness_rating": "Good",
            "angle_rating": "Good",
            "lighting_rating": "Good",
            "occlusion_rating": "Good",
            "sharpness_reason": "",
            "angle_reason": "",
            "lighting_reason": "",
            "occlusion_reason": "",
            "reviewer": "Automated test",
            "review_date": "2026-12-20",
            "final_status": "Ready to Compare",
            "matching_allowed": 1,
            "reason": "All four quality checks were rated Good."
        })

    # --- Creation tests ---

    def test_button_shown_only_for_possible_new_individual(self):
        case_a = self.client.get("/mock-matching/test-sightings/CASE-A-TEST/compare")
        self.assertEqual(case_a.status_code, 200)
        self.assertNotIn(b"Create Temporary Animal Record", case_a.data)

        case_b = self.client.get("/mock-matching/test-sightings/CASE-B-TEST/compare")
        self.assertEqual(case_b.status_code, 200)
        self.assertIn(b"Create Temporary Animal Record", case_b.data)

    def test_api_rejects_ranked_candidates_and_missing_sighting(self):
        ranked = self.client.post("/api/temporary-animals", json={
            "source_sighting_id": "CASE-A-TEST",
            "first_sighting_date": "2026-12-20",
            "photos": list(THREE_PHOTOS),
            "data_status": "SIMULATED"
        })
        self.assertEqual(ranked.status_code, 400)
        self.assertIn("Possible New Individual", ranked.get_json()["error"])

        missing = self.client.post("/api/temporary-animals", json={
            "source_sighting_id": "NON-EXISTENT",
            "first_sighting_date": "2026-12-20",
            "photos": list(THREE_PHOTOS),
            "data_status": "SIMULATED"
        })
        self.assertEqual(missing.status_code, 404)

        # HTML creation route also blocks Ranked Candidates.
        html_ranked = self.client.get(
            "/temporary-animals/create/CASE-A-TEST",
            follow_redirects=True
        )
        self.assertEqual(html_ranked.status_code, 200)
        self.assertIn(b"Possible New Individual", html_ranked.data)
        self.assertEqual(database.get_all_temporary_animals(), [])

    def test_temporary_code_generation_is_unique_and_numeric(self):
        self.assertEqual(database.generate_next_temporary_code(), "TEMP-001")
        first = database.create_temporary_animal(
            "CASE-B-TEST", "2026-12-20", THREE_PHOTOS, "SIMULATED"
        )
        second = database.create_temporary_animal(
            "CASE-B-TEST", "2026-12-20", THREE_PHOTOS, "SIMULATED"
        )
        self.assertEqual(first["temporary_code"], "TEMP-001")
        self.assertEqual(second["temporary_code"], "TEMP-002")

        database.create_temporary_animal(
            "CASE-B-TEST", "2026-12-20", THREE_PHOTOS, "SIMULATED",
            temporary_code="TEMP-009"
        )
        self.assertEqual(database.generate_next_temporary_code(), "TEMP-010")

        with self.assertRaises(sqlite3.IntegrityError):
            database.create_temporary_animal(
                "CASE-B-TEST", "2026-12-20", THREE_PHOTOS, "SIMULATED",
                temporary_code="TEMP-001"
            )

    def test_three_photo_requirement_and_no_orphan_uploads(self):
        # Missing 1 photo / 2 photos via HTML multipart form -> 400 and no files saved.
        before_files = set(os.listdir(self.temp_uploads))
        resp_two = self.client.post(
            "/temporary-animals/create/CASE-B-TEST",
            data={
                "first_sighting_date": "2026-12-20",
                "data_status": "SIMULATED",
                "photo_1": _fake_image("p1.png"),
                "photo_2": _fake_image("p2.png")
            },
            content_type="multipart/form-data"
        )
        self.assertEqual(resp_two.status_code, 400)
        self.assertEqual(set(os.listdir(self.temp_uploads)), before_files)
        self.assertEqual(database.get_all_temporary_animals(), [])

        for bad_photos in ([], ["a.jpg"], ["a.jpg", "b.jpg"], ["a.jpg", "b.jpg", "  "]):
            with self.assertRaises(ValueError):
                database.create_temporary_animal(
                    "CASE-B-TEST", "2026-12-20", bad_photos, "SIMULATED"
                )

    def test_persistence_and_no_catalogue_insertion(self):
        before_elephants = len(database.get_all_elephants())
        created = database.create_temporary_animal(
            "CASE-B-TEST", "2026-12-20", THREE_PHOTOS, "SIMULATED"
        )
        fetched = database.get_temporary_animal_by_code(created["temporary_code"])
        self.assertEqual(fetched["confirmation_status"], "Pending confirmation")
        self.assertEqual(fetched["data_status"], "SIMULATED")
        self.assertEqual(len(database.get_all_elephants()), before_elephants)

    # --- Second-sighting date rules ---

    def test_second_sighting_date_validation(self):
        temp = database.create_temporary_animal(
            "CASE-B-TEST", "2026-12-20", THREE_PHOTOS, "SIMULATED"
        )
        code = temp["temporary_code"]

        # Same day rejected
        with self.assertRaises(ValueError) as ctx:
            database.add_temporary_animal_sighting(
                code, "2026-12-20", SECOND_PHOTOS, "SIMULATED"
            )
        self.assertIn("same calendar day", str(ctx.exception))

        # Earlier day rejected
        with self.assertRaises(ValueError) as ctx2:
            database.add_temporary_animal_sighting(
                code, "2026-12-19", SECOND_PHOTOS, "SIMULATED"
            )
        self.assertIn("earlier", str(ctx2.exception))

        # Invalid date and timestamps rejected
        for bad_date in ("not-a-date", "2026-02-30", "2026-12-21T08:00:00", "2026-12-21 09:00:00"):
            with self.assertRaises(ValueError):
                database.add_temporary_animal_sighting(
                    code, bad_date, SECOND_PHOTOS, "SIMULATED"
                )

        # Missing photos rejected
        with self.assertRaises(ValueError):
            database.add_temporary_animal_sighting(
                code, "2026-12-21", ["only.jpg", "two.jpg"], "SIMULATED"
            )

        # Later day accepted -> Eligible for Human Confirmation (NOT Confirmed!)
        database.add_temporary_animal_sighting(
            code, "2026-12-21", SECOND_PHOTOS, "SIMULATED"
        )
        refreshed = database.get_temporary_animal_by_code(code)
        self.assertEqual(
            refreshed["confirmation_status"],
            "Eligible for Human Confirmation"
        )

    # --- Confirmation tests ---

    def test_confirmation_and_rejection_transitions_and_catalogue_isolation(self):
        before_elephants = len(database.get_all_elephants())

        # TEMP-001: Confirm path
        t1 = database.create_temporary_animal(
            "CASE-B-TEST", "2026-12-20", THREE_PHOTOS, "SIMULATED"
        )
        # Blocked before valid second sighting
        with self.assertRaises(ValueError):
            database.record_temporary_animal_confirmation(
                t1["temporary_code"], "Confirm", reviewer="Reviewer A"
            )

        database.add_temporary_animal_sighting(
            t1["temporary_code"], "2026-12-21", SECOND_PHOTOS, "SIMULATED"
        )
        confirmed = database.record_temporary_animal_confirmation(
            t1["temporary_code"], "Confirm", reviewer="Reviewer A", note="Distinct ear"
        )
        self.assertEqual(confirmed["confirmation_status"], "Confirmed")
        self.assertEqual(confirmed["confirmed_by"], "Reviewer A")
        self.assertTrue(confirmed["confirmed_at"])
        self.assertEqual(len(database.get_all_elephants()), before_elephants)

        # Repeated confirmation blocked
        with self.assertRaises(ValueError):
            database.record_temporary_animal_confirmation(
                t1["temporary_code"], "Reject", reviewer="Reviewer B"
            )

        # TEMP-002: Reject path preserves record and sighting history
        t2 = database.create_temporary_animal(
            "CASE-B-TEST", "2026-12-20", THREE_PHOTOS, "SIMULATED"
        )
        database.add_temporary_animal_sighting(
            t2["temporary_code"], "2026-12-22", SECOND_PHOTOS, "SIMULATED"
        )
        rejected = database.record_temporary_animal_confirmation(
            t2["temporary_code"], "Reject", reviewer="Reviewer B", note="Unclear scar"
        )
        self.assertEqual(rejected["confirmation_status"], "Rejected")
        self.assertEqual(
            len(database.get_temporary_animal_sightings(t2["temporary_code"])),
            1
        )
        self.assertEqual(len(database.get_all_elephants()), before_elephants)

    # --- Complete HTML end-to-end flow ---

    def test_full_html_workflow_and_existing_pages(self):
        before_elephants = len(database.get_all_elephants())

        # Empty listing works
        listing_empty = self.client.get("/temporary-animals")
        self.assertEqual(listing_empty.status_code, 200)
        self.assertIn(b"No temporary animal records yet", listing_empty.data)

        # Create TEMP-001 via HTML form with 3 uploaded photos
        create_resp = self.client.post(
            "/temporary-animals/create/CASE-B-TEST",
            data={
                "first_sighting_date": "2026-12-20",
                "data_status": "SIMULATED",
                "photo_1": _fake_image("first1.png"),
                "photo_2": _fake_image("first2.png"),
                "photo_3": _fake_image("first3.png")
            },
            content_type="multipart/form-data",
            follow_redirects=True
        )
        self.assertEqual(create_resp.status_code, 200)
        self.assertIn(b"TEMP-001", create_resp.data)
        self.assertIn(b"Pending confirmation", create_resp.data)
        self.assertIn(b"NOT PART OF THE CONFIRMED ELEPHANT CATALOGUE", create_resp.data)

        # Not present in main catalogue dashboard
        dash = self.client.get("/")
        self.assertEqual(dash.status_code, 200)
        self.assertNotIn(b"TEMP-001", dash.data)
        self.assertEqual(len(database.get_all_elephants()), before_elephants)

        # Same-day & earlier-day rejected on HTML second-sighting form
        same_day = self.client.post(
            "/temporary-animals/TEMP-001/add-sighting",
            data={
                "sighting_date": "2026-12-20",
                "data_status": "SIMULATED",
                "photo_1": _fake_image("s1.png"),
                "photo_2": _fake_image("s2.png"),
                "photo_3": _fake_image("s3.png")
            },
            content_type="multipart/form-data"
        )
        self.assertEqual(same_day.status_code, 400)
        self.assertIn(b"same calendar day", same_day.data)

        earlier_day = self.client.post(
            "/temporary-animals/TEMP-001/add-sighting",
            data={
                "sighting_date": "2026-12-19",
                "data_status": "SIMULATED",
                "photo_1": _fake_image("s1.png"),
                "photo_2": _fake_image("s2.png"),
                "photo_3": _fake_image("s3.png")
            },
            content_type="multipart/form-data"
        )
        self.assertEqual(earlier_day.status_code, 400)
        self.assertIn(b"earlier", earlier_day.data)

        missing_photo_second = self.client.post(
            "/temporary-animals/TEMP-001/add-sighting",
            data={
                "sighting_date": "2026-12-21",
                "data_status": "SIMULATED",
                "photo_1": _fake_image("s1.png"),
                "photo_2": _fake_image("s2.png")
            },
            content_type="multipart/form-data"
        )
        self.assertEqual(missing_photo_second.status_code, 400)
        self.assertIn(b"All three photographs are required", missing_photo_second.data)

        # Valid later-day accepted
        later = self.client.post(
            "/temporary-animals/TEMP-001/add-sighting",
            data={
                "sighting_date": "2026-12-21",
                "data_status": "SIMULATED",
                "photo_1": _fake_image("s1.png"),
                "photo_2": _fake_image("s2.png"),
                "photo_3": _fake_image("s3.png")
            },
            content_type="multipart/form-data",
            follow_redirects=True
        )
        self.assertEqual(later.status_code, 200)
        self.assertIn(b"Eligible for Human Confirmation", later.data)

        # Human confirmation page renders both sightings
        confirm_get = self.client.get("/temporary-animals/TEMP-001/confirm")
        self.assertEqual(confirm_get.status_code, 200)
        self.assertIn(b"2026-12-20", confirm_get.data)
        self.assertIn(b"2026-12-21", confirm_get.data)
        self.assertIn(b"Confirm Temporary Identity", confirm_get.data)
        self.assertIn(b"Reject Confirmation", confirm_get.data)

        # Explicit confirmation requires reviewer name
        missing_rev = self.client.post(
            "/temporary-animals/TEMP-001/confirm",
            data={"decision": "Confirm", "reviewer": ""}
        )
        self.assertEqual(missing_rev.status_code, 400)

        # Confirm with reviewer identity
        confirm_post = self.client.post(
            "/temporary-animals/TEMP-001/confirm",
            data={
                "decision": "Confirm",
                "reviewer": "Reviewer A",
                "note": "Verified later-day synthetic sighting."
            },
            follow_redirects=True
        )
        self.assertEqual(confirm_post.status_code, 200)
        self.assertIn(b"Explicitly Confirmed Temporary Identity", confirm_post.data)
        self.assertEqual(len(database.get_all_elephants()), before_elephants)

        # Repeated confirmation via HTML POST is rejected
        repeat_confirm = self.client.post(
            "/temporary-animals/TEMP-001/confirm",
            data={"decision": "Reject", "reviewer": "Reviewer B"}
        )
        self.assertEqual(repeat_confirm.status_code, 400)
        self.assertIn(b"not awaiting human confirmation", repeat_confirm.data)

        # Reject path via HTML workflow (TEMP-002)
        self.client.post(
            "/temporary-animals/create/CASE-B-TEST",
            data={
                "first_sighting_date": "2026-12-20",
                "data_status": "SIMULATED",
                "photo_1": _fake_image("r1.png"),
                "photo_2": _fake_image("r2.png"),
                "photo_3": _fake_image("r3.png")
            },
            content_type="multipart/form-data"
        )
        self.client.post(
            "/temporary-animals/TEMP-002/add-sighting",
            data={
                "sighting_date": "2026-12-22",
                "data_status": "SIMULATED",
                "photo_1": _fake_image("rs1.png"),
                "photo_2": _fake_image("rs2.png"),
                "photo_3": _fake_image("rs3.png")
            },
            content_type="multipart/form-data"
        )
        reject_post = self.client.post(
            "/temporary-animals/TEMP-002/confirm",
            data={
                "decision": "Reject",
                "reviewer": "Reviewer B",
                "note": "Synthetic rejection test."
            },
            follow_redirects=True
        )
        self.assertEqual(reject_post.status_code, 200)
        self.assertIn(b"Confirmation Rejected", reject_post.data)
        self.assertEqual(len(database.get_temporary_animal_sightings("TEMP-002")), 1)
        self.assertEqual(len(database.get_all_elephants()), before_elephants)

        # Listing shows both TEMP-001 (Confirmed) and TEMP-002 (Rejected)
        listing = self.client.get("/temporary-animals")
        self.assertEqual(listing.status_code, 200)
        self.assertIn(b"TEMP-001", listing.data)
        self.assertIn(b"Confirmed", listing.data)
        self.assertIn(b"TEMP-002", listing.data)
        self.assertIn(b"Rejected", listing.data)

        # Regression checks on existing pages
        for path in (
            "/",
            "/mock-matching",
            "/quality-check",
            "/test-images",
            "/test-sightings/CASE-B-TEST/quality-check"
        ):
            self.assertEqual(self.client.get(path).status_code, 200)


if __name__ == "__main__":
    unittest.main()
