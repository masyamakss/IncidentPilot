"use strict";

const $ = (s) => document.querySelector(s);
const el = (tag, cls, value) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (value !== undefined) node.textContent = value;
  return node;
};
const group = (tag, cls, ...children) => {
  const node = el(tag, cls);
  node.append(...children);
  return node;
};
const button = (label, cls, action) => {
  const node = el("button", cls, label);
  node.type = "button";
  node.onclick = action;
  return node;
};
const paths = {
  activity: "M2 12h5l3-8 4 16 3-10 2 2h3",
  archive: "M3 4h18v5H3z M5 10v10h14V10 M9 13h6",
  file: "M5 3h9l5 5v13H5z M14 3v6h5 M8 13h8 M8 16h6",
  export: "M12 3v11m-4-4 4 4 4-4 M4 15v5h16v-5",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 7v5l3 2",
  timeout: "M12 3 2 20h20z M12 9v5 M12 16v1",
  upload: "M12 16V4m-5 5 5-5 5 5 M4 16v4h16v-4",
  trash: "M3 6h18 M9 6V3h6v3 M6 7l1 14h10l1-14 M10 10v7m4-7v7",
};
function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "glyph");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", paths[name]);
  svg.append(path);
  return svg;
}
document
  .querySelectorAll("[data-icon]")
  .forEach((n) => n.append(icon(n.dataset.icon)));
const state = {
  workspace: null,
  current: null,
  tab: "Evidence",
  page: 0,
  filter: "",
  query: "",
  sequence: 0,
};
const labels = {
  connection_timeout: "Connection timeout",
  reconnect_attempt: "Reconnect attempt",
  connection_recovered: "Connection recovery",
  transport_error: "Transport error",
  connection_lost: "Connection loss",
  stream_started: "Stream started",
  other: "Other event",
};
const mono = (s) => el("code", "", s);
const clock = (s) => new Date(s).toISOString().slice(11, 19);
const day = (s) =>
  new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(s));
const duration = (s) =>
  s >= 3600
    ? (s / 3600).toFixed(1) + " h"
    : s >= 60
      ? Math.floor(s / 60) + "m " + Math.floor(s % 60) + "s"
      : s + "s";

async function api(path, options = {}) {
  const response = await fetch("/api/v1/" + path, options);
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Request failed (" +
            response.status +
            "). Check the input and retry.",
    );
  }
  return response.status === 204 ? null : response.json();
}
function notice(message) {
  $("#notice").textContent = message;
  $("#notice").hidden = !message;
}
function closeRail() {
  $("#rail").classList.remove("open");
  $("#menu").setAttribute("aria-expanded", "false");
}
function navigate(hash) {
  closeRail();
  if (location.hash === hash) route();
  else location.hash = hash;
}
function openCase(id) {
  navigate("#/case/" + id);
}
async function refreshWorkspace() {
  state.workspace = await api("workspace");
  $("#case-count").textContent = state.workspace.cases.length;
  $("#sample-buttons").replaceChildren(
    ...state.workspace.samples.map((sample) => {
      const b = button(sample.title, "sample", async () => {
        b.disabled = true;
        try {
          const c = await api("samples/" + sample.id, { method: "POST" });
          openCase(c.id);
        } catch (e) {
          notice(e.message);
        } finally {
          b.disabled = false;
        }
      });
      b.prepend(icon("file"));
      return b;
    }),
  );
}
let chartObserver;
async function route() {
  const seq = ++state.sequence;
  notice("");
  try {
    await refreshWorkspace();
    if (seq !== state.sequence) return;
    const history = location.hash === "#/history";
    let id = location.hash.match(/^#\/case\/([a-f0-9]{64})$/)?.[1];
    if (!id) id = state.workspace.cases[0]?.id;
    const c = id && !history ? await api("cases/" + id) : null;
    if (seq !== state.sequence) return;
    state.current = c;
    Object.assign(state, { tab: "Evidence", page: 0, filter: "", query: "" });
    $("#nav-history").classList.toggle("active", history);
    $("#nav-case").classList.toggle("active", !history);
    $("#crumb").textContent = history ? "Case history" : "Investigation";
    chartObserver?.disconnect();
    if (history) renderHistory();
    else if (c) renderCase();
    else
      $("#view").replaceChildren(
        group(
          "section",
          "empty",
          el("h1", "", "Your workspace is empty"),
          el("p", "muted", "Import a log or open a sample to start."),
          button("New investigation", "primary", openImport),
        ),
      );
  } catch (e) {
    if (seq !== state.sequence) return;
    $("#view").replaceChildren(
      group(
        "section",
        "empty",
        el("h2", "", "Could not open investigation"),
        el("p", "error", e.message),
        button("Open case history", "secondary", () => navigate("#/history")),
      ),
    );
  } finally {
    if (seq === state.sequence) $("#view").setAttribute("aria-busy", "false");
  }
}
function renderHistory() {
  const view = $("#view");
  view.replaceChildren(
    el("div", "eyebrow", "Local workspace"),
    el("h1", "", "Case history"),
  );
  if (!state.workspace.cases.length)
    view.append(el("p", "empty", "No saved cases."));
  for (const c of state.workspace.cases) {
    const open = button("", "history-open", () => openCase(c.id));
    open.append(
      el("strong", "", c.title),
      el(
        "span",
        "",
        c.events + " events · " + c.source + " · " + day(c.created),
      ),
    );
    const del = button("", "icon", () => confirmDelete(c));
    del.setAttribute("aria-label", "Delete " + c.title);
    del.append(icon("trash"));
    view.append(group("article", "history-item", icon("file"), open, del));
  }
}
function confirmDelete(c) {
  $("#delete-text").textContent =
    "Remove “" + c.title + "” and its saved analysis from this workspace?";
  $("#confirm-delete").onclick = async () => {
    try {
      await api("cases/" + c.id, { method: "DELETE" });
      $("#delete").close();
      await route();
    } catch (e) {
      $("#delete").close();
      notice(e.message);
    }
  };
  $("#delete").showModal();
}
function source(id) {
  const e = state.current.report.timeline.find((x) => x.evidence_id === id);
  if (!e) return;
  $("#line-title").textContent = "Source line " + e.line_number;
  const meta = el("dl", "detail-meta");
  for (const [k, v] of Object.entries({
    Reference: e.evidence_id,
    Timestamp: e.timestamp,
    Component: e.component,
    Level: e.level,
    Classification: labels[e.kind],
  }))
    meta.append(el("dt", "", k), el("dd", "", v));
  $("#line-detail").replaceChildren(
    meta,
    el("h3", "", "Redacted message"),
    el("pre", "source-text", e.message),
  );
  $("#detail").showModal();
}
function ref(id) {
  const b = button(id, "ref", () => source(id));
  b.setAttribute("aria-label", "Open source " + id);
  return b;
}
function download() {
  const c = state.current;
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(c, null, 2)], { type: "application/json" }),
  );
  const a = el("a");
  a.href = url;
  a.download = "incidentpilot-" + c.id.slice(0, 12) + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
function metric(name, value, note, glyph) {
  return group(
    "div",
    "stat",
    group("span", "stat-label", icon(glyph), name),
    el("strong", "", value),
    el("small", "", note),
  );
}
function drawPlot(canvas, events) {
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    dpr = devicePixelRatio || 1;
  if (!w || !h) return;
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(h * dpr);
  const ctx = canvas.getContext("2d");
  ctx.scale(dpr, dpr);
  const times = events.map((e) => new Date(e.timestamp).getTime());
  const start = times[0],
    end = times.at(-1),
    span = end - start;
  const n = Math.min(24, Math.max(1, Math.ceil(span / 5000)));
  const bins = Array.from({ length: n }, () => [0, 0, 0, 0]);
  const lane = {
    connection_timeout: 0,
    reconnect_attempt: 1,
    connection_recovered: 2,
  };
  events.forEach((e, i) => {
    const bin = Math.min(
      n - 1,
      Math.floor(((times[i] - start) / Math.max(span, 1)) * n),
    );
    bins[bin][lane[e.kind] ?? 3]++;
  });
  const max = Math.max(2, ...bins.map((b) => b.reduce((a, x) => a + x, 0)));
  const left = 21,
    right = w - 12,
    top = 10,
    bottom = h - 23,
    step = (right - left) / n;
  ctx.font = "10px ui-monospace, monospace";
  for (const tick of [...new Set([0, Math.floor(max / 2), max])]) {
    const y = bottom - ((bottom - top) * tick) / max;
    ctx.strokeStyle = "#3d5a50";
    ctx.setLineDash([3, 5]);
    ctx.beginPath();
    ctx.moveTo(left, y);
    ctx.lineTo(right, y);
    ctx.stroke();
    ctx.fillStyle = "#c1d1c5";
    ctx.textAlign = "left";
    ctx.fillText(String(tick), 1, y + 3);
  }
  ctx.setLineDash([]);
  bins.forEach((bin, i) => {
    let y = bottom;
    bin.forEach((value, k) => {
      const bh = ((bottom - top) * value) / max;
      if (value) {
        ctx.fillStyle = ["#f8a47a", "#9cd8de", "#c2ed85", "#b2bdb8"][k];
        ctx.fillRect(
          left + i * step + step * 0.16,
          y - bh,
          Math.max(1, step * 0.68),
          Math.max(1, bh - 1),
        );
        y -= bh;
      }
    });
  });
  const marks = span ? [0, 0.5, 1] : [0];
  marks.forEach((p) => {
    ctx.textAlign = p === 0 ? "left" : p === 1 ? "right" : "center";
    ctx.fillStyle = "#ccdbd0";
    ctx.fillText(clock(start + span * p), left + (right - left) * p, h - 4);
  });
}
function renderCase() {
  const c = state.current,
    r = c.report,
    events = r.timeline,
    stats = r.stats;
  const exp = button("Export JSON", "secondary", download);
  exp.prepend(icon("export"));
  const head = group(
    "div",
    "title-row",
    group(
      "div",
      "",
      el("div", "eyebrow", "Investigation overview"),
      el("h1", "", c.title),
    ),
    exp,
  );
  const meta = group(
    "div",
    "meta",
    el("span", "chip", c.source === "sample" ? "Sample log" : "Uploaded log"),
    el("span", "", day(events[0].timestamp) + " UTC"),
    el("span", "", "·"),
    mono("SHA " + c.id.slice(0, 8)),
  );
  const span =
    (new Date(events.at(-1).timestamp) - new Date(events[0].timestamp)) / 1000;
  const metrics = group(
    "section",
    "stats",
    metric(
      "Parsed events",
      stats.parsed_events,
      stats.skipped_lines + " skipped lines",
      "activity",
    ),
    metric(
      "Timeouts",
      stats.event_counts.connection_timeout || 0,
      "classified events",
      "timeout",
    ),
    metric("Observed span", duration(span), "first to last event", "clock"),
  );
  const canvas = el("canvas");
  canvas.setAttribute("role", "img");
  canvas.setAttribute(
    "aria-label",
    "Event counts grouped by time. All underlying records are in the evidence timeline.",
  );
  const legend = el("div", "legend");
  ["Timeout", "Retry", "Recovery", "Other"].forEach((v, i) =>
    legend.append(group("span", "", el("i", "dot tone" + i), v)),
  );
  const chart = group(
    "section",
    "card plot",
    group(
      "div",
      "card-head",
      el("h2", "", "Event activity"),
      el("span", "zone", "UTC"),
    ),
    el("p", "sub", "Classified events across the observed window"),
    canvas,
    legend,
  );
  const facts = el("div", "brief-items");
  r.facts
    .filter((f) => !f.claim.startsWith("Seconds between"))
    .slice(0, 3)
    .forEach((f) => {
      facts.append(
        group(
          "div",
          "fact",
          el("span", "", f.claim.replace(" recorded event(s).", " events")),
          ref(f.evidence_ids[0]),
        ),
      );
    });
  if (!facts.children.length)
    facts.append(
      el("p", "sub", "No incident patterns matched the recorded messages."),
    );
  const brief = group(
    "section",
    "card brief",
    el("h2", "", "Key observations"),
    el("span", "sub", "Evidence from the uploaded lines"),
    facts,
  );
  const tabs = el("div", "tabs");
  tabs.setAttribute("role", "group");
  tabs.setAttribute("aria-label", "Investigation sections");
  const panel = el("section");
  panel.id = "panel";
  $("#view").replaceChildren(
    head,
    meta,
    metrics,
    group("div", "overview", chart, brief),
    tabs,
    panel,
  );
  chartObserver?.disconnect();
  chartObserver = new ResizeObserver(() => drawPlot(canvas, events));
  chartObserver.observe(canvas);
  for (const name of [
    "Evidence",
    "Findings",
    "Runbooks",
    "Assistant",
    "Replay",
  ]) {
    const b = button(name, "", () => {
      state.tab = name;
      selectTab();
    });
    b.dataset.tab = name;
    if (name === "Evidence") b.append(el("small", "", events.length));
    tabs.append(b);
  }
  selectTab();
}
function selectTab() {
  document.querySelectorAll("[data-tab]").forEach((b) => {
    b.classList.toggle("on", b.dataset.tab === state.tab);
    b.setAttribute("aria-pressed", b.dataset.tab === state.tab);
  });
  const panel = $("#panel");
  panel.replaceChildren();
  ({
    Evidence: renderEvidence,
    Findings: renderFindings,
    Runbooks: renderBooks,
    Assistant: renderAssistant,
    Replay: renderReplay,
  })[state.tab](panel);
}
function renderEvidence(panel) {
  const search = el("input");
  search.type = "search";
  search.placeholder = "Search evidence";
  search.value = state.query;
  search.setAttribute("aria-label", "Search evidence");
  const filter = el("select");
  filter.setAttribute("aria-label", "Filter event kind");
  for (const [key, name] of [
    ["", "All event types"],
    ...Object.entries(labels),
  ]) {
    const op = el("option", "", name);
    op.value = key;
    filter.append(op);
  }
  filter.value = state.filter;
  const body = el("div", "tablecard");
  panel.append(
    group(
      "div",
      "section-head",
      el("h2", "", "Event timeline"),
      group("div", "filters", search, filter),
    ),
    body,
  );
  const update = () => {
    const q = state.query.toLowerCase();
    const rows = state.current.report.timeline.filter(
      (e) =>
        (!state.filter || e.kind === state.filter) &&
        [e.component, e.message, e.evidence_id, e.level, labels[e.kind]].some(
          (x) => x.toLowerCase().includes(q),
        ),
    );
    const size = 12,
      pages = Math.max(1, Math.ceil(rows.length / size));
    state.page = Math.min(pages - 1, state.page);
    const table = el("table"),
      header = el("tr");
    ["Time · UTC", "Event", "Level", "Component", "Source"].forEach((v, i) =>
      header.append(
        el("th", ["", "", "level-cell", "component-cell", ""][i], v),
      ),
    );
    table.append(group("thead", "", header));
    const tbody = el("tbody");
    rows.slice(state.page * size, (state.page + 1) * size).forEach((e) => {
      tbody.append(
        group(
          "tr",
          "",
          el("td", "", clock(e.timestamp)),
          group(
            "td",
            "",
            el("span", "event-name", labels[e.kind]),
            el("span", "event-msg", e.message),
          ),
          group(
            "td",
            "level-cell",
            el("span", "level " + e.level.toLowerCase(), e.level),
          ),
          el("td", "component component-cell", e.component),
          group("td", "", ref(e.evidence_id)),
        ),
      );
    });
    table.append(tbody);
    body.replaceChildren(table);
    if (!rows.length)
      body.append(el("p", "panel", "No events match these filters."));
    const prev = button("Previous", "", () => {
        state.page--;
        update();
      }),
      next = button("Next", "", () => {
        state.page++;
        update();
      });
    prev.disabled = state.page === 0;
    next.disabled = state.page + 1 >= pages;
    body.append(
      group(
        "div",
        "table-foot",
        el(
          "span",
          "",
          rows.length + " events · Page " + (state.page + 1) + " of " + pages,
        ),
        group("div", "", prev, next),
      ),
    );
  };
  search.oninput = () => {
    state.query = search.value;
    state.page = 0;
    update();
  };
  filter.onchange = () => {
    state.filter = filter.value;
    state.page = 0;
    update();
  };
  update();
  const r = state.current.report;
  if (r.stats.skipped_lines) {
    const warnings = el("details", "parse-note");
    warnings.append(
      el(
        "summary",
        "",
        r.stats.skipped_lines + " skipped lines · show parser warnings",
      ),
    );
    r.parse_warnings.forEach((w) =>
      warnings.append(
        el("p", "muted", "Line " + w.line_number + " · " + w.reason),
      ),
    );
    panel.append(warnings);
  }
}
function renderFindings(panel) {
  const r = state.current.report,
    card = group("div", "card panel", el("h2", "", "Evidence-linked findings"));
  r.facts.forEach((f) => {
    const row = group("div", "book", el("p", "", f.claim));
    // Keep large reports navigable without inserting thousands of buttons per claim.
    f.evidence_ids.slice(0, 12).forEach((id) => row.append(ref(id), " "));
    if (f.evidence_ids.length > 12)
      row.append(
        el(
          "small",
          "muted",
          f.evidence_ids.length - 12 + " more references in JSON",
        ),
      );
    card.append(row);
  });
  card.append(
    el("p", "muted", "Root cause: undetermined."),
    el("h3", "", "Recommended checks"),
    group("ul", "checks", ...r.recommended_checks.map((c) => el("li", "", c))),
  );
  panel.append(card);
}
function renderBooks(panel) {
  const card = group("div", "card panel", el("h2", "", "Matching runbooks"));
  state.current.runbooks.forEach((b) =>
    card.append(
      group(
        "article",
        "book",
        el("span", "badge", b.id),
        el("h3", "", b.title),
        el("p", "muted", b.body),
      ),
    ),
  );
  panel.append(card);
}
function renderAssistant(panel) {
  const c = state.current,
    configured = state.workspace.model;
  const card = group("div", "card panel", el("h2", "", "Model assessment"));
  card.append(
    el(
      "p",
      "muted",
      configured
        ? "Send your question, classified event counts, timeout gaps, source references and runbook excerpts to " +
            configured +
            ". A run makes up to four model requests. Hosted providers may charge."
        : "The assistant is off. Set INCIDENTPILOT_MODEL_URL and INCIDENTPILOT_MODEL on the server to enable a compatible model.",
    ),
  );
  if (configured) {
    const question = el("input");
    question.id = "assistant-question";
    question.maxLength = 240;
    question.placeholder = "e.g. What could explain the timeout spacing?";
    question.value = c.ai?.question || "";
    const label = el("label", "", "Investigation question (optional)");
    label.htmlFor = question.id;
    card.append(group("div", "question-field", label, question));
    const run = button("Run assistant", "secondary", async () => {
      run.disabled = true;
      run.textContent = "Investigating…";
      try {
        const updated = await api("cases/" + c.id + "/assistant", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question: question.value.trim() }),
        });
        if (state.current?.id === c.id) {
          state.current = updated;
          selectTab();
          notice("Model assessment saved.");
        }
      } catch (e) {
        if (state.current?.id === c.id) notice(e.message);
      } finally {
        run.disabled = false;
        run.textContent = "Run assistant";
      }
    });
    card.append(run);
  }
  if (c.ai) {
    const a = c.ai;
    if (a.question) card.append(el("p", "muted", "Question: " + a.question));
    card.append(
      el("h3", "book", "Unverified model hypothesis"),
      el("p", "", a.hypothesis),
      ref(a.evidence_id),
      el("p", "muted", "Check the cited source before acting on this interpretation."),
      el("h3", "", a.check_id ? "Selected runbook check" : "Suggested check"),
      el("p", "", a.next_check),
    );
    const book = c.runbooks.find((b) => b.id === a.runbook_id);
    card.append(
      el(
        "p",
        "muted",
        "Runbook: " + a.runbook_id + (book ? " · " + book.title : ""),
      ),
      el("h3", "", "Tool trace"),
    );
    for (const step of a.trace)
      card.append(
        el("p", "sub", step.tool + " → " + step.references.join(", ")),
      );
    card.append(
      el(
        "small",
        "muted",
        a.model +
          " · " +
          a.turns +
          " turns · " +
          (a.elapsed_ms / 1000).toFixed(1) +
          "s" +
          (a.tokens
            ? " · " +
              a.tokens.prompt +
              " input / " +
              a.tokens.completion +
              " output tokens"
            : ""),
      ),
    );
  }
  panel.append(card);
}
function renderReplay(panel) {
  const c = state.current;
  const card = group(
    "div",
    "card panel",
    el("h2", "", "Replay last signal"),
    el(
      "p",
      "muted",
      "Inspect the last classified lifecycle event in this saved log. Approval runs a local simulation; no service or camera is contacted.",
    ),
  );
  if (c.decision === "pending") {
    const act = async (outcome) => {
      try {
        const updated = await api("cases/" + c.id + "/decision", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ outcome }),
        });
        if (state.current?.id === c.id) {
          state.current = updated;
          selectTab();
        }
      } catch (e) {
        notice(e.message);
      }
    };
    card.append(
      group(
        "div",
        "actions",
        button("Approve replay", "primary", () => act("approved")),
        button("Reject", "secondary", () => act("rejected")),
      ),
    );
  } else {
    card.append(
      el(
        "strong",
        "",
        c.decision === "approved" ? "Replay approved" : "Replay rejected",
      ),
      el("p", "sub", c.decided_at),
    );
    if (c.replay) {
      card.append(
        el(
          "p",
          "",
          "Last signal: " + (labels[c.replay.last_signal] || "Unknown"),
        ),
      );
      if (c.replay.evidence_id) card.append(ref(c.replay.evidence_id));
    }
  }
  panel.append(card);
}
let inputMode = "file";
function setMode(mode) {
  inputMode = mode;
  $("#file-pane").hidden = mode !== "file";
  $("#paste-pane").hidden = mode !== "paste";
  $("#file-mode").setAttribute("aria-pressed", mode === "file");
  $("#paste-mode").setAttribute("aria-pressed", mode === "paste");
  $("#import-error").textContent = "";
}
function openImport() {
  closeRail();
  $("#import-form").reset();
  setMode("file");
  $("#import").showModal();
  $("#case-title").focus();
}
$("#new").onclick = openImport;
$("#file-mode").onclick = () => setMode("file");
$("#paste-mode").onclick = () => setMode("paste");
$("#import-form").onsubmit = async (event) => {
  event.preventDefault();
  const file =
    inputMode === "file"
      ? $("#log-file").files[0]
      : new File([$("#log-text").value], "pasted.log", { type: "text/plain" });
  const error = $("#import-error");
  error.textContent = "";
  if (!file?.size || file.size > 1048576) {
    error.textContent = "Choose a nonempty UTF-8 log up to 1 MiB.";
    return;
  }
  const form = new FormData();
  form.append("file", file);
  form.append(
    "title",
    $("#case-title").value.trim() ||
      (inputMode === "file" ? file.name.slice(0, 100) : "Pasted log"),
  );
  const submit = $("#analyze");
  submit.disabled = true;
  try {
    const c = await api("cases", { method: "POST", body: form });
    $("#import").close();
    openCase(c.id);
  } catch (e) {
    error.textContent = e.message;
  } finally {
    submit.disabled = false;
  }
};
document
  .querySelectorAll(".close")
  .forEach((b) => (b.onclick = () => b.closest("dialog").close()));
$("#nav-history").onclick = () => navigate("#/history");
$("#nav-case").onclick = () => navigate("#/");
$("#menu").onclick = () => {
  $("#menu").setAttribute("aria-expanded", $("#rail").classList.toggle("open"));
};
window.addEventListener("hashchange", route);
route();
