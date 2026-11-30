const COLORS = { Unripe: "#00BF63", Ripe: "#FFDD57", Rotten: "#FF3333" };
const $ = id => document.getElementById(id);

const stage = $("stage"), preview = $("preview");
const overlay = $("overlay"), ctx = overlay.getContext("2d");

let lastData = null;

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

async function detect(blob) {
  const fd = new FormData();
  fd.append("file", blob, "frame.jpg");
  fd.append("save", true);
  fd.append("source", "upload");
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

$("uploadBtn").onclick = () => $("fileInput").click();

$("fileInput").onchange = async e => {
  const f = e.target.files[0];
  if (!f) return;
  await new Promise(r => { preview.onload = r; preview.src = URL.createObjectURL(f); });
  preview.hidden = false;
  clearAll();
  try {
    show(await detect(f));
  } catch (err) {
    setResult(null, "Cannot reach the server");
  }
  e.target.value = "";
};

clearAll();