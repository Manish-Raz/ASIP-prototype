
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

        # Quality review history.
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
        # Existing rows and review history are preserved.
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

        # Reviews reference the catalogue record, so remove them first.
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
    """Save one review without replacing earlier review history."""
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
    """Return only the latest quality review for each elephant image."""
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


def get_quality_check_by_id(check_id):
    """Retrieve one quality review by its ID."""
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
    """
    Allow matching only when the selected review is the
    latest review for that image and its status is Ready to Compare.
    """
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
    """Save a quality review for a simulated test image."""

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
    """Get all saved simulated test reviews."""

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
    """Allow only the latest Ready to Compare test review."""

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