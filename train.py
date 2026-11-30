import shutil
from pathlib import Path

import yaml
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent
SRC, DST = ROOT / "dataset", ROOT / "dataset_24"
MODEL = "yolo26s.pt"       
DROP_FRUITS = []            

def prepare_dataset():
    """รวมคลาส Overripe -> Rotten (32 -> 24 คลาส) สร้าง dataset_24 (ข้ามถ้ามีแล้ว)"""
    if (DST / "data.yaml").exists():         
        return
    if DST.exists():
        shutil.rmtree(DST)                   
    names = yaml.safe_load((SRC / "data.yaml").read_text(encoding="utf-8"))["names"]
    names = [names[i] for i in sorted(names)] if isinstance(names, dict) else names

    def convert(n):
        fruit, status = n.split(" ", 1)
        return fruit, f"{fruit} {'Rotten' if status == 'Overripe' else status}"

    new = []
    for n in names:
        fruit, nn = convert(n)
        if fruit not in DROP_FRUITS and nn not in new:
            new.append(nn)
    id_map = {i: (None if convert(n)[0] in DROP_FRUITS else new.index(convert(n)[1]))
              for i, n in enumerate(names)}

    for split in ("train", "valid", "test"):
        lbl_dir, img_dir = SRC / split / "labels", SRC / split / "images"
        if not lbl_dir.exists():
            continue
        (DST / split / "images").mkdir(parents=True)
        (DST / split / "labels").mkdir(parents=True)
        images = {p.stem: p for p in img_dir.iterdir()}
        for lbl in lbl_dir.glob("*.txt"):
            rows = [l.split() for l in lbl.read_text().splitlines() if l.strip()]
            if lbl.stem not in images or any(id_map[int(r[0])] is None for r in rows):
                continue
            for r in rows:
                r[0] = str(id_map[int(r[0])])
            (DST / split / "labels" / lbl.name).write_text("".join(" ".join(r) + "\n" for r in rows))
            shutil.copy2(images[lbl.stem], DST / split / "images" / images[lbl.stem].name)

    (DST / "data.yaml").write_text(yaml.dump(
        {"path": DST.as_posix(), "train": "train/images", "val": "valid/images",
         "test": "test/images", "nc": len(new), "names": new},
        allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"สร้าง dataset_24 แล้ว ({len(new)} คลาส)")


if __name__ == "__main__":
    prepare_dataset()
    data = str(DST / "data.yaml")

    model = YOLO(MODEL)
    model.train(data=data, epochs=60, patience=15, imgsz=640, batch=16, workers=4,
                device=0, project=str(ROOT / "runs"), name="fruit24")

    (ROOT / "models").mkdir(exist_ok=True)
    shutil.copy2(model.trainer.best, ROOT / "models" / "best.pt")   

    YOLO(str(ROOT / "models" / "best.pt")).val(data=data, split="test", device=0, plots=True,
                                               project=str(ROOT / "runs"), name="test_eval")



    