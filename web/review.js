"use strict";

const POLL_MS = 2000;
const $ = (id) => document.getElementById(id);

// CSS class for each result value that the API returns.
const OUTCOME_CLASS = {
  "مستوفي": "passed",
  "متبقي الاختبار الشامل": "pending",
  "غير مستوفي": "failed",
  "تعذرت المراجعة": "unchecked",
};

const selection = { file: null, condition: null };
let conditions = [];
let activeIndex = -1;      // highlighted option in the condition menu
let job = null;            // last job response
let shownRows = 0;         // rows already in the table
let filter = "all";
let pollTimer = null;
let stopping = false;

/* ---------- API ---------- */
class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

async function api(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new ApiError("تعذر الاتصال بالخدمة. تأكد أنها تعمل ثم أعد المحاولة.", 0);
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof body?.detail === "string" ? body.detail : "حدث خطأ في الخدمة. أعد المحاولة.";
    throw new ApiError(detail, response.status);
  }
  return body;
}

/* ---------- Helpers ---------- */
// Student names come from an uploaded file: always insert them as text.
function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}

function showError(id, message) {
  $(id).textContent = message || "";
  $(id).hidden = !message;
}

const isRunning = () => job?.state === "running";

function updateStart() {
  $("start").disabled = !(selection.file && $("diploma").value && selection.condition);
}

// Lock the form and show the running state on the start button.
function setBusy(busy) {
  $("fields").disabled = busy;
  // Change the button only when the state changes, so polls do not restart the spinner.
  if (($("start").getAttribute("aria-busy") === "true") === busy) return;
  $("start").setAttribute("aria-busy", String(busy));
  if (busy) {
    const spinner = icon("spinner");
    spinner.classList.add("spin");
    $("start").replaceChildren(spinner, "جاري المراجعة");
  } else {
    $("start").replaceChildren("ابدأ المراجعة");
  }
}

/* ---------- File ---------- */
function setFile(file) {
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".xlsx")) {
    showError("form-error", "الملف يجب أن يكون بصيغة xlsx.");
    return;
  }
  showError("form-error", "");
  selection.file = file;
  $("file-name").textContent = file.name;
  $("drop").classList.add("filled");
  updateStart();
}

$("file").addEventListener("change", (e) => setFile(e.target.files[0]));
for (const type of ["dragover", "dragleave", "drop"]) {
  $("drop").addEventListener(type, (e) => {
    e.preventDefault();
    $("drop").classList.toggle("over", type === "dragover");
    if (type === "drop" && !$("fields").disabled) setFile(e.dataTransfer.files[0]);
  });
}
$("diploma").addEventListener("change", updateStart);

/* ---------- Condition menu ---------- */
function renderConditions() {
  $("conditions").replaceChildren(...conditions.map((c, i) => {
    const item = element("li");
    item.append(element("span", "", c.label));
    item.id = `condition-${i}`;
    item.setAttribute("role", "option");
    item.setAttribute("aria-selected", String(c.key === selection.condition));
    if (c.key === selection.condition) item.append(icon("check"));
    if (!c.enabled) {
      item.setAttribute("aria-disabled", "true");
      item.append(element("small", "", "قريبًا"));
    }
    item.addEventListener("click", () => chooseCondition(i));
    item.addEventListener("mousemove", () => highlight(i));
    return item;
  }));
}

function highlight(index) {
  activeIndex = index;
  [...$("conditions").children].forEach((li, i) => li.classList.toggle("active", i === index));
  $("conditions").setAttribute("aria-activedescendant", `condition-${index}`);
}

function openMenu(open) {
  $("conditions").hidden = !open;
  $("condition").setAttribute("aria-expanded", String(open));
  if (!open) return;
  const selected = conditions.findIndex((c) => c.key === selection.condition);
  highlight(selected >= 0 ? selected : conditions.findIndex((c) => c.enabled));
  $("conditions").focus();
  $("conditions").children[activeIndex]?.scrollIntoView({ block: "nearest" });
}

function chooseCondition(index) {
  const condition = conditions[index];
  if (!condition?.enabled) return;
  selection.condition = condition.key;
  $("condition-value").textContent = condition.label;
  renderConditions();
  openMenu(false);
  $("condition").focus();
  updateStart();
}

$("condition").addEventListener("click", () => openMenu($("conditions").hidden));
$("conditions").addEventListener("keydown", (e) => {
  const last = conditions.length - 1;
  const moves = {
    ArrowDown: Math.min(activeIndex + 1, last),
    ArrowUp: Math.max(activeIndex - 1, 0),
    Home: 0,
    End: last,
  };
  if (e.key in moves) {
    highlight(moves[e.key]);
    $("conditions").children[activeIndex].scrollIntoView({ block: "nearest" });
  } else if (e.key === "Enter" || e.key === " ") {
    chooseCondition(activeIndex);
  } else if (e.key === "Escape") {
    openMenu(false);
    $("condition").focus();
  } else {
    return;
  }
  e.preventDefault();
});
document.addEventListener("click", (e) => {
  if (!$("menu").contains(e.target)) openMenu(false);
});
$("menu").addEventListener("focusout", (e) => {
  if (e.relatedTarget && !$("menu").contains(e.relatedTarget)) openMenu(false);
});

/* ---------- Results ---------- */
function progressText() {
  const count = `${job.done} من ${job.total}`;
  if (isRunning()) {
    return stopping
      ? `تتوقف المراجعة بعد الطالب الحالي. تمت مراجعة ${count}.`
      : `جاري المراجعة: ${count}`;
  }
  return {
    completed: `اكتملت المراجعة: ${count}`,
    stopped: `أُوقفت المراجعة: ${count}`,
    failed: `توقفت المراجعة بسبب خطأ: ${count}`,
  }[job.state];
}

function renderFilters() {
  const options = [["all", "الكل"], ...Object.keys(OUTCOME_CLASS).map((o) => [o, o])];
  // Update in place, so keyboard focus survives each poll.
  if (!$("filters").children.length) {
    $("filters").append(...options.map(([value, label]) => {
      const button = element("button", "toggle", label);
      button.type = "button";
      button.append(element("b"));
      button.addEventListener("click", () => {
        filter = value;
        renderFilters();
        applyFilter();
      });
      return button;
    }));
  }
  options.forEach(([value], i) => {
    const button = $("filters").children[i];
    button.setAttribute("aria-pressed", String(value === filter));
    button.querySelector("b").textContent =
      value === "all" ? job.done : job.results.filter((r) => r.outcome === value).length;
  });
}

function applyFilter() {
  let visible = 0;
  for (const row of $("rows").children) {
    row.hidden = filter !== "all" && row.dataset.outcome !== filter;
    if (!row.hidden) visible += 1;
  }
  $("no-rows").hidden = visible > 0 || job.done === 0;
}

function resultRow(result) {
  const row = element("tr");
  row.dataset.outcome = result.outcome;

  const student = element("td");
  student.append(element("span", "name", result.name || "بدون اسم"));
  student.append(element("span", "id", result.student_id || "بدون رقم هوية"));

  const outcome = element("td");
  const badge = element("span", `badge ${OUTCOME_CLASS[result.outcome]}`);
  badge.append(icon(OUTCOME_CLASS[result.outcome]), result.outcome);
  outcome.append(badge);

  const reasons = element("td");
  if (result.reasons.length) {
    reasons.append(...result.reasons.map((r) => element("span", "reason", r)));
  } else {
    reasons.append(element("span", "none", "—"));
  }

  const status = element("td", result.status ? "" : "none", result.status || "—");

  const report = element("td");
  if (result.report_url) {
    const link = element("a", "btn btn-link", "عرض الصورة");
    link.href = result.report_url;
    link.target = "_blank";
    link.rel = "noopener";
    link.setAttribute("aria-label", `عرض صورة تقرير ${result.name || result.student_id}`);
    report.append(link);
  } else {
    report.append(element("span", "none", "—"));
  }

  row.append(student, outcome, reasons, status, report);
  return row;
}

function render() {
  const running = isRunning();
  $("empty").hidden = true;
  $("report").hidden = false;
  setBusy(running);
  $("results-title").textContent = `${job.diploma_name} — ${job.condition}`;
  $("progress-text").textContent = progressText();
  $("stop").hidden = !running;
  $("stop").disabled = stopping;
  $("export").hidden = job.done === 0;
  $("export").href = `/review/jobs/${job.id}/export`;
  showError("job-error", job.error);

  $("rows").append(...job.results.slice(shownRows).map(resultRow));
  shownRows = job.results.length;
  renderFilters();
  applyFilter();
}

function showJob(next) {
  if (job?.id !== next.id) {
    shownRows = 0;
    filter = "all";
    stopping = false;
    $("rows").replaceChildren();
  }
  job = next;
  // The job ID in the address lets a page refresh return to the same review.
  history.replaceState(null, "", `#${job.id}`);
  render();
  clearTimeout(pollTimer);
  if (isRunning()) pollTimer = setTimeout(poll, POLL_MS);
}

async function poll() {
  try {
    showJob(await api(`/review/jobs/${job.id}`));
  } catch (error) {
    if (error.status === 404) {
      // The service restarted and lost the job. Keep the results on screen.
      job = { ...job, state: "failed", error: error.message };
      render();
      $("export").hidden = true;
      return;
    }
    showError("job-error", "انقطع الاتصال بالخدمة. تُعاد المحاولة تلقائيًا.");
    pollTimer = setTimeout(poll, POLL_MS);
  }
}

$("setup").addEventListener("submit", async (e) => {
  e.preventDefault();
  if ($("start").disabled) return;
  const body = new FormData();
  body.append("file", selection.file);
  body.append("diploma", $("diploma").value);
  body.append("condition", selection.condition);

  showError("form-error", "");
  setBusy(true);
  try {
    showJob(await api("/review/jobs", { method: "POST", body }));
  } catch (error) {
    setBusy(false);
    showError("form-error", error.message);
  }
});

$("stop").addEventListener("click", async () => {
  stopping = true;
  render();
  try {
    await api(`/review/jobs/${job.id}/stop`, { method: "POST" });
  } catch (error) {
    stopping = false;
    render();
    showError("job-error", error.message);
  }
});

/* ---------- Start ---------- */
async function init() {
  try {
    const [diplomas, list] = await Promise.all([api("/diplomas"), api("/review/conditions")]);
    $("diploma").append(...diplomas.map((d) => new Option(`${d.name} (${d.plan_number})`, d.plan_number)));
    conditions = list;
    renderConditions();
  } catch (error) {
    showError("form-error", error.message);
    return;
  }
  const jobId = location.hash.slice(1);
  if (!jobId) return;
  try {
    showJob(await api(`/review/jobs/${encodeURIComponent(jobId)}`));
  } catch {
    history.replaceState(null, "", location.pathname);
  }
}

init();
