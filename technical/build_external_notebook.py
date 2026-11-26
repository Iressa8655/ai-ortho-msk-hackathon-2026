"""產生 08_external_multilab_validation.ipynb。

目的：把 notebook 01 的 baseline（TCGA 60 人、LMS 對 DDLPS）原封不動拿去
看 Chai 2026 的多實驗室資料（同一塊組織，30 家 NHS 實驗室各自染色，
兩台掃描器）。問兩件事：外部的 LMS 會不會被叫對，以及換實驗室、
換掃描器時預測和特徵會飄多少。每個 code cell 前後各一個 markdown cell。
"""

import nbformat as nbf

nb = nbf.v4.new_notebook()
cells = []


def md(text):
    cells.append(nbf.v4.new_markdown_cell(text.strip()))


def code(text):
    cells.append(nbf.v4.new_code_cell(text.strip()))


md(r"""
# 08 · External check on a multi-lab, multi-scanner sarcoma set

**為什麼做這本（why）。**
Notebook 01 到 07 都只用 TCGA 的切片，訓練和測試來自同一批醫院的染色習慣。
評審一定會問：換一家醫院染色、換一台掃描器（scanner），模型還站得住嗎？
[Chai and colleagues 2026](https://doi.org/10.1002/2056-4538.70080) 公開了一個剛好回答這題的資料集：
同一塊組織切成連續切片（serial sections），寄給 30 家 NHS 實驗室各自做 H&E，
再用 Leica Aperio GT450、Hamamatsu NanoZoomer S360、3D-Histech 三台掃描器掃描
（[dataset page](https://bhchai.com/visualise_scan_stain_efffects/dataset.html)，Kaggle，CC BY 4.0）。

**我們用哪一部分，為什麼。**
資料集有 14 種腫瘤，每種只有**一個病例**。
跟 baseline 重疊的只有 leiomyosarcoma（LMS），沒有 dedifferentiated liposarcoma（DDLPS）。
所以這本**不能**算外部 AUC，能做的是下面這些。

| § | Question | Data |
|---|---|---|
| 4 | Is the external LMS called LMS | 1 LMS case, up to 29 slides on Aperio and 28 on Hamamatsu |
| 5 | How much does the prediction move across labs and scanners | same slides |
| 6 | What does it say about a liposarcoma it never saw | 1 myxoid liposarcoma case, same labs |
| 7 | Do features cluster by tissue or by lab | PCA of slide features |
| 8 | Does Macenko normalisation shrink the spread | LMS slides, normalised then re-scored |

3D-Histech（.mrxs 多檔格式）無法用 HTTP Range 讀單一層，先不做。
3 張超過 4 GB 的 Hamamatsu LMS 檔（h7、h12、h22）tifffile 讀不出檔頭，沒有納入。
每張切片只讀一層金字塔，縮到 4.0 µm/px，接近 TCGA 40x 切片最低層（下採樣 16 倍，約 4 µm/px），由 `fetch_external.py` 預先抓好。
""")

md(r"""
## 1 · Setup

**為什麼先做這步。** 跟 01 一樣固定種子、只用 CPU，評審重跑要得到同樣的數字。
""")
code(r"""
import random                     # Python 層亂數
import re                         # 從檔名拆出實驗室編號
from pathlib import Path          # 路徑

import numpy as np                # 陣列
import pandas as pd               # 表格
import torch                      # 只做推論
import torchvision                # ResNet50
import matplotlib.pyplot as plt   # 畫圖
from PIL import Image             # 讀 PNG
from tqdm.auto import tqdm        # 進度條
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

Image.MAX_IMAGE_PIXELS = None     # 外部切片約 5000 x 6000 px，關掉 PIL 的大圖警告

SEED = 42
random.seed(SEED)
np.random.seed(SEED)
torch.manual_seed(SEED)

HERE = Path.cwd()
DATA = HERE / "data"
EXT = DATA / "external"
FIG = HERE / "figures"
print("torch", torch.__version__)
""")
md(r"""
**輸出的意思。** 版本號。後面所有數字都從這個環境算出來。
""")

md(r"""
## 2 · The external slides

**為什麼要先看清單。** 檔名帶著診斷和染色實驗室編號（`_h10` = hospital 10），檔名前綴是掃描器。
先確認每組各有幾張，才知道後面比例的分母。
""")
code(r"""
pngs = sorted((EXT / "png").glob("*.png"))
rows = []
for path in pngs:
    scanner, stem = path.stem.split("__")          # 「掃描器__原檔名」
    match = re.match(r"(.+)_h(\d+)$", stem)       # 拆出診斷與實驗室編號
    rows.append({
        "scanner": scanner,
        "diagnosis": match.group(1) if match else stem,
        "lab": f"h{int(match.group(2)):02d}" if match else stem,
        "png": str(path),
    })
ext = pd.DataFrame(rows)
print(ext.groupby(["diagnosis", "scanner"]).size())
""")
md(r"""
**輸出的意思。** 每格是一組切片數。
同一個診斷的所有切片來自**同一個病人的同一塊組織**，只差在哪家實驗室染、哪台機器掃。
所以組內的任何差異都是染色或掃描造成的，不是生物差異。
""")

md(r"""
**為什麼先看圖。** 先用眼睛看染色差多少，後面的數字纔有感覺。
""")
code(r"""
fig, axes = plt.subplots(2, 4, figsize=(12, 6))
lms_aperio = ext[(ext.diagnosis == "leiomyosarcoma") & (ext.scanner == "aperio")]
for ax, (_, row) in zip(axes.flat, lms_aperio.head(8).iterrows()):
    image = Image.open(row.png)
    image.thumbnail((400, 400))                    # 只為了畫圖縮小
    ax.imshow(image)
    ax.set_title(f"LMS, lab {row.lab}")
    ax.axis("off")
fig.suptitle("Same LMS tissue block, stained in different NHS labs (Aperio)")
fig.tight_layout()
fig.savefig(FIG / "fig17_external_lab_examples.png", dpi=120)
plt.show()
""")
md(r"""
**輸出的意思。** Figure 17。同一塊組織，顏色深淺、偏紫偏粉都不一樣，這就是模型要扛的變異。
""")

md(r"""
## 3 · Features with the same frozen ResNet50

**為什麼一模一樣。** 要測的是 baseline 本身，所以 tile 大小、組織門檻、ResNet50 權重、平均方式全部照抄 notebook 01，只換輸入圖片。
特徵存檔，重跑不必重算。
""")
code(r"""
TILE = 224                        # 跟 01 一樣
MIN_TISSUE = 0.40                 # 跟 01 一樣

weights = torchvision.models.ResNet50_Weights.IMAGENET1K_V2
backbone = torchvision.models.resnet50(weights=weights)
backbone.fc = torch.nn.Identity()                  # 留 2048 維特徵
backbone = backbone.eval()
preprocess = weights.transforms()


def tissue_coords(arr):
    # 所有至少四成是組織的 224 px 格子左上角，規則同 01 的 tile_overview
    h, w, _ = arr.shape
    grey = arr.mean(axis=2)
    return [(y, x) for y in range(0, h - TILE + 1, TILE)
            for x in range(0, w - TILE + 1, TILE)
            if (grey[y:y + TILE, x:x + TILE] < 220).mean() >= MIN_TISSUE]


@torch.no_grad()
def features_at(arr, coords, batch=64):
    # 指定格子過 ResNet50 再平均，得到一張切片一個向量
    feats = []
    for start in range(0, len(coords), batch):
        tensors = torch.stack([
            preprocess(Image.fromarray(arr[y:y + TILE, x:x + TILE]))
            for y, x in coords[start:start + batch]
        ])
        feats.append(backbone(tensors))
    return torch.cat(feats).mean(dim=0).numpy()


feat_path = EXT / "external_features.npz"
if feat_path.exists():
    cache = np.load(feat_path, allow_pickle=True)
    assert list(cache["png"]) == list(ext["png"])  # 快取要對得上這份清單
    X_ext, n_tiles = cache["X"], cache["n_tiles"]
else:
    out, counts = [], []
    for png in tqdm(ext["png"], desc="ResNet50 external"):
        arr = np.asarray(Image.open(png).convert("RGB"))
        coords = tissue_coords(arr)
        counts.append(len(coords))
        if len(coords) < 3:                        # 01 的規則：少於 3 個組織 tile 就丟
            out.append(np.full(2048, np.nan))
            continue
        out.append(features_at(arr, coords))
    X_ext, n_tiles = np.stack(out), np.array(counts)
    np.savez(feat_path, X=X_ext, n_tiles=n_tiles, png=np.array(ext["png"]))
ext["n_tiles"] = n_tiles
dropped = ext[ext["n_tiles"] < 3]
print("dropped for < 3 tissue tiles (same rule as notebook 01):")
print(dropped[["scanner", "diagnosis", "lab", "n_tiles"]].to_string())
keep = (ext["n_tiles"] >= 3).to_numpy()
ext = ext[keep].reset_index(drop=True)
X_ext = X_ext[keep]
print("external features", X_ext.shape)
print(ext.groupby(["diagnosis", "scanner"])["n_tiles"].describe()[["min", "mean", "max"]])
""")
md(r"""
**輸出的意思。** 每張切片一個 2048 維向量，以及每組的 tile 數。
少於 3 個組織 tile 的切片照 notebook 01 的規則丟掉並列出來。
Myxoid liposarcoma 的黏液基質很淡，灰階常高於 220，所以它的 tile 特別少，這本身就是低解析度組織遮罩的限制。
同一塊組織各實驗室切到的面積應該差不多，tile 數差很多代表切片大小或掃描範圍不同。
""")

md(r"""
## 4 · Train the baseline once on all 60 TCGA patients, then score the external LMS

**為什麼這樣做。** 外部驗證（external validation）就是模型只看訓練資料，測試資料一張都不能參與調整。
所以用 01 的同一條 pipeline（StandardScaler + logistic regression, C = 0.1），在全部 60 個 TCGA 病人上訓練一次，然後凍結，直接打分。
閾值用 0.5，跟 01 的混淆矩陣一樣。
P(DDLPS) < 0.5 就是叫成 LMS，也就是叫對。
""")
code(r"""
cohort = pd.read_csv(DATA / "cohort.csv")
cache = np.load(DATA / "slide_features.npz", allow_pickle=True)
cases = list(cache["cases"])
cohort = cohort[cohort["case"].isin(cases)].reset_index(drop=True)
X_tcga = np.stack([cache["X"][cases.index(c)] for c in cohort["case"]])
y_tcga = (cohort["label"] == "DDLPS").astype(int).to_numpy()   # DDLPS = 1

model = make_pipeline(
    StandardScaler(),
    LogisticRegression(C=0.1, max_iter=2000, random_state=SEED),
)
model.fit(X_tcga, y_tcga)                          # 只用 TCGA 訓練
ext["p_ddlps"] = model.predict_proba(X_ext)[:, 1]  # 外部切片打分，不再調整

lms = ext[ext.diagnosis == "leiomyosarcoma"].copy()
summary = lms.groupby("scanner")["p_ddlps"].agg(
    n="size",
    called_lms=lambda p: int((p < 0.5).sum()),
    mean="mean", sd="std", min="min", max="max",
)
summary["pct_called_lms"] = 100 * summary["called_lms"] / summary["n"]
print("TCGA training patients:", len(y_tcga), " DDLPS:", y_tcga.sum())
print(summary.to_string())
print("all LMS slides called LMS:", int((lms.p_ddlps < 0.5).sum()), "of", len(lms))
""")
md(r"""
**輸出的意思。** 每台掃描器一列。
`called_lms` 是幾張被叫對（叫成 LMS），`pct_called_lms` 是比例。
注意分母是**同一個病人**的很多張切片，不是很多個病人。
所以這是「同一個病例換染色換機器，答案穩不穩」，不是準確率（accuracy）的估計。

**這次跑出來的結果。** 56 張外部 LMS 切片，0 張被叫成 LMS；Aperio 平均 P(DDLPS) 0.96，Hamamatsu 0.87。
也就是說 baseline 在這個外部病例上**穩定地答錯**。
這是真正的外部失敗（external failure），不是雜訊：模型一張都沒有叫對。
""")

md(r"""
## 4b · Is it the image scale

**為什麼加這步。** 如果 §4 的外部 LMS 大多被叫成 DDLPS，第一個要排除的是比例尺（scale）不對。
TCGA 的切片有 40x 也有 20x，最低層分別約 4 和 8 µm/px，而外部切片統一縮到 4 µm/px。
所以把外部圖再縮一半（約 8 µm/px）重抽特徵打分。
如果結果大翻轉，問題在比例尺；如果差不多，問題在染色、掃描或病例本身。
""")
code(r"""
half_path = EXT / "external_features_8um_lms.npz"
lms_rows = ext.index[ext.diagnosis == "leiomyosarcoma"]
if half_path.exists():
    X_half = np.load(half_path)["X"]
else:
    half = []
    for i in tqdm(lms_rows, desc="8 um/px + ResNet50"):
        image = Image.open(ext.png[i]).convert("RGB")
        image = image.resize((image.width // 2, image.height // 2), Image.LANCZOS)
        arr = np.asarray(image)
        half.append(features_at(arr, tissue_coords(arr)))
    X_half = np.stack(half)
    np.savez(half_path, X=X_half)
p_half = model.predict_proba(X_half)[:, 1]
print("LMS slides at 8 um/px called LMS:", int((p_half < 0.5).sum()), "of", len(p_half))
print("mean P(DDLPS) at 8 um/px:", p_half.mean(), " at 4 um/px:", lms.p_ddlps.mean())

# 參考：TCGA 自己的 LMS 在 01 的同一模型下（訓練集內，所以偏樂觀）
p_train = model.predict_proba(X_tcga)[:, 1]
print("TCGA LMS in-sample mean P(DDLPS):", p_train[y_tcga == 0].mean())
""")
md(r"""
**輸出的意思。** 比較兩種比例尺下叫對的張數和平均機率。
TCGA 那一行是訓練集內的分數，只當參考，不能拿來當表現。

**這次跑出來的結果。** 縮到 8 µm/px 後仍是 0 of 56 叫對，平均 P(DDLPS) 從 0.91 變 0.96。
比例尺不是原因。
剩下的解釋是 domain shift（TCGA 美國醫院的切片與 RNOH/NHS 的切片之間的差異：組織處理、切片範圍、掃描器），或者這一個 LMS 病例本身長得不典型。
只有一個病例，兩者分不開。
""")

md(r"""
## 5 · How much does the prediction move across labs and scanners

**為什麼看這個。** 組織一樣，理想模型會給每張切片同一個機率。
機率的全距（range）和標準差（SD）就是染色加掃描能推動模型的幅度。
再用同一家實驗室的同一張玻片在兩台掃描器上的配對差，單獨量出掃描器效應。
""")
code(r"""
pivot = lms.pivot_table(index="lab", columns="scanner", values="p_ddlps")
paired = pivot.dropna()                            # 兩台都有掃的實驗室
scanner_diff = paired["hamamatsu"] - paired["aperio"]
print("labs scanned on both:", len(paired))
print("mean Hamamatsu minus Aperio:", scanner_diff.mean())
print("mean absolute difference:", scanner_diff.abs().mean())
print("max absolute difference:", scanner_diff.abs().max())
flip = ((paired["hamamatsu"] >= 0.5) != (paired["aperio"] >= 0.5)).sum()
print("labs whose call flips between scanners:", int(flip))

fig, ax = plt.subplots(figsize=(10, 4))
order = pivot.mean(axis=1).sort_values().index
for scanner, marker in [("aperio", "o"), ("hamamatsu", "s")]:
    ax.scatter(range(len(order)), pivot.loc[order, scanner], marker=marker,
               label=scanner.capitalize())
ax.axhline(0.5, color="grey", linestyle="--", linewidth=1)
ax.set_xticks(range(len(order)))
ax.set_xticklabels(order, rotation=90)
ax.set_ylim(0, 1)
ax.set_xlabel("Staining laboratory")
ax.set_ylabel("Predicted P(DDLPS)")
ax.set_title("One LMS tissue block, re-stained in each lab: baseline output")
ax.legend()
fig.tight_layout()
fig.savefig(FIG / "fig18_external_lms_by_lab.png", dpi=120)
plt.show()
""")
md(r"""
**輸出的意思。** Figure 18。每個點是一張切片，橫軸是實驗室，虛線是 0.5。
點都在虛線下方且擠在一起，代表模型穩；散得越開，代表染色和掃描在推它。
配對差的平均值告訴我們掃描器有沒有一致地把機率往某一邊推。

**這次跑出來的結果。** 27 家實驗室兩台都有掃：Hamamatsu 平均比 Aperio 低 0.09，最大差 0.23，但沒有一家的判斷因換掃描器而翻轉。
掃描器會推機率，推的幅度不小，只是這個病例離 0.5 太遠，所以沒翻。
""")

md(r"""
## 6 · A liposarcoma the model never saw

**為什麼放這個例子（why）。** Myxoid liposarcoma（MLS）不是 baseline 的類別，所以沒有「對」的答案。
放它是為了看模型會不會把不在訓練範圍內的脂肪肉瘤硬塞進 DDLPS 或 LMS。
這提醒我們 production 需要一個「不認識」的出口（out-of-distribution flag）。
""")
code(r"""
mls = ext[ext.diagnosis == "myxoid_liposarcoma"]
print(mls.groupby("scanner")["p_ddlps"].agg(
    n="size",
    called_ddlps=lambda p: int((p >= 0.5).sum()),
    mean="mean", sd="std", min="min", max="max",
).to_string())
""")
md(r"""
**輸出的意思。** `called_ddlps` 是幾張被叫成 DDLPS。
這不是對錯，是模型面對沒見過的類別時的行為。

**這次跑出來的結果。** 57 張 MLS 全部叫成 DDLPS，平均 P(DDLPS) 約 0.98 到 0.99。
加上 §4，baseline 把兩種不同的外部腫瘤都叫成 DDLPS，代表外部資料整體被推到 DDLPS 那一側，模型分辨不出它們。
""")

md(r"""
## 7 · Do features cluster by tissue or by lab

**為什麼看特徵，不只看機率。** 機率只是特徵投影到一條線上的結果。
如果同一個腫瘤不同實驗室的切片在特徵空間裡擠在一起，而兩種腫瘤分得開，代表 ResNet50 主要在看組織；反過來就是在看顏色。
我們用 PCA 畫前兩個主成分，再算一個簡單比值：同腫瘤跨實驗室的平均距離除以兩種腫瘤之間的平均距離。
比值越小越好。
""")
code(r"""
scaled = StandardScaler().fit(X_tcga).transform(X_ext)     # 用 TCGA 的尺度
coords_pca = PCA(n_components=2, random_state=SEED).fit_transform(scaled)


def mean_distance(a, b):
    # 兩組向量之間所有配對的平均歐氏距離（同組時含自己對自己的 0）
    diff = a[:, None, :] - b[None, :, :]
    return np.sqrt((diff ** 2).sum(axis=2)).mean()


is_lms = (ext.diagnosis == "leiomyosarcoma").to_numpy()
within_lms = mean_distance(scaled[is_lms], scaled[is_lms])
within_mls = mean_distance(scaled[~is_lms], scaled[~is_lms])
between = mean_distance(scaled[is_lms], scaled[~is_lms])
print("mean distance within LMS (across labs/scanners):", within_lms)
print("mean distance within MLS (across labs/scanners):", within_mls)
print("mean distance between LMS and MLS:", between)
print("ratio within/between, LMS:", within_lms / between,
      " MLS:", within_mls / between)

fig, ax = plt.subplots(figsize=(6, 5))
styles = {("leiomyosarcoma", "aperio"): ("tab:blue", "o"),
          ("leiomyosarcoma", "hamamatsu"): ("tab:blue", "s"),
          ("myxoid_liposarcoma", "aperio"): ("tab:orange", "o"),
          ("myxoid_liposarcoma", "hamamatsu"): ("tab:orange", "s")}
for (diagnosis, scanner), (colour, marker) in styles.items():
    pick = ((ext.diagnosis == diagnosis) & (ext.scanner == scanner)).to_numpy()
    ax.scatter(coords_pca[pick, 0], coords_pca[pick, 1], c=colour, marker=marker,
               alpha=0.7, label=f"{diagnosis.replace('_', ' ')}, {scanner}")
ax.set_xlabel("PC1")
ax.set_ylabel("PC2")
ax.set_title("Slide features: tumour vs lab and scanner")
ax.legend(fontsize=8)
fig.tight_layout()
fig.savefig(FIG / "fig19_external_feature_pca.png", dpi=120)
plt.show()
""")
md(r"""
**輸出的意思。** Figure 19。顏色是腫瘤，形狀是掃描器。
兩種顏色各成一團、形狀混在團裡，代表組織訊號大於染色和掃描訊號。
同色的兩種形狀各自分開，代表掃描器本身在特徵上留下指紋。

**這次跑出來的結果。** LMS 跨實驗室與掃描器的平均距離是 LMS 對 MLS 距離的 0.24 倍，所以 LMS 的特徵很緊、跟 MLS 分得開。
MLS 的比值是 0.89，幾乎跟兩腫瘤之間一樣散，因為它的黏液組織很淡，各實驗室留下的 tile 數從 3 到 316 都有。
特徵本身看得出組織差異；錯在 TCGA 學到的那條分界線放不到外部資料上。
""")

md(r"""
## 8 · Does Macenko normalisation shrink the spread

**為什麼做。** Notebook 06 用過 Macenko 標準化（[Macenko and colleagues 2009](https://doi.org/10.1109/ISBI.2009.5193250)）。
這裡是它最該發揮的地方，因為組織完全一樣，只有染色不同。
外部切片約 3000 萬像素，所以染色向量用 20 萬個隨機像素估計，再分塊轉換，避免記憶體爆掉；數學跟 06 一樣。
組織格子在原圖上決定，標準化後沿用同一組，也跟 06 一致。
""")
code(r"""
HE_REF = np.array([[0.5626, 0.2159], [0.7201, 0.8012], [0.4062, 0.5581]])
MAXC_REF = np.array([1.9705, 1.0308])
IO, BETA, ALPHA = 240, 0.15, 1
CHUNK = 2_000_000
rng = np.random.default_rng(SEED)


def macenko_normalise(arr):
    # 1 光密度；2 子樣本取主成分平面；3 角度分位數找 H、E 向量；4 分塊投影到參考向量
    flat = arr.reshape(-1, 3)
    pick = rng.choice(len(flat), size=min(200_000, len(flat)), replace=False)
    od = -np.log((flat[pick].astype(float) + 1) / IO)
    od_hat = od[(od > BETA).all(axis=1)]
    if len(od_hat) < 100:
        return arr
    _, eigvecs = np.linalg.eigh(np.cov(od_hat.T))
    plane = eigvecs[:, 1:3]
    t_hat = od_hat @ plane
    phi = np.arctan2(t_hat[:, 1], t_hat[:, 0])
    lo, hi = np.percentile(phi, ALPHA), np.percentile(phi, 100 - ALPHA)
    v_min = plane @ np.array([np.cos(lo), np.sin(lo)])
    v_max = plane @ np.array([np.cos(hi), np.sin(hi)])
    if v_min[0] > v_max[0]:
        he = np.array([v_min, v_max]).T
    else:
        he = np.array([v_max, v_min]).T
    conc = np.linalg.lstsq(he, od.T, rcond=None)[0]      # 子樣本的染色濃度
    max_c = np.percentile(conc, 99, axis=1) + 1e-6
    pinv = np.linalg.pinv(he)
    out = np.empty_like(flat)
    for start in range(0, len(flat), CHUNK):             # 分塊，省記憶體
        block = -np.log((flat[start:start + CHUNK].astype(float) + 1) / IO)
        c = (pinv @ block.T) * (MAXC_REF / max_c)[:, None]
        out[start:start + CHUNK] = np.clip(IO * np.exp(-HE_REF @ c), 0, 255).T
    return out.reshape(arr.shape)


mac_path = EXT / "external_features_macenko_lms.npz"
lms_idx = np.where(is_lms)[0]
if mac_path.exists():
    X_mac = np.load(mac_path)["X"]
else:
    mac = []
    for i in tqdm(lms_idx, desc="Macenko + ResNet50"):
        arr = np.asarray(Image.open(ext.png[i]).convert("RGB"))
        mac.append(features_at(macenko_normalise(arr), tissue_coords(arr)))
    X_mac = np.stack(mac)
    np.savez(mac_path, X=X_mac)

# 公平的比較：用 notebook 06 快取的 Macenko TCGA tile 特徵重新訓練同一條 pipeline
X_tcga_mac = np.stack([
    np.load(DATA / "tile_features" / f"{c}_macenko_resnet.npy").mean(axis=0)
    for c in cohort["case"]
])
model_mac = make_pipeline(
    StandardScaler(),
    LogisticRegression(C=0.1, max_iter=2000, random_state=SEED),
)
model_mac.fit(X_tcga_mac, y_tcga)

lms["p_macenko"] = model_mac.predict_proba(X_mac)[:, 1]
compare = lms.groupby("scanner").agg(
    n=("p_ddlps", "size"),
    sd_raw=("p_ddlps", "std"),
    sd_macenko=("p_macenko", "std"),
    called_lms_raw=("p_ddlps", lambda p: int((p < 0.5).sum())),
    called_lms_macenko=("p_macenko", lambda p: int((p < 0.5).sum())),
)
print(compare.to_string())
print("overall SD raw:", lms.p_ddlps.std(), " Macenko:", lms.p_macenko.std())
print("all LMS called LMS, Macenko:", int((lms.p_macenko < 0.5).sum()), "of", len(lms))
""")
md(r"""
**輸出的意思。** 同一批 LMS 切片，標準化前後的機率標準差和叫對張數。
標準化這一臂兩邊都標準化：TCGA 訓練特徵用 notebook 06 的 Macenko 快取，外部切片也標準化，所以比較是公平的。
標準差變小代表標準化真的吸收了實驗室之間的染色差。

**這次跑出來的結果。** 標準化後叫對 5 of 56（Aperio 4、Hamamatsu 1），原本 0 of 56。
但跨實驗室的標準差從 0.09 變大到 0.21：機率被拉近 0.5，各實驗室之間反而更散。
在這個資料上，Macenko 沒有讓模型更穩，只是讓它更不確定。
""")

md(r"""
**為什麼畫箱型圖。** 一眼看出標準化前後的散布和是否跨過 0.5。
""")
code(r"""
fig, ax = plt.subplots(figsize=(6, 4))
groups = [lms.loc[lms.scanner == s, col]
          for s in ["aperio", "hamamatsu"] for col in ["p_ddlps", "p_macenko"]]
ax.boxplot(groups)
ax.set_xticks([1, 2, 3, 4])
ax.set_xticklabels(["Aperio\nraw", "Aperio\nMacenko",
                    "Hamamatsu\nraw", "Hamamatsu\nMacenko"])
ax.axhline(0.5, color="grey", linestyle="--", linewidth=1)
ax.set_ylim(0, 1)
ax.set_ylabel("Predicted P(DDLPS) on LMS slides")
ax.set_title("Stain normalisation and cross-lab spread")
fig.tight_layout()
fig.savefig(FIG / "fig20_external_macenko.png", dpi=120)
plt.show()
""")
md(r"""
**輸出的意思。** Figure 20。箱子越扁，跨實驗室越穩；箱子整個在虛線下，代表都叫成 LMS。
""")

md(r"""
## 9 · Limits

- **One patient per tumour.** 29 到 31 張切片都來自同一塊 LMS 組織，所以這是穩定度（robustness）的測試，不是準確率。外部 AUC 需要多個病人且兩類都有，這個資料集沒有 DDLPS。
- **Main finding is a failure.** 凍結的 baseline 在外部 LMS 上 0 of 56 叫對；只有一個病例，無法區分 domain shift 跟病例不典型。下一步是拿多病例、兩類都有的外部資料（例如 RNOH 的回顧性切片）重訓與驗證。
- **Low resolution.** 跟 baseline 一樣只看約 4 µm/px 的縮圖，細胞核細節看不到。
- **Two of three scanners.** 3D-Histech 的 .mrxs 格式沒讀。
- **No tuning on external data.** 兩個模型都只用 TCGA 訓練；外部切片完全沒參與調整。
- **Macenko subsample.** 外部切片的染色向量用 20 萬像素子樣本估計，TCGA 那邊用整張圖（notebook 06），方法相同但估計方式略有不同。
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3",
                                "language": "python"}
nbf.write(nb, "08_external_multilab_validation.ipynb")
print("wrote 08_external_multilab_validation.ipynb with", len(cells), "cells")
