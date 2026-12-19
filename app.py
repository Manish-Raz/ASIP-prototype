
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
    flash
)
from werkzeug.utils import secure_filename

from database import (
    init_db,
    add_elephant,
    get_all_elephants,
    delete_elephant,
    save_image_quality,
    get_quality_checks,
    get_matching_queue,
    get_quality_check_by_id,
    can_enter_matching,
    save_simulated_test,
    get_simulated_test_results,
    can_simulated_test_enter_matching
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

    return render_template(
        "mock_matching.html",
        matching_queue=matching_queue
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
