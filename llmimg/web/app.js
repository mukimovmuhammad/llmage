/* llmimg playground front-end: plain JS, talks to the local stdlib server. */
"use strict";

const $ = (id) => document.getElementById(id);
const state = { previewUrl: null, frames: 1, busy: false };

function setStatus(text, kind = "") {
  const el = $("status-line");
  el.textContent = text;
  el.className = "status " + kind;
}

async function postJSON(path, body) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res;
}

async function readError(res) {
  try {
    const data = await res.json();
    return data.error || res.statusText || "request failed";
  } catch (_err) {
    return res.statusText || "request failed";
  }
}

function editorText() {
  return $("editor").value.trim();
}

function updateCount() {
  const chars = $("editor").value.length;
  $("char-count").textContent = `${chars} chars · ~${Math.ceil(chars / 4)} tokens`;
}

function optionalInt(id) {
  const raw = $(id).value.trim();
  if (raw === "") return null;
  const n = Number.parseInt(raw, 10);
  return Number.isFinite(n) ? n : null;
}

function readInt(id, fallback, min = 0, max = 100000) {
  const n = optionalInt(id);
  if (n === null) return fallback;
  return Math.max(min, Math.min(max, n));
}

/* ------------------------------------------------------------------ */
/* Validation                                                          */
/* ------------------------------------------------------------------ */

let validateTimer = null;

function scheduleValidate() {
  updateCount();
  clearTimeout(validateTimer);
  validateTimer = setTimeout(() => runValidate(), 250);
}

function statChip(label, value) {
  const span = document.createElement("span");
  span.className = "stat";
  const b = document.createElement("b");
  b.textContent = String(value);
  span.append(b, " " + label);
  return span;
}

function renderReport(report) {
  const stats = $("stats");
  const errors = $("errors");
  const warnings = $("warnings");
  stats.replaceChildren();
  errors.replaceChildren();
  warnings.replaceChildren();

  if (report.width === null || report.width === undefined) {
    $("play-btn").disabled = true;
    state.frames = 0;
    if (!report.errors.length) {
      setStatus("Empty document.", "muted");
      return;
    }
  }
  if (report.width) {
    stats.append(
      statChip("grid", `${report.width}×${report.height}`),
      statChip("colours", report.colors),
      statChip("rows", report.rows),
      statChip("runs", report.runs),
      statChip("chars", report.chars),
    );
    if (report.frames > 1) stats.append(statChip("frames", report.frames));
    if (report.has_alpha) stats.append(statChip("alpha", "yes"));
    if (report.macros) stats.append(statChip("macros", report.macros));
    if (report.materials && report.materials.length) {
      stats.append(statChip("materials", report.materials.join(" ")));
    }
  }
  state.frames = report.frames || 0;
  $("play-btn").disabled = state.frames < 2;

  for (const msg of report.errors) {
    const div = document.createElement("div");
    div.className = "message error";
    div.textContent = "✗ " + msg;
    errors.append(div);
  }
  for (const msg of report.warnings) {
    const div = document.createElement("div");
    div.className = "message warning";
    div.textContent = "⚠ " + msg;
    warnings.append(div);
  }

  if (report.ok) {
    const extra = report.frames > 1 ? `, ${report.frames} frames` : "";
    setStatus(`Valid .llmage — ${report.width}×${report.height}${extra}`, "ok");
  } else {
    const n = report.errors.length;
    setStatus(`Invalid — ${n} error${n === 1 ? "" : "s"} (decoder will repair)`, "fail");
  }
}

async function runValidate() {
  const text = editorText();
  if (!text) {
    setStatus("Paste some .llmage text to begin.", "muted");
    $("stats").replaceChildren();
    $("errors").replaceChildren();
    $("warnings").replaceChildren();
    $("play-btn").disabled = true;
    return null;
  }
  try {
    const res = await postJSON("/api/validate", { text });
    const report = await res.json();
    renderReport(report);
    return report;
  } catch (err) {
    setStatus("Validation failed: " + err.message, "fail");
    return null;
  }
}

/* ------------------------------------------------------------------ */
/* Decode / preview                                                    */
/* ------------------------------------------------------------------ */

function showPreview(blob, label) {
  if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
  state.previewUrl = URL.createObjectURL(blob);
  const img = $("preview");
  img.src = state.previewUrl;
  img.classList.add("visible");
  $("preview-placeholder").style.display = "none";
  const dl = $("download-link");
  dl.href = state.previewUrl;
  dl.classList.remove("disabled");
  const ext = blob.type === "image/gif" ? "gif" : "png";
  dl.download = "llmimg." + ext;
  setStatus(label, "info");
}

async function decodeText(animated = false) {
  const text = editorText();
  if (!text) {
    setStatus("Nothing to decode — paste .llmage text first.", "muted");
    return;
  }
  if (state.busy) return;
  state.busy = true;
  try {
    const payload = {
      text,
      upscale: readInt("opt-upscale", 8, 1, 32),
      seed: optionalInt("opt-seed"),
      frame: readInt("opt-frame", 0, 0, 9999),
      animated,
    };
    const res = await postJSON("/api/decode", payload);
    if (!res.ok) {
      const msg = await readError(res);
      setStatus("Decode error: " + msg, "fail");
      return;
    }
    const blob = await res.blob();
    const frames = Number(res.headers.get("X-Llmeal-Frames") || "1");
    const mode = res.headers.get("X-Llmeal-Mode") || "";
    const w = res.headers.get("X-Llmeal-Width") || "?";
    const h = res.headers.get("X-Llmeal-Height") || "?";
    let label = `${w}×${h} · ${mode}`;
    if (animated && frames > 1) label += ` · ${frames} frames`;
    else if (frames > 1) label += ` · frame ${payload.frame} of ${frames}`;
    showPreview(blob, label);
  } catch (err) {
    setStatus("Decode failed: " + err.message, "fail");
  } finally {
    state.busy = false;
  }
}

/* ------------------------------------------------------------------ */
/* Normalize / encode                                                  */
/* ------------------------------------------------------------------ */

async function normalizeText() {
  const text = editorText();
  if (!text) return;
  const res = await postJSON("/api/normalize", { text });
  const data = await res.json();
  if (!res.ok) {
    setStatus("Normalize error: " + (data.error || "failed"), "fail");
    return;
  }
  $("editor").value = data.text;
  setStatus("Normalized: macros expanded, unused colours dropped, runs merged.", "ok");
  await runValidate();
}

function fileToDataURL(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error || new Error("cannot read file"));
    reader.readAsDataURL(file);
  });
}

async function encodeFile() {
  const file = $("file-input").files[0];
  if (!file) {
    setStatus("Choose an image file to encode first.", "muted");
    return;
  }
  setStatus("Encoding " + file.name + " …", "info");
  try {
    const dataUrl = await fileToDataURL(file);
    const body = {
      image: dataUrl,
      size: $("opt-size").value,
      colors: readInt("opt-colors", 16, 1, 52),
      dither: $("opt-dither").value,
      quantizer: $("opt-quantizer").value,
      seed: readInt("opt-palette-seed", 0, 0, 1000000),
      macros: $("opt-macros").checked,
      max_chars: optionalInt("opt-max-chars"),
    };
    const res = await postJSON("/api/encode", body);
    if (!res.ok) {
      setStatus("Encode error: " + (await readError(res)), "fail");
      return;
    }
    const data = await res.json();
    $("editor").value = data.text;
    $("opt-frame").value = "0";
    await runValidate();
    await decodeText(false);
  } catch (err) {
    setStatus("Encode failed: " + err.message, "fail");
  }
}

/* ------------------------------------------------------------------ */
/* Examples & init                                                     */
/* ------------------------------------------------------------------ */

async function loadExample(id) {
  const res = await fetch("/api/examples");
  const items = await res.json();
  const item = items.find((e) => e.id === id) || items[0];
  if (!item) return;
  $("editor").value = item.text;
  $("opt-frame").value = "0";
  const report = await runValidate();
  if (report && report.width) await decodeText(false);
}

async function initExamples() {
  const select = $("example-select");
  try {
    const res = await fetch("/api/examples");
    const items = await res.json();
    select.replaceChildren();
    for (const item of items) {
      const opt = document.createElement("option");
      opt.value = item.id;
      opt.textContent = item.name;
      opt.title = item.note || "";
      select.append(opt);
    }
    select.addEventListener("change", () => loadExample(select.value));
    if (items.length) await loadExample(items[0].id);
  } catch (err) {
    setStatus("Could not load examples: " + err.message, "fail");
  }
}

function bind() {
  $("editor").addEventListener("input", scheduleValidate);
  $("validate-btn").addEventListener("click", () => runValidate());
  $("normalize-btn").addEventListener("click", normalizeText);
  $("decode-btn").addEventListener("click", () => decodeText(false));
  $("play-btn").addEventListener("click", () => decodeText(true));
  $("encode-btn").addEventListener("click", encodeFile);
  $("file-input").addEventListener("change", () => {
    const file = $("file-input").files[0];
    if (file) setStatus("Selected " + file.name + " — press Encode.", "muted");
  });
}

window.addEventListener("DOMContentLoaded", () => {
  bind();
  updateCount();
  initExamples();
});
