"use strict";
const $ = id => document.getElementById(id);
const fmt = seconds => {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return "—";
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
};
let state = null, token = null, lastEventKey = "", toastTimer, lastDataTime = 0, backendInstance = null;
function toast(message) {
  $("toast").textContent = message; $("toast").hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { $("toast").hidden = true; }, 4500);
}
async function action(payload) {
  try {
    const response = await fetch("/api/action", {method: "POST", headers: {"Content-Type": "application/json", "X-RiftDJ-Token": token}, body: JSON.stringify(payload)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "操作失败。");
    await refresh();
    return true;
  } catch (error) { toast(error.message); return false; }
}

class SoundPlayer {
  constructor() {
    this.enabled = false; this.context = null; this.master = null;
    this.nodes = new Set(); this.buffers = new Map(); this.track = null;
    this.requested = null; this.generation = 0; this.startedAt = 0;
    this.channel = "BroadcastChannel" in window ? new BroadcastChannel("riftdj-player") : null;
    if (this.channel) this.channel.onmessage = e => {
      if (e.data === "playing" && this.enabled) { this.pause(); toast("另一个面板已接管配乐，本面板暂停播放。"); }
    };
  }
  async play() {
    try {
      if (!this.context) {
        this.context = new AudioContext(); this.master = this.context.createGain();
        this.master.gain.value = Number($("volume").value) / 100;
        this.master.connect(this.context.destination);
      }
      await this.context.resume();
      this.enabled = true;
      if (this.channel) this.channel.postMessage("playing");
      $("record").classList.add("playing");
      $("play-label").textContent = "暂停配乐";
      $("play-icon").querySelector("use").setAttribute("href", "#i-pause");
      $("audio-note").textContent = "声音已启用 · 自动跟随游戏状态 · 2.4 秒淡入淡出";
      await this.setTrack(state?.track);
    } catch (error) { this.fail("无法开启声音，请检查浏览器的声音权限后重试。"); }
  }
  pause() {
    this.enabled = false; this.generation++; this.requested = null; this.track = null;
    if (this.context) {
      const now = this.context.currentTime;
      for (const node of this.nodes) {
        node.gain.gain.cancelScheduledValues(now);
        node.gain.gain.setTargetAtTime(0, now, 0.06);
        try { node.source.stop(now + 0.3); } catch (_) { /* already stopped */ }
      }
    }
    $("record").classList.remove("playing"); $("play-label").textContent = "开启配乐";
    $("play-icon").querySelector("use").setAttribute("href", "#i-play");
    $("audio-status").textContent = "声音已暂停";
    $("audio-note").textContent = "声音已暂停 · 游戏状态与选曲决策继续同步";
  }
  fail(message) { this.pause(); $("audio-status").textContent = "播放失败"; $("audio-note").textContent = message; toast(message); }
  async setTrack(track) {
    if (!this.enabled || !track || this.requested === track.id) return;
    this.requested = track.id;
    const generation = ++this.generation;
    $("audio-status").textContent = "正在载入配乐";
    try {
      let buffer = this.buffers.get(track.id);
      if (!buffer) {
        const response = await fetch(track.url);
        if (!response.ok) throw new Error("音乐文件无法读取。");
        buffer = await this.context.decodeAudioData(await response.arrayBuffer());
        this.buffers.set(track.id, buffer);
        let bytes = [...this.buffers.values()].reduce((sum, b) => sum + b.length * b.numberOfChannels * 4, 0);
        for (const [id, old] of this.buffers) {
          if (bytes <= 96 * 1024 * 1024) break;
          this.buffers.delete(id); bytes -= old.length * old.numberOfChannels * 4;
        }
      }
      if (!this.enabled || generation !== this.generation) return;
      const now = this.context.currentTime;
      for (const node of this.nodes) {
        node.gain.gain.cancelScheduledValues(now);
        node.gain.gain.setValueAtTime(node.gain.gain.value, now);
        node.gain.gain.linearRampToValueAtTime(0, now + 2.4);
        try { node.source.stop(now + 2.5); } catch (_) { /* already stopping */ }
      }
      const source = this.context.createBufferSource(), gain = this.context.createGain();
      source.buffer = buffer; source.loop = true;
      source.connect(gain); gain.connect(this.master);
      gain.gain.setValueAtTime(0, now); gain.gain.linearRampToValueAtTime(1, now + 2.4);
      const node = {source, gain}; this.nodes.add(node);
      source.onended = () => { this.nodes.delete(node); source.disconnect(); gain.disconnect(); };
      source.start(now); this.startedAt = now; this.track = track; this.currentDuration = buffer.duration;
      $("audio-status").textContent = "正在播放 · 自动配乐";
      drawWave(buffer);
    } catch (error) {
      if (generation === this.generation && this.enabled) this.fail("配乐载入失败，请检查音频格式；可在曲库中更换曲目后重试。");
    }
  }
  volume(value) {
    if (this.master) this.master.gain.setTargetAtTime(value, this.context.currentTime, 0.05);
  }
}
const player = new SoundPlayer();

function drawWave(buffer) {
  const canvas = $("waveform"), ctx = canvas.getContext("2d"), w = canvas.width, h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  const samples = buffer?.getChannelData(0), bars = 64;
  for (let i = 0; i < bars; i++) {
    let amplitude = 0.08;
    if (samples) {
      const start = Math.floor(i * samples.length / bars), end = Math.floor((i + 1) * samples.length / bars);
      let sum = 0, count = 0;
      for (let j = start; j < end; j += 100) { sum += samples[j] ** 2; count++; }
      amplitude = Math.min(0.94, Math.sqrt(sum / Math.max(1, count)) * 3.8 + 0.06);
    }
    ctx.fillStyle = samples ? (i % 5 === 0 ? "#d5b87c" : "#74b59b") : "#385247";
    const bar = amplitude * h;
    ctx.fillRect(i * w / bars, (h - bar) / 2, Math.max(2, w / bars - 5), bar);
  }
}

function drawEmotion(target, track) {
  const canvas = $("emotion-chart"), ctx = canvas.getContext("2d"), w = canvas.width, h = canvas.height;
  const l = 44, r = w - 30, top = 24, b = h - 32;
  const x = v => l + (v + 1) / 2 * (r - l), y = a => b - a * (b - top);
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = "#101b1e"; ctx.fillRect(l, top, r-l, b-top);
  ctx.strokeStyle = "#273a37"; ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i++) {
    ctx.beginPath(); ctx.moveTo(l+(r-l)*i/4, top); ctx.lineTo(l+(r-l)*i/4,b); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(l, top+(b-top)*i/4); ctx.lineTo(r,top+(b-top)*i/4); ctx.stroke();
  }
  ctx.font = '15px "Microsoft YaHei",sans-serif'; ctx.fillStyle = "#688b84";
  ctx.fillText("低能量", 0, b + 4); ctx.fillText("高能量", 0, 17);
  ctx.fillText("消极", l, h - 8); ctx.fillText("积极", r-28, h-8);
  ctx.textAlign = "center"; ctx.fillText("情绪正负程度", (l+r)/2,h-8); ctx.textAlign = "start";
  if (target && track) {
    ctx.setLineDash([4,5]); ctx.strokeStyle="#688779";
    ctx.beginPath();ctx.moveTo(x(target.valence),y(target.arousal));ctx.lineTo(x(track.valence),y(track.arousal));ctx.stroke();ctx.setLineDash([]);
  }
  if (target) { ctx.beginPath();ctx.arc(x(target.valence),y(target.arousal),10,0,2*Math.PI);ctx.strokeStyle="#86e4bf";ctx.lineWidth=2;ctx.stroke(); }
  if (track) { ctx.beginPath();ctx.arc(x(track.valence),y(track.arousal),5,0,2*Math.PI);ctx.fillStyle="#d5b87c";ctx.fill(); }
}

function renderEvents(events, mode) {
  const key = `${mode}:${events.map(e => e.id).join(",")}`;
  if (key === lastEventKey) return;
  lastEventKey = key;
  $("event-count").textContent = `${events.length} 条事件 · ${mode === "demo" ? "模拟输入" : "真实接入"}`;
  const list = $("events"); list.replaceChildren();
  if (!events.length) { const empty = document.createElement("p"); empty.className="empty";empty.textContent="等待事件到来。";list.append(empty);return; }
  for (const event of events) {
    const row = document.createElement("div"); row.className="event-row";row.dataset.kind=event.kind;
    const at=document.createElement("time"), dot=document.createElement("i"), title=document.createElement("strong"), detail=document.createElement("p");
    at.textContent=event.game_time === null ? new Date(event.at*1000).toLocaleTimeString("zh-CN",{hour:"2-digit",minute:"2-digit",hour12:false}) : fmt(event.game_time);
    dot.className="event-dot";title.textContent=event.title;detail.textContent=event.detail;
    row.append(at,dot,title,detail);list.append(row);
  }
}
let libraryScene = "bp", libraryRenderKey = "", previewWasPlaying = false, pendingDelete = null;
const playlistDrafts = new Map();
function sceneDraft(data, scene = libraryScene) {
  let draft = playlistDrafts.get(scene);
  if (!draft || (!draft.dirty && draft.revision !== data.library_revision)) {
    draft = {ids: new Set(data.playlists?.[scene]?.tracks || []), dirty: false, revision: data.library_revision};
    playlistDrafts.set(scene, draft);
  }
  const known = new Set(data.library.map(t => t.id));
  for (const id of draft.ids) if (!known.has(id)) draft.ids.delete(id);
  return draft;
}
function button(label, handler, className = "track-button") {
  const el = document.createElement("button"); el.type = "button"; el.textContent = label;
  el.className = className; el.addEventListener("click", handler); return el;
}
function renderLibrary(data, selected) {
  const ready = !!data.music_scenes;
  for (const id of ["import-button", "playlist-save", "playlist-default"]) $(id).disabled = !ready;
  if (!ready) {$("playlist-summary").textContent = "曲库服务版本尚未更新，请重新启动 RiftDJ 后刷新页面。"; return;}
  const scene = data.music_scenes.find(s => s.id === libraryScene);
  const draft = sceneDraft(data), playlist = data.playlists[libraryScene];
  if (!$("scene-tabs").childElementCount) {
    for (const entry of data.music_scenes) {
      const tab = button(entry.label, () => {libraryScene = entry.id; renderLibrary(state, state.track?.id);}, "scene-tab");
      tab.dataset.scene = entry.id; tab.setAttribute("aria-pressed", "false"); $("scene-tabs").append(tab);
    }
  }
  for (const tab of $("scene-tabs").children) {
    tab.classList.toggle("active", tab.dataset.scene === libraryScene);
    tab.setAttribute("aria-pressed", String(tab.dataset.scene === libraryScene));
  }
  $("playlist-heading").textContent = scene.label;
  $("playlist-summary").textContent = draft.dirty ? `已勾选 ${draft.ids.size} 首 · 尚未保存` : playlist?.mode === "custom" ? draft.ids.size ? `自定义曲库 · ${draft.ids.size} 首 · 已保存` : "自定义曲库为空 · 自动回退内置推荐" : `当前使用内置推荐 · 可勾选曲目建立自定义曲库`;
  $("playlist-save").textContent = draft.dirty ? `保存此场景曲库（${draft.ids.size}）` : "保存此场景曲库";
  const search = $("library-search").value.trim().toLocaleLowerCase(), customOnly = $("custom-only").checked;
  const tracks = data.library.filter(t => (!customOnly || t.custom) && `${t.title} ${t.tags.join(" ")}`.toLocaleLowerCase().includes(search));
  $("library-count").textContent = `${data.library.filter(t => t.custom).length} 首导入 / ${data.library.length} 首总计`;
  $("library-empty").hidden = tracks.length > 0;
  $("library-notice").hidden = !data.library_notices?.length;
  $("library-notice").textContent = (data.library_notices || []).join(" ");
  $("ml-status").textContent = data.ml?.available ? "情绪模型已安装：可点击“分析情绪”生成预测；数值仍可手动修改。" : (data.ml?.message || "音乐情绪模型不可用。") + " 曲目暂用场景预设或手动设置。";
  const key = `${data.library_revision}:${libraryScene}:${[...draft.ids].sort().join(",")}:${search}:${customOnly}:${JSON.stringify(data.ml?.tracks || {})}:${data.ml?.available}`;
  if (key !== libraryRenderKey) {
    libraryRenderKey = key; $("library").replaceChildren();
    tracks.forEach((track, index) => {
      const card = document.createElement("article"), art = document.createElement("span"), info = document.createElement("div"), title = document.createElement("h3"), note = document.createElement("p"), source = document.createElement("span"), current = document.createElement("span"), membership = document.createElement("label"), checkbox = document.createElement("input"), controls = document.createElement("div");
      card.className = "library-track managed-track"; card.dataset.id = track.id;
      checkbox.type = "checkbox"; checkbox.checked = draft.ids.has(track.id);
      checkbox.setAttribute("aria-label", `加入${scene.label}曲库：${track.title}`);
      checkbox.addEventListener("change", () => {if (checkbox.checked) draft.ids.add(track.id); else draft.ids.delete(track.id); draft.dirty = true; renderLibrary(state, state.track?.id);});
      membership.className = "track-membership"; membership.append(checkbox);
      art.className = "library-art"; art.textContent = String(index + 1).padStart(2, "0");
      info.className = "track-details"; title.textContent = track.title; title.title = track.title;
      note.textContent = `情绪 ${track.valence.toFixed(2)} / 能量 ${track.arousal.toFixed(2)} · ${fmt(track.duration)}`;
      source.className = "track-source";
      const analysis = data.ml?.tracks?.[track.id];
      source.textContent = track.custom ? (analysis?.message || (track.emotion_source === "mert_deam" ? "本地音乐 · 模型预测" : "本地音乐 · 手动 / 场景预设")) : "内置合成配乐";
      current.className = "playing-label"; current.textContent = "当前配乐";
      info.append(title, note, source); controls.className = "track-actions";
      controls.append(button("试听", () => previewTrack(track)));
      if (track.custom) {
        const busy = ["running", "queued"].includes(analysis?.status);
        const analyze = button(analysis?.status === "running" ? "分析中…" : analysis?.status === "queued" ? "排队中…" : "分析情绪", () => action({action: "track_analyze", id: track.id}));
        analyze.disabled = !data.ml?.available || busy;
        if (!data.ml?.available) analyze.title = data.ml?.message || "模型未安装";
        controls.append(analyze);
        controls.append(button("编辑", () => editTrack(track)));
        controls.append(button("删除", () => {
          pendingDelete = track.id;
          $("delete-description").textContent = `删除「${track.title}」？它将从所有场景曲库移除。原始文件不受影响。`;
          $("delete-dialog").showModal();
        }, "track-button delete-track"));
      }
      card.append(membership, art, info, controls, current); $("library").append(card);
    });
  }
  for (const card of $("library").children) card.classList.toggle("selected", card.dataset.id === selected);
  const known = new Set(data.library.map(t => t.id));
  for (const id of player.buffers.keys()) if (!known.has(id)) player.buffers.delete(id);
}
async function savePlaylist(mode) {
  const scene = libraryScene, draft = sceneDraft(state, scene);
  if (await action({action: "playlist", scene, mode, tracks: [...draft.ids]})) {
    playlistDrafts.delete(scene); libraryRenderKey = ""; await refresh();
    toast(mode === "auto" ? "此场景已恢复内置推荐，其他场景保持原设置。" : "此场景曲库已保存，将自动用于对应游戏状态。");
  }
}
function editTrack(track) {
  $("edit-track-id").value = track.id; $("edit-title").value = track.title;
  $("edit-valence").value = track.valence; $("edit-arousal").value = track.arousal;
  updateEmotionFields(); $("track-editor").showModal();
}
function updateEmotionFields() {
  $("edit-valence-value").textContent = Number($("edit-valence").value).toFixed(2);
  $("edit-arousal-value").textContent = Number($("edit-arousal").value).toFixed(2);
}
function previewTrack(track) {
  previewWasPlaying = player.enabled; if (player.enabled) player.pause();
  $("preview-title").textContent = track.title; $("preview-audio").src = track.url;
  $("preview-audio").volume = Number($("volume").value) / 100;
  $("track-preview").showModal();
  $("preview-audio").play().catch(() => toast("可点击试听播放器的播放按钮；若仍失败，请检查音频格式。"));
}
function audioDuration(file) {
  return new Promise((resolve, reject) => {
    const audio = new Audio(), url = URL.createObjectURL(file);
    const cleanup = () => {clearTimeout(timer); audio.onloadedmetadata = audio.onerror = null; audio.removeAttribute("src"); audio.load(); URL.revokeObjectURL(url);};
    const timer = setTimeout(() => {cleanup(); reject(new Error("音频读取超时，请尝试其他文件。"));}, 15000);
    audio.preload = "metadata";
    audio.onloadedmetadata = () => {const duration = audio.duration; audio.onloadedmetadata = audio.onerror = null; cleanup(); if (Number.isFinite(duration) && duration >= .1 && duration <= 1200) resolve(duration); else reject(new Error("音频时长需在 0.1 秒至 20 分钟之间。"));};
    audio.onerror = () => {audio.onloadedmetadata = audio.onerror = null; cleanup(); reject(new Error("当前浏览器无法读取此音频，请换用 WAV 或 MP3。"));};
    audio.src = url;
  });
}
async function importFiles(files) {
  if (!files.length) return;
  const scene = libraryScene, sceneName = state.music_scenes.find(s => s.id === scene).label;
  $("import-results").replaceChildren(); $("import-meter").max = files.length; $("import-meter").value = 0;
  $("import-done").disabled = true; $("import-dialog").showModal();
  let success = 0;
  for (let i = 0; i < files.length; i++) {
    const file = files[i], line = document.createElement("p");
    $("import-progress").textContent = `导入到「${sceneName}」：${i + 1} / ${files.length}`;
    try {
      if (!/\.(wav|mp3|ogg|m4a|flac)$/i.test(file.name)) throw new Error("格式不支持。");
      if (file.size < 16 || file.size > 50 * 1024 * 1024) throw new Error("文件为空或超过 50 MB。");
      const duration = await audioDuration(file);
      const response = await fetch(`/api/library/import?scene=${encodeURIComponent(scene)}`, {method: "POST", headers: {"Content-Type": "application/octet-stream", "X-RiftDJ-Token": token, "X-Audio-Filename": encodeURIComponent(file.name), "X-Audio-Duration": String(duration)}, body: file});
      const result = await response.json(); if (!response.ok) throw new Error(result.error || "导入失败。");
      const draft = playlistDrafts.get(scene); if (draft?.dirty) draft.ids.add(result.track.id);
      line.textContent = `✓ ${file.name}`; line.className = "import-success"; success++;
    } catch (error) {line.textContent = `× ${file.name}：${error.message}`; line.className = "import-error";}
    $("import-results").append(line); $("import-meter").value = i + 1;
  }
  $("import-progress").textContent = `已导入 ${success} / ${files.length} 首到「${sceneName}」。`;
  $("import-done").disabled = false; $("audio-files").value = ""; libraryRenderKey = ""; await refresh();
}
function render(data) {
  state = data;
  const demo = data.mode === "demo";
  $("live-mode").classList.toggle("selected",!demo);$("demo-mode").classList.toggle("selected",demo);
  $("demo-controls").hidden=!demo;$("source-badge").classList.toggle("demo",demo);
  const badge = $("source-badge");badge.replaceChildren();
  const statusDot=document.createElement("i");statusDot.className="status-dot";
  if (!demo && (data.connections.live.connected || data.connections.lcu.connected)) statusDot.classList.add("connected");
  badge.append(statusDot,document.createTextNode(demo ? "模拟演示 · 非真实对局" : data.connections.live.connected ? "真实接入 · 对局已连接" : data.connections.lcu.connected ? "真实接入 · 客户端已连接" : "真实接入 · 等待客户端"));
  $("mode-description").textContent=demo ? "演示事件用于测试播放流程，不代表真实对局。" : "打开 LOL 客户端，BP 与对局状态将自动同步。";
  for (const key of ["lcu","live"]) {
    const connection=data.connections[key];$(key+"-dot").classList.toggle("connected",!demo && connection.connected);
    $(key+"-status").textContent=demo ? "模拟输入" : connection.connected ? "已连接" : "等待中";
    $(key+"-message").textContent=connection.message;
  }
  const stage=data.phase === "ChampSelect" ? "bp" : ["InProgress","Reconnect","GameStart"].includes(data.phase) ? "game" : ["EndOfGame","PreEndOfGame","WaitingForStats"].includes(data.phase) ? "ended" : "client";
  document.querySelectorAll(".stage").forEach(el=>el.classList.toggle("active",el.dataset.stage===stage));
  $("phase-label").textContent=data.phase_label;$("game-time").textContent=fmt(data.game_time);
  const p=data.player;$("champion").textContent=p.champion || "—";
  $("kda").textContent=p.kills !== undefined ? `${p.kills} / ${p.deaths} / ${p.assists}` : "— / — / —";
  $("health-label").textContent=p.health != null ? p.dead ? "已阵亡" : `${Math.round(p.health*100)}%` : "等待数据";
  $("health-bar").style.width=`${Math.round((p.health || 0)*100)}%`;
  $("mood-label").textContent=data.mood_label;$("reason-text").textContent=data.reason;
  $("decision-explanation").textContent=data.decision.explanation;
  $("decision-status").textContent=data.decision.status === "cooldown" ? "保持当前曲目" : "匹配当前状态";
  $("cooldown").textContent=data.cooldown_remaining > 0 ? `冷却 ${Math.ceil(data.cooldown_remaining)}s` : "允许切换";
  if (data.track) {
    $("track-title").textContent=data.track.title;$("track-subtitle").textContent=data.track.subtitle;
    $("track-category").textContent=data.track.category;
    $("track-tags").replaceChildren(...data.track.tags.map(tag=>{const span=document.createElement("span");span.textContent=tag;return span;}));
    $("duration").textContent=`${fmt(data.track.duration)} / 循环`;
    player.setTrack(data.track);
  }
  drawEmotion(data.target,data.track);renderEvents(data.events,data.mode);renderLibrary(data,data.track?.id);
  if (!$("scenario-buttons").childElementCount) {
    for (const scenario of data.scenarios) {const button=document.createElement("button");button.textContent=scenario.label;button.addEventListener("click",()=>action({action:"scenario",scenario:scenario.id}));$("scenario-buttons").append(button);}
  }
}
let refreshing = false;
async function refresh() {
  if (refreshing) return;
  refreshing=true;
  try {
    const response=await fetch("/api/state",{cache:"no-store"});
    if (!response.ok) throw new Error("服务未就绪");
    const data=await response.json();
    if (data.instance_id && data.instance_id !== backendInstance) {
      const response = await fetch("/api/bootstrap", {cache: "no-store"});
      if (!response.ok) throw new Error("服务正在重连");
      token = (await response.json()).token; backendInstance = data.instance_id;
    }
    lastDataTime=Date.now();render(data);
  } catch (_) {
    $("source-badge").textContent="本地服务已断开";
    for (const key of ["lcu","live"]) {$(key+"-dot").classList.remove("connected");$(key+"-status").textContent="服务断开";}
    if (player.enabled && Date.now()-lastDataTime>8000) {player.pause();toast("本地服务已断开，配乐已暂停。重新启动程序后刷新面板。");}
  } finally {refreshing=false;}
}
$("play-button").addEventListener("click",()=>player.enabled ? player.pause() : player.play());
$("next-button").addEventListener("click",()=>action({action:"next"}));
$("volume").addEventListener("input",e=>{$("volume-value").textContent=e.target.value+"%";player.volume(Number(e.target.value)/100);});
$("live-mode").addEventListener("click",()=>action({action:"mode",mode:"live"}));
$("demo-mode").addEventListener("click",()=>action({action:"mode",mode:"demo"}));
function openSettings() {$("install-path").value=state?.settings.install_path || "";$("settings").showModal();}
$("settings-button").addEventListener("click",openSettings);$("settings-top").addEventListener("click",openSettings);
$("close-settings").addEventListener("click",()=>$("settings").close());
$("settings-form").addEventListener("submit",async e=>{e.preventDefault();if(await action({action:"settings",install_path:$("install-path").value})){$("settings").close();toast("目录已保存，正在重新发现客户端。");}});
$("playlist-save").addEventListener("click", () => savePlaylist("custom"));
$("playlist-default").addEventListener("click", () => savePlaylist("auto"));
$("library-search").addEventListener("input", () => state && renderLibrary(state, state.track?.id));
$("custom-only").addEventListener("change", () => state && renderLibrary(state, state.track?.id));
$("import-button").addEventListener("click", () => $("audio-files").click());
$("audio-files").addEventListener("change", event => importFiles([...event.target.files]));
$("import-done").addEventListener("click", () => $("import-dialog").close());
$("import-dialog").addEventListener("cancel", event => {if ($("import-done").disabled) event.preventDefault();});
$("close-track-editor").addEventListener("click", () => $("track-editor").close());
$("edit-valence").addEventListener("input", updateEmotionFields); $("edit-arousal").addEventListener("input", updateEmotionFields);
$("track-edit-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (await action({action: "track_edit", id: $("edit-track-id").value, changes: {title: $("edit-title").value.trim(), valence: Number($("edit-valence").value), arousal: Number($("edit-arousal").value)}})) {$("track-editor").close(); toast("曲目信息已保存。");}
});
$("close-preview").addEventListener("click", () => $("track-preview").close());
$("track-preview").addEventListener("close", () => {
  $("preview-audio").pause(); $("preview-audio").removeAttribute("src"); $("preview-audio").load();
  if (previewWasPlaying) player.play(); previewWasPlaying = false;
});
$("delete-cancel").addEventListener("click", () => $("delete-dialog").close());
$("delete-confirm").addEventListener("click", async () => {
  if (await action({action: "track_delete", id: pendingDelete})) {$("delete-dialog").close(); toast("曲目已删除，原始音频文件未修改。");}
});
setInterval(()=>{
  if(player.enabled && player.track && player.context){const duration=player.currentDuration || 1;$("elapsed").textContent=fmt((player.context.currentTime-player.startedAt)%duration);}
},500);
async function boot() {
  drawWave(null);
  try {const response=await fetch("/api/bootstrap");if(!response.ok)throw new Error();token=(await response.json()).token;}
  catch(_){toast("无法连接本地服务，请重新启动程序后刷新。");}
  await refresh();setInterval(refresh,1000);
}
boot();
