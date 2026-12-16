const API_URL = "";
const AUTH_STORAGE_KEY = "admin_basic_auth";

let queuedFiles = [];      // [{ id, file, previewUrl }]
let selectedPhotoIds = new Set();

function getAuthHeader() {
    const token = sessionStorage.getItem(AUTH_STORAGE_KEY);
    return token ? { "Authorization": `Basic ${token}` } : null;
}

function showAdminPanel() {
    document.getElementById("loginSection").classList.add("hidden");
    document.getElementById("adminPanel").classList.remove("hidden");
    loadAdminPhotos();
}

function showLoginPanel(errorMsg = "") {
    sessionStorage.removeItem(AUTH_STORAGE_KEY);
    selectedPhotoIds.clear();
    updateDeleteButtonVisibility();
    document.getElementById("adminPanel").classList.add("hidden");
    document.getElementById("loginSection").classList.remove("hidden");
    document.getElementById("loginError").textContent = errorMsg;
}

//Check first if credentials are accepted by the backend  
async function verifyCredentials(token) {
    const res = await fetch(`${API_URL}/api/photos/00000000-0000-0000-0000-000000000000`, {
        method: "DELETE",
        headers: { "Authorization": `Basic ${token}` }
    });
    // 401 = invalid credentials ; 404 = proper acces credentials
    return res.status !== 401;
}

// --- Connect / Disconnect ---
document.getElementById("loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const user = document.getElementById("username").value.trim();
    const pass = document.getElementById("password").value;
    const token = btoa(`${user}:${pass}`);

    const ok = await verifyCredentials(token);
    if (!ok) {
        showLoginPanel("Invalid login or password.");
        return;
    }

    sessionStorage.setItem(AUTH_STORAGE_KEY, token);
    document.getElementById("loginForm").reset();
    showAdminPanel();
});

document.getElementById("logoutBtn").addEventListener("click", () => {
    showLoginPanel();
});

// --- Upload & Drag & Drop multi files ---
const openUploadBtn = document.getElementById("openUploadBtn");
const uploadArea = document.getElementById("uploadArea");
const dropZone = document.getElementById("dropZone");
const fileListEl = document.getElementById("fileList");
const submitUploadBtn = document.getElementById("submitUploadBtn");
const uploadStatus = document.getElementById("uploadStatus");

openUploadBtn.addEventListener("click", () => {
    uploadArea.classList.toggle("hidden");
});

dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("dragover");
});

dropZone.addEventListener("dragleave", () => {
    dropZone.classList.remove("dragover");
});

dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("dragover");

    const droppedFiles = Array.from(e.dataTransfer.files || []).filter(f =>
        f.type.startsWith("image/")
    );

    droppedFiles.forEach(file => {
        queuedFiles.push({
            id: crypto.randomUUID(),
            file,
            previewUrl: URL.createObjectURL(file)
        });
    });

    renderFileQueue();
});

function renderFileQueue() {
    fileListEl.innerHTML = "";

    queuedFiles.forEach(item => {
        const li = document.createElement("li");
        li.className = "file-item";

        const sizeKb = (item.file.size / 1024).toFixed(1);
        li.innerHTML = `
            <img src="${item.previewUrl}" alt="${item.file.name}">
            <span>${item.file.name} (${sizeKb} Ko)</span>
            <button type="button" data-remove-id="${item.id}">Remove</button>
        `;

        li.querySelector("button").addEventListener("click", () => {
            URL.revokeObjectURL(item.previewUrl);
            queuedFiles = queuedFiles.filter(x => x.id !== item.id);
            renderFileQueue();
        });

        fileListEl.appendChild(li);
    });

    submitUploadBtn.classList.toggle("hidden", queuedFiles.length === 0);
}

submitUploadBtn.addEventListener("click", async () => {
    const authHeaders = getAuthHeader();
    if (!authHeaders) {
        showLoginPanel("Session expired. Please sign in again.");
        return;
    }
    if (!queuedFiles.length) return;

    submitUploadBtn.disabled = true;
    uploadStatus.textContent = `Sending ${queuedFiles.length} image(s)...`;

    let successCount = 0;
    for (const item of [...queuedFiles]) {
        const formData = new FormData();
        formData.append("file", item.file);

        const res = await fetch(`${API_URL}/api/photos`, {
            method: "POST",
            headers: authHeaders,
            body: formData
        });

        if (res.status === 401) {
            submitUploadBtn.disabled = false;
            showLoginPanel("Authentication failed.");
            return;
        }

        if (res.ok) {
            successCount++;
            URL.revokeObjectURL(item.previewUrl);
            queuedFiles = queuedFiles.filter(x => x.id !== item.id);
        }
    }

    renderFileQueue();
    submitUploadBtn.disabled = false;
    uploadStatus.textContent = `${successCount} photo(s) uploaded. Lambda processing may take a few seconds.`;
    await loadAdminPhotos();
});

// --- Upload & Multi-Select for Deletion ---
function updateDeleteButtonVisibility() {
    const toolbar = document.getElementById("adminToolbar");
    const countSpan = document.getElementById("selectedCount");
    countSpan.textContent = String(selectedPhotoIds.size);
    toolbar.classList.toggle("hidden", selectedPhotoIds.size === 0);
}

async function loadAdminPhotos() {
    const container = document.getElementById("adminPhotos");
    container.innerHTML = "Loading...";

    const res = await fetch(`${API_URL}/api/photos`);
    const data = await res.json();
    const photos = data.photos || [];

    selectedPhotoIds.clear();
    updateDeleteButtonVisibility();
    container.innerHTML = "";

    photos.forEach(photo => {
        const card = document.createElement("div");
        card.className = "admin-photo-card";

        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.value = photo.photo_id;

        checkbox.addEventListener("change", () => {
            if (checkbox.checked) {
                selectedPhotoIds.add(photo.photo_id);
            } else {
                selectedPhotoIds.delete(photo.photo_id);
            }
            updateDeleteButtonVisibility();
        });

        const imgSrc = photo.thumbnail_url || photo.original_url || "";
        card.innerHTML = `
            <img src="${imgSrc}" alt="${photo.filename || photo.photo_id}">
            <span>${photo.filename || photo.photo_id}</span>
        `;
        card.prepend(checkbox);
        container.appendChild(card);
    });
}

document.getElementById("deleteSelectedBtn").addEventListener("click", async () => {
    const authHeaders = getAuthHeader();
    if (!authHeaders) {
        showLoginPanel("Session expired. Please sign in again.");
        return;
    }
    if (selectedPhotoIds.size === 0) return;

    const idsToDelete = Array.from(selectedPhotoIds);
    if (!confirm(`Permanently delete ${idsToDelete.length} photo(s) ?`)) {
        return;
    }

    const deleteBtn = document.getElementById("deleteSelectedBtn");
    const deleteStatus = document.getElementById("deleteStatus");
    deleteBtn.disabled = true;
    deleteStatus.textContent = "Deleting...";

    let deletedCount = 0;
    for (const id of idsToDelete) {
        const res = await fetch(`${API_URL}/api/photos/${encodeURIComponent(id)}`, {
            method: "DELETE",
            headers: authHeaders
        });

        if (res.status === 401) {
            deleteBtn.disabled = false;
            showLoginPanel("Authentication failed.");
            return;
        }

        if (res.ok) {
            deletedCount++;
        }
    }

    deleteBtn.disabled = false;
    deleteStatus.textContent = `${deletedCount} photo(s) deleted.`;
    await loadAdminPhotos();
});

// When loading /admin, check whether a session is already active.
(async function init() {
    const token = sessionStorage.getItem(AUTH_STORAGE_KEY);
    if (token && await verifyCredentials(token)) {
        showAdminPanel();
    } else {
        showLoginPanel();
    }
})();