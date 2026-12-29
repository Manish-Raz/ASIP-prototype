
import os
import sqlite3
import uuid
from datetime import date

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    jsonify
)
from werkzeug.utils import secure_filename

from database import (
    init_db,
    add_elephant,
    get_elephant_by_id,
update_elephant_traits,
    get_all_elephants,
    get_test_sighting_by_id,
    delete_elephant,
    save_image_quality,
    get_quality_checks,
    get_matching_queue,
    get_eligible_catalogue_candidates,
    get_quality_check_by_id,
    can_enter_matching,
    save_simulated_test,
    get_simulated_test_results,
    can_simulated_test_enter_matching,
        add_test_sighting as save_test_sighting,
    get_all_test_sightings,
    get_test_sightings_with_latest_quality,
    save_test_sighting_quality,
    get_test_sighting_quality_checks,
    get_test_sighting_quality_queue,
    can_test_sighting_enter_matching,
    VALID_REVIEWER_DECISIONS,
    save_reviewer_decision,
    get_reviewer_decisions,
    has_reviewer_decided,
    calculate_decision_status,
    get_reviewer_decision_summary,
    VALID_TEMP_DATA_STATUSES,
    VALID_TEMP_CONFIRMATION_STATUSES,
    generate_next_temporary_code,
    create_temporary_animal,
    get_temporary_animal_by_code,
    get_all_temporary_animals,
    get_temporary_animal_sightings,
    add_temporary_animal_sighting,
    record_temporary_animal_confirmation,
    get_temporary_animal_with_sightings
)
# OpenCV is optional. Manual review must still work without it.
try:
    import cv2
except ImportError:
    cv2 = None


app = Flask(__name__)
app.secret_key = "elephant-catalogue-development-key"

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

UPLOAD_FOLDER = os.path.join(
    BASE_DIR,
    "static",
    "uploads"
)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB


# Simulated images used only for Task 3 testing.
# These are not elephant catalogue records.

TEST_IMAGES = [
    {
        "test_id": "TC-01",
        "filename": "TC-01_clear.png",
        "condition": "Clear image"
    },
    {
        "test_id": "TC-02",
        "filename": "TC-02_blurry.png",
        "condition": "Blur"
    },
    {
        "test_id": "TC-03",
        "filename": "TC-03_tilted.png",
        "condition": "Tilted view"
    },
    {
        "test_id": "TC-04",
        "filename": "TC-04_shadows.png",
        "condition": "Uneven lighting and shadows"
    },
    {
        "test_id": "TC-05",
        "filename": "TC-05_obstructed.png",
        "condition": "Partial obstruction"
    },
    {
        "test_id": "TC-06",
        "filename": "TC-06_multiple_issues.png",
        "condition": "Multiple image-quality issues"
    }
]

# These are labels for Task 4 demonstration records only.  They deliberately
# describe a future workflow, not an identified animal or validated outcome.
DEMONSTRATION_CASES = {
    "Case A: Clear candidate-ranking demonstration": (
        "Simulated coded-trait candidate-ranking demonstration. Scores are "
        "not validated identification results."
    ),
    "Case B: Possible new individual demonstration": (
        "Simulated possible-new-individual demonstration. All coded-trait "
        "scores are configured below the threshold. "
        "This will not create a catalogue record automatically."
    )
}

# One documented threshold for the simulated coded-trait demonstration.
# Set ELEPHANT_SIMILARITY_THRESHOLD (0–100) before starting the app to change
# it. This is not a scientific identification threshold.
try:
    configured_threshold = float(
        os.environ.get("ELEPHANT_SIMILARITY_THRESHOLD", "60")
    )
except ValueError:
    configured_threshold = 60.0

app.config["SIMILARITY_THRESHOLD"] = (
    configured_threshold
    if 0 <= configured_threshold <= 100
    else 60.0
)

DEMONSTRATION_CANDIDATE_IDS = {
    "DEMO-001",
    "DEMO-002",
    "DEMO-003",
    "DEMO-004",
    "DEMO-005"
}

TRAIT_FIELDS = (
    ("ear_attribute", "Ear"),
    ("scar_attribute", "Scar"),
    ("tail_attribute", "Tail"),
    ("tusk_attribute", "Tusk")
)

UNKNOWN_TRAIT_VALUES = {
    "",
    "unknown",
    "not visible",
    "not_visible",
    "notvisible",
    "n/a",
    "na",
    "none"
}

# Phase 1 note: this application has no reviewer login/authentication yet.
# Reviewer names supplied to the backend decision endpoint are manually
# entered strings for testing and are NOT verified identities.
UNVERIFIED_IDENTITY_NOTE = (
    "Reviewer names are manually entered for Phase 1 backend testing "
    "and are not verified identities. Authentication is not implemented."
)

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Create missing database tables/columns without deleting existing data.
init_db()


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def save_image(file, image_name):
    """
    Save an uploaded image with a unique filename.
    Existing uploaded images are not overwritten.
    """
    if not file or file.filename == "":
        return None

    if not allowed_file(file.filename):
        raise ValueError(
            "Please upload a PNG, JPG, JPEG, or WEBP image."
        )

    original_name = secure_filename(file.filename)
    extension = original_name.rsplit(".", 1)[1].lower()

    unique_name = (
        f"{image_name}_{uuid.uuid4().hex}.{extension}"
    )

    file_path = os.path.join(
        app.config["UPLOAD_FOLDER"],
        unique_name
    )

    file.save(file_path)

    return unique_name


def get_image_path(filename):
    if not filename:
        return None

    return os.path.join(
        app.config["UPLOAD_FOLDER"],
        filename
    )


def analyze_image(filename):
    """
    Calculate optional image measurements.

    These measurements are only supporting information.
    They do NOT decide the reviewer's ratings or final status.

    If OpenCV is unavailable or the image cannot be read,
    the manual quality review can still continue.
    """
    result = {
        "sharpness_score": None,
        "brightness_score": None,
        "contrast_score": None
    }

    if cv2 is None:
        return result

    image_path = get_image_path(filename)

    if not image_path or not os.path.isfile(image_path):
        return result

    try:
        image = cv2.imread(image_path)

        if image is None:
            return result

        gray = cv2.cvtColor(
            image,
            cv2.COLOR_BGR2GRAY
        )

        sharpness = cv2.Laplacian(
            gray,
            cv2.CV_64F
        ).var()

        brightness = gray.mean()
        contrast = gray.std()

        result["sharpness_score"] = round(
            float(sharpness), 2
        )

        result["brightness_score"] = round(
            float(brightness), 2
        )

        result["contrast_score"] = round(
            float(contrast), 2
        )

    except Exception:
        # Do not block a manual review if image analysis fails.
        pass

    return result


def decide_quality(sharpness, angle, lighting, occlusion):
    """
    Apply the official manual rating rules.

    Any Poor rating   -> Retake
    Any Limited rating, with no Poor -> Limited Evidence
    All Good          -> Ready to Compare
    """
    ratings = [
        sharpness,
        angle,
        lighting,
        occlusion
    ]

    if "Poor" in ratings:
        return "Retake", 0

    if "Limited" in ratings:
        return "Limited Evidence", 0

    return "Ready to Compare", 1


def build_review_reason(data):
    """
    Collect the reviewer's explanation for every
    Limited or Poor rating.
    """
    reason_fields = [
        ("Sharpness", "sharpness_result", "sharpness_reason"),
        ("Viewing angle", "angle_rating", "angle_reason"),
        ("Lighting", "lighting_result", "lighting_reason"),
        ("Occlusion", "occlusion_rating", "occlusion_reason")
    ]

    reasons = []

    for label, rating_field, reason_field in reason_fields:
        rating = data[rating_field]
        explanation = data.get(reason_field, "").strip()

        if rating in ("Limited", "Poor"):
            reasons.append(
                f"{label} ({rating}): {explanation}"
            )

    if not reasons:
        return "All four quality checks were rated Good."

    return " | ".join(reasons)


def normalise_known_trait(value):
    """Return a comparable trait value, or None for Unknown/Not Visible.

    The matching workbench uses a deliberately simple, deterministic formula:

        similarity = matching known traits / comparable known traits × 100

    Both sighting and candidate must have a known value for a field before it
    is comparable. This is an educational simulation only; it is not a trained
    model or a scientifically validated elephant-identification method.
    """
    normalised = " ".join(str(value or "").strip().casefold().split())
    return None if normalised in UNKNOWN_TRAIT_VALUES else normalised


def compare_coded_traits(sighting, candidate):
    """Produce transparent per-trait evidence for one simulated candidate."""
    comparisons = []
    comparable_count = 0
    matching_count = 0

    for field, label in TRAIT_FIELDS:
        sighting_value = sighting[field] or "Unknown"
        candidate_value = candidate[field] or "Unknown"
        normalised_sighting = normalise_known_trait(sighting_value)
        normalised_candidate = normalise_known_trait(candidate_value)
        comparable = bool(normalised_sighting and normalised_candidate)
        matches = comparable and normalised_sighting == normalised_candidate

        if comparable:
            comparable_count += 1
            matching_count += int(matches)

        comparisons.append({
            "label": label,
            "sighting_value": sighting_value,
            "candidate_value": candidate_value,
            "comparable": comparable,
            "matches": matches
        })

    score = None
    if comparable_count:
        score = round((matching_count / comparable_count) * 100, 1)

    return {
        "score": score,
        "matching_traits": matching_count,
        "comparable_traits": comparable_count,
        "comparisons": comparisons
    }


def build_simulated_ranking(sighting, candidates, threshold):
    """Rank eligible candidates and state the non-identification outcome."""
    ranking = []

    for candidate in candidates:
        comparison = compare_coded_traits(sighting, candidate)
        ranking.append({
            "candidate": candidate,
            **comparison
        })

    ranking.sort(
        key=lambda item: (
            item["score"] is None,
            -(item["score"] or 0),
            item["candidate"]["elephant_id"]
        )
    )

    scored_candidates = [item for item in ranking if item["score"] is not None]
    above_threshold = [
        item for item in scored_candidates
        if item["score"] >= threshold
    ]

    if not scored_candidates:
        outcome = "Insufficient Evidence"
        outcome_message = (
            "No known coded traits can be compared. No similarity score was generated."
        )
    elif not above_threshold:
        outcome = "Possible New Individual"
        outcome_message = (
            "POSSIBLE NEW INDIVIDUAL — ALL CANDIDATE SCORES BELOW THRESHOLD."
        )
    else:
        outcome = "Ranked Candidates"
        outcome_message = (
            "Ranked simulated candidates are shown below. This is not an identification result."
        )

    return {
        "ranking": ranking,
        "outcome": outcome,
        "outcome_message": outcome_message,
        "threshold": threshold
    }


def get_elephant_by_id(elephant_id):
    """
    Find one elephant record using its unique elephant ID.
    """
    for elephant in get_all_elephants():
        if elephant["elephant_id"] == elephant_id:
            return elephant

    return None


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@app.route("/")
def index():
    elephants = get_all_elephants()

    total_elephants = len(elephants)

    simulated_count = sum(
        1 for elephant in elephants
        if elephant["data_status"].lower() == "simulated"
    )

    real_count = sum(
        1 for elephant in elephants
        if elephant["data_status"].lower() == "real"
    )

    return render_template(
        "index.html",
        elephants=elephants,
        total_elephants=total_elephants,
        simulated_count=simulated_count,
        real_count=real_count
    )


# --------------------------------------------------
# ADD ELEPHANT
# --------------------------------------------------

@app.route("/add", methods=["GET", "POST"])
def add():
    if request.method == "POST":

        elephant_id = request.form.get(
            "elephant_id", ""
        ).strip()

        data_status = request.form.get(
            "data_status", ""
        ).strip()

        if not elephant_id:
            flash("Please enter an Elephant ID.", "error")
            return redirect(url_for("add"))

        if data_status not in ("Simulated", "Real"):
            flash(
                "Please select a valid data status.",
                "error"
            )
            return redirect(url_for("add"))

        saved_files = []

        try:
            left_image = save_image(
                request.files.get("left_image"),
                "left"
            )

            if left_image:
                saved_files.append(left_image)

            right_image = save_image(
                request.files.get("right_image"),
                "right"
            )

            if right_image:
                saved_files.append(right_image)

            front_image = save_image(
                request.files.get("front_image"),
                "front"
            )

            if front_image:
                saved_files.append(front_image)

            elephant_data = {
                "elephant_id": elephant_id,
                "data_status": data_status,
                "left_image": left_image,
                "right_image": right_image,
                "front_image": front_image,
                "ear_attribute": request.form.get(
                    "ear_attribute", "Unknown"
                ),
                "scar_attribute": request.form.get(
                    "scar_attribute", "Unknown"
                ),
                "tail_attribute": request.form.get(
                    "tail_attribute", "Unknown"
                ),
                "tusk_attribute": request.form.get(
                    "tusk_attribute", "Unknown"
                ),
                "sighting_date": request.form.get(
                    "sighting_date", ""
                )
            }

            add_elephant(elephant_data)

            flash(
                f"Elephant {elephant_id} was added successfully.",
                "success"
            )

            return redirect(url_for("index"))

        except ValueError as error:
            flash(str(error), "error")

        except sqlite3.IntegrityError:
            flash(
                "This Elephant ID already exists. Please use a unique ID.",
                "error"
            )

        except Exception as error:
            flash(
                f"Could not save the elephant record: {error}",
                "error"
            )

        # Remove only files created during this failed submission.
        for filename in saved_files:
            file_path = get_image_path(filename)

            if file_path and os.path.isfile(file_path):
                os.remove(file_path)

        return redirect(url_for("add"))

    return render_template("add_elephant.html")

@app.route("/edit/<elephant_id>", methods=["GET", "POST"])
def edit_elephant(elephant_id):

    elephant = get_elephant_by_id(elephant_id)

    if not elephant:
        flash("Elephant record not found.", "error")
        return redirect(url_for("index"))

    if request.method == "POST":

        data = {
            "ear_attribute": request.form.get("ear_attribute"),
            "scar_attribute": request.form.get("scar_attribute"),
            "tail_attribute": request.form.get("tail_attribute"),
            "tusk_attribute": request.form.get("tusk_attribute")
        }

        update_elephant_traits(elephant_id, data)

        flash(
            f"Traits for {elephant_id} updated successfully.",
            "success"
        )
        return redirect(url_for("index"))

    return render_template(
        "edit_elephant.html",
        elephant=elephant
    )


# --------------------------------------------------
# DELETE ELEPHANT RECORD
# --------------------------------------------------

@app.route("/delete/<elephant_id>", methods=["POST"])
def delete_elephant_record(elephant_id):
    """Remove a catalogue record, its review history, and its uploaded views."""
    try:
        image_filenames = delete_elephant(elephant_id)

        if image_filenames is None:
            flash("The elephant record could not be found.", "error")
            return redirect(url_for("index"))

        for filename in image_filenames:
            image_path = get_image_path(filename)

            if image_path and os.path.isfile(image_path):
                os.remove(image_path)

        flash(
            f"Elephant {elephant_id} and its review history were deleted.",
            "success"
        )

    except Exception as error:
        flash(
            f"Could not delete the elephant record: {error}",
            "error"
        )

    return redirect(url_for("index"))


# --------------------------------------------------
# IMAGE QUALITY CHECK WORKBENCH
# --------------------------------------------------

@app.route("/add-test-sighting", methods=["GET", "POST"])
def add_test_sighting_route():
    if request.method == "GET":
        return render_template("add_test_sighting.html")

    sighting_id = request.form.get("sighting_id", "").strip()
    sighting_date = request.form.get("sighting_date", "").strip()
    case_label = request.form.get("case_label", "").strip()
    image_file = request.files.get("sighting_image")

    if not sighting_id or not sighting_date:
        flash("Please enter the sighting ID and date.", "error")
        return redirect(url_for("add_test_sighting_route"))

    if not image_file or image_file.filename == "":
        flash("Please upload a sighting photo.", "error")
        return redirect(url_for("add_test_sighting_route"))

    if case_label not in DEMONSTRATION_CASES:
        flash("Please select either demonstration Case A or Case B.", "error")
        return redirect(url_for("add_test_sighting_route"))

    saved_image = None

    try:
        saved_image = save_image(image_file, "sighting")

        sighting_data = {
            "sighting_id": sighting_id,
            "image_filename": saved_image,
            "ear_attribute": request.form.get("ear_attribute", "Unknown"),
            "scar_attribute": request.form.get("scar_attribute", "Unknown"),
            "tail_attribute": request.form.get("tail_attribute", "Unknown"),
            "tusk_attribute": request.form.get("tusk_attribute", "Unknown"),
            "sighting_date": sighting_date,
            "case_label": case_label,
            "matching_scenario": DEMONSTRATION_CASES[case_label]
        }

        if not save_test_sighting(sighting_data):
            raise sqlite3.IntegrityError

        flash("Simulated test sighting saved successfully.", "success")
        return redirect(url_for("mock_matching"))

    except (ValueError, sqlite3.IntegrityError) as error:
        if isinstance(error, ValueError):
            flash(str(error), "error")
        else:
            flash("This sighting ID already exists. Use a unique ID.", "error")

        if saved_image:
            image_path = get_image_path(saved_image)
            if image_path and os.path.isfile(image_path):
                os.remove(image_path)

        return redirect(url_for("add_test_sighting_route"))
@app.route("/test-sightings/<sighting_id>/quality-check", methods=["GET", "POST"])
def test_sighting_quality_check(sighting_id):
    sighting = get_test_sighting_by_id(sighting_id)

    if sighting is None:
        flash("Test sighting not found.", "error")
        return redirect(url_for("mock_matching"))

    if request.method == "GET":
        return render_template(
            "test_sighting_quality_check.html",
            sighting=sighting,
            quality_history=get_test_sighting_quality_checks(sighting_id)
        )

    reviewer = request.form.get("reviewer", "").strip()

    ratings = {
        "sharpness": request.form.get("sharpness_rating"),
        "angle": request.form.get("angle_rating"),
        "lighting": request.form.get("lighting_rating"),
        "occlusion": request.form.get("occlusion_rating")
    }

    if not reviewer:
        flash("Please enter the reviewer name.", "error")
        return redirect(url_for(
            "test_sighting_quality_check",
            sighting_id=sighting_id
        ))

    if any(value not in ["Good", "Limited", "Poor"] for value in ratings.values()):
        flash("Please select all four quality ratings.", "error")
        return redirect(url_for(
            "test_sighting_quality_check",
            sighting_id=sighting_id
        ))

    reasons = {
        "sharpness": request.form.get("sharpness_reason", "").strip(),
        "angle": request.form.get("angle_reason", "").strip(),
        "lighting": request.form.get("lighting_reason", "").strip(),
        "occlusion": request.form.get("occlusion_reason", "").strip()
    }

    for key, rating in ratings.items():
        if rating in ["Limited", "Poor"] and not reasons[key]:
            flash(f"Please explain the {key} issue.", "error")
            return redirect(url_for(
                "test_sighting_quality_check",
                sighting_id=sighting_id
            ))

    final_status, matching_allowed = decide_quality(
        ratings["sharpness"],
        ratings["angle"],
        ratings["lighting"],
        ratings["occlusion"]
    )

    review_reason = build_review_reason({
        "sharpness_result": ratings["sharpness"],
        "angle_rating": ratings["angle"],
        "lighting_result": ratings["lighting"],
        "occlusion_rating": ratings["occlusion"],
        "sharpness_reason": reasons["sharpness"],
        "angle_reason": reasons["angle"],
        "lighting_reason": reasons["lighting"],
        "occlusion_reason": reasons["occlusion"]
    })

    review_data = {
        "sighting_id": sighting_id,
        "image_filename": sighting["image_filename"],
        "sharpness_rating": ratings["sharpness"],
        "angle_rating": ratings["angle"],
        "lighting_rating": ratings["lighting"],
        "occlusion_rating": ratings["occlusion"],
        "sharpness_reason": reasons["sharpness"],
        "angle_reason": reasons["angle"],
        "lighting_reason": reasons["lighting"],
        "occlusion_reason": reasons["occlusion"],
        "reviewer": reviewer,
        "review_date": date.today().isoformat(),
        "final_status": final_status,
        "matching_allowed": matching_allowed,
        "reason": review_reason
    }

    save_test_sighting_quality(review_data)

    flash(
        f"Quality review saved: {final_status}",
        "success"
    )
    return redirect(url_for("mock_matching"))
# --------------------------------------------------
# IMAGE QUALITY CHECK WORKBENCH
# --------------------------------------------------

@app.route("/quality-check", methods=["GET", "POST"])
def quality_check():

    if request.method == "POST":

        elephant_id = request.form.get(
            "elephant_id", ""
        ).strip()

        image_slot = request.form.get(
            "image_slot", ""
        ).strip().lower()

        reviewer = request.form.get(
            "reviewer", ""
        ).strip()

        # Get the four manual ratings.
        sharpness = request.form.get(
            "sharpness_result", ""
        ).strip()

        angle = request.form.get(
            "angle_rating", ""
        ).strip()

        lighting = request.form.get(
            "lighting_result", ""
        ).strip()

        occlusion = request.form.get(
            "occlusion_rating", ""
        ).strip()

        valid_ratings = {"Good", "Limited", "Poor"}

        # Validate the selected elephant.
        elephant = get_elephant_by_id(elephant_id)

        if not elephant:
            flash("Please select a valid elephant record.", "error")
            return redirect(url_for("quality_check"))

        # Validate the selected image slot.
        image_slots = {
            "left": "left_image",
            "right": "right_image",
            "front": "front_image"
        }

        if image_slot not in image_slots:
            flash("Please select a valid image view.", "error")
            return redirect(
                url_for(
                    "quality_check",
                    elephant_id=elephant_id
                )
            )

        # Get the image filename from the selected elephant record.
        image_filename = elephant[image_slots[image_slot]]

        if not image_filename:
            flash(
                "There is no image uploaded for this view.",
                "error"
            )
            return redirect(
                url_for(
                    "quality_check",
                    elephant_id=elephant_id
                )
            )

        image_path = get_image_path(image_filename)

        if not image_path or not os.path.isfile(image_path):
            flash(
                "The selected image file could not be found.",
                "error"
            )
            return redirect(
                url_for(
                    "quality_check",
                    elephant_id=elephant_id
                )
            )

        # Validate reviewer name.
        if not reviewer:
            flash("Please enter the reviewer name.", "error")
            return redirect(
                url_for(
                    "quality_check",
                    elephant_id=elephant_id
                )
            )

        # Validate all four ratings.
        ratings = [
            sharpness,
            angle,
            lighting,
            occlusion
        ]

        if any(rating not in valid_ratings for rating in ratings):
            flash(
                "Please select Good, Limited, or Poor for all four checks.",
                "error"
            )
            return redirect(
                url_for(
                    "quality_check",
                    elephant_id=elephant_id
                )
            )

        # Read explanations.
        sharpness_reason = request.form.get(
            "sharpness_reason", ""
        ).strip()

        angle_reason = request.form.get(
            "angle_reason", ""
        ).strip()

        lighting_reason = request.form.get(
            "lighting_reason", ""
        ).strip()

        occlusion_reason = request.form.get(
            "occlusion_reason", ""
        ).strip()

        # Every Limited or Poor rating needs an explanation.
        reason_pairs = [
            (sharpness, sharpness_reason, "Sharpness"),
            (angle, angle_reason, "Viewing angle"),
            (lighting, lighting_reason, "Lighting"),
            (occlusion, occlusion_reason, "Occlusion")
        ]

        for rating, explanation, label in reason_pairs:
            if rating in ("Limited", "Poor") and not explanation:
                flash(
                    f"Please explain why the {label} rating is {rating}.",
                    "error"
                )
                return redirect(
                    url_for(
                        "quality_check",
                        elephant_id=elephant_id
                    )
                )

        # Determine the final status using manual ratings only.
        final_status, matching_allowed = decide_quality(
            sharpness,
            angle,
            lighting,
            occlusion
        )

        # Create the combined reason for the review.
        review_data = {
            "sharpness_result": sharpness,
            "angle_rating": angle,
            "lighting_result": lighting,
            "occlusion_rating": occlusion,
            "sharpness_reason": sharpness_reason,
            "angle_reason": angle_reason,
            "lighting_reason": lighting_reason,
            "occlusion_reason": occlusion_reason
        }

        overall_reason = build_review_reason(review_data)

        # Calculate optional supporting image measurements.
        measurements = analyze_image(image_filename)

        # Prepare the database record.
        quality_data = {
            "elephant_id": elephant_id,
            "image_slot": image_slot,
            "image_filename": image_filename,

            "sharpness_score": measurements["sharpness_score"],
            "sharpness_result": sharpness,
            "angle_rating": angle,

            "brightness_score": measurements["brightness_score"],
            "contrast_score": measurements["contrast_score"],
            "lighting_result": lighting,
            "occlusion_rating": occlusion,

            "sharpness_reason": sharpness_reason,
            "angle_reason": angle_reason,
            "lighting_reason": lighting_reason,
            "occlusion_reason": occlusion_reason,

            "reviewer": reviewer,
            "review_date": date.today().isoformat(),

            "final_status": final_status,
            "matching_allowed": matching_allowed,
            "reason": overall_reason
        }

        try:
            save_image_quality(quality_data)

            flash(
                f"Quality review saved. Final status: {final_status}.",
                "success"
            )

        except Exception as error:
            flash(
                f"Could not save the quality review: {error}",
                "error"
            )

        return redirect(
            url_for(
                "quality_check",
                elephant_id=elephant_id
            )
        )

    # GET request: show the workbench.
    elephants = get_all_elephants()

    selected_elephant_id = request.args.get(
        "elephant_id", ""
    )

    quality_results = []

    if selected_elephant_id:
        quality_results = get_quality_checks(
            selected_elephant_id
        )

    return render_template(
        "quality_check.html",
        elephants=elephants,
        selected_elephant_id=selected_elephant_id,
        quality_results=quality_results
    )


@app.route("/mock-matching")
def mock_matching():
    matching_queue = get_matching_queue()
    test_sightings = get_test_sightings_with_latest_quality()
    test_sighting_quality_queue = get_test_sighting_quality_queue()

    return render_template(
        "mock_matching.html",
        matching_queue=matching_queue,
        test_sightings=test_sightings,
        test_sighting_quality_queue=test_sighting_quality_queue,
        similarity_threshold=app.config["SIMILARITY_THRESHOLD"]
    )


def _get_test_sighting_quality_gate_state(sighting_id):
    """Return authoritative quality-gate status for a test sighting.

    Reuses existing quality-review functions without modifying their rules.
    """
    allowed = can_test_sighting_enter_matching(sighting_id)
    checks = get_test_sighting_quality_checks(sighting_id)
    if checks:
        latest_status = checks[0]["final_status"]
    else:
        latest_status = "Not reviewed"

    if allowed:
        reason = None
    elif not checks:
        reason = (
            "Reviewer decisions blocked: this test sighting has not completed "
            "a quality review yet. Only Ready to Compare sightings can receive "
            "reviewer decisions."
        )
    else:
        reason = (
            f"Reviewer decisions blocked: the latest quality-review status is "
            f"'{latest_status}'. Only Ready to Compare sightings can receive "
            "reviewer decisions."
        )

    return {
        "quality_gate_passed": allowed,
        "quality_status": latest_status,
        "quality_block_reason": reason
    }


@app.route(
    "/mock-matching/test-sightings/<sighting_id>/compare",
    methods=["GET", "POST"]
)
def compare_test_sighting(sighting_id):
    """Run the explicitly simulated coded-trait comparison for one sighting."""
    sighting = get_test_sighting_by_id(sighting_id)

    if sighting is None:
        flash("Test sighting not found.", "error")
        return redirect(url_for("mock_matching"))

    # Keep the existing quality gate authoritative for test sightings.
    gate = _get_test_sighting_quality_gate_state(sighting_id)
    if not gate["quality_gate_passed"]:
        flash(
            "Matching blocked: the latest test-sighting review is not Ready to Compare.",
            "error"
        )
        return redirect(url_for("mock_matching"))

    eligible_candidates = [
        candidate
        for candidate in get_eligible_catalogue_candidates()
        if candidate["elephant_id"] in DEMONSTRATION_CANDIDATE_IDS
        and candidate["reference_image_filename"]
        and os.path.isfile(get_image_path(candidate["reference_image_filename"]))
    ]

    if len(eligible_candidates) < len(DEMONSTRATION_CANDIDATE_IDS):
        flash(
            "Matching cannot run: fewer than five eligible demonstration "
            "catalogue references are available after the quality gate.",
            "error"
        )
        return redirect(url_for("mock_matching"))

    result = build_simulated_ranking(
        sighting,
        eligible_candidates,
        app.config["SIMILARITY_THRESHOLD"]
    )

    for item in result["ranking"]:
        candidate_id = item["candidate"]["elephant_id"]
        summary = get_reviewer_decision_summary(sighting_id, candidate_id)
        item["reviewer_summary"] = {
            "status": summary["status"],
            "decision_count": summary["decision_count"],
            "decisions": [
                _serialize_reviewer_decision(row)
                for row in summary["decisions"]
            ]
        }

    return render_template(
        "test_sighting_matching_result.html",
        sighting=sighting,
        valid_decisions=VALID_REVIEWER_DECISIONS,
        identity_note=UNVERIFIED_IDENTITY_NOTE,
        **gate,
        **result
    )


@app.route("/mock-matching/<int:check_id>/start", methods=["POST"])
def start_mock_matching(check_id):
    review = get_quality_check_by_id(check_id)

    if review is None:
        flash("Quality review not found.", "error")
        return redirect(url_for("mock_matching"))

    if not can_enter_matching(check_id):
        reason = review["reason"] or (
            f"Image status is {review['final_status']}."
        )

        flash(
            f"Matching blocked: {reason}",
            "error"
        )
        return redirect(url_for("mock_matching"))

    return render_template(
        "mock_matching_result.html",
        review=review
    )
# --------------------------------------------------
# SIMULATED IMAGE TESTING
# --------------------------------------------------

@app.route("/test-images", methods=["GET"])
def test_images():
    results = get_simulated_test_results()

    return render_template(
        "test_images.html",
        test_images=TEST_IMAGES,
        results=results
    )


@app.route("/test-images/<test_id>/review", methods=["POST"])
def review_test_image(test_id):

    # Find the requested test image.
    test_image = next(
        (
            item for item in TEST_IMAGES
            if item["test_id"] == test_id
        ),
        None
    )

    if test_image is None:
        flash("Invalid test image.", "error")
        return redirect(url_for("test_images"))

    reviewer = request.form.get("reviewer", "").strip()

    sharpness = request.form.get("sharpness_rating", "").strip()
    angle = request.form.get("angle_rating", "").strip()
    lighting = request.form.get("lighting_rating", "").strip()
    occlusion = request.form.get("occlusion_rating", "").strip()

    valid_ratings = {"Good", "Limited", "Poor"}

    if not reviewer:
        flash("Please enter the reviewer name.", "error")
        return redirect(url_for("test_images"))

    ratings = [sharpness, angle, lighting, occlusion]

    if any(rating not in valid_ratings for rating in ratings):
        flash("Please select a valid rating for all four checks.", "error")
        return redirect(url_for("test_images"))

    # Collect explanations.
    reasons = {
        "sharpness_reason": request.form.get("sharpness_reason", "").strip(),
        "angle_reason": request.form.get("angle_reason", "").strip(),
        "lighting_reason": request.form.get("lighting_reason", "").strip(),
        "occlusion_reason": request.form.get("occlusion_reason", "").strip()
    }

    reason_pairs = [
        (sharpness, reasons["sharpness_reason"], "Sharpness"),
        (angle, reasons["angle_reason"], "Viewing angle"),
        (lighting, reasons["lighting_reason"], "Lighting"),
        (occlusion, reasons["occlusion_reason"], "Occlusion")
    ]

    for rating, explanation, label in reason_pairs:
        if rating in ("Limited", "Poor") and not explanation:
            flash(
                f"Please explain why {label} is rated {rating}.",
                "error"
            )
            return redirect(url_for("test_images"))

    # Apply the existing quality rules.
    final_status, matching_allowed = decide_quality(
        sharpness,
        angle,
        lighting,
        occlusion
    )

    review_data = {
        "sharpness_result": sharpness,
        "angle_rating": angle,
        "lighting_result": lighting,
        "occlusion_rating": occlusion,
        **reasons
    }

    overall_reason = build_review_reason(review_data)

    # Save separately from the elephant catalogue.
    test_data = {
        "test_id": test_id,
        "image_filename": test_image["filename"],
        "sharpness_rating": sharpness,
        "angle_rating": angle,
        "lighting_rating": lighting,
        "occlusion_rating": occlusion,
        **reasons,
        "reviewer": reviewer,
        "review_date": date.today().isoformat(),
        "final_status": final_status,
        "matching_allowed": matching_allowed,
        "reason": overall_reason
    }

    try:
        save_simulated_test(test_data)
        flash(
            f"{test_id} review saved: {final_status}.",
            "success"
        )
    except Exception as error:
        flash(f"Could not save test review: {error}", "error")

    return redirect(url_for("test_images"))

# --------------------------------------------------
# SIMULATED TEST MATCHING GATE
# --------------------------------------------------

@app.route(
    "/test-images/<test_id>/matching",
    methods=["POST"]
)
def test_image_matching_gate(test_id):

    # Confirm that this is one of our six test images.
    valid_test = any(
        item["test_id"] == test_id
        for item in TEST_IMAGES
    )

    if not valid_test:
        flash("Invalid test image.", "error")
        return redirect(url_for("test_images"))

    # Check the latest saved review.
    if not can_simulated_test_enter_matching(test_id):
        flash(
            f"Matching blocked for {test_id}. "
            "The latest review is not Ready to Compare.",
            "error"
        )
        return redirect(url_for("test_images"))

    # This only tests the gate. It does not perform identification.
    flash(
        f"Gate test passed for {test_id}. "
        "This is a simulated test only; no elephant identification was performed.",
        "success"
    )

    return redirect(url_for("test_images"))
# --------------------------------------------------
# INDEPENDENT REVIEWER DECISIONS API (PHASE 1 BACKEND ONLY)
# --------------------------------------------------

def _serialize_reviewer_decision(row):
    return {
        "id": row["id"],
        "sighting_id": row["sighting_id"],
        "candidate_elephant_id": row["candidate_elephant_id"],
        "reviewer": row["reviewer"],
        "decision": row["decision"],
        "comment": row["comment"],
        "submitted_at": row["submitted_at"]
    }


def _get_candidate_quality_gate_state(candidate_elephant_id):
    """Return authoritative quality-gate status for a catalogue candidate.

    Reuses ``get_eligible_catalogue_candidates`` so a candidate is eligible
    only when at least one image slot's *latest* review is ``Ready to Compare``
    with ``matching_allowed == 1``.
    """
    eligible = any(
        row["elephant_id"] == candidate_elephant_id
        for row in get_eligible_catalogue_candidates()
    )
    if eligible:
        return {
            "candidate_quality_gate_passed": True,
            "candidate_quality_status": "Ready to Compare",
            "candidate_quality_block_reason": None
        }

    checks = get_quality_checks(candidate_elephant_id)
    if not checks:
        latest_status = "Not reviewed"
        reason = (
            f"Reviewer decisions blocked: candidate elephant "
            f"'{candidate_elephant_id}' has not completed a quality review yet. "
            "Only Ready to Compare candidates can receive reviewer decisions."
        )
    else:
        latest_status = checks[0]["final_status"]
        reason = (
            f"Reviewer decisions blocked: candidate elephant "
            f"'{candidate_elephant_id}' has no eligible Ready to Compare image "
            f"(latest quality-review status: '{latest_status}'). Only Ready to "
            "Compare candidates can receive reviewer decisions."
        )

    return {
        "candidate_quality_gate_passed": False,
        "candidate_quality_status": latest_status,
        "candidate_quality_block_reason": reason
    }


@app.route(
    "/api/test-sightings/<sighting_id>/candidates/<candidate_elephant_id>/decisions",
    methods=["GET", "POST"]
)
def reviewer_decisions_api(sighting_id, candidate_elephant_id):
    """Record and inspect independent reviewer decisions for a candidate pair.

    Enforces BOTH the test-sighting quality gate and the candidate elephant
    quality gate on POST so decisions cannot bypass Ready to Compare status
    via direct API calls. Because the application does not have reviewer
    authentication, the reviewer field accepts a manually entered name and
    must NOT be treated as verified.
    """
    sighting = get_test_sighting_by_id(sighting_id)
    if sighting is None:
        return jsonify({"error": f"Test sighting '{sighting_id}' not found."}), 404

    candidate = get_elephant_by_id(candidate_elephant_id)
    if candidate is None:
        return jsonify({
            "error": f"Candidate elephant '{candidate_elephant_id}' not found."
        }), 404

    gate = _get_test_sighting_quality_gate_state(sighting_id)
    candidate_gate = _get_candidate_quality_gate_state(candidate_elephant_id)

    if request.method == "POST":
        if not gate["quality_gate_passed"]:
            return jsonify({
                "error": gate["quality_block_reason"],
                "quality_status": gate["quality_status"],
                "quality_gate_passed": False,
                "candidate_quality_status": candidate_gate["candidate_quality_status"],
                "candidate_quality_gate_passed": candidate_gate["candidate_quality_gate_passed"]
            }), 403

        if not candidate_gate["candidate_quality_gate_passed"]:
            return jsonify({
                "error": candidate_gate["candidate_quality_block_reason"],
                "quality_status": gate["quality_status"],
                "quality_gate_passed": gate["quality_gate_passed"],
                "candidate_quality_status": candidate_gate["candidate_quality_status"],
                "candidate_quality_gate_passed": False
            }), 403

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            payload = request.form

        reviewer = payload.get("reviewer", "")
        decision = payload.get("decision", "")
        comment = payload.get("comment")

        try:
            saved = save_reviewer_decision(
                sighting_id=sighting_id,
                candidate_elephant_id=candidate_elephant_id,
                reviewer=reviewer,
                decision=decision,
                comment=comment
            )
        except ValueError as error:
            return jsonify({
                "error": str(error),
                "allowed_decisions": list(VALID_REVIEWER_DECISIONS)
            }), 400
        except LookupError as error:
            return jsonify({"error": str(error)}), 404
        except sqlite3.IntegrityError as error:
            return jsonify({"error": str(error)}), 409

        summary = get_reviewer_decision_summary(
            sighting_id,
            candidate_elephant_id
        )
        return jsonify({
            "decision": _serialize_reviewer_decision(saved),
            "sighting_id": summary["sighting_id"],
            "candidate_elephant_id": summary["candidate_elephant_id"],
            "status": summary["status"],
            "decision_count": summary["decision_count"],
            "decisions": [
                _serialize_reviewer_decision(row)
                for row in summary["decisions"]
            ],
            "quality_status": gate["quality_status"],
            "quality_gate_passed": gate["quality_gate_passed"],
            "candidate_quality_status": candidate_gate["candidate_quality_status"],
            "candidate_quality_gate_passed": candidate_gate["candidate_quality_gate_passed"],
            "identity_verified": False,
            "identity_note": UNVERIFIED_IDENTITY_NOTE
        }), 201

    summary = get_reviewer_decision_summary(sighting_id, candidate_elephant_id)
    return jsonify({
        "sighting_id": summary["sighting_id"],
        "candidate_elephant_id": summary["candidate_elephant_id"],
        "status": summary["status"],
        "decision_count": summary["decision_count"],
        "decisions": [
            _serialize_reviewer_decision(row)
            for row in summary["decisions"]
        ],
        "quality_status": gate["quality_status"],
        "quality_gate_passed": gate["quality_gate_passed"],
        "quality_block_reason": gate["quality_block_reason"],
        "candidate_quality_status": candidate_gate["candidate_quality_status"],
        "candidate_quality_gate_passed": candidate_gate["candidate_quality_gate_passed"],
        "candidate_quality_block_reason": candidate_gate["candidate_quality_block_reason"],
        "identity_verified": False,
        "identity_note": UNVERIFIED_IDENTITY_NOTE
    }), 200


# --------------------------------------------------
# TEMPORARY NEW-ANIMAL API (PHASE 1 BACKEND ONLY)
# --------------------------------------------------

TEMP_NOT_IN_CATALOGUE_NOTICE = (
    "This record is not part of the confirmed elephant catalogue."
)


def _serialize_temporary_animal(row):
    return {
        "id": row["id"],
        "temporary_code": row["temporary_code"],
        "source_sighting_id": row["source_sighting_id"],
        "first_sighting_date": row["first_sighting_date"],
        "photo_1": row["photo_1"],
        "photo_2": row["photo_2"],
        "photo_3": row["photo_3"],
        "data_status": row["data_status"],
        "confirmation_status": row["confirmation_status"],
        "confirmation_note": row["confirmation_note"],
        "confirmed_by": row["confirmed_by"],
        "confirmed_at": row["confirmed_at"],
        "created_at": row["created_at"],
        "in_confirmed_catalogue": False,
        "catalogue_notice": TEMP_NOT_IN_CATALOGUE_NOTICE
    }


def _serialize_temporary_sighting(row):
    return {
        "id": row["id"],
        "temporary_code": row["temporary_code"],
        "sighting_date": row["sighting_date"],
        "photo_1": row["photo_1"],
        "photo_2": row["photo_2"],
        "photo_3": row["photo_3"],
        "data_status": row["data_status"],
        "created_at": row["created_at"]
    }


def _evaluate_test_sighting_outcome(sighting_id):
    """Run the existing quality gate and simulated ranking for a sighting.

    Reuses the existing matching formula, 60% threshold, and quality-review
    rules without modifying any of them.

    Raises:
        LookupError: If the sighting does not exist.
        PermissionError: If the sighting is not Ready to Compare.
        ValueError: If fewer than five eligible demonstration candidates exist.
    """
    sighting = get_test_sighting_by_id(sighting_id)
    if sighting is None:
        raise LookupError(f"Test sighting '{sighting_id}' not found.")

    gate = _get_test_sighting_quality_gate_state(sighting_id)
    if not gate["quality_gate_passed"]:
        raise PermissionError(gate["quality_block_reason"])

    eligible_candidates = [
        candidate
        for candidate in get_eligible_catalogue_candidates()
        if candidate["elephant_id"] in DEMONSTRATION_CANDIDATE_IDS
        and candidate["reference_image_filename"]
        and os.path.isfile(get_image_path(candidate["reference_image_filename"]))
    ]

    if len(eligible_candidates) < len(DEMONSTRATION_CANDIDATE_IDS):
        raise ValueError(
            "Matching cannot run: fewer than five eligible demonstration "
            "catalogue references are available after the quality gate."
        )

    result = build_simulated_ranking(
        sighting,
        eligible_candidates,
        app.config["SIMILARITY_THRESHOLD"]
    )
    return sighting, gate, result


def _extract_three_photos_from_request(prefix):
    """Extract three photo filenames from either multipart files or JSON/form.

    Validates all three uploads BEFORE saving any file so failed submissions
    do not leave orphaned images on disk. Returns (photos, newly_saved_files).
    """
    saved_files = []
    if request.files:
        file_objects = []
        for idx in (1, 2, 3):
            file_obj = request.files.get(f"photo_{idx}")
            if not file_obj or not file_obj.filename or file_obj.filename.strip() == "":
                raise ValueError(
                    "All three photographs are required "
                    "(Photograph 1, Photograph 2, and Photograph 3 must be uploaded)."
                )
            if not allowed_file(file_obj.filename):
                raise ValueError(
                    f"Photograph {idx}: Please upload a PNG, JPG, JPEG, or WEBP image."
                )
            file_objects.append((idx, file_obj))

        photos = []
        try:
            for idx, file_obj in file_objects:
                filename = save_image(file_obj, f"{prefix}_p{idx}")
                if not filename:
                    raise ValueError(
                        "All three photographs are required "
                        "(Photograph 1, Photograph 2, and Photograph 3 must be uploaded)."
                    )
                saved_files.append(filename)
                photos.append(filename)
        except Exception:
            for filename in saved_files:
                file_path = get_image_path(filename)
                if file_path and os.path.isfile(file_path):
                    os.remove(file_path)
            raise
        return photos, saved_files

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = request.form

    if isinstance(payload.get("photos"), list):
        photos = payload.get("photos")
    else:
        photos = [
            payload.get("photo_1", ""),
            payload.get("photo_2", ""),
            payload.get("photo_3", "")
        ]
    return photos, saved_files


def _cleanup_saved_files(filenames):
    for filename in filenames:
        file_path = get_image_path(filename)
        if file_path and os.path.isfile(file_path):
            os.remove(file_path)


@app.route("/api/temporary-animals", methods=["GET", "POST"])
def temporary_animals_api():
    """List or create temporary animal records.

    Enforces server-side that a temporary record can ONLY be created from a
    test sighting whose simulated matching outcome is 'Possible New Individual'.
    Never creates rows in the confirmed `elephants` catalogue.
    """
    if request.method == "GET":
        records = get_all_temporary_animals()
        return jsonify({
            "temporary_animals": [
                _serialize_temporary_animal(row) for row in records
            ],
            "count": len(records),
            "catalogue_notice": TEMP_NOT_IN_CATALOGUE_NOTICE
        }), 200

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = request.form

    source_sighting_id = str(payload.get("source_sighting_id", "")).strip()
    first_sighting_date = payload.get("first_sighting_date", "")
    data_status = payload.get("data_status", "SIMULATED")
    saved_files = []

    if not source_sighting_id:
        return jsonify({"error": "Source test sighting ID is required."}), 400

    try:
        _, _, eval_result = _evaluate_test_sighting_outcome(source_sighting_id)
        if eval_result["outcome"] != "Possible New Individual":
            return jsonify({
                "error": (
                    f"Temporary animal record creation is only allowed when the "
                    f"matching outcome is 'Possible New Individual' "
                    f"(current outcome: '{eval_result['outcome']}')."
                ),
                "outcome": eval_result["outcome"]
            }), 400

        photos, saved_files = _extract_three_photos_from_request("temp_first")
        created = create_temporary_animal(
            source_sighting_id=source_sighting_id,
            first_sighting_date=first_sighting_date,
            photos=photos,
            data_status=data_status
        )
        return jsonify({
            "temporary_animal": _serialize_temporary_animal(created),
            "sightings": [],
            "in_confirmed_catalogue": False,
            "catalogue_notice": TEMP_NOT_IN_CATALOGUE_NOTICE
        }), 201
    except PermissionError as error:
        status_code = 403
        response_body = {"error": str(error)}
    except ValueError as error:
        status_code = 400
        response_body = {"error": str(error)}
    except LookupError as error:
        status_code = 404
        response_body = {"error": str(error)}
    except sqlite3.IntegrityError as error:
        status_code = 409
        response_body = {"error": str(error)}

    _cleanup_saved_files(saved_files)
    return jsonify(response_body), status_code


@app.route("/api/temporary-animals/<temporary_code>", methods=["GET"])
def temporary_animal_detail_api(temporary_code):
    """Return one temporary animal record and its linked follow-up sightings."""
    bundle = get_temporary_animal_with_sightings(temporary_code)
    if bundle is None:
        return jsonify({
            "error": f"Temporary animal '{temporary_code}' not found."
        }), 404

    return jsonify({
        "temporary_animal": _serialize_temporary_animal(bundle["temporary_animal"]),
        "sightings": [
            _serialize_temporary_sighting(row) for row in bundle["sightings"]
        ],
        "in_confirmed_catalogue": False,
        "catalogue_notice": TEMP_NOT_IN_CATALOGUE_NOTICE
    }), 200


@app.route(
    "/api/temporary-animals/<temporary_code>/sightings",
    methods=["POST"]
)
def add_temporary_animal_sighting_api(temporary_code):
    """Add a later-day second sighting linked to a temporary animal."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = request.form

    sighting_date = payload.get("sighting_date", "")
    data_status = payload.get("data_status", "SIMULATED")
    saved_files = []

    try:
        photos, saved_files = _extract_three_photos_from_request("temp_second")
        saved = add_temporary_animal_sighting(
            temporary_code=temporary_code,
            sighting_date=sighting_date,
            photos=photos,
            data_status=data_status
        )
        bundle = get_temporary_animal_with_sightings(temporary_code)
        return jsonify({
            "sighting": _serialize_temporary_sighting(saved),
            "temporary_animal": _serialize_temporary_animal(
                bundle["temporary_animal"]
            ),
            "sightings": [
                _serialize_temporary_sighting(row)
                for row in bundle["sightings"]
            ],
            "in_confirmed_catalogue": False,
            "catalogue_notice": TEMP_NOT_IN_CATALOGUE_NOTICE
        }), 201
    except ValueError as error:
        status_code = 400
        response_body = {"error": str(error)}
    except LookupError as error:
        status_code = 404
        response_body = {"error": str(error)}

    for filename in saved_files:
        file_path = get_image_path(filename)
        if file_path and os.path.isfile(file_path):
            os.remove(file_path)

    return jsonify(response_body), status_code


@app.route(
    "/api/temporary-animals/<temporary_code>/confirm",
    methods=["POST"]
)
def confirm_temporary_animal_api(temporary_code):
    """Explicit human confirmation or rejection for a temporary animal.

    Does NOT insert into the confirmed `elephants` catalogue.
    """
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = request.form

    decision = payload.get("decision", "")
    reviewer = payload.get("reviewer")
    note = payload.get("note")

    try:
        updated = record_temporary_animal_confirmation(
            temporary_code=temporary_code,
            decision=decision,
            reviewer=reviewer,
            note=note
        )
        bundle = get_temporary_animal_with_sightings(temporary_code)
        return jsonify({
            "temporary_animal": _serialize_temporary_animal(updated),
            "sightings": [
                _serialize_temporary_sighting(row)
                for row in bundle["sightings"]
            ],
            "in_confirmed_catalogue": False,
            "catalogue_notice": TEMP_NOT_IN_CATALOGUE_NOTICE
        }), 200
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except LookupError as error:
        return jsonify({"error": str(error)}), 404


# --------------------------------------------------
# TEMPORARY NEW-ANIMAL HTML WORKFLOW PAGES
# --------------------------------------------------

@app.route("/temporary-animals", methods=["GET"])
def temporary_animals_list():
    """Display all temporary animal records separately from the catalogue."""
    records = get_all_temporary_animals()
    enriched = []
    for row in records:
        sightings = get_temporary_animal_sightings(row["temporary_code"])
        enriched.append({
            "record": row,
            "sighting_count": len(sightings)
        })
    return render_template(
        "temporary_animals.html",
        temporary_animals=enriched,
        catalogue_notice=TEMP_NOT_IN_CATALOGUE_NOTICE
    )


@app.route("/temporary-animals/create/<sighting_id>", methods=["GET", "POST"])
def create_temporary_animal_page(sighting_id):
    """Create a temporary animal record from a Possible New Individual sighting."""
    try:
        sighting, _, eval_result = _evaluate_test_sighting_outcome(sighting_id)
    except LookupError:
        flash(f"Test sighting '{sighting_id}' not found.", "error")
        return redirect(url_for("mock_matching"))
    except PermissionError as error:
        flash(str(error), "error")
        return redirect(url_for("mock_matching"))
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("mock_matching"))

    if eval_result["outcome"] != "Possible New Individual":
        flash(
            f"Cannot create a temporary animal record for '{sighting_id}': "
            f"only 'Possible New Individual' results qualify "
            f"(current outcome: {eval_result['outcome']}).",
            "error"
        )
        return redirect(url_for("mock_matching"))

    next_code = generate_next_temporary_code()
    default_date = sighting["sighting_date"] or date.today().isoformat()

    if request.method == "POST":
        first_sighting_date = request.form.get("first_sighting_date", "").strip()
        data_status = request.form.get("data_status", "SIMULATED").strip().upper()
        saved_files = []

        try:
            photos, saved_files = _extract_three_photos_from_request("temp_first")
            created = create_temporary_animal(
                source_sighting_id=sighting_id,
                first_sighting_date=first_sighting_date,
                photos=photos,
                data_status=data_status
            )
            flash(
                f"Temporary animal record {created['temporary_code']} created "
                "with status 'Pending confirmation'. It has NOT been added to "
                "the confirmed elephant catalogue.",
                "success"
            )
            return redirect(
                url_for(
                    "temporary_animal_detail",
                    temporary_code=created["temporary_code"]
                )
            )
        except (ValueError, LookupError, sqlite3.IntegrityError) as error:
            _cleanup_saved_files(saved_files)
            flash(str(error), "error")
            default_date = first_sighting_date or default_date
            return render_template(
                "create_temporary_animal.html",
                sighting=sighting,
                next_code=generate_next_temporary_code(),
                default_date=default_date,
                selected_data_status=data_status,
                valid_data_statuses=VALID_TEMP_DATA_STATUSES
            ), 400

    return render_template(
        "create_temporary_animal.html",
        sighting=sighting,
        next_code=next_code,
        default_date=default_date,
        selected_data_status="SIMULATED",
        valid_data_statuses=VALID_TEMP_DATA_STATUSES
    )


@app.route("/temporary-animals/<temporary_code>", methods=["GET"])
def temporary_animal_detail(temporary_code):
    """Display one temporary animal record, its photographs, and follow-up sightings."""
    bundle = get_temporary_animal_with_sightings(temporary_code)
    if bundle is None:
        flash(f"Temporary animal '{temporary_code}' not found.", "error")
        return redirect(url_for("temporary_animals_list"))

    return render_template(
        "temporary_animal_detail.html",
        animal=bundle["temporary_animal"],
        sightings=bundle["sightings"],
        catalogue_notice=TEMP_NOT_IN_CATALOGUE_NOTICE
    )


@app.route(
    "/temporary-animals/<temporary_code>/add-sighting",
    methods=["GET", "POST"]
)
def add_temporary_sighting_page(temporary_code):
    """Add a strictly later-day second sighting for a temporary animal."""
    bundle = get_temporary_animal_with_sightings(temporary_code)
    if bundle is None:
        flash(f"Temporary animal '{temporary_code}' not found.", "error")
        return redirect(url_for("temporary_animals_list"))

    animal = bundle["temporary_animal"]

    if request.method == "POST":
        sighting_date = request.form.get("sighting_date", "").strip()
        data_status = request.form.get("data_status", "SIMULATED").strip().upper()
        saved_files = []

        try:
            photos, saved_files = _extract_three_photos_from_request("temp_second")
            add_temporary_animal_sighting(
                temporary_code=animal["temporary_code"],
                sighting_date=sighting_date,
                photos=photos,
                data_status=data_status
            )
            flash(
                f"Second sighting ({sighting_date}) saved for "
                f"{animal['temporary_code']}. Status is now 'Eligible for "
                "Human Confirmation'. It has NOT been automatically confirmed "
                "or added to the confirmed catalogue.",
                "success"
            )
            return redirect(
                url_for(
                    "temporary_animal_detail",
                    temporary_code=animal["temporary_code"]
                )
            )
        except (ValueError, LookupError) as error:
            _cleanup_saved_files(saved_files)
            flash(str(error), "error")
            return render_template(
                "add_temporary_sighting.html",
                animal=animal,
                entered_date=sighting_date,
                selected_data_status=data_status,
                valid_data_statuses=VALID_TEMP_DATA_STATUSES
            ), 400

    return render_template(
        "add_temporary_sighting.html",
        animal=animal,
        entered_date="",
        selected_data_status=animal["data_status"],
        valid_data_statuses=VALID_TEMP_DATA_STATUSES
    )


@app.route(
    "/temporary-animals/<temporary_code>/confirm",
    methods=["GET", "POST"]
)
def confirm_temporary_animal_page(temporary_code):
    """Explicit human confirmation or rejection page for a temporary animal."""
    bundle = get_temporary_animal_with_sightings(temporary_code)
    if bundle is None:
        flash(f"Temporary animal '{temporary_code}' not found.", "error")
        return redirect(url_for("temporary_animals_list"))

    animal = bundle["temporary_animal"]
    sightings = bundle["sightings"]

    if request.method == "POST":
        decision = request.form.get("decision", "").strip()
        reviewer = request.form.get("reviewer", "").strip()
        note = request.form.get("note", "").strip()

        if not reviewer:
            flash("Please enter a reviewer identity before submitting.", "error")
            return render_template(
                "confirm_temporary_animal.html",
                animal=animal,
                sightings=sightings,
                identity_note=UNVERIFIED_IDENTITY_NOTE,
                catalogue_notice=TEMP_NOT_IN_CATALOGUE_NOTICE
            ), 400

        try:
            updated = record_temporary_animal_confirmation(
                temporary_code=animal["temporary_code"],
                decision=decision,
                reviewer=reviewer,
                note=note
            )
            if updated["confirmation_status"] == "Confirmed":
                flash(
                    f"Temporary identity {updated['temporary_code']} has been "
                    "explicitly confirmed. It remains a separate temporary "
                    "record and was NOT added to the confirmed elephant catalogue.",
                    "success"
                )
            else:
                flash(
                    f"Confirmation rejected for {updated['temporary_code']}. "
                    "All photographs, sighting records, and decision history "
                    "have been preserved.",
                    "success"
                )
            return redirect(
                url_for(
                    "temporary_animal_detail",
                    temporary_code=updated["temporary_code"]
                )
            )
        except (ValueError, LookupError) as error:
            flash(str(error), "error")
            return render_template(
                "confirm_temporary_animal.html",
                animal=animal,
                sightings=sightings,
                identity_note=UNVERIFIED_IDENTITY_NOTE,
                catalogue_notice=TEMP_NOT_IN_CATALOGUE_NOTICE
            ), 400

    return render_template(
        "confirm_temporary_animal.html",
        animal=animal,
        sightings=sightings,
        identity_note=UNVERIFIED_IDENTITY_NOTE,
        catalogue_notice=TEMP_NOT_IN_CATALOGUE_NOTICE
    )


# --------------------------------------------------
# ERROR HANDLERS
# --------------------------------------------------

@app.errorhandler(413)
def file_too_large(error):
    flash(
        "The uploaded image is too large. Maximum size is 10 MB.",
        "error"
    )
    return redirect(url_for("add"))


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":
    app.run(
        debug=True,
        host="127.0.0.1",
        port=5000
    )
