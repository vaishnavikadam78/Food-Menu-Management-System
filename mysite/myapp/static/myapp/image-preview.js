document.querySelectorAll(".image-upload input[type='file']").forEach(function (input) {
    const upload = input.closest(".image-upload");
    const preview = upload.querySelector(".image-preview");
    const fallback = upload.querySelector(".image-fallback");
    const fileName = upload.querySelector(".image-file-name");
    const clear = upload.querySelector("input[type='checkbox']");
    const currentPreview = preview.innerHTML;

    input.addEventListener("change", function () {
        if (!input.files.length) return;
        if (clear) clear.checked = false;
        fileName.textContent = input.files[0].name;
        preview.innerHTML = "";
        const image = document.createElement("img");
        image.src = URL.createObjectURL(input.files[0]);
        image.className = preview.dataset.imageClass;
        image.alt = "Image preview";
        preview.appendChild(image);
        preview.classList.remove("hidden");
        fallback.classList.add("hidden");
    });

    if (clear) {
        clear.addEventListener("change", function () {
            if (clear.checked) {
                input.value = "";
                fileName.textContent = "No file selected";
                preview.classList.add("hidden");
                fallback.classList.remove("hidden");
            } else {
                preview.innerHTML = currentPreview;
                preview.classList.remove("hidden");
                fallback.classList.add("hidden");
            }
        });
    }
});
