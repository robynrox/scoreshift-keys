"use strict";

if (window.pdfjsLib) {
  pdfjsLib.GlobalWorkerOptions.workerSrc = "vendor/pdfjs/pdf.worker.min.js";
}

const STORAGE_KEY = "scoreshift-v1";
const state = {
  manifest: null,
  key: null,
  groupBy: "rhythm",
  difficulty: "all",
  current: null,
  seen: {},
  pdfDoc: null,
  pdfLoadingTask: null,
  renderTasks: [],
  renderToken: 0,
  audio: null,
  audioMaster: null,
  audioNodes: [],
  audioTimer: null,
  audioToken: 0,
};

const el = (id) => document.getElementById(id);

function savedState() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) || {};
  } catch {
    return {};
  }
}

function persist() {
  localStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      key: state.key,
      groupBy: state.groupBy,
      difficulty: state.difficulty,
      seen: state.seen,
    }),
  );
}

function keyData(label) {
  return state.manifest.keys.find((entry) => entry.label === label);
}

function availablePieces() {
  const data = keyData(state.key);
  if (!data) return [];
  if (state.difficulty === "all") return data.pieces;
  const level = Number(state.difficulty);
  if (state.groupBy === "score") {
    return data.pieces.filter((piece) => piece.difficulty_band === level);
  }
  return data.pieces.filter((piece) => piece.rhythm_level === level);
}

function derivedBands() {
  const counts = new Map();
  for (const keyEntry of state.manifest.keys || []) {
    for (const piece of keyEntry.pieces || []) {
      if (typeof piece.difficulty_band !== "number") continue;
      const current = counts.get(piece.difficulty_band) || {
        band: piece.difficulty_band,
        label: piece.difficulty_band_label || "",
        count: 0,
      };
      current.count += 1;
      counts.set(piece.difficulty_band, current);
    }
  }
  return [...counts.values()].sort((a, b) => a.band - b.band);
}

function difficultyOptions() {
  if (state.groupBy === "score") {
    const bands = state.manifest.difficulty_bands;
    const entries = bands && bands.length ? bands : derivedBands();
    return entries.map((band) => ({
      value: String(band.band),
      label: `Band ${band.band} — ${band.label}`,
    }));
  }
  return (state.manifest.rhythms || []).map((rhythm) => ({
    value: String(rhythm.level),
    label: `Level ${rhythm.level} — ${rhythm.label}`,
  }));
}

function difficultyLabel(value = state.difficulty) {
  if (value === "all") return "";
  const entry = difficultyOptions().find(
    (option) => option.value === String(value),
  );
  return entry ? entry.label : "";
}

function seenKey() {
  return `${state.key}:${state.groupBy}:${state.difficulty}`;
}

function seenIds() {
  return new Set(state.seen[seenKey()] || []);
}

function populateDifficulties() {
  const select = el("difficulty-filter");
  select.replaceChildren(new Option("Any", "all"));
  for (const option of difficultyOptions()) {
    select.add(new Option(option.label, option.value));
  }
  select.value = state.difficulty;
}

function buildCircle() {
  const circle = el("circle");
  circle.replaceChildren();
  const keys = state.manifest.circle_of_fifths;
  const count = keys.length;

  keys.forEach((key, index) => {
    const angle = -Math.PI / 2 + (index * 2 * Math.PI) / count;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "key";
    button.textContent = key;
    button.dataset.key = key;
    button.style.left = `${50 + 42 * Math.cos(angle)}%`;
    button.style.top = `${50 + 42 * Math.sin(angle)}%`;
    const data = keyData(key);
    if (!data || !data.pieces.length) {
      button.disabled = true;
      button.title = `No pieces yet in ${key} major`;
    }
    button.addEventListener("click", () => selectKey(key));
    circle.appendChild(button);
  });
}

function updateSelectionStatus() {
  const pieces = availablePieces();
  const start = el("start");
  if (!pieces.length) {
    start.disabled = true;
    el("selection-status").textContent = `No pieces are available in ${state.key} major yet.`;
  } else {
    start.disabled = false;
    el("selection-status").textContent = "";
  }
}

function selectKey(key) {
  state.key = key;
  for (const button of document.querySelectorAll(".key")) {
    button.classList.toggle("selected", button.dataset.key === key);
  }
  el("key-caption").textContent = `${key} major`;
  updateSelectionStatus();
  persist();
}

function showSelection() {
  cancelRender();
  stopMidi();
  clearScore();
  state.current = null;
  el("practice-view").hidden = true;
  el("selection-view").hidden = false;
  closeInfo();
  updateSelectionStatus();
}

function showPractice() {
  el("selection-view").hidden = true;
  el("practice-view").hidden = false;
}

function showToast(message) {
  const toast = el("toast");
  toast.textContent = message;
  toast.hidden = false;
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => {
    toast.hidden = true;
  }, 2600);
}

function clearScore() {
  el("score-pages").replaceChildren();
  el("score-pages").classList.remove("multi");
  el("score-loading").hidden = true;
  el("practice-empty").hidden = true;
}

function cancelRender() {
  state.renderToken += 1;
  for (const task of state.renderTasks) {
    try {
      task.cancel();
    } catch {
      // The render may already have finished.
    }
  }
  state.renderTasks = [];
  if (state.pdfDoc) {
    state.pdfDoc.destroy();
    state.pdfDoc = null;
  }
  if (state.pdfLoadingTask) {
    try {
      state.pdfLoadingTask.destroy();
    } catch {
      // Already destroyed.
    }
    state.pdfLoadingTask = null;
  }
}

function stopMidi() {
  state.audioToken += 1;
  if (state.audioTimer) {
    window.clearTimeout(state.audioTimer);
    state.audioTimer = null;
  }
  for (const node of state.audioNodes) {
    try {
      node.stop();
    } catch {
      // Already stopped.
    }
  }
  state.audioNodes = [];
  if (state.audioMaster) {
    try {
      state.audioMaster.disconnect();
    } catch {
      // Already disconnected.
    }
    state.audioMaster = null;
  }
  if (state.audio) {
    const ctx = state.audio;
    state.audio = null;
    ctx.close().catch(() => {});
  }
  const button = el("info-play");
  if (button && !button.hidden) button.textContent = "Listen";
}

function parseMidi(buffer) {
  const view = new DataView(buffer);
  let offset = 0;
  const u8 = () => view.getUint8(offset++);
  const u16 = () => {
    const value = view.getUint16(offset);
    offset += 2;
    return value;
  };
  const u32 = () => {
    const value = view.getUint32(offset);
    offset += 4;
    return value;
  };
  const text = (length) => {
    let value = "";
    for (let i = 0; i < length; i += 1) value += String.fromCharCode(u8());
    return value;
  };
  const variable = () => {
    let value = 0;
    for (;;) {
      const byte = u8();
      value = (value << 7) | (byte & 0x7f);
      if (!(byte & 0x80)) return value;
    }
  };

  if (text(4) !== "MThd") throw new Error("Not a MIDI file");
  const headerLength = u32();
  u16(); // format
  const trackCount = u16();
  const division = u16();
  if (division & 0x8000) throw new Error("SMPTE MIDI timing is not supported");
  offset = 8 + headerLength;

  const tempos = [{ tick: 0, us: 500000 }];
  const rawNotes = [];

  for (let track = 0; track < trackCount; track += 1) {
    if (text(4) !== "MTrk") throw new Error("Bad MIDI track");
    const trackLength = u32();
    const trackEnd = offset + trackLength;
    let tick = 0;
    let running = 0;
    const active = new Map();

    while (offset < trackEnd) {
      tick += variable();
      let status = view.getUint8(offset);
      if (status & 0x80) {
        offset += 1;
        if (status >= 0x80 && status < 0xf0) running = status;
      } else {
        status = running;
      }

      if (status === 0xff) {
        const meta = u8();
        const length = variable();
        if (meta === 0x51 && length === 3) {
          const us =
            (view.getUint8(offset) << 16) |
            (view.getUint8(offset + 1) << 8) |
            view.getUint8(offset + 2);
          tempos.push({ tick, us });
        }
        offset += length;
      } else if (status === 0xf0 || status === 0xf7) {
        offset += variable();
      } else if (status === 0xf1 || status === 0xf3) {
        offset += 1;
      } else if (status === 0xf2) {
        offset += 2;
      } else if (status >= 0xf6) {
        // System real-time messages carry no data.
      } else {
        const type = status & 0xf0;
        if (type === 0x90) {
          const note = u8();
          const velocity = u8();
          if (velocity > 0) {
            active.set(note, { start: tick, velocity });
          } else {
            const started = active.get(note);
            if (started) {
              rawNotes.push({
                note,
                start: started.start,
                end: tick,
                velocity: started.velocity,
              });
              active.delete(note);
            }
          }
        } else if (type === 0x80) {
          const note = u8();
          u8();
          const started = active.get(note);
          if (started) {
            rawNotes.push({
              note,
              start: started.start,
              end: tick,
              velocity: started.velocity,
            });
            active.delete(note);
          }
        } else if (type === 0xc0 || type === 0xd0) {
          offset += 1;
        } else {
          offset += 2;
        }
      }
    }

    for (const [note, started] of active) {
      rawNotes.push({
        note,
        start: started.start,
        end: tick,
        velocity: started.velocity,
      });
    }
    offset = trackEnd;
  }

  tempos.sort((a, b) => a.tick - b.tick);
  const secondsAt = (tick) => {
    let seconds = 0;
    let lastTick = 0;
    let us = 500000;
    for (const tempo of tempos) {
      if (tempo.tick >= tick) break;
      seconds += ((tempo.tick - lastTick) / division) * (us / 1e6);
      lastTick = tempo.tick;
      us = tempo.us;
    }
    return seconds + ((tick - lastTick) / division) * (us / 1e6);
  };

  const notes = rawNotes
    .filter((note) => note.end > note.start)
    .map((note) => ({
      note: note.note,
      velocity: note.velocity,
      start: secondsAt(note.start),
      end: secondsAt(note.end),
    }))
    .sort((a, b) => a.start - b.start);

  return {
    notes,
    duration: notes.length ? notes[notes.length - 1].end : 0,
  };
}

async function playMidi(piece) {
  if (state.audio) {
    stopMidi();
    return;
  }
  const button = el("info-play");
  const status = el("info-audio-status");
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) {
    status.hidden = false;
    status.textContent = "Audio is not supported.";
    return;
  }

  button.disabled = true;
  status.hidden = false;
  status.textContent = "Loading…";

  // Create and resume the context inside the click handler so iOS grants audio.
  const ctx = new AudioContextClass();
  state.audio = ctx;
  const token = ++state.audioToken;

  try {
    await ctx.resume();
    const response = await fetch(piece.midi);
    if (token !== state.audioToken) return;
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const parsed = parseMidi(await response.arrayBuffer());
    if (token !== state.audioToken) return;
    if (!parsed.notes.length) throw new Error("No notes in MIDI");
    const master = ctx.createGain();
    master.gain.value = 0.16;
    master.connect(ctx.destination);
    const start = ctx.currentTime + 0.08;
    const nodes = [];

    for (const note of parsed.notes) {
      const t0 = start + note.start;
      const t1 = Math.max(t0 + 0.04, start + note.end);
      const peak = Math.min(0.13, 0.03 + (note.velocity / 100) * 0.1);
      const osc = ctx.createOscillator();
      osc.type = "triangle";
      osc.frequency.value = 440 * 2 ** ((note.note - 69) / 12);
      const gain = ctx.createGain();
      gain.gain.setValueAtTime(0, t0);
      gain.gain.linearRampToValueAtTime(peak, t0 + 0.01);
      gain.gain.exponentialRampToValueAtTime(
        Math.max(0.001, peak * 0.4),
        Math.min(t1, t0 + 0.18),
      );
      gain.gain.setValueAtTime(Math.max(0.001, peak * 0.4), t1);
      gain.gain.exponentialRampToValueAtTime(0.0001, t1 + 0.12);
      osc.connect(gain).connect(master);
      osc.start(t0);
      osc.stop(t1 + 0.15);
      nodes.push(osc);
    }

    state.audioMaster = master;
    state.audioNodes = nodes;
    button.disabled = false;
    button.textContent = "Stop";
    status.textContent = "";
    state.audioTimer = window.setTimeout(
      () => stopMidi(),
      (parsed.duration + 0.5) * 1000,
    );
  } catch (error) {
    if (token !== state.audioToken) return;
    console.error(error);
    stopMidi();
    status.hidden = false;
    status.textContent = "Could not play this MIDI.";
    button.disabled = false;
  }
}

function scoreErrorMessage(message) {
  const empty = el("practice-empty");
  empty.replaceChildren();
  const text = document.createElement("span");
  text.textContent = `${message} `;
  const link = document.createElement("a");
  link.href = state.current ? state.current.pdf : "#";
  link.target = "_blank";
  link.rel = "noopener";
  link.textContent = "Open the PDF instead.";
  empty.append(text, link);
  empty.hidden = false;
}

async function renderScore(piece) {
  cancelRender();
  const token = state.renderToken;
  clearScore();
  el("score-loading").hidden = false;

  if (!window.pdfjsLib) {
    el("score-loading").hidden = true;
    scoreErrorMessage("The score viewer did not load.");
    return;
  }

  try {
    const loadingTask = pdfjsLib.getDocument(piece.pdf);
    state.pdfLoadingTask = loadingTask;
    const doc = await loadingTask.promise;
    if (token !== state.renderToken) {
      doc.destroy();
      return;
    }
    state.pdfDoc = doc;
    state.pdfLoadingTask = null;

    const container = el("score-pages");
    const multi = doc.numPages > 1;
    container.classList.toggle("multi", multi);
    const availWidth = Math.max(320, container.clientWidth);
    const availHeight = Math.max(
      240,
      container.clientHeight || window.innerHeight - 80,
    );
    const dpr = Math.min(window.devicePixelRatio || 1, 3);

    for (let pageNumber = 1; pageNumber <= doc.numPages; pageNumber += 1) {
      const page = await doc.getPage(pageNumber);
      if (token !== state.renderToken) return;
      const base = page.getViewport({ scale: 1 });
      const fitWidth = availWidth / base.width;
      const fitHeight = availHeight / base.height;
      const cssScale = Math.min(fitWidth, fitHeight);
      const viewport = page.getViewport({ scale: cssScale * dpr });
      const canvas = document.createElement("canvas");
      canvas.className = "score-page";
      canvas.width = Math.floor(viewport.width);
      canvas.height = Math.floor(viewport.height);
      canvas.style.width = `${Math.floor(viewport.width / dpr)}px`;
      canvas.style.height = `${Math.floor(viewport.height / dpr)}px`;
      canvas.setAttribute(
        "aria-label",
        pageNumber === 1 ? "Sight-reading score" : `Score page ${pageNumber}`,
      );
      const task = page.render({
        canvasContext: canvas.getContext("2d"),
        viewport,
      });
      state.renderTasks.push(task);
      await task.promise;
      if (token !== state.renderToken) return;
      container.appendChild(canvas);
      page.cleanup();
    }

    el("score-loading").hidden = true;
    el("practice-empty").hidden = true;
  } catch (error) {
    if (token !== state.renderToken) return;
    console.error(error);
    el("score-loading").hidden = true;
    clearScore();
    scoreErrorMessage("Could not load this score.");
  }
}

function showPiece(piece) {
  stopMidi();
  state.current = piece;
  showPractice();
  renderScore(piece);

  const difficulty = difficultyLabel();
  el("practice-meta").textContent = difficulty
    ? `${state.key} major · ${difficulty}`
    : `${state.key} major`;
  el("info").disabled = false;
}

function pickNext() {
  const all = availablePieces();
  if (!all.length) {
    showPractice();
    cancelRender();
    clearScore();
    el("practice-empty").hidden = false;
    el("practice-empty").textContent = `No pieces are available in ${state.key} major.`;
    el("info").disabled = true;
    return;
  }

  let seen = seenIds();
  let unseen = all.filter((piece) => !seen.has(piece.id));
  let newRound = false;
  if (!unseen.length) {
    state.seen[seenKey()] = [];
    seen = new Set();
    unseen = all;
    newRound = true;
  }

  const piece = unseen[Math.floor(Math.random() * unseen.length)];
  state.seen[seenKey()] = [...seen, piece.id];
  persist();
  showPiece(piece);
  if (newRound) showToast("All pieces seen in this key — starting a new round.");
}

function startPractice() {
  if (!availablePieces().length) {
    updateSelectionStatus();
    return;
  }
  pickNext();
}

function openInfo() {
  const piece = state.current;
  if (!piece) return;
  el("info-title").textContent = piece.title;
  const details = [];
  if (piece.tune) details.push(piece.tune);
  details.push(`Originally ${piece.original_key}`);
  details.push(piece.meter);
  details.push(`Level ${piece.rhythm_level} — ${piece.rhythm_label}`);
  details.push(`Shortest note: ${piece.shortest_note_name}`);
  if (piece.has_tuplets) details.push("Tuplets");
  if (piece.has_dotted) details.push("Dotted rhythms");
  if (piece.page_count > 1) details.push(`${piece.page_count} pages`);
  if (typeof piece.difficulty_score === "number") {
    details.push(`Overall difficulty ${piece.difficulty_score}/7 (${piece.difficulty_band_label})`);
  }
  el("info-details").textContent = details.join(" · ");
  el("info-pdf").href = piece.pdf;
  const source = el("info-source");
  if (piece.source_pdf) {
    source.href = piece.source_pdf;
    source.hidden = false;
  } else {
    source.hidden = true;
    source.removeAttribute("href");
  }

  const midi = el("info-midi");
  const play = el("info-play");
  const audioStatus = el("info-audio-status");
  if (piece.midi) {
    midi.href = piece.midi;
    midi.hidden = false;
    play.hidden = false;
    play.disabled = false;
    play.textContent = "Listen";
  } else {
    midi.hidden = true;
    midi.removeAttribute("href");
    play.hidden = true;
  }
  audioStatus.hidden = true;
  audioStatus.textContent = "";

  el("info-overlay").hidden = false;
  el("info-close").focus();
}

function closeInfo() {
  stopMidi();
  el("info-overlay").hidden = true;
}

function bind() {
  el("start").addEventListener("click", startPractice);
  el("next").addEventListener("click", pickNext);
  el("menu").addEventListener("click", showSelection);
  el("info").addEventListener("click", openInfo);
  el("info-play").addEventListener("click", () => {
    if (state.current) playMidi(state.current);
  });
  el("info-close").addEventListener("click", closeInfo);
  el("info-overlay").addEventListener("click", (event) => {
    if (event.target === el("info-overlay")) closeInfo();
  });
  el("group-filter").addEventListener("change", (event) => {
    state.groupBy = event.target.value === "score" ? "score" : "rhythm";
    state.difficulty = "all";
    populateDifficulties();
    persist();
    updateSelectionStatus();
  });
  el("difficulty-filter").addEventListener("change", (event) => {
    state.difficulty = event.target.value;
    persist();
    updateSelectionStatus();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeInfo();
  });

  let resizeTimer;
  window.addEventListener("resize", () => {
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(() => {
      if (state.current && !el("practice-view").hidden) {
        renderScore(state.current);
      }
    }, 180);
  });
}

async function init() {
  const saved = savedState();
  const params = new URLSearchParams(window.location.search);
  state.seen = saved.seen || {};
  state.groupBy = saved.groupBy === "score" ? "score" : "rhythm";
  if (params.get("group") === "score" || params.get("group") === "rhythm") {
    state.groupBy = params.get("group");
  }
  state.difficulty = saved.difficulty || "all";
  if (params.get("difficulty") !== null) {
    state.difficulty = params.get("difficulty");
  }

  try {
    const response = await fetch("app.json", { cache: "no-cache" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    state.manifest = await response.json();
  } catch (error) {
    el("selection-status").textContent =
      "Could not load the library manifest. Start the server from build/library.";
    console.error(error);
    return;
  }

  const keys = state.manifest.circle_of_fifths;
  const withPieces = keys.filter((key) => {
    const data = keyData(key);
    return data && data.pieces.length;
  });
  state.key = withPieces.includes(saved.key) ? saved.key : withPieces[0] || keys[0];

  if (state.groupBy === "score" && !difficultyOptions().length) {
    state.groupBy = "rhythm";
  }
  const validDifficulties = difficultyOptions().map((option) => option.value);
  if (state.difficulty !== "all" && !validDifficulties.includes(state.difficulty)) {
    state.difficulty = "all";
  }

  buildCircle();
  el("group-filter").value = state.groupBy;
  populateDifficulties();
  selectKey(state.key);
  bind();
  el("info").disabled = true;
  showSelection();

  const requestedKey = params.get("key");
  if (requestedKey && keys.includes(requestedKey)) selectKey(requestedKey);

  const requestedPiece = params.get("piece");
  if (requestedPiece) {
    const found = state.manifest.keys
      .flatMap((keyEntry) => keyEntry.pieces)
      .find((piece) => piece.id === requestedPiece);
    if (found) {
      selectKey(found.target_key);
      showPiece(found);
      if (params.get("info") === "1") openInfo();
    }
  } else if (params.get("start") === "1" || params.get("pick") === "1") {
    startPractice();
    if (params.get("info") === "1") openInfo();
  }
}

init();
