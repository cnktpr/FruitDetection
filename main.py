import time
from pathlib import Path

import cv2
import numpy as np
import pymysql
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from ultralytics import YOLO

BASE = Path(__file__).resolve().parent
# db
MAX_SIDE = 1280
COLORS = {"Unripe": (99, 191, 0), "Ripe": (87, 221, 255), "Rotten": (51, 51, 255)}  # BGR

app = FastAPI()
model = YOLO(str(BASE / "models" / "best.pt"))
pymysql.connect(**DB).close()
 
# ตรวจจับผลไม้
def detect(img, conf, iou):
    r = model.predict(img, conf=conf, iou=iou, agnostic_nms=True,
                      device=DEVICE, verbose=False)[0]
    h, w = img.shape[:2]
    out = []
    for b in r.boxes:
        x1, y1, x2, y2 = [int(v) for v in b.xyxy[0]]
        fruit, status = r.names[int(b.cls[0])].split(" ", 1)
        out.append({"fruit": fruit, "status": status,
                    "confidence": round(float(b.conf[0]), 4),
                    "bbox": [max(0, x1), max(0, y1), min(w, x2), min(h, y2)]})
    return out

# วาดกรอบลงบนรูป
def draw(img, dets):
    img = img.copy()
    for d in dets:
        x1, y1, x2, y2 = d["bbox"]
        color = COLORS.get(d["status"], (255, 255, 255))
        label = f'{d["fruit"]} - {d["status"]} {d["confidence"]:.0%}'
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 3)
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        ty = y1 if y1 - th - 10 < 0 else y1 - th - 10
        cv2.rectangle(img, (x1, ty), (x1 + tw + 8, ty + th + 10), color, -1)
        cv2.putText(img, label, (x1 + 4, ty + th + 3), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 2)
    return img

# แปลงรูป
def jpg(img):
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()

# รับรูปมาตรวจ
@app.post("/api/detect")
async def api_detect(file: UploadFile = File(...), conf: float = Form(0.4), iou: float = Form(0.5),
                     save: bool = Form(False), source: str = Form("upload")):
    img = cv2.imdecode(np.frombuffer(await file.read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "Invalid image")
    h, w = img.shape[:2]
    if max(h, w) > MAX_SIDE:
        s = MAX_SIDE / max(h, w)
        img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
        h, w = img.shape[:2]

    t0 = time.time()
    dets = detect(img, conf, iou)
    ms = round((time.time() - t0) * 1000, 1)

    scan_id = None
    if save:
        scan_id = save_scan("camera" if source == "camera" else "upload",
                            jpg(img), jpg(draw(img, dets)), dets)
    return {"detections": dets, "width": w, "height": h, "ms": ms, "scan_id": scan_id}

# database & history
# บันทึกลงตาราง scans
def save_scan(source, original, result, dets):
    top = max(dets, key=lambda d: d["confidence"]) if dets else None
    summary = ", ".join(f'{d["fruit"]} {d["status"]} {d["confidence"]:.0%}' for d in dets)[:500] or None
    conn = pymysql.connect(**DB)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO scans (fruit, status, confidence, fruit_count, summary, source, "
                "original_image, result_image) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (top["fruit"] if top else None, top["status"] if top else None,
                 top["confidence"] if top else None, len(dets), summary, source, original, result))
            scan_id = cur.lastrowid
        conn.commit()
        return scan_id
    except Exception:
        conn.rollback()
        raise   
    finally:
        conn.close()

# ดึงข้อมูลจาก db
def query(sql, args=()):
    conn = pymysql.connect(**DB, cursorclass=pymysql.cursors.DictCursor)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchall()
    finally:
        conn.close()

# ดึงประวัติ 50 อันล่าสุด
@app.get("/api/history")
def history(limit: int = 50):
    return query("SELECT id, created_at, source, fruit, status, confidence, summary "
                 "FROM scans ORDER BY id DESC LIMIT %s", (limit,))

# ดึงรูปจากdbมาแสดง
@app.get("/api/scan/{scan_id}/image")
def scan_image(scan_id: int, kind: str = "result"):
    col = "original_image" if kind == "original" else "result_image"
    rows = query(f"SELECT {col} AS img FROM scans WHERE id = %s", (scan_id,))
    if not rows:
        raise HTTPException(404, "Not found")
    return Response(content=rows[0]["img"], media_type="image/jpeg")

# หน้าเว็บ
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")

@app.get("/image")
def image_page():
    return FileResponse(BASE / "static" / "image.html")

@app.get("/history")
def history_page():
    return FileResponse(BASE / "static" / "history.html")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)


