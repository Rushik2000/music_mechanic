// Feature: Ducking. Add a voice and an instrumental, trim both, and merge them with the music ducked under the voice.
downloadSelectors.push("#dkdl");

const DK_ACCEPT = "audio/*,.mp3,.wav,.m4a,.flac,.aac,.ogg,.opus,.webm";
const DK_FIELDS = [  // [setting name, label, step]
  ["depth_db", "Duck depth (dB)", 0.5], ["lookahead_ms", "Look-ahead (ms)", 10],
  ["fade_down_ms", "Fade down (ms)", 10], ["hold_ms", "Hold (ms)", 10], ["fade_up_ms", "Fade up (ms)", 10],
  ["voice_db", "Voice volume (dB)", 0.5], ["music_db", "Music volume (dB)", 0.5], ["target_lufs", "Loudness (LUFS)", 0.5]];
const DK_TRACKS = [
  {key: "voice", box: "dkvoice", title: "Your voice", add: "add voice recording"},
  {key: "inst", box: "dkinst", title: "Instrumental (no vocals)", add: "add instrumental"}];

const dk = {voice: null, inst: null};  // loaded files: {file, buffer, peaks, duration, start, end}
let dkId = null, dkBusy = false, dkMax = 10, dkConfig = null, dkPreview = null, dkAudio = null;
let dkOffset = 0;    // where the voice starts on the mix timeline, in seconds
let dkPos = 0;       // playhead on the mix timeline, in seconds
let dkPlay = null;   // the "play together" preview while it runs
let dkDrag = null, dkAxis = 0;  // while the voice lane is being dragged
const dkClamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

const dkCtx = () => dkAudio ||= new AudioContext();
const dkTime = s => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, "0")}`;

// ---------- one card per file, with trimming ----------
function dkBuild(t) {
  const el = $(t.box);
  el.className = "card";
  el.innerHTML = `<b>${t.title}</b>
    <div class="actions" style="margin-top:10px"><label class="add"><span>${t.add}</span><input type="file" accept="${DK_ACCEPT}"></label><button class="adjust" hidden aria-expanded="false">Adjust</button></div>
    <p class="info" style="color:var(--mute);overflow-wrap:anywhere"></p>
    <div class="edit" hidden>
      <div class="dk-wave">
        <canvas width="600" height="80" role="img" aria-label="Waveform of ${t.title}"></canvas>
        <div class="dk-h s" role="slider" tabindex="0" aria-label="${t.title}: start"></div>
        <div class="dk-h e" role="slider" tabindex="0" aria-label="${t.title}: end"></div>
      </div>
      <p class="info" style="color:var(--mute);font-size:14px">Drag the two lines to crop the start and end. Arrow keys also work (hold Shift for bigger steps).</p>
      <div class="actions"><button class="prev">Preview</button><button class="reset">Reset</button></div>
    </div>`;
  const q = s => el.querySelector(s);
  t.q = q;
  q("input[type=file]").onchange = async e => { await dkLoad(t, e.target.files[0]); e.target.value = ""; };
  q(".adjust").onclick = () => {
    q(".edit").hidden = !q(".edit").hidden;
    q(".adjust").setAttribute("aria-expanded", String(!q(".edit").hidden));
    dkDraw(t);
  };
  q(".reset").onclick = () => { const tr = dk[t.key]; tr.start = 0; tr.end = tr.duration; dkUpdate(t); };
  q(".prev").onclick = () => dkPlayPreview(t);
  dkHandle(t, "start"); dkHandle(t, "end");
}

// A draggable (and keyboard-friendly) line on the waveform
function dkHandle(t, which) {
  const h = t.q(which === "start" ? ".dk-h.s" : ".dk-h.e"), wave = t.q(".dk-wave");
  const get = () => dk[t.key][which];
  const set = v => {
    const tr = dk[t.key];
    if (which === "start") tr.start = dkClamp(v, 0, tr.end - 0.5);
    else tr.end = dkClamp(v, tr.start + 0.5, tr.duration);
    dkUpdate(t);
  };
  let dragging = false;
  h.onpointerdown = e => { if (dkBusy || !dk[t.key]) return; dragging = true; h.setPointerCapture(e.pointerId); e.preventDefault(); };
  h.onpointermove = e => {
    if (!dragging) return;
    const r = wave.getBoundingClientRect();
    set((e.clientX - r.left) / r.width * dk[t.key].duration);
  };
  h.onpointerup = h.onpointercancel = () => { dragging = false; };
  h.onkeydown = e => {
    if (dkBusy || !dk[t.key]) return;
    const step = e.shiftKey ? 1 : 0.1;
    if (e.key === "ArrowLeft" || e.key === "ArrowDown") set(get() - step);
    else if (e.key === "ArrowRight" || e.key === "ArrowUp") set(get() + step);
    else return;
    e.preventDefault();
  };
}

function dkPlace(t) {
  const tr = dk[t.key];
  if (!tr) return;
  for (const [sel, val] of [[".dk-h.s", tr.start], [".dk-h.e", tr.end]]) {
    const h = t.q(sel);
    h.style.left = `${val / tr.duration * 100}%`;
    h.setAttribute("aria-valuemin", "0"); h.setAttribute("aria-valuemax", tr.duration.toFixed(2));
    h.setAttribute("aria-valuenow", val.toFixed(2)); h.setAttribute("aria-valuetext", dkTime(val));
  }
}

async function dkLoad(t, file) {
  if (!file || dkBusy) return;
  const info = t.q(".info");
  if (file.size > maxMb * 1024 * 1024) {
    info.textContent = `That file is ${(file.size / 1048576).toFixed(1)} MB. The limit is ${maxMb} MB.`;
    return;
  }
  dkStopPreview();
  info.textContent = "Reading the file…";
  try {
    const buffer = await dkCtx().decodeAudioData(await file.arrayBuffer());
    if (buffer.duration < 1) throw new Error("too short");
    dk[t.key] = {file, buffer, peaks: dkPeaks(buffer), duration: buffer.duration, start: 0, end: buffer.duration};
    dkPos = 0;
    t.q(".adjust").hidden = false;
    dkUpdate(t);
  } catch {
    dk[t.key] = null;
    info.textContent = "Couldn't read that file. Try an MP3, WAV, M4A, FLAC or OGG that is at least a second long.";
    t.q(".adjust").hidden = true; t.q(".edit").hidden = true;
    dkStopMix(); dkTimeline(); dkRefresh();
  }
}

function dkPeaks(buf, n = 600) {
  const ch = buf.getChannelData(0), step = Math.max(1, Math.floor(ch.length / n)), out = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const a = i * step, b = Math.min(ch.length, a + step), skip = Math.max(1, Math.floor((b - a) / 200));
    let m = 0;
    for (let j = a; j < b; j += skip) m = Math.max(m, Math.abs(ch[j]));
    out[i] = m;
  }
  return out;
}

function dkDraw(t) {
  const tr = dk[t.key];
  if (!tr || t.q(".edit").hidden) return;
  const c = t.q("canvas"), g = c.getContext("2d"), w = c.width, h = c.height;
  const x0 = tr.start / tr.duration * w, x1 = tr.end / tr.duration * w, bw = w / tr.peaks.length;
  g.clearRect(0, 0, w, h);
  tr.peaks.forEach((p, i) => {
    const x = i * bw, bar = Math.max(1, p * h * 0.95);
    g.fillStyle = x + bw >= x0 && x <= x1 ? "#2b3fd6" : "#a8adb3";  // blue = kept, grey = cropped away
    g.fillRect(x, (h - bar) / 2, Math.max(1, bw - 1), bar);
  });
}

function dkUpdate(t) {
  dkStopMix();
  const tr = dk[t.key];
  t.q(".info").textContent = `${tr.file.name} · using ${dkTime(tr.start)} to ${dkTime(tr.end)} (${dkTime(tr.end - tr.start)} of ${dkTime(tr.duration)})`;
  dkPlace(t); dkDraw(t); dkTimeline(); dkRefresh();
}

function dkStopPreview() {
  if (!dkPreview) return;
  const p = dkPreview; dkPreview = null;
  try { p.src.stop(); } catch {}
  p.btn.textContent = "Preview";
}

function dkPlayPreview(t) {
  dkStopMix();
  const tr = dk[t.key], btn = t.q(".prev"), wasThis = dkPreview && dkPreview.btn === btn;
  dkStopPreview();
  if (wasThis) return;
  const ctx = dkCtx(); ctx.resume();
  const src = ctx.createBufferSource();
  src.buffer = tr.buffer; src.connect(ctx.destination);
  src.start(0, tr.start, tr.end - tr.start);
  const p = {src, btn};
  dkPreview = p; btn.textContent = "Stop";
  src.onended = () => { if (dkPreview === p) { dkPreview = null; btn.textContent = "Preview"; } };
}

// ---------- line them up: play both together ----------
function dkLens() {
  const v = dk.voice ? dk.voice.end - dk.voice.start : 0, i = dk.inst ? dk.inst.end - dk.inst.start : 0;
  return {v, i, off: dkOffset, total: Math.max(i, dkOffset + v)};
}

function dkLane(g, tr, top, h, from, len, axis, w) {
  const x0 = Math.round(from / axis * w), x1 = Math.max(x0 + 1, Math.round((from + len) / axis * w));
  for (let x = x0; x < x1 && x < w; x++) {
    const tt = tr.start + (x - x0) / (x1 - x0) * len;
    const p = tr.peaks[Math.min(tr.peaks.length - 1, Math.floor(tt / tr.duration * tr.peaks.length))];
    const bar = Math.max(1, p * h * 0.95);
    g.fillRect(x, top + (h - bar) / 2, 1, bar);
  }
}

function dkDrawMix() {
  const c = $("dkmix"), g = c.getContext("2d"), w = c.width, h = c.height, {v, i, off, total} = dkLens();
  const axis = dkAxis || total;
  g.clearRect(0, 0, w, h);
  g.font = "12px sans-serif"; g.fillStyle = "#5c5c5c";
  g.fillText("Instrumental", 2, 12); g.fillText("Your voice (drag to move)", 2, 82);
  g.fillStyle = "#0000000d"; g.fillRect(0, 18, w, 48); g.fillRect(0, 88, w, 48);
  if (!axis) return;
  if (dk.inst) { g.fillStyle = "#2b3fd6"; dkLane(g, dk.inst, 18, 48, 0, i, axis, w); }
  if (dk.voice) { g.fillStyle = "#d6456a"; dkLane(g, dk.voice, 88, 48, off, v, axis, w); }
  g.fillStyle = "#141414"; g.fillRect(dkClamp(dkPos / axis * w, 1, w - 1) - 1, 14, 2, 126);  // playhead
}

function dkTimeline() {
  const {off, total} = dkLens();
  $("dkinfo").textContent = total
    ? `Your voice starts at ${dkTime(off)}. Finished mix: ${dkTime(total)}.` +
      (total > dkMax * 60 ? ` That is over the ${dkMax}-minute limit.` : "")
    : "Add both files to line them up.";
  dkDrawMix();
}

const dkField = k => { const i = [...$("dkadv").querySelectorAll("input")].find(x => x.dataset.k === k); return i ? +i.value || 0 : 0; };

function dkStopMix(finished) {
  if (!dkPlay) return;
  const p = dkPlay; dkPlay = null;
  cancelAnimationFrame(p.raf);
  p.srcs.forEach(s => { try { s.stop(); } catch {} });
  if (finished) dkPos = 0;
  $("dkplay").textContent = "Play together";
  dkDrawMix();
}

function dkPlayMix() {
  dkStopPreview(); dkStopMix();
  const {v, i, off, total} = dkLens();
  if (!dk.voice || !dk.inst || !total) return;
  if (dkPos >= total - 0.05) dkPos = 0;
  const ctx = dkCtx(); ctx.resume();
  const t0 = ctx.currentTime + 0.08, srcs = [];
  const add = (tr, when, from, len, db) => {  // plays len seconds of tr, starting at "when"
    if (len <= 0.01) return;
    const s = ctx.createBufferSource(), g = ctx.createGain();
    s.buffer = tr.buffer; g.gain.value = 10 ** (db / 20);
    s.connect(g); g.connect(ctx.destination); s.start(when, from, len); srcs.push(s);
  };
  if (dkPos < i) add(dk.inst, t0, dk.inst.start + dkPos, i - dkPos, dkField("music_db"));
  if (dkPos < off) add(dk.voice, t0 + (off - dkPos), dk.voice.start, v, dkField("voice_db"));
  else if (dkPos < off + v) add(dk.voice, t0, dk.voice.start + (dkPos - off), v - (dkPos - off), dkField("voice_db"));
  const p = {srcs, t0, p0: dkPos, total, raf: 0};
  dkPlay = p; $("dkplay").textContent = "Stop";
  const tick = () => {
    if (dkPlay !== p) return;
    const pos = p.p0 + Math.max(0, ctx.currentTime - p.t0);
    if (pos >= p.total) { dkStopMix(true); return; }
    dkPos = pos; dkDrawMix(); p.raf = requestAnimationFrame(tick);
  };
  tick();
}

$("dkplay").onclick = () => { if (dkPlay) dkStopMix(); else dkPlayMix(); };

$("dknudge").onclick = e => {
  const b = e.target.closest("button[data-nudge]");
  if (!b || dkBusy) return;
  const was = !!dkPlay;
  dkOffset = Math.max(0, Math.round((dkOffset + +b.dataset.nudge) * 100) / 100);
  dkTimeline();
  if (was) dkPlayMix();
};

const dkMix = $("dkmix");
dkMix.onpointerdown = e => {
  if (dkBusy || !dk.voice || !dk.inst) return;
  const r = dkMix.getBoundingClientRect(), {v, total} = dkLens();
  const y = (e.clientY - r.top) / r.height * dkMix.height;
  if (y < 70) {  // top lane: choose where playback starts
    dkPos = dkClamp((e.clientX - r.left) / r.width * total, 0, Math.max(0, total - 0.1));
    if (dkPlay) dkPlayMix(); else dkDrawMix();
    return;
  }
  dkStopMix();
  dkDrag = {x: e.clientX, off: dkOffset, axis: total, width: r.width, v};
  dkAxis = total;  // keep the scale steady while dragging
  dkMix.setPointerCapture(e.pointerId);
};
dkMix.onpointermove = e => {
  if (!dkDrag) return;
  const d = (e.clientX - dkDrag.x) / dkDrag.width * dkDrag.axis;
  dkOffset = Math.round(dkClamp(dkDrag.off + d, 0, Math.max(0, dkDrag.axis - dkDrag.v)) * 100) / 100;
  dkTimeline();
};
dkMix.onpointerup = dkMix.onpointercancel = () => { dkDrag = null; dkAxis = 0; dkTimeline(); };

function dkRefresh() {
  if (dkBusy) return;
  const both = !!(dk.voice && dk.inst);
  $("dkgo").disabled = !both; $("dkplay").disabled = !both;
  $("dknudge").querySelectorAll("button").forEach(b => { b.disabled = !both; });
}

// ---------- settings ----------
function dkApplyPreset(name) {
  const v = {...dkConfig.shared, ...dkConfig.presets[name]};
  $("dkpreset").value = name;
  $("dkadv").querySelectorAll("input").forEach(i => { i.value = v[i.dataset.k]; });
}

configReady.then(c => {
  if (!c.ducking) return;
  dkConfig = c.ducking; dkMax = dkConfig.max_minutes;
  $("dkpreset").innerHTML = Object.keys(dkConfig.presets).map(n => `<option>${n}</option>`).join("") + "<option>Custom</option>";
  $("dkadv").innerHTML = DK_FIELDS.map(([k, label, step]) => {
    const [lo, hi] = dkConfig.limits[k];
    return `<label>${label}<input class="field" type="number" data-k="${k}" min="${lo}" max="${hi}" step="${step}"></label>`;
  }).join("");
  dkApplyPreset(Object.keys(dkConfig.presets)[0]);
  dkTimeline();
});
$("dkpreset").onchange = e => { if (dkConfig && e.target.value !== "Custom") dkApplyPreset(e.target.value); };
$("dkadv").oninput = () => { $("dkpreset").value = "Custom"; };

function dkOptions() {
  const o = {offset: dkOffset, clean_voice: $("dkclean").checked, reduce_noise: $("dknoise").checked};
  $("dkadv").querySelectorAll("input").forEach(i => { if (i.value !== "") o[i.dataset.k] = +i.value; });
  for (const [key, prefix] of [["voice", "vocal"], ["inst", "inst"]]) {
    const tr = dk[key];
    o[prefix + "_start"] = +tr.start.toFixed(3);
    o[prefix + "_end"] = tr.end >= tr.duration - 0.02 ? 0 : +tr.end.toFixed(3);  // 0 means "to the end"
  }
  return o;
}

// ---------- run, download, start over ----------
function setDkBusy(on) {
  dkBusy = on;
  if (on) { dkStopMix(); dkStopPreview(); }
  $("tab-ducking").querySelectorAll("input,select,button").forEach(el => { el.disabled = on; });
  $("dkloader").hidden = !on;
  if (!on) dkRefresh();
}

$("dkgo").onclick = async () => {
  if (dkBusy || !dk.voice || !dk.inst) return;
  const {total} = dkLens();
  if (total > dkMax * 60) {
    $("dkmsg").textContent = `The finished mix would be ${dkTime(total)}. The limit is ${dkMax} minutes. Trim the files or move the voice earlier.`;
    return;
  }
  dkStopPreview(); setDkBusy(true);
  $("dkresult").hidden = true; $("dkplayer").pause();
  $("dkmsg").textContent = "Uploading your files";
  try {
    if (dkId) { const old = dkId; dkId = null; fetch(`/api/songs/${old}`, {method: "DELETE"}).catch(() => {}); }
    const body = new FormData();
    body.append("vocal", dk.voice.file); body.append("instrumental", dk.inst.file);
    body.append("options", JSON.stringify(dkOptions()));
    let res = await fetch("/api/ducking", {method: "POST", body}), data = await res.json();
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Those files or settings weren't accepted.");
    dkId = data.id;
    do {
      await new Promise(r => setTimeout(r, 1200));
      res = await fetch(`/api/songs/${dkId}`); data = await res.json();
      if (!res.ok || data.status === "error") throw new Error(data.detail || "Something went wrong.");
      $("dkmsg").textContent = data.status === "queued" ? "Waiting for another job to finish…" : (data.stage || "Working") + "…";
    } while (data.status !== "ready");
    $("dkplayer").src = `/api/ducking/${dkId}/mp3`;
    $("dkdetail").textContent = `${dkTime(data.seconds)} long. Found ${data.phrases} spoken phrase${data.phrases === 1 ? "" : "s"} (${data.detector} detector).`;
    $("dkresult").hidden = false; $("dkmsg").textContent = "Done.";
  } catch (err) {
    $("dkmsg").textContent = "That didn't work: " + err.message;
  }
  setDkBusy(false);
};

$("dkdl").onclick = () => {
  const id = dkId, name = cleanName(dk.inst ? dk.inst.file.name : "mix");
  if (!id) return;
  runDownload($("dkdl"), "Preparing…", async () => {
    const res = await fetch(`/api/ducking/${id}/mp3`);
    if (!res.ok) throw new Error("the MP3 is no longer available. Create it again.");
    save(await res.blob(), `${name}-ducked.mp3`);
  });
};

$("dknew").onclick = async () => {
  if (dkBusy) return;
  dkStopPreview();
  const old = dkId;
  dkId = null; dk.voice = null; dk.inst = null;
  DK_TRACKS.forEach(dkBuild);
  $("dkplayer").pause(); $("dkplayer").removeAttribute("src");
  $("dkresult").hidden = true; $("dkmsg").textContent = "";
  dkStopMix(); dkOffset = 0; dkPos = 0; $("dkclean").checked = true; $("dknoise").checked = false;
  if (dkConfig) dkApplyPreset(Object.keys(dkConfig.presets)[0]);
  dkTimeline(); dkRefresh();
  if (old) { try { await fetch(`/api/songs/${old}`, {method: "DELETE"}); } catch {} }
};

DK_TRACKS.forEach(dkBuild);
dkTimeline();
