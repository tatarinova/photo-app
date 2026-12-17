const API_URL = "";

const gallery = document.getElementById("gallery");
const detailsPanel = document.getElementById("photoDetails");
const closeDetailsBtn = document.getElementById("closeDetailsBtn");
const detailPreview = document.getElementById("detailPreview");
const detailFilename = document.getElementById("detailFilename");
const detailDescription = document.getElementById("detailDescription");
const detailKeywords = document.getElementById("detailKeywords");
const detailModel = document.getElementById("detailModel");
const detailFullLink = document.getElementById("detailFullLink");

let activeCard = null;

function showPhotoDetails(photo, cardElement) {
    if (activeCard) {
        activeCard.classList.remove("selected");
    }
    activeCard = cardElement;
    activeCard.classList.add("selected");

    const openUrl = photo.watermark_url || photo.original_url || "#";

    detailPreview.src = photo.watermark_url || photo.thumbnail_url || "";
    detailPreview.alt = photo.filename || photo.photo_id;
    detailFilename.textContent = photo.filename || photo.photo_id;
    detailDescription.textContent = photo.ai_description || "No description available.";
    detailModel.textContent = photo.ai_model_id || "Unknown";
    detailFullLink.href = openUrl;

    // Mots-clés sous forme de badges
    detailKeywords.innerHTML = "";
    const keywords = Array.isArray(photo.ai_keywords) ? photo.ai_keywords : [];
    if (keywords.length === 0) {
        detailKeywords.textContent = "No keywords available.";
    } else {
        keywords.forEach(kw => {
            const tag = document.createElement("span");
            tag.className = "keyword-tag";
            tag.textContent = kw;
            detailKeywords.appendChild(tag);
        });
    }

    detailsPanel.classList.remove("hidden");
}

closeDetailsBtn.addEventListener("click", () => {
    detailsPanel.classList.add("hidden");
    if (activeCard) {
        activeCard.classList.remove("selected");
        activeCard = null;
    }
});


async function loadPhotos() {
    const response = await fetch(`${API_URL}/api/photos`);
    const data = await response.json();

    //const gallery = document.getElementById("gallery");

    gallery.innerHTML = "";
    activeCard = null;

    // data.photos.forEach(photo => {

    //     const card = document.createElement("div");

    //     card.className = "photo-card";
        
    //     const openUrl = photo.watermark_url || photo.original_url;

    //     card.innerHTML = `
    //         <a href="${openUrl}" target="_blank" rel="noopener noreferrer">
    //             <img src="${photo.thumbnail_url}" alt="${photo.filename}">
    //         </a>
    //     `;

    //     gallery.appendChild(card);
    // });

    (data.photos || []).forEach(photo => {
        const card = document.createElement("div");
        card.className = "photo-card";

        const img = document.createElement("img");
        img.src = photo.thumbnail_url || "";
        img.alt = photo.filename || photo.photo_id;

        card.appendChild(img);
        card.addEventListener("click", () => showPhotoDetails(photo, card));

        gallery.appendChild(card);
    });

}


async function uploadPhoto() {

    const input = document.getElementById("photoInput");

    if (!input.files.length) {
        return;
    }

    const formData = new FormData();

    formData.append("file", input.files[0]);

    await fetch(`${API_URL}/api/photos`, {
        method: "POST",
        body: formData
    });

    loadPhotos();
}



loadPhotos();
