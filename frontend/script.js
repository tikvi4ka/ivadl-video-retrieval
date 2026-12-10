const API_BASE = window.API_BASE || "http://localhost:5000";

const openBtn = document.getElementById('openSidebarBtn');
const closeBtn = document.getElementById('closeSidebarBtn');
const sidebar = document.getElementById('sidebarMenu');

if (openBtn && closeBtn && sidebar) {
    openBtn.addEventListener('click', () => sidebar.classList.add('active'));
    closeBtn.addEventListener('click', () => sidebar.classList.remove('active'));
}

// Display the user input as the heading for the results
const searchHeading = document.getElementById('searchHeading');
const urlParams = new URLSearchParams(window.location.search);
const searchQuery = urlParams.get('query');
if (searchQuery) {
    searchHeading.textContent = `»${searchQuery}«`;
} else {
    searchHeading.textContent = "No search query provided.";
}

const queryTextarea = document.getElementById('queryTextarea');
const requeryBtn = document.getElementById('requeryBtn');

if (queryTextarea && searchQuery) {
    queryTextarea.value = decodeURIComponent(searchQuery.replace(/\+/g, ' '));
}

if (requeryBtn) {
    requeryBtn.addEventListener('click', () => {
        const newQuery = queryTextarea.value.trim();
        if (!newQuery) return;

        const params = new URLSearchParams(window.location.search);
        params.set('query', newQuery);
        window.history.replaceState({}, '', `${window.location.pathname}?${params}`);

        if (searchHeading) searchHeading.textContent = `»${newQuery}«`;
        runSearch(newQuery);
        sidebar.classList.remove('active');
    });
}

const mainImg = document.getElementById('mainFeaturedVideo');
const strip = document.getElementById('thumbnailStrip');
const stripText = document.getElementById('thumbnailStripText');
const noResults = document.getElementById('noResults');
const metaVideoId = document.getElementById('metaVideoId');
const metaShotId = document.getElementById('metaShotId');
const metaFrame = document.getElementById('metaFrame');
const metaStartMs = document.getElementById('metaStartMs');
const metaEndMs = document.getElementById('metaEndMs');
const metaScore = document.getElementById('metaScore');
const submitBtn = document.getElementById('submitBtn');
const submitStatus = document.getElementById('submitStatus');
const evalSelect = document.getElementById('evalSelect');

let selectedResult = null;

function keyframeUrl(absolutePath) {
    return `${API_BASE}/keyframe?path=${encodeURIComponent(absolutePath)}`;
}

function selectResult(r) {
    selectedResult = r;
    // Update meta fields
    if (metaVideoId) metaVideoId.textContent = r.video_id;
    if (metaShotId) metaShotId.textContent = r.shot_id;
    if (metaFrame) metaFrame.textContent = r.frame_number;
    if (metaStartMs) metaStartMs.textContent = r.start_ms ?? "—";
    if (metaEndMs) metaEndMs.textContent = r.end_ms ?? "—";
    if (metaScore) metaScore.textContent = r.score.toFixed(4);
    if (submitBtn) submitBtn.disabled = false;
    if (noResults) noResults.style.display = "none";

    // Load video
    try {
        const videoPlayer = document.getElementById('mainFeaturedVideo');
        videoPlayer.style.display = 'block';
        videoPlayer.src = `${API_BASE}/stream_video?video_id=${r.video_id}`;
        
        const targetSecond = r.frame_number / r.fps;

        videoPlayer.addEventListener('error', function(e) {
            console.error('Video failed to load:', e);
            videoPlayer.style.display = 'none';
        }, { once: true });

        videoPlayer.addEventListener('loadedmetadata', function () {
            // Adjust the video size to fit the container
            const aspectRatio = videoPlayer.videoWidth / videoPlayer.videoHeight;
            const containerHeight = videoPlayer.parentElement.offsetHeight;
            const containerWidth = videoPlayer.parentElement.offsetWidth;
            const naturalWidth = containerHeight * aspectRatio;
            videoPlayer.style.height = containerHeight + 'px';
            videoPlayer.style.width = Math.min(naturalWidth, containerWidth) + 'px';

            // Jump to the exact frame
            videoPlayer.currentTime = targetSecond;
        }, { once: true });

    } catch (err) {
        console.error('Video player error:', err);
    }
    
}

function renderStrip(stripEl, results) {
    if (!stripEl) return;
    stripEl.innerHTML = "";

    if (results.length === 0) {
        stripEl.innerHTML = "<p class='scroll-placeholder'>No results.</p>";
        return;
    }

    results.forEach((r, idx) => {

        const img = document.createElement("img");
        img.className = "suggestedVideos";
        img.alt = `Result ${idx + 1}: video ${r.video_id}`;
        img.title = `Video ${r.video_id} · Shot ${r.shot_id} · Score ${r.score.toFixed(3)}`;

        const frameUrl = `${API_BASE}/frame?video_id=${r.video_id}&shot_id=${r.shot_id}&frame_number=${r.frame_number}`;
        img.src = frameUrl;
        img.onerror = () => {
            img.onerror = null;
            const placeholder = document.createElement("div");
            placeholder.className = "suggestedVideos thumb-placeholder";
            placeholder.textContent = `#${idx + 1} · Video ${r.video_id} · Shot ${r.shot_id}`;
            placeholder.addEventListener("click", () => {
                document.querySelectorAll(".suggestedVideos")
                        .forEach(el => el.classList.remove("active-thumb"));
                placeholder.classList.add("active-thumb");
                selectResult(r);
            });
            img.replaceWith(placeholder);
        };

        img.addEventListener("click", () => {
            document.querySelectorAll(".suggestedVideos")
                    .forEach(el => el.classList.remove("active-thumb"));
            img.classList.add("active-thumb");
            selectResult(r);
        });

        stripEl.appendChild(img);
    });
}

let currentQuestion = "";
let lastSuggestedFor = "";


async function suggestVqaAnswer() {
    const questionInput = document.getElementById('vqaQuestionInput');
    const vqaText = document.getElementById('vqaText');
    if (!questionInput || !vqaText) return;

    const question = questionInput.value.trim();
    if (!question) {
        alert("Paste the question from the DRES screen first!");
        return;
    }

    vqaText.value = "Thinking ...";
    try {
        const resp = await fetch(`${API_BASE}/api/vqa_suggest`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ question }),
        });
        const data = await resp.json();
        if (data.error) {
            vqaText.value = "";
            console.error("VQA suggest error:", data.error);
            alert("Suggest failed: " + data.error);
        } else {
            vqaText.value = data.answer || "";
            console.log("VQA frames used:", data.frames_used);
        }
    } catch (err) {
        vqaText.value = "";
        console.error("VQA suggest failed:", err);
    }
}

async function syncUIToSelectedEval() {
    if (!evalSelect || !evalSelect.value) return;
    try {
        const resp = await fetch(`${API_BASE}/api/task?eval_id=${encodeURIComponent(evalSelect.value)}`);
        const taskData = await resp.json();
        const kisSection = document.querySelector('.actionGroup');
    } catch (err) {
        console.error("Could not sync UI to selected eval:", err);
    }
}

if (evalSelect) {
    evalSelect.addEventListener('change', syncUIToSelectedEval);
}


// Handle VQA Submission
const suggestVqaBtn = document.getElementById('suggestVqaBtn');
if (suggestVqaBtn) {
    suggestVqaBtn.addEventListener('click', suggestVqaAnswer);
}

const submitVqaBtn = document.getElementById('submitVqaBtn');
const vqaText = document.getElementById('vqaText');
if (submitVqaBtn) {
    submitVqaBtn.addEventListener('click', async () => {
        const answer = vqaText.value.trim();
        if (!answer) return alert("Please type or confirm an answer!");

        const evalSelectEl = document.getElementById('evalSelect');
        const chosenEvalId = evalSelectEl ? evalSelectEl.value : null;

        submitVqaBtn.disabled = true;
        try {
            const resp = await fetch(`${API_BASE}/api/submit`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ text: answer, eval_id: chosenEvalId })
            });
            const data = await resp.json();

            if (resp.ok) {
                let dresData = data.dres_response;
                if (typeof dresData === 'string') {
                    dresData = JSON.parse(dresData);
                }

                if (dresData && dresData.submission === "CORRECT") {
                    alert("Correct VQA submission!");
                    window.location.href = `submitted.html?msg=${encodeURIComponent(dresData.description || 'VQA Answer Accepted')}`;
                } else {
                    alert("Response: " + (dresData?.description || JSON.stringify(data)));
                }
            } else {
                alert("Submission failed: " + (data.error || resp.status));
            }
        } catch (err) {
            alert("Error: " + err.message);
        } finally {
            submitVqaBtn.disabled = false;
        }
    });
}

async function runSearch(query) {
    if (!strip) return;
    strip.innerHTML = "<p class='scroll-placeholder'>Searching ...</p>";

    try {
        const resp = await fetch(`${API_BASE}/api/search`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ query, limit: 10 }),
        });
        if (!resp.ok) throw new Error(`Server returned ${resp.status}`);
        const data = await resp.json();

        const visualResults = data.visual ?? data.results ?? [];
        const textResults = data.text ?? [];

        renderStrip(strip, visualResults);
        if (stripText) renderStrip(stripText, textResults);

        if (visualResults.length > 0) {
            selectResult(visualResults[0]);
            const firstThumb = strip.querySelector(".suggestedVideos");
            if (firstThumb) firstThumb.classList.add("active-thumb");
        } else if (textResults.length > 0) {
            selectResult(textResults[0]);
        } else {
            if (mainImg) mainImg.style.display = "none";
            if (noResults) noResults.style.display = "block";
        }
    } catch (err) {
        if (searchHeading) searchHeading.textContent = "Search failed.";
        if (strip) strip.innerHTML = `<p class='scroll-placeholder'>Error: ${err.message}</p>`;
        console.error(err);
    }
}

// Load evaluations into dropdown

if (evalSelect) {
    fetch(`${API_BASE}/api/dres/evaluations`)
        .then(r => r.json())
        .then(data => {
            data.evaluations.forEach(ev => {
                const option = document.createElement('option');
                option.value = ev.id;
                option.textContent = ev.name;
                evalSelect.appendChild(option);
            });
            syncUIToSelectedEval();
        })
        .catch(err => console.error('Failed to load evaluations:', err));
}

const setStartBtn = document.getElementById('setStartBtn');
const setEndBtn = document.getElementById('setEndBtn');

function currentPlayerMs() {
    return Math.round((mainImg?.currentTime ?? 0) * 1000);
}


if (setStartBtn) {
    setStartBtn.addEventListener('click', () => {
        if (!selectedResult) return;
        const ms = currentPlayerMs();
        selectedResult.start_ms = ms;
        if (metaStartMs) metaStartMs.textContent = ms;
    });
}

if (setEndBtn) {
    setEndBtn.addEventListener('click', () => {
        if (!selectedResult) return;
        const ms = currentPlayerMs();
        selectedResult.end_ms = ms;
        if (metaEndMs) metaEndMs.textContent = ms;
    });
}

if (submitBtn) {
    submitBtn.addEventListener("click", async () => {
        const chosenEvalId = evalSelect ? evalSelect.value : null;
        if (!chosenEvalId) return alert("Pick an evaluation first.");

        submitBtn.disabled = true;
        submitStatus.textContent = "Checking task type…";
        submitStatus.style.display = "block";

        try {
            const taskResp = await fetch(`${API_BASE}/api/task?eval_id=${encodeURIComponent(chosenEvalId)}`);
            const taskData = await taskResp.json();

            let payload;
            if (taskData.type === "VQA") {
                const answer = vqaText.value.trim();
                if (!answer) {
                    submitStatus.textContent = "Type or confirm an answer first.";
                    submitBtn.disabled = false;
                    return;
                }
                payload = { text: answer, eval_id: chosenEvalId };
            } else if (taskData.type === "KIS") {
                if (!selectedResult) {
                    submitStatus.textContent = "Pick a video result first.";
                    submitBtn.disabled = false;
                    return;
                }
                payload = {
                    video_id: selectedResult.video_id,
                    start_ms: selectedResult.start_ms ?? 0,
                    end_ms: selectedResult.end_ms ?? selectedResult.start_ms ?? 0,
                    eval_id: chosenEvalId,
                };
            } else {
                submitStatus.textContent = `No active task on this evaluation (${taskData.type}).`;
                submitBtn.disabled = false;
                return;
            }

            submitStatus.textContent = "Submitting to DRES…";
            const resp = await fetch(`${API_BASE}/api/submit`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            const data = await resp.json();

            if (resp.ok) {
                let dresData = data.dres_response;
                if (typeof dresData === 'string') dresData = JSON.parse(dresData);

                if (dresData?.submission === "CORRECT") {
                    submitStatus.textContent = "Correct submission!";
                    setTimeout(() => {
                        window.location.href = `submitted.html?msg=${encodeURIComponent(dresData.description || '')}`;
                    }, 1500);
                } else {
                    submitStatus.textContent = dresData?.description || 'Submission processed.';
                    submitBtn.disabled = false;
                }
            } else {
                submitStatus.textContent = `Error: ${data.error ?? resp.status}`;
                submitBtn.disabled = false;
            }
        } catch (err) {
            submitStatus.textContent = `Network error: ${err.message}`;
            submitBtn.disabled = false;
        }
    });
}

if (searchQuery && strip) {
    runSearch(searchQuery);
}