import sqlite3

DATABASE = "elephants.db"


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
