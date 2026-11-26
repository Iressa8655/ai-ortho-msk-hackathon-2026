"""讀 Chai 2026 多實驗室染色資料集（Kaggle, CC BY 4.0）的低解析度層。

跟 fetch_overviews.py 一樣只用 HTTP Range 讀金字塔的一層，不下載整個
1 到 4 GB 的 WSI。每張切片縮放到 4.0 um/px，接近 TCGA 40x 切片最低層的
解析度，讓 baseline 看到同樣大小的組織。

    python -I fetch_external.py        # 讀 data/external/manifest.csv，存 PNG

資料集：https://bhchai.com/visualise_scan_stain_efffects/dataset.html
"""

import sys
import time
from pathlib import Path

import fsspec
import numpy as np
import pandas as pd
import requests
import tifffile
from PIL import Image
from tqdm import tqdm

HERE = Path(__file__).resolve().parent
EXT = HERE / "data" / "external"
KAGGLE = "https://www.kaggle.com/api/v1/datasets/download/"
TARGET_MPP = 4.0          # 目標解析度，um/px


def signed_url(dataset, name):
    """Kaggle 公開檔案會 302 轉到一個有時效的 Google Storage 網址。"""
    reply = requests.get(
        KAGGLE + dataset + "/" + name,
        allow_redirects=False,
        headers={"User-Agent": "curl/8.0"},
        timeout=60,
    )
    reply.raise_for_status()
    return reply.headers["Location"]


def base_mpp(tiff):
    """從檔頭讀最高解析度層的 um/px（Aperio 寫在描述裡，NDPI 寫在 XResolution）。"""
    page = tiff.pages[0]
    for field in page.description.split("|"):
        if field.strip().startswith("MPP"):
            return float(field.split("=")[1])
    pixels_per_cm = page.tags["XResolution"].value
    return 1e4 * pixels_per_cm[1] / pixels_per_cm[0]


def read_at_target(url):
    """挑最接近但不粗於 4 um/px 的那層，讀進來再縮到 4 um/px。"""
    filesystem = fsspec.filesystem("http", block_size=2 * 1024 * 1024)
    with filesystem.open(url, "rb") as handle:
        tiff = tifffile.TiffFile(handle)
        levels = tiff.series[0].levels
        mpp0 = base_mpp(tiff)
        full_height = levels[0].shape[0]
        chosen = levels[0]
        for level in levels:
            level_mpp = mpp0 * full_height / level.shape[0]
            if level_mpp <= TARGET_MPP:
                chosen = level
        level_mpp = mpp0 * full_height / chosen.shape[0]
        array = chosen.asarray()[..., :3]
    scale = level_mpp / TARGET_MPP
    image = Image.fromarray(array)
    new_size = (round(image.width * scale), round(image.height * scale))
    return image.resize(new_size, Image.LANCZOS), mpp0, level_mpp


def main():
    manifest = pd.read_csv(EXT / "manifest.csv")
    out_dir = EXT / "png"
    out_dir.mkdir(parents=True, exist_ok=True)
    log = []
    for row in tqdm(manifest.itertuples(), total=len(manifest), desc="slides"):
        png = out_dir / f"{row.scanner}__{Path(row.name).stem}.png"
        if png.exists():
            continue
        for attempt in range(4):
            try:
                image, mpp0, level_mpp = read_at_target(
                    signed_url(row.dataset, row.name)
                )
                image.save(png)
                log.append((row.name, row.scanner, mpp0, level_mpp))
                break
            except Exception as error:  # 網路斷線就等一下重試
                print(row.name, "attempt", attempt, error, file=sys.stderr)
                time.sleep(10)
    pd.DataFrame(log, columns=["name", "scanner", "base_mpp", "read_mpp"]).to_csv(
        EXT / "fetch_log.csv", mode="a", index=False,
        header=not (EXT / "fetch_log.csv").exists(),
    )


if __name__ == "__main__":
    main()
