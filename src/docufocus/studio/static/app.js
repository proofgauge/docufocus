const PRESET_LABELS = {
  newspaper: "Newspaper clipping",
  manuscript: "Parchment manuscript",
  blueprint: "Historical blueprint",
};

const SHOWCASE_TIME = {
  newspaper: 5.4,
  manuscript: 4.8,
  blueprint: 5.3,
};

const state = {
  preset: "newspaper",
  theme: "archival-warm",
  aspect: "16:9",
  time: 5.4,
  duration: 11.6,
  zoom: 0,
  grain: 0.34,
  vignette: 0.52,
  spotlight: true,
  highlight: true,
  highlightColor: "#e8b040",
  highlightCustom: false,
  playing: false,
};

const themeHighlights = {
  "archival-warm": "#e8b040",
  "newspaper-noir": "#d6ba48",
  "dark-doc": "#d49e3a",
  "museum-clean": "#ecc456",
};

const durations = {
  newspaper: 11.6,
  manuscript: 10.9,
  blueprint: 11.0,
};

const els = {
  preview: document.getElementById("preview"),
  placeholder: document.getElementById("preview-placeholder"),
  status: document.getElementById("status"),
  preset: document.getElementById("preset"),
  theme: document.getElementById("theme"),
  aspect: document.getElementById("aspect"),
  time: document.getElementById("time"),
  timeReadout: document.getElementById("time-readout"),
  zoom: document.getElementById("zoom"),
  zoomReadout: document.getElementById("zoom-readout"),
  grain: document.getElementById("grain"),
  grainReadout: document.getElementById("grain-readout"),
  vignette: document.getElementById("vignette"),
  vignetteReadout: document.getElementById("vignette-readout"),
  spotlight: document.getElementById("spotlight"),
  highlight: document.getElementById("highlight"),
  highlightColor: document.getElementById("highlight-color"),
  cli: document.getElementById("cli-command"),
  copy: document.getElementById("copy-cli"),
  play: document.getElementById("play"),
};

let previewUrl = null;
let timer = null;
let inflight = 0;
let playClock = null;

function cliCommand() {
  const parts = [
    "docufocus",
    "--preset",
    state.preset,
    "--theme",
    state.theme,
    "--aspect",
    state.aspect,
    "--grain",
    state.grain.toFixed(2),
    "--vignette",
    state.vignette.toFixed(2),
    "--highlight-color",
    state.highlightColor,
    "-o",
    "docufocus-out.mp4",
  ];
  return parts.join(" ");
}

function applyDuration(preset) {
  const next = Number(durations[preset] || state.duration || 11.6);
  state.duration = next;
  els.time.max = String(next);
  const showcase = Number(SHOWCASE_TIME[preset] || Math.min(1.4, next));
  state.time = Math.min(showcase, next);
  els.time.value = String(state.time);
}

function syncReadouts() {
  els.timeReadout.textContent = `${state.time.toFixed(2)}s / ${state.duration.toFixed(1)}s`;
  els.zoomReadout.textContent = state.zoom.toFixed(2);
  els.grainReadout.textContent = state.grain.toFixed(2);
  els.vignetteReadout.textContent = state.vignette.toFixed(2);
  els.cli.textContent = cliCommand();
  els.play.textContent = state.playing ? "Pause" : "Play";
}

function schedulePreview() {
  syncReadouts();
  window.clearTimeout(timer);
  timer = window.setTimeout(requestPreview, 80);
}

async function requestPreview() {
  const ticket = ++inflight;
  els.status.textContent = "Rendering…";
  try {
    const response = await fetch("/api/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        preset: state.preset,
        theme: state.theme,
        aspect: state.aspect,
        time: state.time,
        zoom: state.zoom,
        grain: state.grain,
        vignette: state.vignette,
        spotlight: state.spotlight,
        highlight: state.highlight,
        highlight_color: state.highlightColor,
      }),
    });
    if (!response.ok) {
      const err = await response.json().catch(() => ({ error: response.statusText }));
      throw new Error(err.error || "Preview failed");
    }
    const blob = await response.blob();
    if (ticket !== inflight) {
      return;
    }
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    previewUrl = URL.createObjectURL(blob);
    els.preview.src = previewUrl;
    els.preview.hidden = false;
    if (els.placeholder) {
      els.placeholder.hidden = true;
    }
    els.status.textContent = "Preview ready";
  } catch (error) {
    if (ticket === inflight) {
      els.status.textContent = error.message || "Preview failed";
    }
  }
}

function stopPlayback() {
  state.playing = false;
  if (playClock) {
    window.clearInterval(playClock);
    playClock = null;
  }
  syncReadouts();
}

function startPlayback() {
  state.playing = true;
  syncReadouts();
  playClock = window.setInterval(() => {
    state.time = Math.min(state.duration, state.time + 0.12);
    els.time.value = String(state.time);
    schedulePreview();
    if (state.time >= state.duration) {
      stopPlayback();
    }
  }, 120);
}

function bind() {
  els.preset.addEventListener("change", () => {
    state.preset = els.preset.value;
    stopPlayback();
    applyDuration(state.preset);
    schedulePreview();
  });
  els.theme.addEventListener("change", () => {
    state.theme = els.theme.value;
    if (!state.highlightCustom && themeHighlights[state.theme]) {
      state.highlightColor = themeHighlights[state.theme];
      els.highlightColor.value = state.highlightColor;
    }
    schedulePreview();
  });
  els.aspect.addEventListener("change", () => {
    state.aspect = els.aspect.value;
    document.getElementById("preview-wrap").classList.toggle("portrait", state.aspect === "9:16");
    schedulePreview();
  });
  els.time.addEventListener("input", () => {
    state.time = Number(els.time.value);
    schedulePreview();
  });
  els.zoom.addEventListener("input", () => {
    state.zoom = Number(els.zoom.value);
    schedulePreview();
  });
  els.grain.addEventListener("input", () => {
    state.grain = Number(els.grain.value);
    schedulePreview();
  });
  els.vignette.addEventListener("input", () => {
    state.vignette = Number(els.vignette.value);
    schedulePreview();
  });
  els.spotlight.addEventListener("change", () => {
    state.spotlight = els.spotlight.checked;
    schedulePreview();
  });
  els.highlight.addEventListener("change", () => {
    state.highlight = els.highlight.checked;
    schedulePreview();
  });
  els.highlightColor.addEventListener("input", () => {
    state.highlightColor = els.highlightColor.value;
    state.highlightCustom = true;
    schedulePreview();
  });
  els.play.addEventListener("click", () => {
    if (state.playing) {
      stopPlayback();
      return;
    }
    if (state.time >= state.duration) {
      state.time = 0;
      els.time.value = "0";
    }
    startPlayback();
  });
  els.copy.addEventListener("click", async () => {
    const command = cliCommand();
    try {
      await navigator.clipboard.writeText(command);
      els.copy.textContent = "Copied";
      window.setTimeout(() => {
        els.copy.textContent = "Copy CLI Command";
      }, 1200);
    } catch {
      els.cli.textContent = command;
    }
  });
}

async function boot() {
  try {
    const meta = await fetch("/api/meta").then((r) => r.json());
    if (Array.isArray(meta.presets) && meta.presets.length) {
      els.preset.innerHTML = meta.presets
        .map((name) => `<option value="${name}">${PRESET_LABELS[name] || name}</option>`)
        .join("");
    }
    if (Array.isArray(meta.themes) && meta.themes.length) {
      els.theme.innerHTML = meta.themes
        .map((theme) => `<option value="${theme.id}">${theme.label}</option>`)
        .join("");
      for (const theme of meta.themes) {
        if (theme.id && theme.highlight) {
          themeHighlights[theme.id] = theme.highlight.toLowerCase();
        }
      }
    }
    if (meta.durations && typeof meta.durations === "object") {
      Object.assign(durations, meta.durations);
    }
  } catch {
    // Keep the static fallbacks already in the markup.
  }
  bind();
  applyDuration(state.preset);
  syncReadouts();
  requestPreview();
}

boot();
