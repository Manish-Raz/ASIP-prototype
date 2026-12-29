# Task 4 End-to-End Test Checklist & Verification Note

## 1. Test Environment & Summary

- **Date:** 2026-12-29
- **Platform:** Windows (PowerShell 5.1)
- **Python:** 3.12.10
- **Test Runner:** `python -m unittest discover -s tests -v` (Flask `test_client()` + isolated SQLite temp databases and temp upload directories)
- **Real Database Status:** `elephants.db` was **not modified, deleted, or reset**.
  - SHA-256 before testing: `7B66584FA35B3774C01CDC2C55FB64DFDA4EE13D85843176B0FA3D3C433CF8C2`
  - SHA-256 after testing: `7B66584FA35B3774C01CDC2C55FB64DFDA4EE13D85843176B0FA3D3C433CF8C2`
- **Referenced Upload Files Check:** All image files referenced across `elephants`, `test_sightings`, `image_quality_checks`, `temporary_animals`, and `temporary_animal_sightings` exist in `static/uploads/` (`MISSING FILES: []`).
- **GET Route Smoke Check (snapshot copy of `elephants.db`):** 20/20 GET routes returned HTTP `200`.

### Automated vs. Manual Browser Testing

| Testing Type | Executed? | Result | Notes |
| --- | --- | --- | --- |
| **Automated backend / Flask route & HTML integration tests** | **Yes** | **37 passed, 0 failed** (7.130s) | Ran in isolated temp DBs/upload folders and a read-only copy of `elephants.db`. |
| **Manual interactive browser testing (visual UI, JS events, screenshots)** | **No** | **Not performed** | No browser session was run and no screenshots were captured. Use Section 4 below to verify in a live browser. |

---

## 2. Automated Test Suite Breakdown (37 Passed, 0 Failed)

| Test File | Tests | Passed | Failed | Scope |
| --- | ---: | ---: | ---: | --- |
| [tests/test_simulated_matching.py](file:///e:/ASIP-2026/MileStone2/elephant-catalogue/tests/test_simulated_matching.py) | 6 | 6 | 0 | Coded-trait ranking, Unknown/Not Visible exclusion, threshold behavior, quality gate |
| [tests/test_reviewer_decisions.py](file:///e:/ASIP-2026/MileStone2/elephant-catalogue/tests/test_reviewer_decisions.py) | 13 | 13 | 0 | Decision status matrix, duplicate guard, API validation/403/409, FK/CHECK constraints, HTML history rendering |
| [tests/test_temporary_animals.py](file:///e:/ASIP-2026/MileStone2/elephant-catalogue/tests/test_temporary_animals.py) | 8 | 8 | 0 | Temporary codes, 3-photo rule, date rules, confirmation/rejection transitions, catalogue isolation, HTML workflow |
| [tests/test_end_to_end_task4.py](file:///e:/ASIP-2026/MileStone2/elephant-catalogue/tests/test_end_to_end_task4.py) *(new)* | 10 | 10 | 0 | Full HTTP E2E flows, candidate-side API quality-gate regression, nav-link check, and snapshot DB verification |
| **Total** | **37** | **37** | **0** | **`Ran 37 tests in 7.130s` — `OK`** |

---

## 3. Required End-to-End Test Cases & Failed-Rule Checks

| ID | Scenario | Preconditions | Steps to Execute | Expected Result | Actual Result (Automated) | Status | Evidence Reference |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **E2E-01** | Ranked candidates (full sighting-to-results flow) | Isolated DB with 5 eligible `DEMO-001`–`DEMO-005` refs + 2 ineligible refs (`Limited Evidence`, `Retake`) and mixed slots on `DEMO-002`/`DEMO-003`. | 1. Submit Case A sighting via `POST /add-test-sighting`. 2. Attempt compare before review (blocked). 3. Submit all-`Good` review via `POST /test-sightings/E2E-CASE-A/quality-check`. 4. Run `POST /mock-matching/test-sightings/E2E-CASE-A/compare`. | Unreviewed sighting blocked. Ranked candidates appear in descending order (`100.0%`, `75.0%`, `50.0%`, `25.0%`, `0.0%`). Simulated-data labels and threshold `60.0%` visible. Only latest `Ready to Compare` image slots participate. No temp-create button shown. Catalogue count unchanged. | All assertions passed: order `DEMO-001`→`DEMO-005`, scores `100.0%`–`0.0%`, labels `SIMULATED DEMONSTRATION SCORE` / `NOT A VALIDATED IDENTIFICATION RESULT` / `RANKED CANDIDATES` / `Data status: Simulated` present; `BAD-LIM-001` and `BAD-RET-001` excluded; `DEMO-002` used `left`, `DEMO-003` used `right`. | **Pass** (automated) | `test_e2e_1_ranked_candidates_full_flow_and_labels`; `test_snapshot_sight_001_ranked_and_non_eligible_excluded` |
| **E2E-02** | Low-score result (`CASE-B-SIM-001`) | Isolated DB and temp snapshot of `elephants.db` containing `CASE-B-SIM-001` with synthetic traits below 60%. | 1. Add `CASE-B-SIM-001` (or load snapshot copy). 2. Ensure `Ready to Compare`. 3. Run `POST /mock-matching/test-sightings/CASE-B-SIM-001/compare`. | `SIMULATED DEMONSTRATION SCORE` and `POSSIBLE NEW INDIVIDUAL` displayed. `Create Temporary Animal Record` button displayed. No row inserted into `elephants` or `temporary_animals`. | Passed on both isolated DB and snapshot copy of `elephants.db`: `POSSIBLE NEW INDIVIDUAL` and create button rendered; `elephants` row count unchanged; no automatic temp record created. | **Pass** (automated) | `test_e2e_2_case_b_low_score_possible_new_individual`; `test_snapshot_case_b_sim_001_possible_new_individual_and_isolation` |
| **E2E-03** | Separate reviewer decisions (pending, confirmed, duplicate, confirm+reject) | `Ready to Compare` sighting (`E2E-REV-A`) and eligible candidates `DEMO-001`, `DEMO-002`. | 1. POST `Confirm` as `Reviewer One` on `DEMO-001`. 2. GET compare page. 3. POST duplicate as `"  reviewer   one "` on `DEMO-001`. 4. POST `Confirm` as `Reviewer Two` on `DEMO-001`. 5. POST `Confirm` (`Reviewer One`) + `Reject` (`Reviewer Two`) on `DEMO-002`. 6. GET compare page. | Single Confirm → `Pending second reviewer` (persisted on reload). Duplicate → HTTP `409`. Second different Confirm → `Confirmed` (`decision_count: 2`). Confirm + Reject → `Not confirmed`. Histories remain independent. | All API status codes (`201`, `409`) and statuses (`Pending second reviewer`, `Confirmed`, `Not confirmed`) matched; compare page reload rendered persisted history and badges. | **Pass** (automated) | `test_e2e_3_reviewer_decisions_pending_confirmed_duplicate_and_rejected`; `tests/test_reviewer_decisions.py` |
| **E2E-04** | Temporary new-animal workflow & catalogue isolation | `Ready to Compare` `CASE-B-SIM-001` yielding `Possible New Individual`. | 1. Submit create form with 0 photos and with invalid `.txt` extension. 2. Submit valid create form with 3 PNGs (`2026-12-25`). 3. Attempt confirm via API, HTML GET, and HTML POST before 2nd sighting. 4. Submit same-day (`2026-12-25`) and earlier-day (`2026-12-24`) 2nd sightings with 3 PNGs. 5. Submit valid later-day (`2026-12-27`) 2nd sighting with 3 PNGs. 6. Submit explicit `Confirm`. 7. Check `elephants` table and `/`. | 0 photos / invalid ext / 2 photos rejected with HTTP `400` and no orphan files. Created record starts as `Pending confirmation`. Confirm blocked before valid 2nd sighting (API `400`, HTML locked). Same-day and earlier-day rejected (`400`, no orphan files). Later-day moves to `Eligible for Human Confirmation`. Explicit Confirm marks `Confirmed` while keeping record out of `elephants` and `/`. | All checks passed. Zero orphan files left on failed uploads. Record remained `Pending confirmation` until `2026-12-27`, then `Eligible for Human Confirmation`, then `Confirmed`. `TEMP-001` absent from `elephants` and dashboard `/`. | **Pass** (automated) | `test_e2e_4_temporary_animal_workflow_end_to_end`; `tests/test_temporary_animals.py` |
| **FR-01** | Failed rule: `Limited Evidence` or `Retake` cannot enter matching | Test sighting reviewed as `Limited Evidence`, then `Retake`; catalogue candidate downgraded to `Retake`. | 1. POST compare for `Limited Evidence` sighting. 2. POST compare for `Retake` sighting. 3. Downgrade `DEMO-001` left slot to `Retake` and re-POST compare with `Ready to Compare` sighting. 4. POST `/mock-matching/<check_id>/start` for `BAD-LIM-001` and `BAD-RET-001`. | All four attempts blocked with `Matching blocked` / `fewer than five eligible demonstration` redirect messages. `can_test_sighting_enter_matching()` returns `False` for `Limited Evidence` and `Retake`. | Passed: sighting gate, catalogue pool check, and catalogue mock-matching route all blocked `Limited Evidence` and `Retake`. | **Pass** (automated) | `test_failed_rule_1_limited_and_retake_cannot_enter_matching` |
| **FR-02** | Failed rule: Same reviewer cannot submit twice for same candidate & sighting | Existing `Confirm` decision by `Reviewer One` / `Reviewer A` on candidate pair. | Submit second decision with identical name, different case, or extra whitespace via DB helper and API POST. | DB raises `sqlite3.IntegrityError`; API returns HTTP `409`; original decision preserved and status stays `Pending second reviewer`. | Passed via DB constraint, API (`409`), and case/whitespace variants. | **Pass** (automated) | `test_3_same_reviewer_second_submission_blocked`; `test_e2e_3_reviewer_decisions_pending_confirmed_duplicate_and_rejected` |
| **FR-03** | Failed rule: Same-day second sighting cannot qualify for confirmation | `TEMP-001` created with `first_sighting_date = 2026-12-25` (or `2026-12-20`). | Submit second sighting on same calendar day (and earlier day / timestamped date) via DB, API, and HTML form. | Rejected with HTTP `400` / `ValueError` (`same calendar day`, `earlier`, `YYYY-MM-DD`). Status stays `Pending confirmation`; no follow-up row saved. | Passed across DB helper, API, and HTML form. | **Pass** (automated) | `test_second_sighting_date_validation`; `test_e2e_4_temporary_animal_workflow_end_to_end` |
| **FR-04** | Failed rule: Temporary record cannot be created from `Ranked Candidates` | `Ready to Compare` Case A sighting yielding `Ranked Candidates` (plus unreviewed Case A sighting). | 1. Inspect compare page HTML. 2. POST `/api/temporary-animals` for unreviewed and `Ranked Candidates` sightings. 3. GET `/temporary-animals/create/<id>`. | Create button absent on `Ranked Candidates` page. API returns `403` (unreviewed) and `400` (`outcome: "Ranked Candidates"`). HTML route redirects with error message. No temp record created. | Passed: button hidden, API returned `403`/`400`, HTML redirected with error, `temporary_animals` remained empty. | **Pass** (automated) | `test_failed_rule_4_temporary_record_blocked_for_ranked_candidates_and_non_ready`; `tests/test_temporary_animals.py` |
| **FR-05** | Failed rule: Non-`Ready to Compare` candidate cannot receive reviewer decision via direct API | `Ready to Compare` sighting (`E2E-CAND-GATE`); candidates with `Not reviewed`, `Limited Evidence`, `Retake`, downgraded `Retake`, and mixed (`left` Ready / `right` Limited) slots. | 1. GET & POST `/api/test-sightings/E2E-CAND-GATE/candidates/<id>/decisions` for `CAND-UNREV-001`, `BAD-LIM-001`, `BAD-RET-001`. 2. Downgrade `DEMO-001` only Ready slot to `Retake` and POST. 3. POST for `DEMO-002` (still has Ready `left` slot). | Non-eligible candidates return `candidate_quality_gate_passed: false` on GET and HTTP `403` on POST with zero saved decision rows. `DEMO-002` still accepts POST (`201`). | Passed: all non-eligible candidates blocked with `403` and no rows persisted; `DEMO-002` allowed (`201`). | **Pass** (automated) | `test_failed_rule_candidate_not_ready_blocked_by_decision_api` |
| **UI-01** | Navigation consistency on test sighting quality check page | Existing test sighting (`E2E-NAV-001`). | GET `/test-sightings/E2E-NAV-001/quality-check`. | Sidebar includes link to `/temporary-animals` labelled `Temporary Animals`. | Passed: `href="/temporary-animals">Temporary Animals</a>` rendered with HTTP `200`. | **Pass** (automated) | `test_test_sighting_quality_check_includes_temporary_animals_nav_link` |

*No screenshots were attached because interactive browser testing was not performed in this run.*

---

## 4. Teammate Manual Browser Testing Checklist

Run against a **temporary copy** of `elephants.db` if you want to avoid modifying shared demo data (or create fresh clearly labelled simulated IDs).

Start server:
```powershell
python app.py
```
Open `http://127.0.0.1:5000`.

- [ ] **1. Ranked Candidates (`SIGHT-001`):**
  - Open **Mock Matching** → confirm `SIMULATED WORKFLOW` banner is visible.
  - Confirm `ELE-TEST-001` / `ELE-TEST-003` show **Matching Blocked** in section 1.
  - Click **Run Simulated Trait Comparison** for `SIGHT-001`.
  - Confirm yellow banner `SIMULATED DEMONSTRATION SCORE — NOT A VALIDATED IDENTIFICATION RESULT.` is visible.
  - Confirm 5 candidates are ranked `DEMO-001` (100.0%) through `DEMO-005` (0.0%), threshold `60.0%`.
  - Confirm **Create Temporary Animal Record** button is **not** shown.
- [ ] **2. Low-Score Result (`CASE-B-SIM-001`):**
  - From **Mock Matching**, click **Run Simulated Trait Comparison** for `CASE-B-SIM-001`.
  - Confirm outcome banner says `POSSIBLE NEW INDIVIDUAL`.
  - Confirm **Create Temporary Animal Record** button **is** shown.
  - Open **Dashboard** (`/`) and confirm no new catalogue entry was created.
- [ ] **3. Independent Reviewer Decisions (UI + JS):**
  - On a fresh comparison results page (e.g., a newly added `Ready to Compare` Case A sighting), pick a candidate.
  - Submit `Confirm` as `Alice` → confirm pill updates to `Pending second reviewer` and submit button disables while `Alice` stays in the input.
  - Refresh the page → confirm `Pending second reviewer` and `Alice — Confirm` persist.
  - Re-type `alice` (lowercase) → confirm client-side duplicate warning blocks submission.
  - Submit `Confirm` as `Bob` → confirm pill updates to `Confirmed`.
  - On a different candidate, submit `Confirm` (`Alice`) then `Reject` (`Bob`) → confirm pill updates to `Not confirmed`.
- [ ] **4. Temporary New-Animal Workflow:**
  - From `CASE-B-SIM-001` results, click **Create Temporary Animal Record**.
  - Try submitting with only 2 photos → confirm browser/server rejects it.
  - Upload 3 valid images with date `2026-12-25` and status `SIMULATED` → confirm redirect to detail page with `Pending confirmation` and yellow `NOT PART OF THE CONFIRMED ELEPHANT CATALOGUE` banner.
  - Visit `/temporary-animals/TEMP-XXX/confirm` → confirm confirmation is blocked and buttons are hidden.
  - Click **Add Second Sighting**, try `2026-12-25` (same day) with 3 photos → confirm rejection.
  - Try `2026-12-24` (earlier day) with 3 photos → confirm rejection.
  - Submit `2026-12-27` (later day) with 3 photos → confirm status becomes `Eligible for Human Confirmation`.
  - Click **Review & Confirm Identity**, enter reviewer name, click **Confirm Temporary Identity**.
  - Confirm status becomes `Confirmed`, and open **Dashboard** (`/`) to verify `TEMP-XXX` does **not** appear in the main catalogue.
- [ ] **5. Quality Gate Rejection:**
  - Add a new test sighting (`POST /add-test-sighting`), rate one check `Limited` (with reason) → verify **Run Simulated Trait Comparison** button does not appear and status shows blocked.
  - Re-review with one check `Poor` (with reason) → verify status becomes `Retake` and matching stays blocked.
- [ ] **6. Capture evidence:** Save screenshots (optional) for your submission folder without fabricating results.

---

## 5. Known Limitations & Resolved Items

### Resolved in Review Follow-Up
- **Candidate-side quality gate on direct decision API:** Added `_get_candidate_quality_gate_state()` in [app.py](file:///e:/ASIP-2026/MileStone2/elephant-catalogue/app.py) and enforced it in `reviewer_decisions_api` so unreviewed, `Limited Evidence`, `Retake`, or downgraded candidates return HTTP `403` on POST (covered by `FR-05`).
- **Sidebar navigation consistency:** Added the **Temporary Animals** link to [templates/test_sighting_quality_check.html](file:///e:/ASIP-2026/MileStone2/elephant-catalogue/templates/test_sighting_quality_check.html) (covered by `UI-01`).

### Remaining Known Limitations
1. **No reviewer authentication:** Reviewer names are manually entered text strings (unverified identities). The UI explicitly notes this limitation.
2. **Existing seeded records in `elephants.db`:** `CASE-B-SIM-001` already contains prior reviewer decisions (`DEMO-001`: Confirmed; `DEMO-002`: Not confirmed), and `TEMP-001` is already `Confirmed` in the separate `temporary_animals` table (not in `elephants`).
3. **Fixed five-candidate demonstration requirement:** `compare_test_sighting` requires all five `DEMONSTRATION_CANDIDATE_IDS` (`DEMO-001`–`DEMO-005`) to have an eligible `Ready to Compare` image on disk; downgrading one candidate without another eligible slot blocks the comparison rather than returning four candidates.
4. **Simulated matching only:** Trait comparison is deterministic (`matching known traits / comparable known traits × 100`, default threshold `60.0%`). It is not a trained ML model or real-world elephant identification.
5. **Development configuration:** `app.py` runs with Flask's built-in development server (`debug=True`) and a development secret key; not intended for production deployment.
6. **Manual browser testing pending:** Automated tests verified backend logic, Flask routes, database constraints, and rendered HTML templates, but visual layout and live client-side JS interactions in a real browser were not executed here.

---

## 6. Files Changed

- **Modified:** [app.py](file:///e:/ASIP-2026/MileStone2/elephant-catalogue/app.py) — added `_get_candidate_quality_gate_state()` and enforced candidate-side `Ready to Compare` validation in `reviewer_decisions_api` (`GET` metadata + `POST` HTTP `403` block).
- **Modified:** [templates/test_sighting_quality_check.html](file:///e:/ASIP-2026/MileStone2/elephant-catalogue/templates/test_sighting_quality_check.html) — added **Temporary Animals** sidebar navigation link.
- **Modified:** [tests/test_reviewer_decisions.py](file:///e:/ASIP-2026/MileStone2/elephant-catalogue/tests/test_reviewer_decisions.py) — marked `CAND-001` as `Ready to Compare` in `test_backend_api_records_blocks_duplicate_and_returns_status` to match the enforced candidate quality gate.
- **Added / Updated:** [tests/test_end_to_end_task4.py](file:///e:/ASIP-2026/MileStone2/elephant-catalogue/tests/test_end_to_end_task4.py) — E2E integration tests plus regression tests for the candidate-side quality gate (`FR-05`) and **Temporary Animals** nav link (`UI-01`).
- **Added / Updated:** [TASK4_END_TO_END_TEST_CHECKLIST.md](file:///e:/ASIP-2026/MileStone2/elephant-catalogue/TASK4_END_TO_END_TEST_CHECKLIST.md) — test note, updated counts (37 passed, 0 failed), and teammate manual browser checklist.
- **Unchanged:** `database.py`, `static/*`, `elephants.db` (SHA-256 unchanged), `tests/test_simulated_matching.py`, `tests/test_temporary_animals.py`, and all other templates.
