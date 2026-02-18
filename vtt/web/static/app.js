// Select All / Deselect All for playlist checkboxes
document.addEventListener("DOMContentLoaded", function () {
    var selectAll = document.getElementById("select-all");
    var deselectAll = document.getElementById("deselect-all");

    if (selectAll) {
        selectAll.addEventListener("click", function () {
            toggleAll(true);
        });
    }
    if (deselectAll) {
        deselectAll.addEventListener("click", function () {
            toggleAll(false);
        });
    }

    updateSelectCount();
    syncHiddenInputs();
});

function toggleAll(checked) {
    var boxes = document.querySelectorAll(".video-checkbox");
    boxes.forEach(function (cb) {
        cb.checked = checked;
    });
    updateSelectCount();
    syncHiddenInputs();
}

function updateSelectCount() {
    var counter = document.getElementById("select-count");
    if (!counter) return;
    var checked = document.querySelectorAll(".video-checkbox:checked").length;
    var total = document.querySelectorAll(".video-checkbox").length;
    counter.textContent = checked + " / " + total + " selected";
}

// Enable/disable hidden title inputs based on checkbox state
function syncHiddenInputs() {
    document.querySelectorAll(".video-checkbox").forEach(function (cb) {
        var hidden = cb.closest("label").querySelector('input[type="hidden"]');
        if (hidden) {
            hidden.disabled = !cb.checked;
        }
    });
}

// Attach change listeners to checkboxes
document.addEventListener("change", function (e) {
    if (e.target.classList.contains("video-checkbox")) {
        updateSelectCount();
        syncHiddenInputs();
    }
});

// AJAX polling for job status
var pollTimer = null;

function startPolling() {
    fetchJobs();
    pollTimer = setInterval(fetchJobs, 3000);
}

function fetchJobs() {
    fetch("/api/jobs")
        .then(function (r) { return r.json(); })
        .then(function (jobs) {
            renderJobs(jobs);
            // Stop polling if all jobs are done or failed
            var active = jobs.some(function (j) {
                return j.status === "pending" || j.status === "running";
            });
            if (!active && jobs.length > 0 && pollTimer) {
                clearInterval(pollTimer);
                pollTimer = null;
            }
        })
        .catch(function () {});
}

function renderJobs(jobs) {
    var container = document.getElementById("jobs-container");
    if (!container) return;

    if (jobs.length === 0) {
        container.innerHTML = '<p class="no-jobs">No jobs yet. Go to the home page to start transcribing.</p>';
        return;
    }

    var html = "";
    jobs.forEach(function (job) {
        var lastMsg = job.progress.length > 0 ? job.progress[job.progress.length - 1] : "";
        html += '<article class="job-card">';
        html += '<div class="job-header">';
        html += '<span class="source-badge ' + (job.source_type || "youtube") + '">' + (job.source_type || "youtube") + '</span> ';
        html += "<strong>" + escapeHtml(job.title) + "</strong>";
        html += '<span class="job-status ' + job.status + '">' + job.status + "</span>";
        html += "</div>";

        if (lastMsg) {
            html += '<div class="job-progress">' + escapeHtml(lastMsg) + "</div>";
        }
        if (job.error) {
            html += '<div class="job-progress" style="color:#721c24">' + escapeHtml(job.error) + "</div>";
        }
        if (job.output_path) {
            html += '<div class="job-progress">Saved: ' + escapeHtml(job.output_path) + "</div>";
        }

        html += "</article>";
    });

    container.innerHTML = html;
}

function escapeHtml(text) {
    var div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}
