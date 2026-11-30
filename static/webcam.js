const COLORS = { Unripe: "#00BF63", Ripe: "#FFDD57", Rotten: "#FF3333" };
const $ = id => document.getElementById(id);
const sleep = ms => new Promise(r => setTimeout(r, ms));

const stage = $("stage"), video = $("video");
const overlay = $("overlay"), ctx = overlay.getContext("2d");

let cam = "idle";      // "idle" | "on" | "off"
let running = false, stream = null, lastData = null;

function render() {
  video.hidden = cam !== "on";
  $("allowLayer").hidden = cam !== "idle";
  $("offLayer").hidden = cam !== "off";
  $("saveBtn").hidden = cam !== "on";
  $("mainBtn").textContent = cam === "off" ? "Enable Webcam" : "Disable Webcam";
}

function notice(msg) {
  $("notice").textContent = msg || "";
  $("notice").hidden = !msg;
}

// result text
function setResult(list, msg) {
  $("result").innerHTML = list && list.length
    ? list.map(d => `<li><span class="dot sm" style="background:${COLORS[d.status] || "#999"}"></span>
        ${d.fruit} – ${d.status} <b>${Math.round(d.confidence * 100)}%</b></li>`).join("")
    : `<li class="muted">${msg || "No fruit detected"}</li>`;
}

function clearAll() {
  lastData = null;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, overlay.width, overlay.height);
  setResult(null, "Waiting for detection…");
}

async function detect(blob, save = false, source = "camera") {
  const fd = new FormData();
  fd.append("file", blob, "frame.jpg");
  fd.append("save", save);
  fd.append("source", source);
  const res = await fetch("/api/detect", { method: "POST", body: fd });
  if (!res.ok) throw new Error("server " + res.status);
  return res.json();
}

function show(data) {
  lastData = data;
  const sw = stage.clientWidth, sh = stage.clientHeight, dpr = window.devicePixelRatio || 1;
  overlay.width = Math.round(sw * dpr);
  overlay.height = Math.round(sh * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, sw, sh);

  const scale = Math.min(sw / data.width, sh / data.height);
  const ox = (sw - data.width * scale) / 2, oy = (sh - data.height * scale) / 2;
  ctx.lineWidth = 3;
  ctx.font = "600 15px sans-serif";

  data.detections.forEach(d => {
    const [bx1, by1, bx2, by2] = d.bbox;
    const x1 = ox + bx1 * scale, y1 = oy + by1 * scale, x2 = ox + bx2 * scale, y2 = oy + by2 * scale;
    const color = COLORS[d.status] || "#fff";
    const label = `${d.fruit} - ${d.status} ${Math.round(d.confidence * 100)}%`;
    ctx.strokeStyle = color;
    ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
    const h = 26, w = ctx.measureText(label).width + 14, ty = y1 - h >= 0 ? y1 - h : y1;
    ctx.fillStyle = color; ctx.fillRect(x1, ty, w, h);
    ctx.fillStyle = "#000"; ctx.fillText(label, x1 + 7, ty + 18);
  });
  setResult(data.detections);
}
window.addEventListener("resize", () => { if (lastData) show(lastData); });

function frameBlob() {
  const c = document.createElement("canvas");
  c.width = video.videoWidth; c.height = video.videoHeight;
  c.getContext("2d").drawImage(video, 0, 0);
  return new Promise(r => c.toBlob(r, "image/jpeg", 0.8));
}

async function loop() {
  while (running) {
    if (video.videoWidth) {
      try {
        const data = await detect(await frameBlob());
        if (running) show(data);
      } catch (e) {
        if (running) setResult(null, "Cannot reach the server");  
        await sleep(1000);
      }
    }
    await sleep(30);
  }
}

async function startCam() {
  if (!navigator.mediaDevices) {
    notice("Camera needs https or localhost. Open the page via http://localhost:8000");
    return;
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false });
  } catch (e) {
    notice("Camera is blocked. Allow camera access in your browser, then try again.");
    return;
  }
  notice("");
  video.srcObject = stream;
  try { await video.play(); } catch (e) {}
  cam = "on"; running = true;
  render(); clearAll(); loop();
}

function stopCam() {
  running = false;
  if (stream) stream.getTracks().forEach(t => t.stop());
  stream = null; video.srcObject = null;
  cam = "off";
  clearAll(); render();
}

$("allowBtn").onclick = startCam;
$("mainBtn").onclick = () => (cam === "on" || cam === "idle") ? stopCam() : startCam();

$("saveBtn").onclick = async () => {
  if (!running) return;
  const b = $("saveBtn");
  try { show(await detect(await frameBlob(), true, "camera")); b.textContent = "Saved ✓"; }
  catch (e) { b.textContent = "Error"; }
  setTimeout(() => b.textContent = "Save", 1500);
};

render(); clearAll();


