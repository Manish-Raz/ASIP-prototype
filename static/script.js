document.addEventListener("DOMContentLoaded", () => {
    const imageInputs = [
        { inputId: "left_image", previewId: "left_preview", empty: "Left view not provided" },
        { inputId: "right_image", previewId: "right_preview", empty: "Right view not provided" },
        { inputId: "front_image", previewId: "front_preview", empty: "Front view not provided" }
    ];

    imageInputs.forEach(({ inputId, previewId, empty }) => {
        const input = document.getElementById(inputId);
        const preview = document.getElementById(previewId);
        if (!input || !preview) return;

        input.addEventListener("change", function () {
            const file = this.files[0];
            if (!file) { preview.textContent = empty; return; }
            if (!file.type.startsWith("image/")) {
                preview.textContent = "Please select an image file";
                input.value = "";
                return;
            }
            const image = document.createElement("img");
            image.src = URL.createObjectURL(file);
            image.alt = "Selected reference image preview";
            preview.replaceChildren(image);
        });
    });

    const elephantSelect = document.getElementById("elephantSelect");
    const imageSlot = document.getElementById("imageSlot");
    const imagePreview = document.getElementById("imagePreview");
    const previewMessage = document.getElementById("previewMessage");
    const imageCaption = document.getElementById("imageCaption");
    const selectedView = document.getElementById("selectedView");

    function updatePreview() {
        if (!elephantSelect || !imageSlot || !imagePreview) return;
        const record = [...document.querySelectorAll(".elephant-image-record")]
            .find((item) => item.dataset.elephantId === elephantSelect.value);
        const source = record && imageSlot.value ? record.dataset[imageSlot.value] : "";
        const viewName = imageSlot.options[imageSlot.selectedIndex]?.text || "";

        if (source) {
            imagePreview.src = source;
            imagePreview.hidden = false;
            previewMessage.hidden = true;
            imageCaption.hidden = false;
            selectedView.textContent = viewName;
        } else {
            imagePreview.removeAttribute("src");
            imagePreview.hidden = true;
            previewMessage.hidden = false;
            imageCaption.hidden = true;
            const text = elephantSelect.value && imageSlot.value
                ? "No photograph is available in this view. Choose another view or update the record."
                : "Select a record and image view to inspect the evidence.";
            previewMessage.querySelector("p").textContent = text;
        }
    }

    if (elephantSelect && imageSlot) {
        elephantSelect.addEventListener("change", updatePreview);
        imageSlot.addEventListener("change", updatePreview);
        updatePreview();
    }

    const finalAssessment = document.getElementById("finalAssessment");
    const finalStatus = document.getElementById("finalStatus");
    const finalDescription = document.getElementById("finalDescription");
    const matchingText = document.getElementById("matchingText");
    const ratings = ["sharpness_result", "angle_rating", "lighting_result", "occlusion_rating"];

    function updateOutcome() {
        if (!finalAssessment) return;
        const values = ratings.map((name) => document.querySelector(`input[name="${name}"]:checked`)?.value);
        finalAssessment.classList.remove("is-limited", "is-retake");
        if (values.includes(undefined)) {
            finalStatus.textContent = "Awaiting ratings";
            finalDescription.textContent = "Complete all four checks to calculate the evidence status.";
            matchingText.textContent = "A result will appear after all checks are rated.";
        } else if (values.includes("Poor")) {
            finalAssessment.classList.add("is-retake");
            finalStatus.textContent = "Retake";
            finalDescription.textContent = "At least one quality check is Poor. Capture a new photograph before comparison.";
            matchingText.textContent = "Matching blocked — this image must be retaken.";
        } else if (values.includes("Limited")) {
            finalAssessment.classList.add("is-limited");
            finalStatus.textContent = "Limited Evidence";
            finalDescription.textContent = "The image has assessment limits that prevent it from proceeding to comparison.";
            matchingText.textContent = "Matching blocked — evidence is limited.";
        } else {
            finalStatus.textContent = "Ready to Compare";
            finalDescription.textContent = "All four quality checks are Good. The image is eligible to proceed to matching.";
            matchingText.textContent = "Eligible to proceed to matching.";
        }
    }

    ratings.forEach((name) => {
        document.querySelectorAll(`input[name="${name}"]`).forEach((input) => {
            input.addEventListener("change", () => {
                const card = input.closest(".check-card");
                const reason = card.querySelector(".reason-field");
                const textarea = reason.querySelector("textarea");
                const state = card.querySelector(".rating-state");
                const needsReason = input.value === "Limited" || input.value === "Poor";
                reason.style.display = needsReason ? "block" : "none";
                textarea.required = needsReason;
                if (!needsReason) textarea.value = "";
                card.classList.remove("is-good", "is-limited", "is-poor");
                card.classList.add(`is-${input.value.toLowerCase()}`);
                state.textContent = input.value;
                updateOutcome();
            });
        });
    });
    updateOutcome();

    document.querySelectorAll(".delete-record-form").forEach((form) => {
        form.addEventListener("submit", (event) => {
            const elephantId = form.dataset.elephantId || "this record";
            const confirmed = window.confirm(
                `Delete ${elephantId} and its quality review history? This cannot be undone.`
            );

            if (!confirmed) event.preventDefault();
        });
    });
});
