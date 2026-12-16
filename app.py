
import os
import sqlite3
import cv2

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
    save_image_quality,
    get_quality_checks
)


app = Flask(__name__)

app.secret_key = "elephantbook-development-key"

UPLOAD_FOLDER = os.path.join("static", "uploads")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Initialise database without deleting existing records
init_db()


# ---------------------------------
# IMAGE UPLOAD HELPERS
# ---------------------------------

def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def save_image(file, image_name):

    if file and file.filename:

        if not allowed_file(file.filename):
            raise ValueError(
                "Only PNG, JPG, JPEG and WEBP images are allowed."
            )

        filename = secure_filename(file.filename)

        if not filename:
            raise ValueError("Invalid image filename.")

        unique_filename = f"{image_name}_{filename}"

        filepath = os.path.join(
            app.config["UPLOAD_FOLDER"],
            unique_filename
        )

        file.save(filepath)

        return unique_filename

    return None


# ---------------------------------
# OPTIONAL AUTOMATIC IMAGE MEASURES
# ---------------------------------

def analyze_image(image_path):

    image = cv2.imread(image_path)

    if image is None:
        raise ValueError("Unable to read this image.")

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Supporting sharpness measurement
    sharpness = cv2.Laplacian(
        gray,
        cv2.CV_64F
    ).var()

    # Supporting brightness measurement
    brightness = gray.mean()

    # Supporting contrast measurement
    contrast = gray.std()

    return {
        "sharpness_score": round(float(sharpness), 2),
        "brightness_score": round(float(brightness), 2),
        "contrast_score": round(float(contrast), 2)
    }


# ---------------------------------
# FINAL QUALITY DECISION
# ---------------------------------

def decide_quality(sharpness, angle, lighting, occlusion):

    ratings = {
        "Sharpness": sharpness,
        "Viewing angle": angle,
        "Lighting": lighting,
        "Occlusion": occlusion
    }

    reasons = []

    # Any Poor rating means Retake
    if "Poor" in ratings.values():
        status = "Retake"

    # At least one Limited and no Poor
    elif "Limited" in ratings.values():
        status = "Limited Evidence"

    # All four ratings are Good
    else:
        status = "Ready to Compare"

    # Collect reasons for every non-Good rating
    for check, rating in ratings.items():

        if rating != "Good":
            reasons.append(f"{check}: {rating}")

    if reasons:
        reason = "; ".join(reasons)
    else:
        reason = "All four quality checks are Good."

    matching_allowed = (
        1 if status == "Ready to Compare" else 0
    )

    return status, matching_allowed, reason


# ---------------------------------
# DASHBOARD
# ---------------------------------

@app.route("/")
def dashboard():

    elephants = get_all_elephants()

    total_elephants = len(elephants)

    total_images = sum(
        sum(
            1 for field in [
                "left_image",
                "right_image",
                "front_image"
            ] if elephant[field]
        )
        for elephant in elephants
    )

    total_sightings = sum(
        1 for elephant in elephants
        if elephant["sighting_date"]
    )

    return render_template(
        "index.html",
        elephants=elephants,
        total_elephants=total_elephants,
        total_images=total_images,
        total_sightings=total_sightings
    )


# ---------------------------------
# ADD ELEPHANT
# ---------------------------------

@app.route("/add", methods=["GET", "POST"])
def add_elephant_page():

    if request.method == "POST":

        try:

            elephant_id = request.form.get(
                "elephant_id", ""
            ).strip()

            data_status = request.form.get(
                "data_status", "SIMULATED"
            )

            if not elephant_id:
                flash("Elephant ID is required.", "error")
                return redirect(url_for("add_elephant_page"))

            if data_status not in ["SIMULATED", "AUTHORIZED"]:
                flash("Invalid data status.", "error")
                return redirect(url_for("add_elephant_page"))

            left_image = save_image(
                request.files.get("left_image"),
                "left"
            )

            right_image = save_image(
                request.files.get("right_image"),
                "right"
            )

            front_image = save_image(
                request.files.get("front_image"),
                "front"
            )

            data = {
                "elephant_id": elephant_id,
                "data_status": data_status,
                "left_image": left_image,
                "right_image": right_image,
                "front_image": front_image,

                "ear_attribute": request.form.get(
                    "ear_attribute", "unknown"
                ),

                "scar_attribute": request.form.get(
                    "scar_attribute", "unknown"
                ),

                "tail_attribute": request.form.get(
                    "tail_attribute", "unknown"
                ),

                "tusk_attribute": request.form.get(
                    "tusk_attribute", "unknown"
                ),

                "sighting_date": request.form.get(
                    "sighting_date"
                ) or None
            }

            add_elephant(data)

            flash(
                "Elephant record saved successfully!",
                "success"
            )

            return redirect(url_for("dashboard"))

        except sqlite3.IntegrityError:

            flash(
                "Duplicate Elephant ID! This ID already exists.",
                "error"
            )

            return redirect(url_for("add_elephant_page"))

        except Exception:

            app.logger.exception(
                "Unable to save elephant record"
            )

            flash(
                "Could not save the record. Check the form and image files.",
                "error"
            )

            return redirect(url_for("add_elephant_page"))

    return render_template("add_elephant.html")


# ---------------------------------
# IMAGE QUALITY CHECK WORKBENCH
# ---------------------------------

@app.route("/quality-check", methods=["GET", "POST"])
def quality_check_page():

    elephants = get_all_elephants()

    if request.method == "POST":

        try:

            elephant_id = request.form.get(
                "elephant_id", ""
            ).strip()

            image_slot = request.form.get(
                "image_slot", ""
            )

            reviewer = request.form.get(
                "reviewer", ""
            ).strip()

            # Read all four ratings
            sharpness = request.form.get("sharpness_rating", "")
            angle = request.form.get("angle_rating", "")
            lighting = request.form.get("lighting_rating", "")
            occlusion = request.form.get("occlusion_rating", "")

            # Read all four reasons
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

            # Validate image slot
            if image_slot not in ["left", "right", "front"]:
                raise ValueError("Choose a valid photograph view.")

            # Validate reviewer
            if not reviewer:
                raise ValueError("Reviewer name is required.")

            # Validate all four ratings
            ratings = {
                "Sharpness": (sharpness, sharpness_reason),
                "Viewing angle": (angle, angle_reason),
                "Lighting": (lighting, lighting_reason),
                "Occlusion": (occlusion, occlusion_reason)
            }

            for check, (rating, reason) in ratings.items():

                if rating not in ["Good", "Limited", "Poor"]:
                    raise ValueError(
                        f"Choose a valid {check} rating."
                    )

                if rating in ["Limited", "Poor"] and not reason:
                    raise ValueError(
                        f"Please provide a reason for the {check} rating."
                    )

            # Find the selected elephant
            elephant = next(
                (
                    item for item in elephants
                    if item["elephant_id"] == elephant_id
                ),
                None
            )

            if elephant is None:
                raise ValueError("Elephant record not found.")

            # Get selected image
            image_filename = elephant[f"{image_slot}_image"]

            if not image_filename:
                raise ValueError(
                    "No photograph exists in the selected image slot."
                )

            image_path = os.path.join(
                app.config["UPLOAD_FOLDER"],
                image_filename
            )

            if not os.path.isfile(image_path):
                raise ValueError(
                    "The photograph file could not be found."
                )

            # Read image and calculate supporting measurements
            metrics = analyze_image(image_path)

            # Calculate final status using reviewer ratings
            final_status, matching_allowed, reason = decide_quality(
                sharpness,
                angle,
                lighting,
                occlusion
            )

            # Save the review date
            review_date = date.today().isoformat()

            # Prepare database record
            quality_data = {
                "elephant_id": elephant_id,
                "image_slot": image_slot,
                "image_filename": image_filename,

                "sharpness_score": metrics["sharpness_score"],
                "sharpness_result": sharpness,

                "angle_rating": angle,

                "brightness_score": metrics["brightness_score"],
                "contrast_score": metrics["contrast_score"],
                "lighting_result": lighting,

                "occlusion_rating": occlusion,

                "sharpness_reason": sharpness_reason,
                "angle_reason": angle_reason,
                "lighting_reason": lighting_reason,
                "occlusion_reason": occlusion_reason,

                "reviewer": reviewer,
                "review_date": review_date,

                "final_status": final_status,
                "matching_allowed": matching_allowed,
                "reason": reason
            }

            save_image_quality(quality_data)

            flash(
                f"Quality review saved successfully: {final_status}",
                "success"
            )

            return redirect(
                url_for(
                    "quality_check_page",
                    elephant_id=elephant_id
                )
            )

        except Exception as error:

            app.logger.exception("Quality review failed")

            flash(str(error), "error")

            return redirect(
                url_for(
                    "quality_check_page",
                    elephant_id=request.form.get("elephant_id", "")
                )
            )

    # Display saved reviews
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


# ---------------------------------
# RUN APPLICATION
# ---------------------------------

if __name__ == "__main__":
    app.run(debug=True)
