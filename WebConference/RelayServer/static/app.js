"use strict";
const $ = (id) => document.getElementById(id);
const state = {
  create: false, ws: null, session: null, room: null, config: null,
  mic: false, speaker: false, camera: false, publisher: null, local: null,
  audioContext: null, micTrack: null, cameraTrack: null, shareTrack: null,
  silentTrack: null, blankTrack: null, canvasTimer: null,
  peers: new Map(), streams: new Map(), pending: new Map(), requestId: 0,
  entries: [], strokes: [], view: "grid", busy: false, leaving: false, speechPending: 0,
  approval: null, approvalSending: false, approvalTimer: null,
  master: null, masterTimer: null, masterListVersion: 0,
};
let toastTimer;
let qualityTimer = null, qualityGeneration = 0, qualityBusy = false;
let qualitySampler = new MoaQuality.Sampler(), autoProfile = new MoaQuality.AutoProfile((state.room?.participants.length ?? 1) <= 4);
let qualityMode = "auto", qualityJob = Promise.resolve(), qualityApplied = "", qualityError = "";
let videoPolicy = new MoaQuality.VideoPolicy(), reportedLimit = 4;
function videoSender() {
  return state.publisher?.getTransceivers().find(t => t.receiver.track.kind === "video")?.sender;
}
function cameraProfile() {
  if (videoPolicy.limit < 4 || state.room?.participants.length > 8) return "low";
  if (qualityMode === "auto" && state.room?.participants.length >= 3) return "low";
  return qualityMode === "auto" ? autoProfile.current : qualityMode;
}
function renderCameraQuality() {
  const settings = state.cameraTrack?.getSettings() || {};
  const label = !videoPolicy.limit ? "영상 송신 일시 중지" : cameraProfile() !== qualityMode && qualityMode !== "auto" ? "음성 우선 360p" : qualityMode === "auto" ? `자동 목표 ${MoaQuality.profiles[cameraProfile()].label}` : MoaQuality.profiles[qualityMode].label;
  $("camera-quality-info").textContent = `${label} · ${state.cameraTrack ? `${settings.width || "?"}×${settings.height || "?"}` : "카메라 꺼짐"}${state.shareTrack ? " · 화면 공유 중" : ""}${qualityError ? " · 일부 설정 미지원" : ""}`;
  $("camera-quality-info").title = qualityError || "선택한 화질은 목표값입니다. 실제 해상도는 카메라와 브라우저 지원 범위에 따라 달라집니다.";
}
function applyCameraQuality() {
  const generation = qualityGeneration;
  qualityJob = qualityJob.catch(() => {}).then(async () => {
    if (generation !== qualityGeneration) return;
    const track = state.cameraTrack, profile = cameraProfile(), p = MoaQuality.profiles[profile];
    qualityError = "";
    if (track?.readyState === "live") {
      try { await track.applyConstraints(MoaQuality.constraints(profile)); }
      catch (error) { qualityError = "카메라가 선택한 해상도 또는 프레임 설정을 지원하지 않습니다."; }
    }
    if (generation !== qualityGeneration || track !== state.cameraTrack) return;
    const sender = videoSender();
    if (sender) {
      const desired = videoPolicy.limit ? state.shareTrack || track : null;
      if (sender.track !== desired) await sender.replaceTrack(desired);
      try {
        const params = sender.getParameters();
        if (params.encodings?.length) {
          for (const encoding of params.encodings) {
            encoding.priority = "low";
            encoding.networkPriority = "low";
            if (state.shareTrack) {
              encoding.maxBitrate = videoPolicy.limit === 4 ? 900000 : 300000;
              encoding.maxFramerate = videoPolicy.limit === 4 ? 12 : 5;
            }
            else { encoding.maxBitrate = p.bitrate; encoding.maxFramerate = p.fps; }
          }
          await sender.setParameters(params);
        }
      } catch (error) { qualityError = "이 브라우저에서 송신 비트레이트 제한을 적용하지 못했습니다. 브라우저 기본 제어를 사용합니다."; }
    }
    if (generation !== qualityGeneration) return;
    qualityApplied = profile; renderCameraQuality();
  });
  return qualityJob;
}
function resetQualityMonitor() {
  $("audio-only-notice").hidden = true;
  clearInterval(qualityTimer); qualityTimer = null; qualityGeneration++; qualityBusy = false;
  qualitySampler = new MoaQuality.Sampler(); autoProfile = new MoaQuality.AutoProfile((state.room?.participants.length ?? 1) <= 4);
  videoPolicy = new MoaQuality.VideoPolicy(); reportedLimit = 4;
  qualityApplied = ""; qualityError = "";
  $("network-quality").dataset.level = "0";
  $("network-label").textContent = "통신 측정 중";
  $("network-metrics").textContent = "미디어 연결 후 약 3초마다 측정합니다.";
}
function mediaStatus(pc) {
  if (["failed", "closed", "disconnected"].includes(pc.connectionState) ||
      ["failed", "closed", "disconnected"].includes(pc.iceConnectionState)) return "끊김";
  if (pc.connectionState === "connected" ||
      (!pc.connectionState && ["connected", "completed"].includes(pc.iceConnectionState))) return "연결";
  return "대기";
}
function describeMedia(publisher, receivers, servers, elapsed) {
  const sending = mediaStatus(publisher);
  const connected = receivers.filter(pc => mediaStatus(pc) === "연결").length;
  const turn = servers.some(server => [server.urls].flat().some(url => /^turns?:/i.test(url)));
  const detail = `송신 ${sending} · 수신 ${connected}/${receivers.length} · TURN ${turn ? "설정됨" : "미설정"}`;
  let issue = "";
  if (sending === "끊김") issue = "송신 연결 끊김";
  else if (sending === "대기") issue = elapsed >= 15000 ? "송신 연결 지연" : "미디어 연결 중";
  else if (receivers.some(pc => mediaStatus(pc) === "끊김")) issue = "수신 연결 끊김";
  else if (connected < receivers.length && elapsed >= 15000) issue = "수신 연결 대기";
  return { detail, issue };
}
let mediaStarted = 0;
async function sampleQuality() {
  if (qualityBusy || !state.publisher || state.leaving) return;
  qualityBusy = true;
  const generation = qualityGeneration, publisher = state.publisher;
  const connections = [publisher, ...state.peers.values()];
  try {
    const path = describeMedia(publisher, connections.slice(1), state.session.ice_servers || [], performance.now() - mediaStarted);
    if ($("network-path")) $("network-path").textContent = path.detail;
    if (path.issue) $("network-label").textContent = path.issue;
    const samples = await Promise.all(connections.map(pc => qualitySampler.read(pc).catch(() => ({ level: 0 }))));
    if (generation !== qualityGeneration || publisher !== state.publisher) return;
    // A single failed remote connection should not disable every other participant.
    const known = samples.filter((s, i) => s.level > 0 && (!i || !s.disconnected));
    const level = known.length ? Math.min(...known.map(s => s.level)) : 0;
    $("network-quality").dataset.level = String(level);
    $("network-label").textContent = level ? `${MoaQuality.labels[level]} ${level}/5` : "연결됨 · 통계 대기";
    const max = key => { const a = samples.map(s => s[key]).filter(v => typeof v === "number" && Number.isFinite(v)); return a.length ? Math.max(...a) : null; };
    const format = (value, unit) => value === null ? "측정값 없음" : `${value.toFixed(unit === "%" ? 1 : 0)}${unit}`;
    $("network-metrics").textContent = `왕복 지연 ${format(max("rtt"), "ms")} · 손실 ${format(max("loss"), "%")} · 지터 ${format(max("jitter"), "ms")}${samples.some(s => s.disconnected) ? " · 미디어 연결 끊김" : ""}${known.length < samples.length ? " · 일부 경로 측정 중" : ""}`;
    const smallRoom = state.room?.participants.length <= 4;
    const limit = videoPolicy.update(level, samples[0].outgoing, smallRoom);
    if (!limit) $("network-label").textContent = "음성 우선 · 영상 일시 중지";
    else if (limit === 1) $("network-label").textContent += " · 영상 1개";
    if (path.issue) $("network-label").textContent = path.issue;
    if (qualityMode === "auto") autoProfile.update(samples[0], smallRoom && level === 5 && limit === 4 && !state.shareTrack);
    if (limit !== reportedLimit || qualityApplied !== cameraProfile()) await applyCameraQuality();
    if (generation !== qualityGeneration || limit === reportedLimit) return;
    if (Array.isArray(state.room?.videos)) await rpc("video_limit", { limit });
    else { renderTiles(); renderFocus(); }
    if (generation !== qualityGeneration) return;
    if (!limit) $("audio-only-notice").hidden = false;
    else if (!reportedLimit) {
      $("audio-only-notice").hidden = true;
      toast("인터넷 연결이 안정되어 영상을 다시 사용할 수 있어요.");
    }
    reportedLimit = limit;
  } finally { if (generation === qualityGeneration) qualityBusy = false; }
}
$("audio-only-ok").onclick = () => { $("audio-only-notice").hidden = true; };
function startQualityMonitor() {
  resetQualityMonitor();
  mediaStarted = performance.now();
  qualityTimer = setInterval(() => { sampleQuality().catch(() => {}); }, 3000);
  sampleQuality().catch(() => {});
}
function toast(message) {
  $("toast").textContent = message; $("toast").hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => $("toast").hidden = true, 6500);
}
function safeAction(fn) { return async (...args) => { try { await fn(...args); } catch (e) { toast(e.message || "요청을 처리하지 못했습니다."); } }; }
function serverURL() {
  const url = new URL($("server").value.trim());
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || (url.pathname !== "/")) throw new Error("서버 주소는 http(s)://호스트:포트 형식으로 입력하세요.");
  if (location.protocol === "https:" && url.protocol !== "https:") throw new Error("HTTPS 화면에서는 HTTPS 서버 주소를 사용하세요.");
  return url.origin;
}
async function api(path, data, token, timeout = 15000) {
  const headers = {}; if (data) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(serverURL() + path, { method: data ? "POST" : "GET", headers, body: data ? JSON.stringify(data) : undefined, signal: AbortSignal.timeout(timeout) });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error = new Error(typeof err.detail === "string" ? err.detail : `요청 실패 (${res.status})`);
    error.status = res.status;
    error.retryAfter = Number(res.headers.get("Retry-After"));
    throw error;
  }
  return res;
}
async function checkServer() {
  $("server-state").textContent = "서버에 연결하는 중…";
  try {
    state.config = await (await api("/api/config")).json();
    $("server-state").textContent = `연결됨 · 한 방 최대 ${state.config.max_participants}명`;
    $("speech-hint").textContent = state.config.speech_available ? (state.config.speech_engine === "faster-whisper" ? "한국어 정밀 전사 준비 완료 · 발화 후 순서대로 기록되며 표시가 늦을 수 있습니다." : "한국어 음성 인식 준비 완료 · 모든 참석자에게 기록 상태가 표시됩니다.") : state.config.speech_message;
    updateMinutesOption(); updateApprovalControls();
  } catch (e) {
    state.config = null; updateMinutesOption(); updateApprovalControls();
    $("server-state").textContent = "연결 실패 · 주소, HTTPS, 서버의 접속 허용 설정을 확인하세요.";
    throw e;
  }
}
function updateMinutesOption() {
  $("pref-minutes").disabled = !state.config?.speech_available || $("mode").value !== "meeting";
  if ($("pref-minutes").disabled) $("pref-minutes").checked = false;
}
function setCreate(value) {
  state.create = value; $("create-fields").hidden = !value; $("join-fields").hidden = value;
  if ($("host-heading")) $("host-heading").hidden = !value;
  $("create-tab").classList.toggle("active", value); $("join-tab").classList.toggle("active", !value);
  $("create-tab").setAttribute("aria-selected", String(value)); $("join-tab").setAttribute("aria-selected", String(!value));
  $("enter").firstChild.textContent = value ? "새 회의 시작하기 " : "회의 참여하기 ";
  $("code").required = !value; $("title").required = value;
  updateApprovalControls();
}
function hostContact() {
  return [$("contact").value.trim(), $("phone")?.value.trim()].filter(Boolean).join(" / ");
}
function approvalMatches() {
  const a = state.approval;
  return a && a.server === $("server").value.trim().replace(/\/$/, "") && a.name === $("name").value.trim() && a.contact === hostContact();
}
function approvalValid() {
  return approvalMatches() && state.approval.status === "approved" && state.approval.expires_at * 1000 > Date.now();
}
function updateApprovalControls() {
  const required = state.config?.master_approval_required !== false && !masterValid();
  $("request-approval").hidden = !state.create || !required;
  $("approval-fields").hidden = !state.create || !required;
  $("contact").disabled = $("approval-fields").hidden;
  if ($("phone")) $("phone").disabled = $("approval-fields").hidden;
  $("contact").required = !$("phone")?.value.trim();
  const status = approvalMatches() ? state.approval.status : null;
  $("request-approval").disabled = state.approvalSending || !state.config?.master_email_ready || ["pending", "approved"].includes(status);
  $("request-approval").textContent = state.approvalSending ? "전송 중…" : status === "pending" ? "승인 대기 중" : status === "approved" ? "인증완료" : "이메일 인증";
  const messages = {pending: "Master에게 인증 요청을 보냈습니다. 승인을 기다려 주세요. 승인 여부를 자동으로 확인합니다.", approved: "Master 인증이 완료되었습니다. 새 회의 시작하기를 눌러 주세요.", rejected: "Master가 요청을 거절했습니다. 정보를 확인한 후 다시 요청하세요.", expired: "인증 유효 시간이 지났습니다. 다시 인증을 요청하세요.", used: "사용된 승인입니다. 새 회의를 만들려면 다시 인증을 요청하세요."};
  $("approval-status").textContent = !state.config ? "서버 연결 후 인증을 요청할 수 있습니다." : !state.config.master_email_ready && required ? "Master 이메일 발송 설정이 필요합니다. 서버 관리자에게 문의하세요." : messages[status] || "이름과 연락처를 입력한 뒤 이메일 인증을 눌러 주세요.";
  if (!status && state.approvalLimit) $("approval-status").textContent = state.approvalLimit;
  $("enter").disabled = state.busy || (state.create && (!state.config || (required && !approvalValid())));
}
function saveApproval() {
  try { if (state.approval) sessionStorage.setItem("moa-host-approval", JSON.stringify(state.approval)); else sessionStorage.removeItem("moa-host-approval"); } catch (_) { /* Private mode */ }
}
function resetApproval() {
  state.approvalLimit = null;
  clearTimeout(state.approvalTimer); state.approval = null; saveApproval(); updateApprovalControls();
}
async function pollApproval() {
  const a = state.approval;
  if (!a || !approvalMatches()) return;
  try {
    const result = await (await api(`/api/host-approvals/${encodeURIComponent(a.request_id)}`, null, a.client_token)).json();
    if (state.approval !== a) return;
    Object.assign(a, result); saveApproval(); updateApprovalControls();
  } catch (e) {
    if (state.approval !== a) return;
    if (a.expires_at * 1000 <= Date.now()) a.status = "expired";
    updateApprovalControls();
    $("approval-status").textContent = "승인 상태 확인 실패: " + e.message;
  }
  if (state.approval === a && ["pending", "approved"].includes(a.status)) state.approvalTimer = setTimeout(pollApproval, 4000);
}
async function requestApproval() {
  if (state.approvalSending) return;
  if (!$("name").reportValidity() || !$("contact").reportValidity() || $("phone")?.reportValidity() === false) return;
  const name = $("name").value.trim(), contact = hostContact(), server = serverURL();
  state.approvalLimit = null;
  state.approvalSending = true; updateApprovalControls();
  try {
    const result = await (await api("/api/host-approvals", {name, contact}, null, 60000)).json();
    if (name !== $("name").value.trim() || contact !== hostContact() || server !== serverURL()) return;
    state.approval = {...result, name, contact, server}; saveApproval();
    clearTimeout(state.approvalTimer); pollApproval();
  } catch (error) {
    if (error.status !== 429 || !(error.retryAfter > 0)) throw error;
    if (contact !== hostContact() || server !== serverURL()) return;
    const retryAt = new Date(Date.now() + error.retryAfter * 1000).toLocaleTimeString("ko-KR");
    state.approvalLimit = error.message.split(". ")[0] + ` · ${retryAt}부터 다시 요청할 수 있습니다.`;
  } finally { state.approvalSending = false; updateApprovalControls(); }
}
function masterValid() {
  try { return !!state.master && state.master.server === serverURL() && state.master.expires_at * 1000 > Date.now(); }
  catch (_) { return false; }
}
function renderMaster() {
  const valid = masterValid();
  $("master-open").textContent = valid ? "Master 관리" : "Master 인증";
  $("master-login-form").hidden = valid;
  $("master-management").hidden = !valid;
  $("master-status").textContent = valid ? `Master 인증 완료 · ${new Date(state.master.expires_at * 1000).toLocaleTimeString("ko-KR")}까지 유효` : "Master 키로 인증하면 회의 생성과 전체 방 관리가 가능합니다.";
  updateApprovalControls();
  if (state.room) renderPeople();
}
function clearMaster() {
  clearTimeout(state.masterTimer); state.master = null; $("master-key").value = "";
  $("master-rooms").replaceChildren(); renderMaster();
}
async function masterApi(path, data) {
  if (!masterValid()) { clearMaster(); throw new Error("Master 인증이 필요합니다."); }
  try { return await (await api(path, data, state.master.token)).json(); }
  catch (e) { if (e.status === 401) clearMaster(); throw e; }
}
async function pollMaster() {
  if (!state.master) return;
  try { await masterApi("/api/master/me"); }
  catch (e) { if (!state.master) { toast(e.message); return; } }
  state.masterTimer = setTimeout(pollMaster, 15000);
}
async function listMasterRooms() {
  const session = state.master, version = ++state.masterListVersion;
  const list = $("master-rooms"); list.replaceChildren();
  const loading = document.createElement("p"); loading.textContent = "방 목록을 불러오는 중입니다."; list.append(loading);
  const data = await masterApi("/api/master/rooms");
  if (state.master !== session || version !== state.masterListVersion) return;
  list.replaceChildren();
  if (!data.rooms.length) { const text = document.createElement("p"); text.textContent = "진행 중인 회의방이 없습니다."; list.append(text); }
  for (const room of data.rooms) {
    const card = document.createElement("article"); card.className = "master-room";
    const title = document.createElement("h3"); title.textContent = room.title;
    const info = document.createElement("p"); info.textContent = `접속 ID ${room.code} · ${room.participants.length}명`;
    const actions = document.createElement("div"); actions.className = "master-tools";
    const join = document.createElement("button"); join.className = "primary"; join.textContent = "방에 입장";
    join.onclick = safeAction(async () => {
      if (state.session?.room_id === room.id) { $("master-dialog").close(); return; }
      if (state.session && !confirm("현재 회의에서 나가 이 방에 입장하시겠습니까?")) return;
      if (state.session) await leave();
      if (!$("name").value.trim()) $("name").value = "Master";
      setCreate(false); $("code").value = room.code; $("master-dialog").close();
      await enter({preventDefault() {}});
    });
    const remove = document.createElement("button"); remove.className = "master-danger"; remove.textContent = "방 삭제";
    remove.onclick = safeAction(async () => {
      if (!confirm(`“${room.title}” 방을 삭제하시겠습니까? 모든 참석자의 연결이 종료됩니다. 저장된 회의록은 보존됩니다.`)) return;
      remove.disabled = true;
      try { await masterApi(`/api/master/rooms/${encodeURIComponent(room.id)}/delete`, {}); await listMasterRooms(); toast("회의방을 삭제했습니다."); }
      finally { remove.disabled = false; }
    });
    actions.append(join, remove); card.append(title, info, actions);
    for (const person of room.participants) {
      const row = document.createElement("div"); row.className = "master-person";
      const name = document.createElement("span"); name.textContent = `${person.name}${person.is_master ? " · Master" : ""}${person.connected ? "" : " · 연결 대기"}`;
      row.append(name);
      if (person.id !== state.session?.participant_id) {
        const kick = document.createElement("button"); kick.className = "master-danger"; kick.textContent = "강제 퇴장";
        kick.onclick = safeAction(() => kickPerson(room.id, person)); row.append(kick);
      }
      card.append(row);
    }
    list.append(card);
  }
}
async function kickPerson(roomId, person) {
  if (!confirm(`“${person.name}” 님을 강제 퇴장시키시겠습니까? 이 방의 접속 ID와 초대 링크도 새로 발급됩니다.`)) return;
  await masterApi(`/api/master/rooms/${encodeURIComponent(roomId)}/participants/${encodeURIComponent(person.id)}/kick`, {});
  if ($("master-dialog").open) await listMasterRooms();
  toast("사용자를 강제 퇴장시켰습니다.");
}
$("master-open").onclick = safeAction(async () => { renderMaster(); $("master-dialog").showModal(); if (masterValid()) await listMasterRooms(); else $("master-key").focus(); });
$("master-close").onclick = () => { $("master-key").value = ""; $("master-dialog").close(); };
$("master-dialog").addEventListener("close", () => { $("master-key").value = ""; });
$("master-login-form").onsubmit = async event => {
  event.preventDefault(); $("master-login").disabled = true;
  try {
    const server = serverURL();
    const result = await (await api("/api/master/login", {key: $("master-key").value}, null, 30000)).json();
    if (server !== serverURL()) return;
    state.master = {...result, server}; clearTimeout(state.masterTimer); renderMaster();
    pollMaster(); await listMasterRooms();
  } catch (e) { $("master-status").textContent = e.message; }
  finally { $("master-key").value = ""; $("master-login").disabled = false; }
};
$("master-refresh").onclick = safeAction(listMasterRooms);
$("master-logout").onclick = safeAction(async () => { try { await masterApi("/api/master/logout", {}); } finally { clearMaster(); } });
$("master-create").onclick = safeAction(async () => {
  if (state.session && !confirm("현재 회의에서 나가 새 회의를 만드시겠습니까?")) return;
  if (state.session) await leave();
  if (!$("name").value.trim()) $("name").value = "Master";
  setCreate(true); $("master-dialog").close(); $("title").focus();
});
function invitationURL() {
  const url = new URL("/", serverURL());
  // Share only the room's invitation code, never the participant/host token.
  url.hash = new URLSearchParams({ room: state.session.code }).toString();
  return url.href;
}
function renderInvitation() {
  $("host-invite").hidden = !isHost();
  if (!isHost()) { $("invite-link").value = ""; return; }
  const url = invitationURL();
  if ($("invite-link").value !== url) $("invite-link").value = url;
  const hostname = new URL(url).hostname;
  $("invite-help").textContent = ["localhost", "127.0.0.1", "[::1]"].includes(hostname)
    ? "현재는 이 PC 전용 주소입니다. 다른 PC를 초대하려면 접속 가능한 HTTPS 서버에서 방을 만들어 주세요."
    : "링크를 받은 사람은 이름을 입력하고 참여할 수 있어요. 방이 종료되면 링크도 만료됩니다.";
}
async function copyInvitation() {
  if (!isHost()) throw new Error("방장만 초대 링크 메뉴를 사용할 수 있습니다.");
  try {
    await navigator.clipboard.writeText(invitationURL());
    toast("초대 링크를 복사했습니다. 메신저나 이메일에 붙여 넣어 공유하세요.");
  } catch (_) {
    $("invite-link").focus(); $("invite-link").select();
    toast("자동 복사가 허용되지 않았습니다. 선택된 링크를 Ctrl+C 또는 길게 눌러 복사하세요.");
  }
}
function loadInvitation() {
  const params = new URLSearchParams(location.hash.slice(1));
  if (!params.has("room")) return;
  // An invitation belongs to the site being opened, regardless of saved settings.
  $("server").value = location.origin;
  const code = params.get("room").replace(/[\s-]/g, "").toUpperCase();
  $("invite-notice").hidden = false;
  if (!/^[A-F0-9]{12}$/.test(code)) {
    $("code").value = "";
    $("invite-notice").textContent = "초대 링크의 접속 ID가 올바르지 않습니다. 방장에게 링크를 다시 받거나 접속 ID를 직접 입력해 주세요.";
    return;
  }
  $("code").value = code;
  $("invite-notice").textContent = "초대 링크로 접속했습니다. 서버 주소와 방 접속 ID가 입력되어 있어요. 이름과 장치 설정을 확인하고 회의 참여하기를 누르세요.";
}
function rpc(action, data = {}) {
  return new Promise((resolve, reject) => {
    if (state.ws?.readyState !== WebSocket.OPEN) return reject(new Error("서버 연결이 끊어졌습니다."));
    const id = ++state.requestId;
    const timer = setTimeout(() => { state.pending.delete(id); reject(new Error("서버 응답이 지연됩니다. 네트워크를 확인하세요.")); }, 60000);
    state.pending.set(id, { resolve, reject, timer });
    state.ws.send(JSON.stringify({ id, action, ...data }));
  });
}
async function connectSocket() {
  const url = new URL(serverURL() + "/ws"); url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(url); state.ws = ws;
    const timer = setTimeout(() => { ws.close(); reject(new Error("서버 연결 시간이 초과되었습니다.")); }, 12000);
    ws.onopen = () => ws.send(JSON.stringify({ token: state.session.token }));
    ws.onerror = () => { clearTimeout(timer); reject(new Error("중계 서버와 연결하지 못했습니다.")); };
    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);
      if (data.type === "reply") {
        const request = state.pending.get(data.id);
        if (request) { clearTimeout(request.timer); state.pending.delete(data.id); data.ok ? request.resolve(data.result) : request.reject(new Error(data.error)); }
      } else if (data.type === "welcome") {
        clearTimeout(timer); state.entries = data.entries; state.strokes = data.strokes;
        updateSpeechStatus(data.speech_pending || 0);
        updateRoom(data.room); renderEntries(); redrawBoard(); resolve();
      } else if (data.type === "state") updateRoom(data.room);
      else if (data.type === "entry") { state.entries.push(data.entry); state.entries = state.entries.slice(-200); renderEntries(); }
      else if (data.type === "stroke") { state.strokes.push(data.stroke); if (data.author !== state.session?.participant_id) drawStroke(data.stroke); }
      else if (data.type === "board") { state.strokes = data.strokes; redrawBoard(); }
      else if (data.type === "speech_status") updateSpeechStatus(data.pending);
      else if (data.type === "notice") toast(data.message);
      else if (data.type === "removed") { leave().then(() => toast(data.message)); }
    };
    ws.onclose = () => {
      clearTimeout(timer); reject(new Error("서버 연결이 종료되었습니다."));
      for (const req of state.pending.values()) { clearTimeout(req.timer); req.reject(new Error("서버 연결이 종료되었습니다.")); }
      state.pending.clear();
      if (!state.leaving && state.session) { toast("연결이 끊어졌습니다. 접속 ID로 다시 입장해 주세요."); leave(); }
    };
  });
}
async function prepareMedia() {
  if (!window.isSecureContext || !navigator.mediaDevices) throw new Error("카메라·마이크 사용을 위해 HTTPS 또는 localhost로 접속하세요.");
  const context = new AudioContext(); state.audioContext = context;
  const destination = context.createMediaStreamDestination();
  const oscillator = context.createOscillator(), gain = context.createGain(); gain.gain.value = 0;
  oscillator.connect(gain).connect(destination); oscillator.start();
  state.silentTrack = destination.stream.getAudioTracks()[0];
  await context.resume();
  const canvas = document.createElement("canvas"); canvas.width = 640; canvas.height = 360;
  const draw = () => { const ctx = canvas.getContext("2d"); ctx.fillStyle = "#e2e8ef"; ctx.fillRect(0, 0, 640, 360); };
  draw(); state.canvasTimer = setInterval(draw, 200); state.blankTrack = canvas.captureStream(5).getVideoTracks()[0];
  if (state.mic) state.micTrack = (await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })).getAudioTracks()[0];
  if (state.camera) state.cameraTrack = (await navigator.mediaDevices.getUserMedia({ video: MoaQuality.constraints(cameraProfile()) })).getVideoTracks()[0];
  state.local = new MediaStream([state.micTrack || state.silentTrack, state.cameraTrack || state.blankTrack]);
}
async function iceComplete(pc) {
  if (pc.iceGatheringState === "complete") return;
  await new Promise((resolve, reject) => {
    const timer = setTimeout(() => { pc.removeEventListener("icegatheringstatechange", change); reject(new Error("미디어 경로를 찾지 못했습니다. STUN/TURN 설정을 확인하세요.")); }, 20000);
    function change() { if (pc.iceGatheringState === "complete") { clearTimeout(timer); pc.removeEventListener("icegatheringstatechange", change); resolve(); } }
    pc.addEventListener("icegatheringstatechange", change);
  });
}
async function negotiate(pc, action, extra = {}) {
  await pc.setLocalDescription(await pc.createOffer()); await iceComplete(pc);
  if (pc.signalingState === "closed") return;
  const answer = await rpc(action, { sdp: pc.localDescription.sdp, ...extra });
  await pc.setRemoteDescription(answer);
}
async function publish() {
  const pc = new RTCPeerConnection({ iceServers: state.session.ice_servers }); state.publisher = pc;
  for (const track of state.local.getTracks()) pc.addTrack(track, state.local);
  pc.onconnectionstatechange = () => { if (pc.connectionState === "failed") toast("미디어 연결 실패 · 서버의 UDP 방화벽과 TURN 설정을 확인한 후 다시 입장하세요."); };
  await negotiate(pc, "publish");
  startQualityMonitor();
  const audio = pc.getSenders().find(s => s.track?.kind === "audio");
  if (audio) {
    const params = audio.getParameters();
    for (const encoding of params.encodings || []) {
      encoding.priority = "high";
      encoding.networkPriority = "high";
      encoding.maxBitrate = 40000;
    }
    await audio.setParameters(params).catch(() => {});
  }
  await applyCameraQuality();
}
const retryTimers = new Map();
function dropPeer(id) {
  clearTimeout(retryTimers.get(id));
  retryTimers.delete(id);
  const pc = state.peers.get(id);
  state.peers.delete(id);
  pc?.close();
  state.streams.delete(id);
  document.getElementById(`audio-${id}`)?.remove();
}
async function subscribe(person, attempt = 0) {
  if (state.peers.has(person.id) || person.id === state.session?.participant_id || !person.ready) return;
  const pc = new RTCPeerConnection({ iceServers: state.session.ice_servers });
  state.peers.set(person.id, pc);
  pc.addTransceiver("audio", { direction: "recvonly" }); pc.addTransceiver("video", { direction: "recvonly" });
  pc.ontrack = (event) => {
    if (state.peers.get(person.id) !== pc) return;
    if (event.track.kind === "video") state.streams.set(person.id, new MediaStream([event.track]));
    if (event.track.kind === "audio") {
      let audio = document.getElementById(`audio-${person.id}`);
      if (!audio) { audio = document.createElement("audio"); audio.id = `audio-${person.id}`; audio.autoplay = true; $("remote-audio").append(audio); }
      audio.srcObject = new MediaStream([event.track]); audio.muted = !state.speaker;
      audio.play().catch(() => { if (state.speaker) toast("소리 재생을 허용하려면 스피커 버튼을 다시 눌러주세요."); });
    }
    renderTiles(); renderFocus();
  };
  const retry = () => {
    if (state.leaving || state.peers.get(person.id) !== pc || retryTimers.has(person.id)) return;
    if (attempt >= 3) {
      toast(`${person.name} 님의 미디어 연결 실패 · 네트워크를 확인하고 다시 입장해 주세요.`);
      return;
    }
    const delay = pc.connectionState === "disconnected" ? 8000 : 1500 * 2 ** attempt;
    retryTimers.set(person.id, setTimeout(() => {
      if (state.peers.get(person.id) !== pc || state.leaving) return;
      const current = state.room?.participants.find(member => member.id === person.id);
      dropPeer(person.id);
      renderTiles(); renderFocus();
      if (current?.ready && state.ws?.readyState === WebSocket.OPEN) subscribe(current, attempt + 1);
    }, delay));
  };
  pc.onconnectionstatechange = () => {
    if (state.peers.get(person.id) !== pc) return;
    if (pc.connectionState === "connected") {
      clearTimeout(retryTimers.get(person.id));
      retryTimers.delete(person.id);
      attempt = 0;
    } else if (["failed", "disconnected"].includes(pc.connectionState)) retry();
  };
  try { await negotiate(pc, "subscribe", { target: person.id }); }
  catch { pc.close(); retry(); }
}
async function enter(event) {
  event.preventDefault(); if (state.busy) return;
  state.busy = true; state.leaving = false; $("enter").disabled = true;
  try {
    await checkServer();
    if (state.create && state.config.master_approval_required && !masterValid() && !approvalValid()) throw new Error("새 회의를 만들려면 먼저 Master 이메일 인증을 완료하세요.");
    state.mic = $("pref-mic").checked; state.speaker = $("pref-speaker").checked; state.camera = $("pref-camera").checked;
    // Only name and address persist. Device use always starts with an explicit choice.
    try { localStorage.setItem("moa-settings", JSON.stringify({ server: serverURL(), name: $("name").value.trim() })); } catch (_) { /* Private mode */ }
    await prepareMedia();
    state.session = await (await api(state.create ? "/api/rooms" : "/api/join", state.create ? {
      title: $("title").value.trim(), name: $("name").value.trim(), mode: $("mode").value, minutes_enabled: $("pref-minutes").checked,
      contact: hostContact(), approval_id: state.approval?.request_id || "", approval_token: state.approval?.client_token || "",
    } : { code: $("code").value.trim(), name: $("name").value.trim() }, masterValid() ? state.master.token : null)).json();
    $("code").value = state.session.code;
    if (state.create) resetApproval();
    await connectSocket();
    $("lobby").hidden = true; $("conference").hidden = false; $("footer").hidden = true;
    await rpc("devices", { mic: state.mic, camera: state.camera });
    await publish(); renderTiles();
    toast("입장했습니다. 마이크와 스피커 상태를 확인해 주세요.");
  } catch (e) { await leave(); toast(e.message || "회의에 입장하지 못했습니다."); }
  finally { state.busy = false; updateApprovalControls(); }
}
function me() { return state.room?.participants.find(p => p.id === state.session?.participant_id); }
function isHost() { return state.room?.host_id === state.session?.participant_id; }
function isPresenter() { return state.room?.presenter_id === state.session?.participant_id; }
function updateRoom(room) {
  const previousPresenter = state.room?.presenter_id;
  const notices = $("departure-notices");
  if (notices && !state.leaving && state.room?.id === room.id) {
    const present = new Set(room.participants.map(person => person.id));
    for (const person of state.room.participants) {
      if (present.has(person.id) || person.id === state.session?.participant_id) continue;
      const notice = document.createElement("div");
      notice.textContent = `${person.name} 님이 회의에서 나갔습니다.`;
      notices.append(notice);
      setTimeout(() => notice.remove(), 3500);
    }
  }
  state.room = room;
  if (state.publisher && qualityApplied !== cameraProfile()) applyCameraQuality().catch(() => {});
  $("room-title").textContent = room.title; $("mode-badge").textContent = room.mode === "free" ? "FREE TALK" : "회의 모드";
  $("room-code").textContent = room.code.match(/.{1,4}/g).join("-");
  renderInvitation();
  $("connection-label").textContent = `${room.participants.length}명이 함께하는 중`;
  if (state.micTrack) state.micTrack.enabled = !!me()?.can_speak;
  if (state.shareTrack && !isPresenter()) safeAction(() => stopShare(false))();
  $("floor-label").textContent = room.mode === "free" ? "자유롭게 대화하는 시간입니다. 마이크를 켜고 함께 이야기하세요." :
    isPresenter() ? "지금은 나의 발표 시간입니다. 마이크를 켜고 이야기하세요." : `${room.participants.find(p => p.id === room.presenter_id)?.name || "다음 발표자"} 님의 발표 시간 · 손을 들어 발언을 요청하세요.`;
  $("hand").textContent = room.hands.includes(state.session?.participant_id) ? "손 내리기" : "손들기";
  $("share").disabled = !isPresenter(); $("clear-board").disabled = !isPresenter();
  $("board-hint").textContent = isPresenter() ? "내가 발표자입니다. 마우스나 손가락으로 그려보세요." : "발표자가 그린 내용이 모두에게 표시됩니다.";
  $("note-form").hidden = !isHost(); $("toggle-minutes").hidden = !isHost() || room.mode !== "meeting";
  $("toggle-minutes").disabled = !state.config?.speech_available;
  $("toggle-minutes").textContent = room.minutes_enabled ? "끄기" : "켜기";
  $("record-label").textContent = room.minutes_enabled ? "● 음성 인식 기록 중" : "자동 기록 꺼짐";
  $("record-label").parentElement.classList.toggle("recording", room.minutes_enabled);
  updateSpeechStatus(state.speechPending || 0);
  for (const pid of state.peers.keys()) if (!room.participants.some(p => p.id === pid && p.ready)) dropPeer(pid);
  renderPeople(); renderTiles(); renderFocus(); updateControls();
  for (const person of room.participants) subscribe(person);
  if (previousPresenter && previousPresenter !== room.presenter_id) redrawBoard();
}
function renderPeople() {
  $("people-count").textContent = state.room.participants.length; $("people").replaceChildren();
  for (const person of state.room.participants) {
    const row = document.createElement("div"); row.className = "person";
    const avatar = document.createElement("span"); avatar.className = "person-avatar"; avatar.textContent = person.name.slice(0, 1);
    const info = document.createElement("div"); info.className = "person-info";
    const name = document.createElement("b"); name.textContent = person.name + (person.id === state.session.participant_id ? " (나)" : "");
    const detail = document.createElement("small");
    detail.textContent = [person.is_master ? "Master" : "", person.id === state.room.host_id ? "방장" : "참석자", person.id === state.room.presenter_id ? "발표자" : "", state.room.hands.includes(person.id) ? "✋ 발언 요청" : "", person.can_speak ? "마이크 켜짐" : "음성 꺼짐"].filter(Boolean).join(" · ");
    info.append(name, detail); row.append(avatar, info);
    if (isHost() && person.id !== state.room.presenter_id) { const button = document.createElement("button"); button.textContent = "발표 지정"; button.onclick = safeAction(() => rpc("presenter", { target: person.id })); row.append(button); }
    if (masterValid() && person.id !== state.session.participant_id) { const button = document.createElement("button"); button.textContent = "강제 퇴장"; button.onclick = safeAction(() => kickPerson(state.room.id, person)); row.append(button); }
    $("people").append(row);
  }
}
function streamFor(pid) { return pid === state.session?.participant_id ? state.local : state.streams.get(pid); }
function videoVisible(person) {
  if (person.id === state.session.participant_id) return person.camera || person.sharing;
  if (Array.isArray(state.room.videos)) return state.room.videos.includes(person.id);
  return videoPolicy.limit > 0 && (person.camera || person.sharing);
}
function renderTiles() {
  if (!state.room) return;
  const ids = new Set(state.room.participants.map(p => p.id));
  for (const tile of [...$("grid").children]) if (!ids.has(tile.dataset.pid)) tile.remove();
  for (const person of state.room.participants) {
    let tile = document.getElementById(`tile-${person.id}`);
    if (!tile) {
      tile = document.createElement("div"); tile.id = `tile-${person.id}`; tile.dataset.pid = person.id; tile.className = "tile";
      const video = document.createElement("video"); video.autoplay = true; video.muted = true; video.playsInline = true;
      const avatar = document.createElement("div"); avatar.className = "avatar";
      const label = document.createElement("div"); label.className = "tile-label";
      const status = document.createElement("div"); status.className = "tile-status";
      tile.append(video, avatar, label, status); $("grid").append(tile);
    }
    const video = tile.querySelector("video"), stream = streamFor(person.id);
    const visible = videoVisible(person) && !!stream?.getVideoTracks().length;
    const resume = visible && (video.hidden || video.srcObject !== stream);
    if (video.srcObject !== (stream || null)) video.srcObject = stream || null;
    video.hidden = !visible; tile.querySelector(".avatar").hidden = visible; tile.querySelector(".avatar").textContent = person.name.slice(0, 1);
    if (resume) video.play().catch(() => {});
    tile.querySelector(".tile-label").textContent = person.name + (person.id === state.session.participant_id ? " (나)" : "");
    tile.querySelector(".tile-status").textContent = person.can_speak ? "음성 켜짐" : "음성 꺼짐";
    tile.classList.toggle("speaking", person.can_speak); tile.classList.toggle("sharing", person.sharing);
  }
}
function renderFocus() {
  if (!state.room) return;
  const person = state.room.participants.find(p => p.id === state.room.presenter_id), stream = person ? streamFor(person.id) : null;
  if ($("focus-video").srcObject !== (stream || null)) $("focus-video").srcObject = stream || null;
  if (stream && state.view === "focus") $("focus-video").play().catch(() => {});
  const visible = person && videoVisible(person) && stream?.getVideoTracks().length;
  $("focus-placeholder").hidden = !!visible;
  $("focus-placeholder").textContent = person ? (person.camera || person.sharing ? "음성 우선 · 영상 대기 중" : `${person.name} 님의 카메라가 꺼져 있습니다.`) : "발표자를 기다리고 있습니다.";
  $("focus-name").textContent = person ? `${person.name}${person.sharing ? " · 화면 공유 중" : " · 발표자"}` : "";
}
function setView(view) {
  state.view = view; $("grid").hidden = view !== "grid"; $("focus").hidden = view !== "focus"; $("board-view").hidden = view !== "board";
  document.querySelectorAll("[data-view]").forEach(button => { button.classList.toggle("active", button.dataset.view === view); button.setAttribute("aria-selected", String(button.dataset.view === view)); });
  if (view === "board") redrawBoard(); if (view === "focus") renderFocus();
  resumeVideos();
}
function resumeVideos() {
  if (!state.room || state.leaving || document.hidden) return;
  for (const video of document.querySelectorAll("#grid video, #focus-video")) {
    if (video.srcObject && video.paused && !video.closest("[hidden]")) video.play().catch(() => {});
  }
}
document.addEventListener("visibilitychange", () => {
  resumeVideos();
  if (!document.hidden && state.speaker && !state.leaving) playRemoteAudio();
});
function updateControls() {
  for (const [id, value, label] of [["toggle-mic", state.mic, "마이크"], ["toggle-speaker", state.speaker, "스피커"], ["toggle-camera", state.camera, "카메라"]]) {
    $(id).classList.toggle("on", value); $(id).setAttribute("aria-pressed", String(value));
    $(id).querySelector("b").textContent = `${label} ${value ? "켜짐" : "꺼짐"}`;
  }
  if (state.mic && !me()?.can_speak) $("toggle-mic").querySelector("b").textContent = "마이크 대기";
  $("share").classList.toggle("on", !!state.shareTrack); $("share").querySelector("b").textContent = state.shareTrack ? "공유 중지" : "화면·파일 공유";
}
async function replaceTrack(kind, track) {
  const sender = kind === "video" ? videoSender() : state.publisher?.getSenders().find(s => s.track?.kind === kind);
  if (sender) await sender.replaceTrack(kind === "video" && (!videoPolicy.limit || track === state.blankTrack) ? null : track);
  const old = state.local?.getTracks().find(t => t.kind === kind);
  if (old) state.local.removeTrack(old); state.local?.addTrack(track);
}
async function toggleMic() {
  const enabled = !state.mic;
  if (enabled) {
    state.micTrack = (await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })).getAudioTracks()[0];
    state.micTrack.enabled = state.room.mode === "free" || isPresenter();
    await replaceTrack("audio", state.micTrack);
  } else { await replaceTrack("audio", state.silentTrack); state.micTrack?.stop(); state.micTrack = null; }
  state.mic = enabled; await rpc("devices", { mic: enabled }); updateControls();
}
async function toggleCamera() {
  const enabled = !state.camera;
  if (enabled) state.cameraTrack = (await navigator.mediaDevices.getUserMedia({ video: MoaQuality.constraints(cameraProfile()) })).getVideoTracks()[0];
  if (!state.shareTrack) await replaceTrack("video", enabled ? state.cameraTrack : state.blankTrack);
  if (!enabled) { state.cameraTrack?.stop(); state.cameraTrack = null; }
  state.camera = enabled; await rpc("devices", { camera: enabled }); renderTiles(); renderFocus(); updateControls();
  await applyCameraQuality();
}
function playRemoteAudio() {
  for (const audio of $("remote-audio").children) audio.play().catch(error => {
    if (state.speaker && error.name === "NotAllowedError") toast("일부 음성 재생이 차단됐습니다. 스피커를 껐다 켜 주세요.");
  });
}
async function toggleSpeaker() {
  state.speaker = !state.speaker;
  for (const audio of $("remote-audio").children) audio.muted = !state.speaker;
  updateControls();
  if (state.speaker) {
    playRemoteAudio();
    await state.audioContext?.resume();
  }
}
async function share() {
  if (state.shareTrack) return stopShare();
  if (!isPresenter()) throw new Error("발표자만 화면을 공유할 수 있습니다.");
  if (!navigator.mediaDevices.getDisplayMedia) throw new Error("이 브라우저는 화면 공유를 지원하지 않습니다. 데스크톱 Chrome 또는 Edge를 사용하세요.");
  const stream = await navigator.mediaDevices.getDisplayMedia({ video: { frameRate: 15 }, audio: false });
  const track = stream.getVideoTracks()[0];
  try {
    await rpc("sharing", { enabled: true }); state.shareTrack = track;
    await replaceTrack("video", track); track.onended = safeAction(() => stopShare());
    await applyCameraQuality();
    setView("focus"); renderTiles(); renderFocus(); updateControls();
  } catch (e) { track.stop(); throw e; }
}
async function stopShare(notify = true) {
  const track = state.shareTrack; state.shareTrack = null;
  if (track) { track.onended = null; track.stop(); }
  if (state.local && state.blankTrack) await replaceTrack("video", state.cameraTrack || state.blankTrack);
  if (notify && state.ws?.readyState === WebSocket.OPEN) await rpc("sharing", { enabled: false });
  await applyCameraQuality();
  renderTiles(); renderFocus(); updateControls();
}
function updateSpeechStatus(pending) {
  const count = Number.isFinite(pending) ? Math.max(0, Math.floor(pending)) : 0;
  state.speechPending = count;
  const visible = state.config?.speech_engine === "faster-whisper";
  const recording = !!state.room?.minutes_enabled;
  const phase = recording ? "recording" : count > 0 ? "waiting" : "ready";
  const title = recording ? "저장 전 자동 기록을 꺼 주세요" : count > 0 ? "음성 인식 중 · 잠시 기다려 주세요" : "기록 처리 완료 · 저장할 수 있어요";
  const message = recording
    ? `${isHost() ? "회의록 탭에서 자동 기록을 끈 뒤" : "방장에게 자동 기록을 꺼 달라고 요청한 뒤"} 대기 0건을 확인해 주세요.`
    : count > 0 ? "대기 건수가 0이 되면 회의록을 저장하세요. 완료될 때까지 방을 나가지 마세요."
    : "대기 0건입니다. 저장 형식을 선택하고 회의록 저장을 눌러 주세요.";
  for (const id of ["speech-pending", "export-speech-status"]) {
    const panel = $(id);
    panel.hidden = !visible;
    const signature = `${visible}:${phase}:${count}:${message}`;
    if (panel.dataset.status === signature) continue;
    panel.dataset.status = signature;
    panel.className = `speech-status ${id === "export-speech-status" ? "speech-status-export" : ""} is-${phase}`;
    panel.setAttribute("aria-atomic", "true");
    const copy = document.createElement("span"); copy.className = "speech-status-copy";
    const heading = document.createElement("strong"); heading.textContent = title;
    const detail = document.createElement("span"); detail.textContent = message;
    copy.append(heading, detail);
    const badge = document.createElement("span"); badge.className = `speech-count ${count > 0 ? "has-pending" : "is-zero"}`;
    const caption = document.createElement("span"); caption.textContent = "인식 대기";
    const number = document.createElement("b"); number.textContent = count.toLocaleString("ko-KR");
    const unit = document.createElement("span"); unit.textContent = "건";
    badge.append(caption, number, unit);
    panel.replaceChildren(copy, badge);
  }
}
function renderEntries() {
  const list = $("entries"); list.replaceChildren();
  if (!state.entries.length) { const p = document.createElement("p"); p.className = "empty-note"; p.textContent = "아직 기록된 내용이 없습니다."; list.append(p); }
  const kinds = { speech: "음성 전사", note: "추가 메모", decision: "확정 결정", action: "실행 항목" };
  for (const entry of [...state.entries].sort((a, b) => a.at.localeCompare(b.at) || a.id - b.id)) {
    const item = document.createElement("article"); item.className = "entry";
    const header = document.createElement("header"), who = document.createElement("b"), time = document.createElement("time");
    who.textContent = entry.speaker; time.textContent = new Date(entry.at).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" });
    const text = document.createElement("p"); text.textContent = entry.text;
    const kind = document.createElement("span"); kind.className = "kind"; kind.textContent = kinds[entry.kind] || entry.kind;
    header.append(who, time); item.append(header, kind, text); list.append(item);
  }
  list.scrollTop = list.scrollHeight;
}
function drawStroke(stroke) {
  const canvas = $("board"), ctx = canvas.getContext("2d");
  ctx.strokeStyle = stroke.color; ctx.fillStyle = stroke.color; ctx.lineWidth = stroke.width; ctx.lineCap = ctx.lineJoin = "round";
  ctx.beginPath(); stroke.points.forEach(([x, y], i) => { i ? ctx.lineTo(x * canvas.width, y * canvas.height) : ctx.moveTo(x * canvas.width, y * canvas.height); });
  if (stroke.points.length === 1) { const [x, y] = stroke.points[0]; ctx.arc(x * canvas.width, y * canvas.height, stroke.width / 2, 0, Math.PI * 2); ctx.fill(); } else ctx.stroke();
}
function redrawBoard() { const canvas = $("board"); canvas.getContext("2d").clearRect(0, 0, canvas.width, canvas.height); state.strokes.forEach(drawStroke); }
let drawing = null, drawingTimer = null;
function point(event) { const rect = $("board").getBoundingClientRect(); return [Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)), Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height))]; }
function flushStroke(end = false) {
  if (!drawing) return;
  const stroke = { ...drawing, points: [...drawing.points] };
  if (stroke.points.length) rpc("stroke", stroke).catch(e => { toast(e.message); redrawBoard(); });
  drawing = end ? null : { ...drawing, points: drawing.points.slice(-1) };
  if (end) { clearInterval(drawingTimer); drawingTimer = null; }
}
$("board").onpointerdown = (event) => {
  if (!isPresenter()) return; $("board").setPointerCapture(event.pointerId);
  drawing = { color: $("pen-color").value, width: Number($("pen-width").value), points: [point(event)] }; drawStroke(drawing);
  drawingTimer = setInterval(() => { if (drawing?.points.length > 1) flushStroke(); }, 90);
};
$("board").onpointermove = (event) => { if (!drawing) return; if (!isPresenter()) return flushStroke(true); const next = point(event); drawStroke({ ...drawing, points: [drawing.points.at(-1), next] }); drawing.points.push(next); if (drawing.points.length >= 100) flushStroke(); };
$("board").onpointerup = () => flushStroke(true); $("board").onpointercancel = () => flushStroke(true);
async function downloadMinutes() {
  const format = $("minutes-format").value, summary = $("minutes-summary").checked;
  const session = state.session;
  const button = $("download"); button.disabled = true; button.textContent = "파일 생성 중…";
  try {
    const query = new URLSearchParams({ format, summary: String(summary) });
    const blob = await (await api(`/api/rooms/${session.room_id}/minutes?${query}`, null, session.token, 120000)).blob();
    const url = URL.createObjectURL(blob), a = document.createElement("a"); a.href = url;
    a.download = `회의록-${session.code}${summary ? "-요약포함" : ""}.${format}`;
    document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 5000);
  } finally { button.disabled = false; button.textContent = "↓ 회의록 저장"; }
}
async function leave() {
  $("departure-notices")?.replaceChildren();
  state.leaving = true; drawing = null; clearInterval(drawingTimer);
  resetQualityMonitor(); qualityMode = "auto"; $("camera-quality").value = "auto";
  state.ws?.close(); state.ws = null;
  state.publisher?.close(); state.publisher = null;
  for (const pid of state.peers.keys()) dropPeer(pid);
  for (const key of ["micTrack", "cameraTrack", "shareTrack", "silentTrack", "blankTrack"]) { if (state[key]) { state[key].onended = null; state[key].stop(); state[key] = null; } }
  clearInterval(state.canvasTimer); await state.audioContext?.close().catch(() => {}); state.audioContext = null;
  state.local = null; state.session = null; state.room = null; state.entries = []; state.strokes = [];
  $("invite-link").value = ""; $("host-invite").hidden = true;
  $("remote-audio").replaceChildren(); $("grid").replaceChildren(); $("focus-video").srcObject = null;
  $("lobby").hidden = false; $("conference").hidden = true; $("footer").hidden = false; $("connection-label").textContent = "나의 회의 공간";
  // Every new entry begins with privacy-preserving device defaults.
  for (const key of ["pref-mic", "pref-speaker", "pref-camera"]) $(key).checked = false;
  state.mic = state.speaker = state.camera = false;
  renderCameraQuality();
}
$("camera-quality").onchange = safeAction(async () => {
  const value = $("camera-quality").value;
  if (value !== "auto" && !MoaQuality.profiles[value]) return;
  qualityMode = value; autoProfile.candidate = null; autoProfile.hits = 0;
  $("camera-quality").disabled = true;
  try { await applyCameraQuality(); }
  finally { $("camera-quality").disabled = false; }
});
$("join-form").onsubmit = enter;
$("request-approval").onclick = safeAction(requestApproval);
for (const id of ["name", "contact", "phone"]) $(id)?.addEventListener("input", resetApproval);
$("server").addEventListener("input", () => { state.config = null; clearMaster(); resetApproval(); });
$("check-server").onclick = safeAction(checkServer);
$("server").onchange = safeAction(checkServer);
$("join-tab").onclick = () => setCreate(false); $("create-tab").onclick = () => setCreate(true);
$("mode").onchange = updateMinutesOption;
for (const [id, action] of [["toggle-mic", toggleMic], ["toggle-speaker", toggleSpeaker], ["toggle-camera", toggleCamera], ["share", share]]) {
  $(id).onclick = safeAction(async () => { $(id).disabled = true; try { await action(); } finally { $(id).disabled = id === "share" && !isPresenter(); } });
}
$("hand").onclick = safeAction(() => rpc("hand"));
$("toggle-minutes").onclick = safeAction(() => rpc("minutes", { enabled: !state.room.minutes_enabled }));
$("clear-board").onclick = safeAction(() => rpc("clear_board"));
$("leave").onclick = safeAction(leave);
$("copy-code").onclick = safeAction(async () => { await navigator.clipboard.writeText(`서버: ${serverURL()}\n접속 ID: ${state.session.code}`); toast("서버 주소와 방 접속 ID를 복사했습니다."); });
$("copy-invite").onclick = safeAction(copyInvitation);
$("invite-link").onclick = () => $("invite-link").select();
$("download").onclick = safeAction(downloadMinutes);
$("fullscreen").onclick = safeAction(() => document.fullscreenElement ? document.exitFullscreen() : $("workspace").requestFullscreen());
$("note-form").onsubmit = safeAction(async event => { event.preventDefault(); await rpc("note", { text: $("note-text").value, kind: $("note-kind").value }); $("note-text").value = ""; });
document.querySelectorAll("[data-view]").forEach(button => button.onclick = () => setView(button.dataset.view));
for (const panel of ["people", "notes"]) $(`${panel}-tab`).onclick = () => { for (const name of ["people", "notes"]) { $(`${name}-panel`).hidden = name !== panel; $(`${name}-tab`).classList.toggle("active", name === panel); } };
setInterval(() => {
  if (!state.room) return;
  const elapsed = Math.max(0, Math.floor((Date.now() - Date.parse(state.room.created_at)) / 1000));
  $("elapsed").textContent = `${String(Math.floor(elapsed / 60)).padStart(2, "0")}:${String(elapsed % 60).padStart(2, "0")}`;
}, 1000);
window.addEventListener("beforeunload", () => state.ws?.close());
window.addEventListener("hashchange", () => {
  if (state.busy) return;
  if (state.session) { toast("다른 초대 링크로 참여하려면 현재 회의에서 나간 뒤 링크를 다시 열어 주세요."); return; }
  setCreate(false); loadInvitation(); safeAction(checkServer)();
});
let saved = {}; try { saved = JSON.parse(localStorage.getItem("moa-settings") || "{}"); } catch (_) { /* No saved settings */ }
$("server").value = saved.server || location.origin; $("name").value = saved.name || "";
try {
  const a = JSON.parse(sessionStorage.getItem("moa-host-approval") || "null");
  if (a && a.server === $("server").value.replace(/\/$/, "") && a.expires_at * 1000 > Date.now()) {
    state.approval = a; $("name").value = a.name;
    if ($("phone")) {
      const [email, phone = ""] = a.contact.split(" / ");
      $("contact").value = email.includes("@") ? email : "";
      $("phone").value = email.includes("@") ? phone : email;
    } else $("contact").value = a.contact;
    pollApproval();
  }
} catch (_) { /* No pending approval */ }
setCreate(false); loadInvitation(); safeAction(checkServer)();
