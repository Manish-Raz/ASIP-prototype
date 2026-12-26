from datetime import date, datetime, timezone
import re
import sqlite3

DATABASE = "elephants.db"

VALID_REVIEWER_DECISIONS = ("Confirm", "Reject", "Can't decide")
VALID_TEMP_DATA_STATUSES = ("SIMULATED", "AUTHORIZED")
VALID_TEMP_CONFIRMATION_STATUSES = (
    "Pending confirmation",
    "Eligible for Human Confirmation",
    "Confirmed",
    "Rejected"
)
TEMP_CODE_PATTERN = re.compile(r"^TEMP-(\d+)$")


def get_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def add_column_if_missing(conn, table, column, definition):
    """Add a column only when it does not already exist."""
    columns = {
        row["name"]
        for row in conn.execute(
            f"PRAGMA table_info({table})"
        ).fetchall()
    }

    if column not in columns:
        conn.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
        )


def init_db():
    conn = get_connection()

    try:
        # Existing elephant catalogue. Do not delete existing records.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS elephants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                elephant_id TEXT UNIQUE NOT NULL,
                data_status TEXT NOT NULL,
                left_image TEXT,
                right_image TEXT,
                front_image TEXT,
                ear_attribute TEXT,
                scar_attribute TEXT,
                tail_attribute TEXT,
                tusk_attribute TEXT,
                sighting_date TEXT
            )
        """)

        # Quality review history for catalogue elephant images.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS image_quality_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                elephant_id TEXT NOT NULL,
                image_slot TEXT NOT NULL,
                image_filename TEXT NOT NULL,

                sharpness_score REAL,
                sharpness_result TEXT NOT NULL DEFAULT 'Good',

                angle_rating TEXT NOT NULL DEFAULT 'Good',

                brightness_score REAL,
                contrast_score REAL,
                lighting_result TEXT NOT NULL DEFAULT 'Good',

                occlusion_rating TEXT NOT NULL DEFAULT 'Good',

                sharpness_reason TEXT,
                angle_reason TEXT,
                lighting_reason TEXT,
                occlusion_reason TEXT,

                reviewer TEXT,
                review_date TEXT,

                final_status TEXT NOT NULL,
                matching_allowed INTEGER NOT NULL DEFAULT 0,
                reason TEXT,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (elephant_id)
                    REFERENCES elephants(elephant_id),

                CHECK (
                    final_status IN (
                        'Ready to Compare',
                        'Limited Evidence',
                        'Retake'
                    )
                )
            )
        """)

        # Safe migrations for databases created by earlier versions.
        quality_columns = {
            "sharpness_score": "REAL",
            "sharpness_result": "TEXT NOT NULL DEFAULT 'Good'",
            "angle_rating": "TEXT NOT NULL DEFAULT 'Good'",
            "brightness_score": "REAL",
            "contrast_score": "REAL",
            "lighting_result": "TEXT NOT NULL DEFAULT 'Good'",
            "occlusion_rating": "TEXT NOT NULL DEFAULT 'Good'",
            "sharpness_reason": "TEXT",
            "angle_reason": "TEXT",
            "lighting_reason": "TEXT",
            "occlusion_reason": "TEXT",
            "reviewer": "TEXT",
            "review_date": "TEXT",
            "matching_allowed": "INTEGER NOT NULL DEFAULT 0",
            "reason": "TEXT",
            "created_at": "TEXT"
        }

        for column, definition in quality_columns.items():
            add_column_if_missing(
                conn,
                "image_quality_checks",
                column,
                definition
            )

        # Separate test results for simulated image examples.
        # These are NOT elephant catalogue records.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS simulated_image_tests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                test_id TEXT NOT NULL,
                image_filename TEXT NOT NULL,

                sharpness_rating TEXT NOT NULL,
                angle_rating TEXT NOT NULL,
                lighting_rating TEXT NOT NULL,
                occlusion_rating TEXT NOT NULL,

                sharpness_reason TEXT,
                angle_reason TEXT,
                lighting_reason TEXT,
                occlusion_reason TEXT,

                reviewer TEXT NOT NULL,
                review_date TEXT NOT NULL,

                final_status TEXT NOT NULL,
                matching_allowed INTEGER NOT NULL DEFAULT 0,
                reason TEXT,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                CHECK (
                    final_status IN (
                        'Ready to Compare',
                        'Limited Evidence',
                        'Retake'
                    )
                )
            )
        """)

        # Simulated test sightings, stored separately from the catalogue.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS test_sightings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sighting_id TEXT UNIQUE NOT NULL,
                image_filename TEXT NOT NULL,
                ear_attribute TEXT DEFAULT 'Unknown',
                scar_attribute TEXT DEFAULT 'Unknown',
                tail_attribute TEXT DEFAULT 'Unknown',
                tusk_attribute TEXT DEFAULT 'Unknown',
                sighting_date TEXT NOT NULL,
                data_status TEXT NOT NULL DEFAULT 'Simulated',
                case_label TEXT NOT NULL DEFAULT 'Unassigned simulated sighting',
                matching_scenario TEXT NOT NULL DEFAULT 'Not assigned',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # These fields label the two Task 4 demonstration cases.  They do not
        # assert an animal identity and keep test sightings separate from the
        # main catalogue.
        add_column_if_missing(
            conn,
            "test_sightings",
            "case_label",
            "TEXT NOT NULL DEFAULT 'Unassigned simulated sighting'"
        )
        add_column_if_missing(
            conn,
            "test_sightings",
            "matching_scenario",
            "TEXT NOT NULL DEFAULT 'Not assigned'"
        )

        # Quality review history for simulated test sightings.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS test_sighting_quality_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sighting_id TEXT NOT NULL,
                image_filename TEXT NOT NULL,

                sharpness_rating TEXT NOT NULL,
                angle_rating TEXT NOT NULL,
                lighting_rating TEXT NOT NULL,
                occlusion_rating TEXT NOT NULL,

                sharpness_reason TEXT,
                angle_reason TEXT,
                lighting_reason TEXT,
                occlusion_reason TEXT,

                reviewer TEXT NOT NULL,
                review_date TEXT NOT NULL,

                final_status TEXT NOT NULL,
                matching_allowed INTEGER NOT NULL DEFAULT 0,
                reason TEXT,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (sighting_id)
                    REFERENCES test_sightings(sighting_id),

                CHECK (
                    final_status IN (
                        'Ready to Compare',
                        'Limited Evidence',
                        'Retake'
                    )
                )
            )
        """)

        # Independent reviewer decisions for test-sighting / candidate pairs.
        # NOTE: Reviewer authentication does not exist in this app yet; the
        # reviewer column stores a manually entered name for Phase 1 backend
        # testing and is NOT a verified identity.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reviewer_decisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sighting_id TEXT NOT NULL,
                candidate_elephant_id TEXT NOT NULL,
                reviewer TEXT NOT NULL COLLATE NOCASE,
                decision TEXT NOT NULL,
                comment TEXT,
                submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (sighting_id)
                    REFERENCES test_sightings(sighting_id),
                FOREIGN KEY (candidate_elephant_id)
                    REFERENCES elephants(elephant_id),

                UNIQUE (sighting_id, candidate_elephant_id, reviewer),

                CHECK (
                    decision IN (
                        'Confirm',
                        'Reject',
                        'Can''t decide'
                    )
                )
            )
        """)

        # Temporary new-animal records (separate from the confirmed catalogue).
        # Creating or confirming a temporary animal NEVER automatically inserts
        # a row into the confirmed elephants table.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS temporary_animals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                temporary_code TEXT UNIQUE NOT NULL,
                source_sighting_id TEXT NOT NULL,
                first_sighting_date TEXT NOT NULL,
                photo_1 TEXT NOT NULL,
                photo_2 TEXT NOT NULL,
                photo_3 TEXT NOT NULL,
                data_status TEXT NOT NULL DEFAULT 'SIMULATED',
                confirmation_status TEXT NOT NULL DEFAULT 'Pending confirmation',
                confirmation_note TEXT,
                confirmed_by TEXT,
                confirmed_at TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (source_sighting_id)
                    REFERENCES test_sightings(sighting_id),

                CHECK (data_status IN ('SIMULATED', 'AUTHORIZED')),
                CHECK (
                    confirmation_status IN (
                        'Pending confirmation',
                        'Eligible for Human Confirmation',
                        'Confirmed',
                        'Rejected'
                    )
                )
            )
        """)

        # Linked subsequent sightings for temporary animals (date-only check
        # enforces a strictly later calendar day than first_sighting_date).
        conn.execute("""
            CREATE TABLE IF NOT EXISTS temporary_animal_sightings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                temporary_code TEXT NOT NULL,
                sighting_date TEXT NOT NULL,
                photo_1 TEXT NOT NULL,
                photo_2 TEXT NOT NULL,
                photo_3 TEXT NOT NULL,
                data_status TEXT NOT NULL DEFAULT 'SIMULATED',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (temporary_code)
                    REFERENCES temporary_animals(temporary_code),

                CHECK (data_status IN ('SIMULATED', 'AUTHORIZED'))
            )
        """)

        conn.commit()

    finally:
        conn.close()


def add_elephant(data):
    conn = get_connection()

    try:
        conn.execute("""
            INSERT INTO elephants (
                elephant_id,
                data_status,
                left_image,
                right_image,
                front_image,
                ear_attribute,
                scar_attribute,
                tail_attribute,
                tusk_attribute,
                sighting_date
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["elephant_id"],
            data["data_status"],
            data["left_image"],
            data["right_image"],
            data["front_image"],
            data["ear_attribute"],
            data["scar_attribute"],
            data["tail_attribute"],
            data["tusk_attribute"],
            data["sighting_date"]
        ))

        conn.commit()

    finally:
        conn.close()


def get_all_elephants():
    conn = get_connection()

    try:
        return conn.execute(
            "SELECT * FROM elephants ORDER BY id DESC"
        ).fetchall()

    finally:
        conn.close()


def delete_elephant(elephant_id):
    """Delete one catalogue record and its dependent quality reviews."""
    conn = get_connection()

    try:
        elephant = conn.execute("""
            SELECT left_image, right_image, front_image
            FROM elephants
            WHERE elephant_id = ?
        """, (elephant_id,)).fetchone()

        if not elephant:
            return None

        conn.execute(
            "DELETE FROM image_quality_checks WHERE elephant_id = ?",
            (elephant_id,)
        )
        conn.execute(
            "DELETE FROM elephants WHERE elephant_id = ?",
            (elephant_id,)
        )
        conn.commit()

        return [
            elephant["left_image"],
            elephant["right_image"],
            elephant["front_image"]
        ]

    finally:
        conn.close()


def save_image_quality(data):
    """Save one catalogue image review without replacing earlier history."""
    conn = get_connection()

    try:
        conn.execute("""
            INSERT INTO image_quality_checks (
                elephant_id,
                image_slot,
                image_filename,
                sharpness_score,
                sharpness_result,
                angle_rating,
                brightness_score,
                contrast_score,
                lighting_result,
                occlusion_rating,
                sharpness_reason,
                angle_reason,
                lighting_reason,
                occlusion_reason,
                reviewer,
                review_date,
                final_status,
                matching_allowed,
                reason
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
        """, (
            data["elephant_id"],
            data["image_slot"],
            data["image_filename"],
            data.get("sharpness_score"),
            data["sharpness_result"],
            data["angle_rating"],
            data.get("brightness_score"),
            data.get("contrast_score"),
            data["lighting_result"],
            data["occlusion_rating"],
            data.get("sharpness_reason"),
            data.get("angle_reason"),
            data.get("lighting_reason"),
            data.get("occlusion_reason"),
            data["reviewer"],
            data["review_date"],
            data["final_status"],
            data["matching_allowed"],
            data["reason"]
        ))

        conn.commit()

    finally:
        conn.close()


def get_quality_checks(elephant_id):
    conn = get_connection()

    try:
        return conn.execute("""
            SELECT *
            FROM image_quality_checks
            WHERE elephant_id = ?
            ORDER BY id DESC
        """, (elephant_id,)).fetchall()

    finally:
        conn.close()


def get_matching_queue():
    """Return only the latest quality review for each catalogue image."""
    conn = get_connection()

    try:
        return conn.execute("""
            SELECT q.*, e.data_status
            FROM image_quality_checks q
            JOIN elephants e
                ON e.elephant_id = q.elephant_id
            WHERE q.id = (
                SELECT MAX(latest.id)
                FROM image_quality_checks latest
                WHERE latest.elephant_id = q.elephant_id
                  AND latest.image_slot = q.image_slot
            )
            ORDER BY q.id DESC
        """).fetchall()

    finally:
        conn.close()


def get_eligible_catalogue_candidates():
    """Return one currently eligible reference image for each catalogue record.

    A reference image is eligible only when its *latest* review for that image
    slot is ``Ready to Compare``.  Selecting one image per elephant prevents
    a record with several reviewed views from appearing more than once in the
    simulated candidate ranking.
    """
    conn = get_connection()

    try:
        return conn.execute("""
            SELECT
                e.*,
                q.id AS quality_check_id,
                q.image_slot AS reference_image_slot,
                q.image_filename AS reference_image_filename
            FROM elephants e
            JOIN image_quality_checks q
                ON q.id = (
                    SELECT latest.id
                    FROM image_quality_checks latest
                    WHERE latest.elephant_id = e.elephant_id
                      AND latest.final_status = 'Ready to Compare'
                      AND latest.matching_allowed = 1
                      AND latest.id = (
                          SELECT MAX(slot_latest.id)
                          FROM image_quality_checks slot_latest
                          WHERE slot_latest.elephant_id = latest.elephant_id
                            AND slot_latest.image_slot = latest.image_slot
                      )
                    ORDER BY latest.id DESC
                    LIMIT 1
                )
            ORDER BY e.elephant_id
        """).fetchall()

    finally:
        conn.close()


def get_quality_check_by_id(check_id):
    """Retrieve one catalogue image quality review by its ID."""
    conn = get_connection()

    try:
        return conn.execute("""
            SELECT *
            FROM image_quality_checks
            WHERE id = ?
        """, (check_id,)).fetchone()

    finally:
        conn.close()


def can_enter_matching(check_id):
    """Allow only the latest Ready to Compare review for a catalogue image."""
    conn = get_connection()

    try:
        result = conn.execute("""
            SELECT q.matching_allowed, q.final_status
            FROM image_quality_checks q
            WHERE q.id = ?
              AND q.id = (
                  SELECT MAX(latest.id)
                  FROM image_quality_checks latest
                  WHERE latest.elephant_id = q.elephant_id
                    AND latest.image_slot = q.image_slot
              )
        """, (check_id,)).fetchone()

        return bool(
            result
            and result["matching_allowed"] == 1
            and result["final_status"] == "Ready to Compare"
        )

    finally:
        conn.close()


def save_simulated_test(data):
    """Save a quality review for a simulated image test."""
    conn = get_connection()

    try:
        conn.execute("""
            INSERT INTO simulated_image_tests (
                test_id,
                image_filename,
                sharpness_rating,
                angle_rating,
                lighting_rating,
                occlusion_rating,
                sharpness_reason,
                angle_reason,
                lighting_reason,
                occlusion_reason,
                reviewer,
                review_date,
                final_status,
                matching_allowed,
                reason
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["test_id"],
            data["image_filename"],
            data["sharpness_rating"],
            data["angle_rating"],
            data["lighting_rating"],
            data["occlusion_rating"],
            data.get("sharpness_reason"),
            data.get("angle_reason"),
            data.get("lighting_reason"),
            data.get("occlusion_reason"),
            data["reviewer"],
            data["review_date"],
            data["final_status"],
            data["matching_allowed"],
            data["reason"]
        ))

        conn.commit()

    finally:
        conn.close()


def get_simulated_test_results():
    """Get all saved simulated image-test reviews."""
    conn = get_connection()

    try:
        return conn.execute("""
            SELECT *
            FROM simulated_image_tests
            ORDER BY id DESC
        """).fetchall()

    finally:
        conn.close()


def can_simulated_test_enter_matching(test_id):
    """Allow only the latest Ready to Compare simulated image test."""
    conn = get_connection()

    try:
        result = conn.execute("""
            SELECT final_status, matching_allowed
            FROM simulated_image_tests
            WHERE test_id = ?
            ORDER BY id DESC
            LIMIT 1
        """, (test_id,)).fetchone()

        return bool(
            result
            and result["final_status"] == "Ready to Compare"
            and result["matching_allowed"] == 1
        )

    finally:
        conn.close()


def get_elephant_by_id(elephant_id):
    conn = get_connection()

    try:
        return conn.execute(
            "SELECT * FROM elephants WHERE elephant_id = ?",
            (elephant_id,)
        ).fetchone()

    finally:
        conn.close()


def update_elephant_traits(elephant_id, data):
    conn = get_connection()

    try:
        conn.execute("""
            UPDATE elephants
            SET ear_attribute = ?,
                scar_attribute = ?,
                tail_attribute = ?,
                tusk_attribute = ?
            WHERE elephant_id = ?
        """, (
            data["ear_attribute"],
            data["scar_attribute"],
            data["tail_attribute"],
            data["tusk_attribute"],
            elephant_id
        ))

        conn.commit()

    finally:
        conn.close()


def add_test_sighting(data):
    conn = get_connection()

    try:
        conn.execute("""
            INSERT INTO test_sightings (
                sighting_id,
                image_filename,
                ear_attribute,
                scar_attribute,
                tail_attribute,
                tusk_attribute,
                sighting_date,
                data_status,
                case_label,
                matching_scenario
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["sighting_id"],
            data["image_filename"],
            data["ear_attribute"],
            data["scar_attribute"],
            data["tail_attribute"],
            data["tusk_attribute"],
            data["sighting_date"],
            "Simulated",
            data["case_label"],
            data["matching_scenario"]
        ))

        conn.commit()
        return True

    except sqlite3.IntegrityError:
        return False

    finally:
        conn.close()


def get_all_test_sightings():
    conn = get_connection()

    try:
        return conn.execute("""
            SELECT * FROM test_sightings
            ORDER BY created_at DESC
        """).fetchall()

    finally:
        conn.close()


def get_test_sightings_with_latest_quality():
    """Return every test sighting with its latest review, when one exists."""
    conn = get_connection()

    try:
        return conn.execute("""
            SELECT
                s.*,
                q.id AS latest_review_id,
                q.final_status AS quality_status,
                q.matching_allowed AS quality_matching_allowed,
                q.reason AS quality_reason,
                q.reviewer AS quality_reviewer,
                q.review_date AS quality_review_date
            FROM test_sightings s
            LEFT JOIN test_sighting_quality_checks q
                ON q.id = (
                    SELECT MAX(latest.id)
                    FROM test_sighting_quality_checks latest
                    WHERE latest.sighting_id = s.sighting_id
                )
            ORDER BY s.created_at DESC, s.id DESC
        """).fetchall()

    finally:
        conn.close()


def save_test_sighting_quality(data):
    """Save one quality review for a simulated test sighting."""
    conn = get_connection()

    try:
        conn.execute("""
            INSERT INTO test_sighting_quality_checks (
                sighting_id,
                image_filename,
                sharpness_rating,
                angle_rating,
                lighting_rating,
                occlusion_rating,
                sharpness_reason,
                angle_reason,
                lighting_reason,
                occlusion_reason,
                reviewer,
                review_date,
                final_status,
                matching_allowed,
                reason
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["sighting_id"],
            data["image_filename"],
            data["sharpness_rating"],
            data["angle_rating"],
            data["lighting_rating"],
            data["occlusion_rating"],
            data.get("sharpness_reason"),
            data.get("angle_reason"),
            data.get("lighting_reason"),
            data.get("occlusion_reason"),
            data["reviewer"],
            data["review_date"],
            data["final_status"],
            data["matching_allowed"],
            data["reason"]
        ))

        conn.commit()

    finally:
        conn.close()


def get_test_sighting_quality_checks(sighting_id):
    """Return the quality-review history for one test sighting."""
    conn = get_connection()

    try:
        return conn.execute("""
            SELECT *
            FROM test_sighting_quality_checks
            WHERE sighting_id = ?
            ORDER BY id DESC
        """, (sighting_id,)).fetchall()

    finally:
        conn.close()


def get_test_sighting_quality_queue():
    """Return the latest quality review for each test sighting."""
    conn = get_connection()

    try:
        return conn.execute("""
            SELECT q.*, s.data_status, s.sighting_date
            FROM test_sighting_quality_checks q
            JOIN test_sightings s
                ON s.sighting_id = q.sighting_id
            WHERE q.id = (
                SELECT MAX(latest.id)
                FROM test_sighting_quality_checks latest
                WHERE latest.sighting_id = q.sighting_id
            )
            ORDER BY q.id DESC
        """).fetchall()

    finally:
        conn.close()


def can_test_sighting_enter_matching(sighting_id):
    """Allow only the latest Ready to Compare review for a test sighting."""
    conn = get_connection()

    try:
        result = conn.execute("""
            SELECT final_status, matching_allowed
            FROM test_sighting_quality_checks
            WHERE sighting_id = ?
            ORDER BY id DESC
            LIMIT 1
        """, (sighting_id,)).fetchone()

        return bool(
            result
            and result["final_status"] == "Ready to Compare"
            and result["matching_allowed"] == 1
        )

    finally:
        conn.close()

def get_test_sighting_by_id(sighting_id):
    conn = get_connection()
    try:
        return conn.execute("""
            SELECT *
            FROM test_sightings
            WHERE sighting_id = ?
        """, (sighting_id,)).fetchone()
    finally:
        conn.close()


# --------------------------------------------------
# INDEPENDENT REVIEWER DECISIONS (TASK 4 - PHASE 1)
# --------------------------------------------------
# NOTE: No reviewer login/authentication exists in this application yet.
# Reviewer names supplied to these functions are manually entered strings
# for backend testing and are NOT verified identities.

def _normalise_reviewer_name(reviewer):
    return " ".join(str(reviewer or "").strip().split())


def save_reviewer_decision(
    sighting_id,
    candidate_elephant_id,
    reviewer,
    decision,
    comment=None
):
    """Save one independent reviewer decision for a sighting-candidate pair.

    Raises:
        ValueError: If required fields are missing or decision is invalid.
        LookupError: If the sighting or candidate elephant does not exist.
        sqlite3.IntegrityError: If the same reviewer already submitted a
            decision for this sighting and candidate pair (case-insensitive).
    """
    sighting_id = str(sighting_id or "").strip()
    candidate_elephant_id = str(candidate_elephant_id or "").strip()
    reviewer = _normalise_reviewer_name(reviewer)
    decision = str(decision or "").strip()
    comment_value = str(comment).strip() if comment is not None else ""
    comment_value = comment_value or None

    if not sighting_id:
        raise ValueError("Test sighting ID is required.")
    if not candidate_elephant_id:
        raise ValueError("Candidate elephant ID is required.")
    if not reviewer:
        raise ValueError("Reviewer identity is required.")
    if decision not in VALID_REVIEWER_DECISIONS:
        allowed = ", ".join(VALID_REVIEWER_DECISIONS)
        raise ValueError(
            f"Invalid decision '{decision}'. Allowed values: {allowed}."
        )

    conn = get_connection()
    try:
        sighting_exists = conn.execute(
            "SELECT 1 FROM test_sightings WHERE sighting_id = ?",
            (sighting_id,)
        ).fetchone()
        if not sighting_exists:
            raise LookupError(f"Test sighting '{sighting_id}' not found.")

        candidate_exists = conn.execute(
            "SELECT 1 FROM elephants WHERE elephant_id = ?",
            (candidate_elephant_id,)
        ).fetchone()
        if not candidate_exists:
            raise LookupError(
                f"Candidate elephant '{candidate_elephant_id}' not found."
            )

        try:
            cursor = conn.execute("""
                INSERT INTO reviewer_decisions (
                    sighting_id,
                    candidate_elephant_id,
                    reviewer,
                    decision,
                    comment
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                sighting_id,
                candidate_elephant_id,
                reviewer,
                decision,
                comment_value
            ))
            conn.commit()
        except sqlite3.IntegrityError as error:
            if "UNIQUE" in str(error).upper():
                raise sqlite3.IntegrityError(
                    f"Reviewer '{reviewer}' has already submitted a decision "
                    f"for sighting '{sighting_id}' and candidate "
                    f"'{candidate_elephant_id}'."
                ) from error
            raise

        return conn.execute("""
            SELECT *
            FROM reviewer_decisions
            WHERE id = ?
        """, (cursor.lastrowid,)).fetchone()
    finally:
        conn.close()


def has_reviewer_decided(sighting_id, candidate_elephant_id, reviewer):
    """Return True if the reviewer already decided for this pair."""
    sighting_id = str(sighting_id or "").strip()
    candidate_elephant_id = str(candidate_elephant_id or "").strip()
    reviewer = _normalise_reviewer_name(reviewer)

    if not (sighting_id and candidate_elephant_id and reviewer):
        return False

    conn = get_connection()
    try:
        row = conn.execute("""
            SELECT 1
            FROM reviewer_decisions
            WHERE sighting_id = ?
              AND candidate_elephant_id = ?
              AND reviewer = ?
        """, (sighting_id, candidate_elephant_id, reviewer)).fetchone()
        return row is not None
    finally:
        conn.close()


def get_reviewer_decisions(sighting_id, candidate_elephant_id):
    """Return all recorded decisions for one sighting-candidate pair.

    Ordered chronologically (id ASC) so the first and second reviewer
    entries remain preserved in submission order.
    """
    sighting_id = str(sighting_id or "").strip()
    candidate_elephant_id = str(candidate_elephant_id or "").strip()

    conn = get_connection()
    try:
        return conn.execute("""
            SELECT *
            FROM reviewer_decisions
            WHERE sighting_id = ?
              AND candidate_elephant_id = ?
            ORDER BY id ASC
        """, (sighting_id, candidate_elephant_id)).fetchall()
    finally:
        conn.close()


def calculate_decision_status(decisions):
    """Calculate overall status from independent reviewer decisions.

    Rules:
    - Confirm + Confirm          -> Confirmed
    - One Confirm only           -> Pending second reviewer
    - Confirm + Reject           -> Not confirmed
    - Reject + Reject            -> Not confirmed
    - Confirm + Can't decide     -> Inconclusive
    - Can't decide + Can't decide -> Inconclusive
    - Reject + Can't decide      -> Not confirmed

    Additional safeguards:
    - 0 decisions                -> Pending review
    - 1 distinct reviewer only   -> Pending second reviewer
    - Duplicate reviewer entries are counted once so a single reviewer can
      never produce Confirmed status.
    """
    if not decisions:
        return "Pending review"

    by_reviewer = {}
    for item in decisions:
        reviewer = _normalise_reviewer_name(item["reviewer"]).casefold()
        decision = str(item["decision"] or "").strip()

        if not reviewer:
            raise ValueError("Reviewer identity is required for each decision.")
        if decision not in VALID_REVIEWER_DECISIONS:
            allowed = ", ".join(VALID_REVIEWER_DECISIONS)
            raise ValueError(
                f"Invalid decision '{decision}'. Allowed values: {allowed}."
            )

        # Preserve the first recorded decision per distinct reviewer.
        if reviewer not in by_reviewer:
            by_reviewer[reviewer] = decision

    unique_decisions = list(by_reviewer.values())

    if len(unique_decisions) == 1:
        return "Pending second reviewer"

    if "Reject" in unique_decisions:
        return "Not confirmed"

    if all(choice == "Confirm" for choice in unique_decisions):
        return "Confirmed"

    return "Inconclusive"


def get_reviewer_decision_summary(sighting_id, candidate_elephant_id):
    """Return decision history and overall status for a sighting-candidate pair."""
    sighting_id = str(sighting_id or "").strip()
    candidate_elephant_id = str(candidate_elephant_id or "").strip()
    decisions = get_reviewer_decisions(sighting_id, candidate_elephant_id)
    status = calculate_decision_status(decisions)

    distinct_reviewers = {
        _normalise_reviewer_name(row["reviewer"]).casefold()
        for row in decisions
    }

    return {
        "sighting_id": sighting_id,
        "candidate_elephant_id": candidate_elephant_id,
        "status": status,
        "decision_count": len(distinct_reviewers),
        "decisions": decisions
    }


# --------------------------------------------------
# TEMPORARY NEW-ANIMAL FLOW (TASK 4 - PHASE 1 BACKEND)
# --------------------------------------------------
# Temporary records remain completely separate from the confirmed elephants
# catalogue. Neither creation nor confirmation inserts into `elephants`.

def _parse_iso_date(value, field_name="Date"):
    """Parse a strict YYYY-MM-DD calendar date (rejects timestamps)."""
    raw = str(value or "").strip()
    if not raw or len(raw) != 10:
        raise ValueError(
            f"{field_name} must use YYYY-MM-DD calendar date format."
        )
    try:
        return date.fromisoformat(raw)
    except ValueError as error:
        raise ValueError(
            f"{field_name} '{raw}' is not a valid calendar date (use YYYY-MM-DD)."
        ) from error


def _validate_three_photos(photos, label="temporary record"):
    """Require exactly three non-empty photo filenames."""
    if not isinstance(photos, (list, tuple)):
        raise ValueError(f"Exactly three photographs are required for {label}.")
    cleaned = [str(item or "").strip() for item in photos]
    if len(cleaned) != 3 or any(not name for name in cleaned):
        raise ValueError(
            f"Three photographs are required for {label} "
            "(photo_1, photo_2, and photo_3 must all be supplied)."
        )
    return cleaned


def _validate_temp_data_status(data_status):
    normalised = str(data_status or "SIMULATED").strip().upper()
    if normalised not in VALID_TEMP_DATA_STATUSES:
        allowed = ", ".join(VALID_TEMP_DATA_STATUSES)
        raise ValueError(
            f"Invalid data status '{normalised}'. Allowed values: {allowed}."
        )
    return normalised


def generate_next_temporary_code(conn=None):
    """Generate the next unique TEMP-NNN code using numeric suffix order."""
    owns_conn = conn is None
    if owns_conn:
        conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT temporary_code FROM temporary_animals"
        ).fetchall()
        max_num = 0
        for row in rows:
            match = TEMP_CODE_PATTERN.match(row["temporary_code"] or "")
            if match:
                num = int(match.group(1))
                if num > max_num:
                    max_num = num
        return f"TEMP-{max_num + 1:03d}"
    finally:
        if owns_conn:
            conn.close()


def create_temporary_animal(
    source_sighting_id,
    first_sighting_date,
    photos,
    data_status="SIMULATED",
    temporary_code=None
):
    """Create a temporary animal record without inserting into `elephants`.

    Raises:
        ValueError: Invalid date, fewer than three photos, or invalid status.
        LookupError: Referenced source_sighting_id does not exist.
        sqlite3.IntegrityError: Duplicate temporary_code.
    """
    source_sighting_id = str(source_sighting_id or "").strip()
    if not source_sighting_id:
        raise ValueError("Source test sighting ID is required.")

    parsed_date = _parse_iso_date(first_sighting_date, "First sighting date")
    photo_1, photo_2, photo_3 = _validate_three_photos(
        photos,
        label="a temporary animal record"
    )
    status_value = _validate_temp_data_status(data_status)

    conn = get_connection()
    try:
        sighting_exists = conn.execute(
            "SELECT 1 FROM test_sightings WHERE sighting_id = ?",
            (source_sighting_id,)
        ).fetchone()
        if not sighting_exists:
            raise LookupError(
                f"Test sighting '{source_sighting_id}' not found."
            )

        code = (
            str(temporary_code).strip().upper()
            if temporary_code is not None and str(temporary_code).strip()
            else generate_next_temporary_code(conn)
        )

        cursor = conn.execute("""
            INSERT INTO temporary_animals (
                temporary_code,
                source_sighting_id,
                first_sighting_date,
                photo_1,
                photo_2,
                photo_3,
                data_status,
                confirmation_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Pending confirmation')
        """, (
            code,
            source_sighting_id,
            parsed_date.isoformat(),
            photo_1,
            photo_2,
            photo_3,
            status_value
        ))
        conn.commit()

        return conn.execute("""
            SELECT *
            FROM temporary_animals
            WHERE id = ?
        """, (cursor.lastrowid,)).fetchone()
    finally:
        conn.close()


def get_temporary_animal_by_code(temporary_code):
    """Retrieve one temporary animal record by its unique temporary code."""
    code = str(temporary_code or "").strip().upper()
    if not code:
        return None
    conn = get_connection()
    try:
        return conn.execute("""
            SELECT *
            FROM temporary_animals
            WHERE temporary_code = ?
        """, (code,)).fetchone()
    finally:
        conn.close()


def get_all_temporary_animals():
    """Return all temporary animal records (newest first)."""
    conn = get_connection()
    try:
        return conn.execute("""
            SELECT *
            FROM temporary_animals
            ORDER BY id DESC
        """).fetchall()
    finally:
        conn.close()


def get_temporary_animal_sightings(temporary_code):
    """Return all linked follow-up sightings ordered chronologically."""
    code = str(temporary_code or "").strip().upper()
    conn = get_connection()
    try:
        return conn.execute("""
            SELECT *
            FROM temporary_animal_sightings
            WHERE temporary_code = ?
            ORDER BY sighting_date ASC, id ASC
        """, (code,)).fetchall()
    finally:
        conn.close()


def add_temporary_animal_sighting(
    temporary_code,
    sighting_date,
    photos,
    data_status="SIMULATED"
):
    """Add a follow-up sighting linked to a temporary animal.

    Enforces strict date-only calendar comparison: the second sighting date
    must be on a strictly later calendar day than first_sighting_date.
    Same-day and earlier dates are rejected with ValueError.

    On success, moves a 'Pending confirmation' record to
    'Eligible for Human Confirmation' without automatically confirming it
    and without inserting into the confirmed `elephants` catalogue.
    """
    code = str(temporary_code or "").strip().upper()
    if not code:
        raise ValueError("Temporary code is required.")

    parsed_second_date = _parse_iso_date(sighting_date, "Second sighting date")
    photo_1, photo_2, photo_3 = _validate_three_photos(
        photos,
        label="a second sighting"
    )
    status_value = _validate_temp_data_status(data_status)

    conn = get_connection()
    try:
        temp_animal = conn.execute("""
            SELECT *
            FROM temporary_animals
            WHERE temporary_code = ?
        """, (code,)).fetchone()
        if not temp_animal:
            raise LookupError(f"Temporary animal '{code}' not found.")

        first_date = _parse_iso_date(
            temp_animal["first_sighting_date"],
            "First sighting date"
        )

        if parsed_second_date == first_date:
            raise ValueError(
                f"Rejected: second sighting date ({parsed_second_date.isoformat()}) "
                f"is the same calendar day as the first sighting "
                f"({first_date.isoformat()}). A later calendar day is required."
            )
        if parsed_second_date < first_date:
            raise ValueError(
                f"Rejected: second sighting date ({parsed_second_date.isoformat()}) "
                f"is earlier than the first sighting ({first_date.isoformat()}). "
                "A later calendar day is required."
            )

        cursor = conn.execute("""
            INSERT INTO temporary_animal_sightings (
                temporary_code,
                sighting_date,
                photo_1,
                photo_2,
                photo_3,
                data_status
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            code,
            parsed_second_date.isoformat(),
            photo_1,
            photo_2,
            photo_3,
            status_value
        ))

        if temp_animal["confirmation_status"] == "Pending confirmation":
            conn.execute("""
                UPDATE temporary_animals
                SET confirmation_status = 'Eligible for Human Confirmation'
                WHERE temporary_code = ?
            """, (code,))

        conn.commit()

        return conn.execute("""
            SELECT *
            FROM temporary_animal_sightings
            WHERE id = ?
        """, (cursor.lastrowid,)).fetchone()
    finally:
        conn.close()


def record_temporary_animal_confirmation(
    temporary_code,
    decision,
    reviewer=None,
    note=None
):
    """Explicitly confirm or reject a temporary animal after a valid 2nd sighting.

    Neither Confirm nor Reject inserts a row into the confirmed `elephants`
    catalogue. Rejected records and sighting history are retained.
    """
    code = str(temporary_code or "").strip().upper()
    action = str(decision or "").strip()
    reviewer_value = _normalise_reviewer_name(reviewer) or None
    note_value = str(note or "").strip() or None

    if action not in ("Confirm", "Reject"):
        raise ValueError(
            "Invalid confirmation decision. Allowed values: Confirm, Reject."
        )

    conn = get_connection()
    try:
        temp_animal = conn.execute("""
            SELECT *
            FROM temporary_animals
            WHERE temporary_code = ?
        """, (code,)).fetchone()
        if not temp_animal:
            raise LookupError(f"Temporary animal '{code}' not found.")

        sighting_count = conn.execute("""
            SELECT COUNT(*) AS cnt
            FROM temporary_animal_sightings
            WHERE temporary_code = ?
        """, (code,)).fetchone()["cnt"]

        if sighting_count < 1:
            raise ValueError(
                "A valid second sighting on a later calendar day is required "
                "before human confirmation or rejection."
            )

        if temp_animal["confirmation_status"] != "Eligible for Human Confirmation":
            raise ValueError(
                f"Temporary animal '{code}' is currently "
                f"'{temp_animal['confirmation_status']}' and is not awaiting "
                "human confirmation."
            )

        new_status = "Confirmed" if action == "Confirm" else "Rejected"
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        conn.execute("""
            UPDATE temporary_animals
            SET confirmation_status = ?,
                confirmed_by = ?,
                confirmation_note = ?,
                confirmed_at = ?
            WHERE temporary_code = ?
        """, (new_status, reviewer_value, note_value, timestamp, code))
        conn.commit()

        return conn.execute("""
            SELECT *
            FROM temporary_animals
            WHERE temporary_code = ?
        """, (code,)).fetchone()
    finally:
        conn.close()


def get_temporary_animal_with_sightings(temporary_code):
    """Return a temporary animal record, its sightings, and catalogue flag."""
    temp_animal = get_temporary_animal_by_code(temporary_code)
    if temp_animal is None:
        return None
    sightings = get_temporary_animal_sightings(temp_animal["temporary_code"])
    return {
        "temporary_animal": temp_animal,
        "sightings": sightings,
        "in_confirmed_catalogue": False
    }
