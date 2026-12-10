import createVerovioModule from "./vendor/verovio/verovio-module.mjs";
import { VerovioToolkit } from "./vendor/verovio/verovio.mjs";

const STORAGE_KEY = "scoreshift-pwa-v1";
const CORPUS_CACHE = "scoreshift-pwa-corpus-v1";
const SCALE = 40;
const PAGE_MODES = new Set(["screen", "a4-portrait", "a4-landscape"]);
const SCREEN_SYSTEM_HEIGHT = 530;
const SCREEN_PAGE_MARGIN = 180;
const MAX_BARS_PER_SYSTEM = 8;
const state = {
  manifest: null,
  key: "C",
  difficulty: "all",
  pageMode: "screen",
  current: null,
  seen: {},
  renderToken: 0,
  toolkitPromise: null,
  audio: null,
  audioMaster: null,
  audioNodes: [],
  audioTimer: null,
  audioToken: 0,
  pageIndex: 0,
  pageElements: [],
  currentXml: null,
  currentXmlId: null,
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
      difficulty: state.difficulty,
      pageMode: state.pageMode,
      seen: state.seen,
    }),
  );
}

function pieces() {
  return state.manifest ? state.manifest.pieces : [];
}

function availablePieces() {
  if (state.difficulty === "all") return pieces();
  const level = Number(state.difficulty);
  return pieces().filter((piece) => piece.rhythm_level === level);
}

function difficultyOptions() {
  const levels = new Map();
  for (const piece of pieces()) {
    if (!levels.has(piece.rhythm_level)) {
      levels.set(piece.rhythm_level, piece.rhythm_label);
    }
  }
  return [...levels.entries()].sort((a, b) => a[0] - b[0]);
}

function difficultyLabel(value = state.difficulty) {
  if (value === "all") return "";
  const entry = difficultyOptions().find(([level]) => String(level) === String(value));
  return entry ? entry[1] : "";
}

function populateDifficulties() {
  const select = el("difficulty-filter");
  select.replaceChildren(new Option("Any", "all"));
  for (const [level, label] of difficultyOptions()) {
    select.add(new Option(`Level ${level} — ${label}`, String(level)));
  }
  select.value = state.difficulty;
}

function buildCircle() {
  const circle = el("circle");
  circle.replaceChildren();
  const keys = state.manifest.circle_of_fifths;
  keys.forEach((key, index) => {
    const angle = -Math.PI / 2 + (index * 2 * Math.PI) / keys.length;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "key";
    button.textContent = keyLabel(key);
    button.dataset.key = key;
    button.setAttribute(
      "aria-label",
      `${key.replace(/b$/, " flat").replace(/#$/, " sharp")} major`,
    );
    button.style.left = `${50 + 42 * Math.cos(angle)}%`;
    button.style.top = `${50 + 42 * Math.sin(angle)}%`;
    button.addEventListener("click", () => selectKey(key));
    circle.appendChild(button);
  });
}

function selectKey(key) {
  state.key = key;
  for (const button of document.querySelectorAll(".key")) {
    button.classList.toggle("selected", button.dataset.key === key);
  }
  el("key-caption").textContent = `${keyLabel(key)} major`;
  updateSelectionStatus();
  persist();
}

function updateSelectionStatus() {
  const count = availablePieces().length;
  el("start").disabled = count === 0;
  el("selection-status").textContent = count
    ? ""
    : `No pieces are available at this rhythm level yet.`;
}

function showSelection() {
  stopMidi();
  cancelRender();
  clearScore();
  state.current = null;
  updatePlayButtons();
  el("practice-view").hidden = true;
  el("selection-view").hidden = false;
  closeInfo();
  updateSelectionStatus();
}

function showPractice() {
  el("selection-view").hidden = true;
  el("practice-view").hidden = false;
}

function clearScore() {
  el("score-pages").replaceChildren();
  el("score-stage").classList.remove("has-pages");
  state.pageIndex = 0;
  state.pageElements = [];
  el("page-nav").hidden = true;
  el("page-prev-edge").hidden = true;
  el("page-next-edge").hidden = true;
  el("score-loading").hidden = true;
  el("practice-empty").hidden = true;
}

function cancelRender() {
  state.renderToken += 1;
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

function scoreErrorMessage(message) {
  const empty = el("practice-empty");
  empty.replaceChildren();
  empty.textContent = message;
  empty.hidden = false;
}

async function verovioToolkit() {
  if (!state.toolkitPromise) {
    state.toolkitPromise = createVerovioModule().then((module) => new VerovioToolkit(module));
  }
  return state.toolkitPromise;
}

function keyLabel(key) {
  return key.replace(/b$/, "\u266D").replace(/#$/, "\u266F");
}

function transposeName(piece, key) {
  const shift = piece.shifts[key] || 0;
  if (!shift) return "";
  return `${shift > 0 ? "+" : "-"}${key}`;
}

function scoreStageSize() {
  const stage = el("score-stage");
  const style = window.getComputedStyle(stage);
  const width = stage.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
  const height = stage.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
  return { width: Math.max(280, width), height: Math.max(280, height) };
}

function screenLayout(piece, area) {
  const landscape = area.width >= area.height;
  const bars = Math.max(1, piece.bars || 16);
  if (bars <= 8) {
    const beats = parseFloat(piece.meter) || 4;
    const targetBarWidth = Math.max(180, 60 * beats);
    const maxSystems = area.width >= area.height ? 4 : 5;
    let barsPerSystem = Math.max(
      1,
      Math.min(bars, Math.floor(area.width / targetBarWidth)),
    );
    let systemsPage = Math.min(maxSystems, Math.ceil(bars / barsPerSystem));
    barsPerSystem = Math.ceil(bars / systemsPage);
    systemsPage = Math.ceil(bars / barsPerSystem);
    const pageHeight = systemsPage * SCREEN_SYSTEM_HEIGHT + SCREEN_PAGE_MARGIN;
    let pageWidth = Math.round((area.width * pageHeight) / area.height);
    const minBarWidth = area.width >= 600 ? 300 : 150;
    const minWidth = barsPerSystem * minBarWidth;
    if (pageWidth < minWidth) pageWidth = minWidth;
    return {
      width: pageWidth,
      height: pageHeight,
      scale: Math.min(
        (area.width * 100) / pageWidth,
        (area.height * 100) / pageHeight,
      ),
      systemsPage,
      barsPerSystem,
    };
  }
  const maxSystems = landscape ? 4 : 5;
  const systemsPage = Math.min(maxSystems, Math.max(1, Math.ceil(bars / 6)));
  const barsPerSystem = Math.min(
    MAX_BARS_PER_SYSTEM,
    Math.max(1, Math.ceil(bars / systemsPage)),
  );
  let pageHeight = systemsPage * SCREEN_SYSTEM_HEIGHT + SCREEN_PAGE_MARGIN;
  let pageWidth = Math.round((area.width * pageHeight) / area.height);
  const minBarWidth = area.width >= 1200 ? 300 : area.width >= 600 ? 200 : 150;
  const minWidth = barsPerSystem * minBarWidth;
  if (pageWidth < minWidth) {
    pageWidth = minWidth;
    pageHeight = Math.round((pageWidth * area.height) / area.width);
  }
  return {
    width: pageWidth,
    height: pageHeight,
    scale: (area.width * 100) / pageWidth,
    systemsPage,
    barsPerSystem,
  };
}

function pageLayout(piece) {
  if (state.pageMode === "a4-portrait") {
    return { width: 2100, height: 2970, scale: SCALE, systemsPage: 0, barsPerSystem: 0 };
  }
  if (state.pageMode === "a4-landscape") {
    return { width: 2970, height: 2100, scale: SCALE, systemsPage: 0, barsPerSystem: 0 };
  }
  return screenLayout(piece, scoreStageSize());
}

function withForcedBreaks(xml, layout, bars) {
  if (!layout.barsPerSystem || !layout.systemsPage) return xml;
  const pageBars = layout.barsPerSystem * layout.systemsPage;
  let result = xml;
  for (let measure = 2; measure <= bars; measure += 1) {
    const newSystem = (measure - 1) % layout.barsPerSystem === 0;
    if (!newSystem) continue;
    const newPage = (measure - 1) % pageBars === 0;
    const attribute = newPage ? 'new-page="yes"' : 'new-system="yes"';
    result = result.replace(
      new RegExp(`(<measure\\s+number="${measure}"[^>]*>)`, "g"),
      `$1<print ${attribute} />`,
    );
  }
  return result;
}

function setPage(index) {
  const count = state.pageElements.length;
  if (!count) {
    state.pageIndex = 0;
    return;
  }
  state.pageIndex = Math.max(0, Math.min(count - 1, index));
  state.pageElements.forEach((page, pageIndex) => {
    page.hidden = pageIndex !== state.pageIndex;
  });
  el("score-stage").classList.toggle("has-pages", count > 1);
  el("page-nav").hidden = count <= 1;
  el("page-indicator").textContent = `${state.pageIndex + 1} / ${count}`;
  el("page-prev").disabled = state.pageIndex <= 0;
  el("page-next").disabled = state.pageIndex >= count - 1;
  el("page-prev-edge").hidden = state.pageIndex <= 0;
  el("page-next-edge").hidden = state.pageIndex >= count - 1;
}

function turnPage(delta) {
  if (state.pageElements.length <= 1) return;
  setPage(state.pageIndex + delta);
}

async function renderScore(piece, { keepPage = false } = {}) {
  cancelRender();
  const token = state.renderToken;
  const previousPage = state.pageIndex;
  clearScore();
  el("score-loading").hidden = false;
  try {
    let xml = state.currentXml;
    if (state.currentXmlId !== piece.id || !xml) {
      const response = await fetch(`corpus/${piece.xml}`);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      xml = await response.text();
      state.currentXml = xml;
      state.currentXmlId = piece.id;
    }
    if (token !== state.renderToken) return;
    const toolkit = await verovioToolkit();
    if (token !== state.renderToken) return;
    const layout = pageLayout(piece);
    const bars = Math.max(1, piece.bars || 16);
    const renderXml = withForcedBreaks(xml, layout, bars);
    const options = {
      inputFrom: "xml",
      scale: layout.scale,
      pageWidth: layout.width,
      pageHeight: layout.height,
      adjustPageHeight: false,
      adjustPageWidth: false,
      footer: "none",
      header: "none",
      mnumInterval: 1,
      breaks: layout.barsPerSystem && bars > layout.barsPerSystem ? "encoded" : "auto",
      breaksNoWidow: true,
      // Justify a final system that is nearly as full as the others; leave
      // only a genuinely short tail at its natural width.  Verovio does not
      // offer partial justification, so this chooses between full width and
      // natural width.
      ...(layout.barsPerSystem
        ? {
            minLastJustification:
              bars <= 8 ||
              (bars % layout.barsPerSystem || layout.barsPerSystem) /
                layout.barsPerSystem >=
                0.6
                ? 0
                : 1,
          }
        : {}),
      spacingStaff: 12,
      spacingSystem: 16,
    };
    // Always set transpose, including the empty string.  Verovio's
    // setOptions merges into the existing toolkit, so omitting this would
    // leave the previous piece's transpose in place when Next is pressed.
    options.transpose = transposeName(piece, state.key);
    toolkit.setOptions(options);
    if (!toolkit.loadData(renderXml)) throw new Error("Verovio could not load the score");
    const pages = toolkit.getPageCount();
    const container = el("score-pages");
    for (let page = 1; page <= pages; page += 1) {
      const svg = toolkit.renderToSVG(page, {});
      const wrapper = document.createElement("div");
      wrapper.className = "score-page";
      wrapper.innerHTML = svg;
      wrapper.hidden = true;
      container.appendChild(wrapper);
      state.pageElements.push(wrapper);
    }
    el("score-loading").hidden = true;
    el("practice-empty").hidden = true;
    setPage(keepPage ? previousPage : 0);
  } catch (error) {
    if (token !== state.renderToken) return;
    console.error(error);
    el("score-loading").hidden = true;
    clearScore();
    scoreErrorMessage(`Could not render this score: ${error.message}`);
  }
}

function showPiece(piece) {
  stopMidi();
  state.current = piece;
  updatePlayButtons();
  showPractice();
  renderScore(piece);
  const difficulty = difficultyLabel();
  el("practice-meta").textContent = difficulty
    ? `${keyLabel(state.key)} major · ${difficulty} · OH ${piece.id}`
    : `${keyLabel(state.key)} major · OH ${piece.id}`;
  el("info").disabled = false;
}

function seenKey() {
  return `${state.key}:${state.difficulty}`;
}

function seenIds() {
  return new Set(state.seen[seenKey()] || []);
}

function pickNext() {
  const all = availablePieces();
  if (!all.length) {
    showPractice();
    cancelRender();
    clearScore();
    scoreErrorMessage(`No pieces are available at this rhythm level.`);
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

/* ---------- MIDI preview ---------- */

function updatePlayButtons({ playing = false, disabled = false } = {}) {
  const hasMidi = Boolean(state.current && state.current.midi);
  for (const id of ["practice-play", "info-play"]) {
    const button = el(id);
    if (!button) continue;
    button.hidden = !hasMidi;
    button.disabled = disabled;
    button.textContent = playing ? "Stop" : "Listen";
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
      // already stopped
    }
  }
  state.audioNodes = [];
  if (state.audioMaster) {
    try {
      state.audioMaster.disconnect();
    } catch {
      // already disconnected
    }
    state.audioMaster = null;
  }
  if (state.audio) {
    const ctx = state.audio;
    state.audio = null;
    ctx.close().catch(() => {});
  }
  updatePlayButtons();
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
  u16();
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
        // system real-time: no data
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
              rawNotes.push({ note, start: started.start, end: tick, velocity: started.velocity });
              active.delete(note);
            }
          }
        } else if (type === 0x80) {
          const note = u8();
          u8();
          const started = active.get(note);
          if (started) {
            rawNotes.push({ note, start: started.start, end: tick, velocity: started.velocity });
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
      rawNotes.push({ note, start: started.start, end: tick, velocity: started.velocity });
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
  return { notes, duration: notes.length ? notes[notes.length - 1].end : 0 };
}

async function playMidi(piece) {
  if (!piece || !piece.midi) return;
  if (state.audio) {
    stopMidi();
    return;
  }
  const status = el("info-audio-status");
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) {
    showToast("Audio is not supported.");
    status.hidden = false;
    status.textContent = "Audio is not supported.";
    return;
  }
  updatePlayButtons({ disabled: true });
  status.hidden = false;
  status.textContent = "Loading…";
  const ctx = new AudioContextClass();
  state.audio = ctx;
  const token = ++state.audioToken;
  try {
    await ctx.resume();
    const response = await fetch(`corpus/${piece.midi}`);
    if (token !== state.audioToken) return;
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const parsed = parseMidi(await response.arrayBuffer());
    if (token !== state.audioToken) return;
    const shift = piece.shifts[state.key] || 0;
    const notes = parsed.notes.map((note) => ({
      ...note,
      note: Math.max(0, Math.min(127, note.note + shift)),
    }));
    if (!notes.length) throw new Error("No notes in MIDI");
    const master = ctx.createGain();
    master.gain.value = 0.16;
    master.connect(ctx.destination);
    const start = ctx.currentTime + 0.08;
    const nodes = [];
    for (const note of notes) {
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
    updatePlayButtons({ playing: true });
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
  }
}

function openInfo() {
  const piece = state.current;
  if (!piece) return;
  el("info-title").textContent = piece.title;
  const details = [];
  if (piece.tune) details.push(piece.tune);
  if (piece.composer) details.push(piece.composer);
  if (piece.author) details.push(piece.author);
  details.push(`Originally ${keyLabel(piece.original_key)}`);
  details.push(piece.meter);
  details.push(`Level ${piece.rhythm_level} — ${piece.rhythm_label}`);
  details.push(`Shortest note: ${piece.shortest_note_name}`);
  details.push(`Overall difficulty ${piece.difficulty_score}/7 (${piece.difficulty_band_label})`);
  el("info-details").textContent = details.join(" · ");
  const midi = el("info-midi");
  const status = el("info-audio-status");
  updatePlayButtons({ playing: Boolean(state.audio) });
  if (piece.midi) {
    midi.href = `corpus/${piece.midi}`;
    midi.hidden = false;
  } else {
    midi.hidden = true;
    midi.removeAttribute("href");
  }
  status.hidden = true;
  el("info-overlay").hidden = false;
  el("info-close").focus();
}

function closeInfo() {
  stopMidi();
  el("info-overlay").hidden = true;
}

/* ---------- offline corpus ---------- */

function corpusCacheName() {
  return CORPUS_CACHE;
}

async function corpusCacheReady() {
  if (!("caches" in window)) return false;
  const cache = await caches.open(corpusCacheName());
  if (!pieces().length) return false;
  const first = await cache.match(new URL(`corpus/${pieces()[0].xml}`, location.href).href);
  const last = await cache.match(new URL(`corpus/${pieces()[pieces().length - 1].midi}`, location.href).href);
  return Boolean(first && last);
}

async function updateCorpusStatus() {
  const title = el("corpus-title");
  const description = el("corpus-description");
  const meta = el("corpus-meta");
  const status = el("corpus-status");
  const download = el("corpus-download");
  const remove = el("corpus-remove");
  const m = state.manifest;
  if (!m) return;
  title.textContent = m.title;
  description.textContent = m.description;
  const bytes = m.pieces.reduce((sum, p) => sum + (p.xml_size || 0) + (p.midi_size || 0), 0);
  meta.textContent = `${m.piece_count} pieces · ${(bytes / 1e6).toFixed(1)} MB · original-key MusicXML + MIDI`;
  const secure = window.isSecureContext || location.hostname === "localhost";
  const cached = await corpusCacheReady();
  download.disabled = !secure || cached;
  download.textContent = cached ? "Available offline" : "Download for offline";
  remove.hidden = !cached;
  status.textContent = secure
    ? cached
      ? "Stored on this device. You can practice without a network."
      : "Download once, then practice offline."
    : "Offline download requires HTTPS or localhost.";
}

async function downloadCorpus() {
  const download = el("corpus-download");
  const status = el("corpus-status");
  const cache = await caches.open(corpusCacheName());
  download.disabled = true;
  const total = pieces().length * 2 + 1;
  let done = 0;
  try {
    for (const piece of pieces()) {
      for (const relative of [piece.xml, piece.midi]) {
        const url = new URL(`corpus/${relative}`, location.href).href;
        const response = await fetch(url);
        if (!response.ok) throw new Error(`HTTP ${response.status} for ${relative}`);
        await cache.put(url, response.clone());
        done += 1;
        download.textContent = `Downloading… ${Math.round((done / total) * 100)}%`;
      }
    }
    const corpusResponse = await fetch("corpus/corpus.json");
    if (corpusResponse.ok) {
      await cache.put(new URL("corpus/corpus.json", location.href).href, corpusResponse.clone());
    }
    done += 1;
    download.textContent = "Available offline";
    download.disabled = true;
    el("corpus-remove").hidden = false;
    status.textContent = "Stored on this device. You can practice without a network.";
  } catch (error) {
    console.error(error);
    download.textContent = "Download failed — retry";
    download.disabled = false;
    status.textContent = "The corpus could not be stored. Check the connection and try again.";
  }
}

async function removeCorpus() {
  await caches.delete(corpusCacheName());
  el("corpus-remove").hidden = true;
  el("corpus-download").disabled = false;
  el("corpus-download").textContent = "Download for offline";
  el("corpus-status").textContent = "Download once, then practice offline.";
}

function setPageMode(mode) {
  if (!PAGE_MODES.has(mode)) return;
  state.pageMode = mode;
  el("page-size").value = mode;
  persist();
}

function rerenderCurrent() {
  if (!state.current || el("practice-view").hidden) return;
  renderScore(state.current, { keepPage: true });
}

function bind() {
  el("start").addEventListener("click", startPractice);
  el("next").addEventListener("click", pickNext);
  el("menu").addEventListener("click", showSelection);
  el("info").addEventListener("click", openInfo);
  el("info-play").addEventListener("click", () => {
    if (state.current) playMidi(state.current);
  });
  el("practice-play").addEventListener("click", () => {
    if (state.current) playMidi(state.current);
  });
  el("info-close").addEventListener("click", closeInfo);
  el("info-overlay").addEventListener("click", (event) => {
    if (event.target === el("info-overlay")) closeInfo();
  });
  el("difficulty-filter").addEventListener("change", (event) => {
    state.difficulty = event.target.value;
    persist();
    updateSelectionStatus();
  });
  el("page-size").addEventListener("change", (event) => {
    setPageMode(event.target.value);
    rerenderCurrent();
  });
  el("page-prev").addEventListener("click", () => turnPage(-1));
  el("page-next").addEventListener("click", () => turnPage(1));
  el("page-prev-edge").addEventListener("click", () => turnPage(-1));
  el("page-next-edge").addEventListener("click", () => turnPage(1));
  el("score-stage").addEventListener("click", (event) => {
    if (state.pageElements.length <= 1) return;
    if (event.target.closest("button, a, .page-nav")) return;
    const rect = el("score-pages").getBoundingClientRect();
    turnPage(event.clientX < rect.left + rect.width / 2 ? -1 : 1);
  });
  el("corpus-download").addEventListener("click", downloadCorpus);
  el("corpus-remove").addEventListener("click", removeCorpus);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeInfo();
      return;
    }
    if (el("practice-view").hidden || !el("info-overlay").hidden) return;
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      turnPage(-1);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      turnPage(1);
    }
  });
  let resizeTimer = 0;
  const handleViewportChange = () => {
    if (state.pageMode !== "screen") return;
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(rerenderCurrent, 250);
  };
  window.addEventListener("resize", handleViewportChange);
  window.addEventListener("orientationchange", handleViewportChange);
  window.addEventListener("online", updateCorpusStatus);
  window.addEventListener("offline", updateCorpusStatus);
}

async function init() {
  const saved = savedState();
  state.seen = saved.seen || {};
  state.difficulty = saved.difficulty || "all";
  state.pageMode = PAGE_MODES.has(saved.pageMode) ? saved.pageMode : "screen";
  try {
    const response = await fetch("corpus/corpus.json", { cache: "no-cache" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    state.manifest = await response.json();
  } catch (error) {
    el("corpus-title").textContent = "Corpus could not be loaded";
    el("corpus-description").textContent = "Build the symbolic corpus and serve the PWA from its build directory.";
    console.error(error);
    return;
  }
  const keys = state.manifest.circle_of_fifths;
  state.key = keys.includes(saved.key) ? saved.key : "C";
  const valid = difficultyOptions().map(([level]) => String(level));
  if (state.difficulty !== "all" && !valid.includes(state.difficulty)) {
    state.difficulty = "all";
  }
  const params = new URLSearchParams(location.search);
  const requestedPageSize = params.get("pageSize");
  if (PAGE_MODES.has(requestedPageSize)) state.pageMode = requestedPageSize;
  populateDifficulties();
  el("page-size").value = state.pageMode;
  buildCircle();
  selectKey(state.key);
  bind();
  el("info").disabled = true;
  showSelection();
  await updateCorpusStatus();

  if ("serviceWorker" in navigator && (window.isSecureContext || location.hostname === "localhost")) {
    navigator.serviceWorker.register("./sw.js").catch((error) => {
      console.error("Service worker registration failed", error);
    });
  }
  const requestedKey = params.get("key");
  if (requestedKey && keys.includes(requestedKey)) selectKey(requestedKey);
  if (params.get("start") === "1") startPractice();
  const requestedPiece = params.get("piece");
  if (requestedPiece) {
    const piece = pieces().find((entry) => entry.id === requestedPiece);
    if (piece) showPiece(piece);
  }
}

init();
