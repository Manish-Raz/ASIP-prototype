
import sqlite3

DATABASE = "elephants.db"


def get_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def add_column_if_missing(conn, table, column, definition):
    columns = [
        row["name"]
        for row in conn.execute(
            f"PRAGMA table_info({table})"
        ).fetchall()
    ]

    if column not in columns:
        conn.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
        )


def init_db():
    conn = get_connection()

    # Existing elephant catalogue table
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

    # Quality review table
    conn.execute("""
        CREATE TABLE IF NOT EXISTS image_quality_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            elephant_id TEXT NOT NULL,
            image_slot TEXT NOT NULL,
            image_filename TEXT NOT NULL,

            sharpness_score REAL,
            sharpness_result TEXT NOT NULL,

            angle_rating TEXT NOT NULL,

            brightness_score REAL,
            contrast_score REAL,
            lighting_result TEXT NOT NULL,

            occlusion_rating TEXT NOT NULL,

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

    # Safely update an older quality-check table.
    # Existing review history is preserved.
    new_columns = {
        "sharpness_reason": "TEXT",
        "angle_reason": "TEXT",
        "lighting_reason": "TEXT",
        "occlusion_reason": "TEXT",
        "reviewer": "TEXT",
        "review_date": "TEXT"
    }

    for column, definition in new_columns.items():
        add_column_if_missing(
            conn,
            "image_quality_checks",
            column,
            definition
        )

    conn.commit()
    conn.close()


def add_elephant(data):
    conn = get_connection()

    conn.execute("""
        INSERT INTO elephants (
            elephant_id, data_status,
            left_image, right_image, front_image,
            ear_attribute, scar_attribute,
            tail_attribute, tusk_attribute,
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
    conn.close()


def get_all_elephants():
    conn = get_connection()

    records = conn.execute(
        "SELECT * FROM elephants ORDER BY id DESC"
    ).fetchall()

    conn.close()
    return records


def save_image_quality(data):
    conn = get_connection()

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

        data["sharpness_score"],
        data["sharpness_result"],
        data["angle_rating"],

        data["brightness_score"],
        data["contrast_score"],
        data["lighting_result"],
        data["occlusion_rating"],

        data["sharpness_reason"],
        data["angle_reason"],
        data["lighting_reason"],
        data["occlusion_reason"],

        data["reviewer"],
        data["review_date"],

        data["final_status"],
        data["matching_allowed"],
        data["reason"]
    ))

    conn.commit()
    conn.close()


def get_quality_checks(elephant_id):
    conn = get_connection()

    records = conn.execute("""
        SELECT *
        FROM image_quality_checks
        WHERE elephant_id = ?
        ORDER BY id DESC
    """, (elephant_id,)).fetchall()

    conn.close()
    return records


def can_enter_matching(check_id):
    conn = get_connection()

    result = conn.execute("""
        SELECT matching_allowed, final_status
        FROM image_quality_checks
        WHERE id = ?
    """, (check_id,)).fetchone()

    conn.close()

    return bool(
        result
        and result["matching_allowed"] == 1
        and result["final_status"] == "Ready to Compare"
    )
