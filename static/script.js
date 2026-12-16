
// Get all three image inputs
const imageInputs = [
    {
        inputId: "left_image",
        previewId: "left_preview"
    },
    {
        inputId: "right_image",
        previewId: "right_preview"
    },
    {
        inputId: "front_image",
        previewId: "front_preview"
    }
];

// Image preview functionality
imageInputs.forEach((item) => {

    const input = document.getElementById(item.inputId);
    const preview = document.getElementById(item.previewId);

    if (!input || !preview) return;

    input.addEventListener("change", function () {

        const file = this.files[0];

        if (!file) {
            preview.textContent = "Image not provided";
            return;
        }

        if (!file.type.startsWith("image/")) {
            preview.textContent = "Please select an image file";
            input.value = "";
            return;
        }

        const imageURL = URL.createObjectURL(file);

        preview.innerHTML = "";

        const img = document.createElement("img");
        img.src = imageURL;
        img.alt = "Selected reference image preview";

        preview.appendChild(img);
    });

});

// Form submission is handled by Flask.
// Do not use event.preventDefault() here.

// Automatically remove toast messages after 4 seconds
document.querySelectorAll(".toast-message").forEach((toast) => {
    setTimeout(() => {
        toast.style.transition = "opacity 0.4s ease";
        toast.style.opacity = "0";

        setTimeout(() => {
            toast.remove();
        }, 400);
    }, 4000);
});
