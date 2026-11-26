"""產生 09_finetune_multilab.ipynb。

目的：notebook 08 證明凍結的 baseline 在外部 LMS 上 0 of 56。這本把外部
切片的一部分實驗室加進訓練，留下其他實驗室測試（leave-lab-out），看
(1) 被留下的實驗室能不能叫對，(2) TCGA 的表現會不會被弄壞，(3) 不用標籤
的特徵平均對齊（domain adaptation）有沒有用，(4) 沒見過的腫瘤能不能被
OOD flag 抓到。全部用 notebook 08 快取的特徵，不重新抽。
"""

import nbformat as nbf

nb = nbf.v4.new_notebook()
cells = []


def md(text):
    cells.append(nbf.v4.new_markdown_cell(text.strip()))


def code(text):
    cells.append(nbf.v4.new_code_cell(text.strip()))


md(r"""
# 09 · Fine-tuning on multi-lab data (V2.1)

**為什麼做這本（why）。**
Notebook 08 的凍結 baseline 在 Chai 2026 多實驗室資料的 LMS 上 0 of 56 叫對。
下一個自然的問題是：如果讓模型看過一部分 NHS 實驗室的切片，沒看過的實驗室會不會變好？

**最重要的限制，先講。**
外部的 LMS **全部來自同一個病人**（同一塊組織的連續切片），MLS 也是。
所以這裡「留下來的實驗室」變好，量到的是**對染色和掃描器的穩健性（robustness to lab and scanner）**，
**不是**對新病人的泛化（generalisation to new patients）。
模型很可能只是記住了這一個病人的樣子，這本無法排除。

| § | Question | Method |
|---|---|---|
| 3 | Before: frozen TCGA model | same as notebook 08, per held-out lab split |
| 4 | Fine-tune with external LMS from training labs | grouped by lab, 5 folds × 4 shuffles = 20 splits |
| 5 | Does TCGA performance survive | TCGA 5-fold out-of-fold AUC with the external slides added to every training fold |
| 6 | Unlabelled domain adaptation | shift external features so their mean matches TCGA |
| 7 | Out-of-distribution flag | distance to the training set, threshold from the training data |
""")

md(r"""
## 1 · Setup

**為什麼先做這步。** 固定種子，所有結果可重跑。
""")
code(r"""
import random                     # Python 層亂數
from pathlib import Path          # 路徑

import numpy as np                # 陣列
import pandas as pd               # 表格
import matplotlib.pyplot as plt   # 畫圖
from tqdm.auto import tqdm        # 進度條
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedKFold
from sklearn.neighbors import NearestNeighbors
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

HERE = Path.cwd()
DATA = HERE / "data"
EXT = DATA / "external"
FIG = HERE / "figures"
""")
md(r"""
**輸出的意思。** 沒有輸出，只是載入工具和固定種子。
""")

md(r"""
## 2 · Load the cached features

**為什麼用快取。** 特徵在 notebook 01（TCGA）和 08（外部）已經抽好，這本只換訓練方式，所以不必再跑 ResNet50。
外部切片沿用 08 的排除規則：少於 3 個組織 tile 的丟掉。
""")
code(r"""
# TCGA：60 人，DDLPS = 1，LMS = 0
cohort = pd.read_csv(DATA / "cohort.csv")
cache = np.load(DATA / "slide_features.npz", allow_pickle=True)
cases = list(cache["cases"])
cohort = cohort[cohort["case"].isin(cases)].reset_index(drop=True)
X_tcga = np.stack([cache["X"][cases.index(c)] for c in cohort["case"]])
y_tcga = (cohort["label"] == "DDLPS").astype(int).to_numpy()

# 外部：從檔名拆出掃描器、診斷、實驗室
ext_cache = np.load(EXT / "external_features.npz", allow_pickle=True)
rows = []
for png in ext_cache["png"]:
    scanner, stem = Path(str(png)).stem.split("__")
    diagnosis, lab = stem.rsplit("_h", 1)
    rows.append({"scanner": scanner, "diagnosis": diagnosis,
                 "lab": f"h{int(lab):02d}"})
ext = pd.DataFrame(rows)
keep = ext_cache["n_tiles"] >= 3                   # 08 的排除規則
ext = ext[keep].reset_index(drop=True)
X_ext = ext_cache["X"][keep]
is_lms = (ext["diagnosis"] == "leiomyosarcoma").to_numpy()
print("TCGA", X_tcga.shape, " external", X_ext.shape)
print(ext.groupby(["diagnosis", "scanner"]).size().to_string())
print("distinct labs:", ext["lab"].nunique())
""")
md(r"""
**輸出的意思。** 和 notebook 08 一樣的 113 張外部切片（56 LMS、57 MLS）。
實驗室編號是之後分組的單位：同一家實驗室的兩台掃描器切片永遠一起進訓練或一起進測試，避免同一張玻片兩邊都出現。
""")

md(r"""
## 3 · The splits, and the frozen model as the "before"

**為什麼用 GroupKFold by lab。** 如果同一家實驗室的切片同時出現在訓練和測試，模型可以靠記住那家的染色作弊。
所以把實驗室分成 5 組，每次留 1 組（約 1/5 的實驗室）測試，其餘 4/5 可以拿來訓練；再把實驗室洗牌 4 次，共 20 個 split，報平均 ± SD。
「之前」就是只用 TCGA 訓練、在每個 split 的留出實驗室上打分。
""")
code(r"""
labs = ext["lab"].to_numpy()
unique_labs = np.array(sorted(set(labs)))
splits = []
for repeat in range(4):
    # 每次把實驗室編號洗牌再分 5 組，讓不同 repeat 的分組不同
    rng = np.random.default_rng(SEED + repeat)
    shuffled = dict(zip(unique_labs, rng.permutation(len(unique_labs))))
    groups = np.array([shuffled[lab] for lab in labs])
    for train_idx, test_idx in GroupKFold(n_splits=5).split(X_ext, groups=groups):
        assert not set(labs[train_idx]) & set(labs[test_idx])  # 沒有實驗室重疊
        splits.append((train_idx, test_idx))
print("splits:", len(splits))


def new_model():
    # 跟 notebook 01 完全一樣的 head
    return make_pipeline(
        StandardScaler(),
        LogisticRegression(C=0.1, max_iter=2000, random_state=SEED),
    )


frozen = new_model().fit(X_tcga, y_tcga)
before = []
for train_idx, test_idx in splits:
    test_lms = test_idx[is_lms[test_idx]]
    p = frozen.predict_proba(X_ext[test_lms])[:, 1]
    before.append((p < 0.5).mean())                  # 留出實驗室 LMS 叫對的比例
before = np.array(before)
print("before, held-out LMS correct rate: mean", before.mean(), "SD", before.std())
""")
md(r"""
**輸出的意思。** 20 個 split，每個留出實驗室之間沒有重疊（`assert` 通過）。
凍結模型在留出實驗室上的叫對率就是「之前」的基準，應該和 notebook 08 一致，接近 0。
""")

md(r"""
## 4 · Fine-tune: add the training labs' LMS slides

**為什麼這樣做。** 這裡的 fine-tune 指的是重新訓練 head（logistic regression）：
ResNet50 仍然凍結，因為特徵是快取的，在 CPU 上重新訓練整個網路也不切實際。
外部只有 LMS 有標籤（MLS 不是兩類之一，不進這一步）。

兩種權重，因為這是關鍵的誠實問題：
- **unweighted**：每張外部切片算一個樣本。約 37 張同一病人的切片會壓過 30 個 TCGA LMS 病人。
- **one-patient weight**：所有外部訓練切片加起來只算 1 個病人的權重，因為它們真的就是 1 個病人。
""")
code(r"""
def fit_with_external(train_ext_idx, weighting, X_base=X_tcga, y_base=y_tcga):
    # TCGA 加上訓練實驗室的外部 LMS（標成 LMS = 0）
    ext_lms = train_ext_idx[is_lms[train_ext_idx]]
    X = np.vstack([X_base, X_ext[ext_lms]])
    y = np.concatenate([y_base, np.zeros(len(ext_lms), dtype=int)])
    w_ext = 1.0 if weighting == "unweighted" else 1.0 / len(ext_lms)
    weights = np.concatenate([np.ones(len(y_base)), np.full(len(ext_lms), w_ext)])
    model = new_model()
    model.fit(X, y, logisticregression__sample_weight=weights)
    return model


after = {"unweighted": [], "one-patient weight": []}
held_mls_ddlps = {"unweighted": [], "one-patient weight": []}
for train_idx, test_idx in tqdm(splits, desc="fine-tune splits"):
    test_lms = test_idx[is_lms[test_idx]]
    test_mls = test_idx[~is_lms[test_idx]]
    for weighting in after:
        model = fit_with_external(train_idx, weighting)
        after[weighting].append((model.predict_proba(X_ext[test_lms])[:, 1] < 0.5).mean())
        held_mls_ddlps[weighting].append(
            (model.predict_proba(X_ext[test_mls])[:, 1] >= 0.5).mean())
for weighting, values in after.items():
    values = np.array(values)
    print(f"{weighting}: held-out LMS correct rate mean {values.mean():.3f}"
          f" SD {values.std():.3f}; held-out MLS called DDLPS"
          f" {np.mean(held_mls_ddlps[weighting]):.3f}")
""")
md(r"""
**輸出的意思。** 每種權重在 20 個 split 上的平均叫對率和 SD，加上留出實驗室的 MLS 有多少被叫成 DDLPS。
提醒：留出的實驗室沒看過，但**病人**看過（訓練實驗室的切片來自同一塊組織），所以叫對率上升代表對染色和掃描器的穩健性，不是對新病人的泛化。
""")

md(r"""
## 5 · Does TCGA performance survive

**為什麼要查。** 加進大量同一病人的外部 LMS，可能把分界線拉歪，讓 TCGA 的 DDLPS 也被叫成 LMS。
所以重做 notebook 01 的 5-fold 交叉驗證（同一個種子），每個訓練 fold 都加上這個 split 的外部 LMS，量 TCGA out-of-fold AUC 和閾值 0.5 下的 DDLPS 敏感度。
""")
code(r"""
cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)


def tcga_oof(train_ext_idx=None, weighting=None):
    # TCGA out-of-fold 機率；train_ext_idx 為 None 時就是原本的 baseline
    oof = np.zeros(len(y_tcga))
    for tr, te in cv.split(X_tcga, y_tcga):
        if train_ext_idx is None:
            model = new_model().fit(X_tcga[tr], y_tcga[tr])
        else:
            model = fit_with_external(train_ext_idx, weighting,
                                      X_tcga[tr], y_tcga[tr])
        oof[te] = model.predict_proba(X_tcga[te])[:, 1]
    return oof


base_oof = tcga_oof()
print("TCGA OOF AUC before:", roc_auc_score(y_tcga, base_oof),
      " DDLPS sensitivity at 0.5:", (base_oof[y_tcga == 1] >= 0.5).mean())
tcga_after = {"unweighted": [], "one-patient weight": []}
tcga_sens = {"unweighted": [], "one-patient weight": []}
for train_idx, _ in tqdm(splits, desc="TCGA CV per split"):
    for weighting in tcga_after:
        oof = tcga_oof(train_idx, weighting)
        tcga_after[weighting].append(roc_auc_score(y_tcga, oof))
        tcga_sens[weighting].append((oof[y_tcga == 1] >= 0.5).mean())
for weighting in tcga_after:
    auc = np.array(tcga_after[weighting])
    sens = np.array(tcga_sens[weighting])
    print(f"{weighting}: TCGA OOF AUC mean {auc.mean():.3f} SD {auc.std():.3f};"
          f" DDLPS sensitivity mean {sens.mean():.3f} SD {sens.std():.3f}")
""")
md(r"""
**輸出的意思。** 「before」那行應該重現 notebook 01 的 AUC 0.822。
AUC 衡量排序，不受閾值影響；DDLPS 敏感度看的是閾值 0.5 下 DDLPS 還會不會被叫對。
如果 AUC 持平但敏感度掉，代表外部 LMS 把整體往 LMS 那邊推了。
""")

md(r"""
## 6 · Unlabelled domain adaptation: feature-mean alignment

**為什麼試這個。** 它不需要外部標籤，只用訓練實驗室的外部切片（LMS 和 MLS 都用，不看診斷）算一個平均，
把所有外部特徵平移，讓外部平均等於 TCGA 平均，再用凍結的 TCGA 模型打分。
TCGA 模型本身不變，所以 TCGA 的 AUC 跟 before 完全一樣。
缺點要講清楚：外部沒有 DDLPS，平移會把外部的平均硬塞到 TCGA「一半 LMS 一半 DDLPS」的中心。
""")
code(r"""
tcga_mean = X_tcga.mean(axis=0)
aligned = []
aligned_mls = []
for train_idx, test_idx in splits:
    shift = tcga_mean - X_ext[train_idx].mean(axis=0)  # 只用訓練實驗室，不看標籤
    test_lms = test_idx[is_lms[test_idx]]
    test_mls = test_idx[~is_lms[test_idx]]
    p_lms = frozen.predict_proba(X_ext[test_lms] + shift)[:, 1]
    p_mls = frozen.predict_proba(X_ext[test_mls] + shift)[:, 1]
    aligned.append((p_lms < 0.5).mean())
    aligned_mls.append((p_mls >= 0.5).mean())
aligned = np.array(aligned)
print("mean alignment: held-out LMS correct rate mean", aligned.mean(),
      "SD", aligned.std(), "; held-out MLS called DDLPS", np.mean(aligned_mls))
""")
md(r"""
**輸出的意思。** 對齊之後留出實驗室的 LMS 叫對率。
因為平移是把 LMS 和 MLS 混在一起算的，LMS 和 MLS 的結果要一起看，才知道它是真的分開了兩種腫瘤，還是只是把所有外部切片推向同一邊。
""")

md(r"""
## 7 · An out-of-distribution flag

**為什麼需要。** Notebook 08 裡沒見過的 MLS 全部被叫成 DDLPS，機率接近 0.99。
外部沒有 DDLPS 可以當第三類，所以不訓練「other」類（那只會學到「外部」本身），改做一個不需要 OOD 樣本的旗子：
在標準化的特徵空間裡，量每張切片到訓練集最近 5 個鄰居的平均距離；
閾值是訓練集自己（leave-one-out）距離的第 95 百分位。
超過閾值就舉旗「不認識，交給病理醫師」。
理想上留出的 MLS 被舉旗，留出的 LMS 不被舉旗。
""")
code(r"""
K = 5
flag_mls, flag_lms, flag_mls_frozen, flag_lms_frozen = [], [], [], []


def flag_rates(X_train, X_test):
    # 用訓練集的尺度標準化，量到最近 K 個訓練樣本的平均距離
    scaler = StandardScaler().fit(X_train)
    train_s = scaler.transform(X_train)
    nn = NearestNeighbors(n_neighbors=K + 1).fit(train_s)
    own = nn.kneighbors(train_s)[0][:, 1:].mean(axis=1)   # 跳過自己
    threshold = np.percentile(own, 95)
    test_d = nn.kneighbors(scaler.transform(X_test), n_neighbors=K)[0].mean(axis=1)
    return test_d > threshold


for train_idx, test_idx in splits:
    test_lms = test_idx[is_lms[test_idx]]
    test_mls = test_idx[~is_lms[test_idx]]
    train_lms = train_idx[is_lms[train_idx]]
    # 版本 A：訓練集 = TCGA + 訓練實驗室的外部 LMS（fine-tune 之後的模型會看到的資料）
    X_train = np.vstack([X_tcga, X_ext[train_lms]])
    flag_lms.append(flag_rates(X_train, X_ext[test_lms]).mean())
    flag_mls.append(flag_rates(X_train, X_ext[test_mls]).mean())
    # 版本 B：只有 TCGA（凍結模型）
    flag_lms_frozen.append(flag_rates(X_tcga, X_ext[test_lms]).mean())
    flag_mls_frozen.append(flag_rates(X_tcga, X_ext[test_mls]).mean())
print("TCGA-only training set: flagged held-out LMS", np.mean(flag_lms_frozen),
      " held-out MLS", np.mean(flag_mls_frozen))
print("TCGA + training-lab LMS: flagged held-out LMS", np.mean(flag_lms),
      "SD", np.std(flag_lms), " held-out MLS", np.mean(flag_mls),
      "SD", np.std(flag_mls))
""")
md(r"""
**輸出的意思。** 兩種訓練集下，留出實驗室的 LMS 和 MLS 各有多少比例被舉旗。
只用 TCGA 時，若 LMS 和 MLS 都被大量舉旗，代表旗子只是在說「這是外部資料」，分不出腫瘤種類。
加入同一病人的 LMS 後，LMS 不再被舉旗是預期中的（同一個病人），重點是 MLS 還會不會被舉旗。
""")

md(r"""
## 8 · Summary figure

**為什麼畫這張。** 把「之前、fine-tune 兩種權重、平均對齊」的留出實驗室叫對率，和 TCGA AUC 放在一起，一眼看出取捨。
""")
code(r"""
labels = ["Frozen\n(before)", "Fine-tune\nunweighted",
          "Fine-tune\none-patient weight", "Mean\nalignment"]
ext_values = [before, np.array(after["unweighted"]),
              np.array(after["one-patient weight"]), aligned]
tcga_values = [np.full(len(splits), roc_auc_score(y_tcga, base_oof)),
               np.array(tcga_after["unweighted"]),
               np.array(tcga_after["one-patient weight"]),
               np.full(len(splits), roc_auc_score(y_tcga, base_oof))]
fig, axes = plt.subplots(1, 2, figsize=(11, 4))
positions = np.arange(len(labels))
axes[0].bar(positions, [v.mean() for v in ext_values],
            yerr=[v.std() for v in ext_values], capsize=4, color="tab:blue")
axes[0].set_ylim(0, 1.05)
axes[0].set_ylabel("Held-out-lab LMS slides called LMS")
axes[0].set_title("External LMS, labs never seen in training")
axes[1].bar(positions, [v.mean() for v in tcga_values],
            yerr=[v.std() for v in tcga_values], capsize=4, color="tab:grey")
axes[1].set_ylim(0.5, 1.0)
axes[1].set_ylabel("TCGA out-of-fold AUC")
axes[1].set_title("TCGA LMS vs DDLPS, 5-fold CV")
for ax in axes:
    ax.set_xticks(positions)
    ax.set_xticklabels(labels, fontsize=8)
fig.suptitle("Mean ± SD over 20 leave-lab-out splits (one external patient)")
fig.tight_layout()
fig.savefig(FIG / "fig21_finetune_leave_lab_out.png", dpi=120)
plt.show()
""")
md(r"""
**輸出的意思。** Figure 21。左邊是留出實驗室的 LMS 叫對率，右邊是 TCGA 交叉驗證 AUC。
理想的方法左邊高、右邊不掉。
誤差線是 20 個 split 之間的 SD，反映的是哪些實驗室被留出，不是病人之間的變異。
""")

md(r"""
## 9 · What this run found

**為什麼集中寫一次。** 上面每個 cell 的說明是事先寫好的通用解讀，這裡把實際數字串起來（全部來自上面的輸出）。

| Method | Held-out-lab LMS called LMS | Held-out MLS called DDLPS | TCGA OOF AUC | TCGA DDLPS sensitivity at 0.5 |
|---|---|---|---|---|
| Frozen (before) | 0.000 ± 0.000 | not computed per split (notebook 08: 57 of 57) | 0.822 | 0.700 |
| Fine-tune, unweighted | 1.000 ± 0.000 | 0.723 | 0.754 ± 0.005 | 0.682 ± 0.017 |
| Fine-tune, one-patient weight | 0.941 ± 0.066 | 0.982 | 0.783 ± 0.002 | 0.750 ± 0.017 |
| Mean alignment (no labels) | 0.824 ± 0.103 | 0.735 | 0.822 (model unchanged) | 0.700 |

OOD flag（§7）：留出實驗室的 LMS 被舉旗 0.0，MLS 被舉旗 0.562（± 0.076）；只用 TCGA 當訓練集時也是 0.0 和 0.562。

**怎麼讀。**
- 看過同一病人其他實驗室的切片後，沒看過的實驗室幾乎全部叫對，代表**實驗室和掃描器的差異可以被學掉**。
- 代價是 TCGA AUC 從 0.822 掉到 0.754（unweighted）或 0.783（one-patient weight）：一個病人的切片在拉歪分界線。
- 不用標籤的平均對齊不動 TCGA，就讓留出實驗室的 LMS 叫對率到 0.824，但 MLS 也有 0.735 被叫成 DDLPS，它分不太開兩種外部腫瘤。
- 簡單的 k 近鄰旗子不會誤舉 LMS，能抓到約一半多的沒見過的 MLS。
- 再說一次：外部 LMS 只有一個病人，這些數字是**染色穩健性**，不是對新病人的準確率。
""")

md(r"""
## 10 · Limits

- **One external patient per tumour type.** 留出實驗室的提升量的是染色和掃描器的穩健性，不是對新病人的泛化；模型可能只是記住了這一個病人。
- **Head only.** ResNet50 沒有 fine-tune，只重新訓練 logistic regression head。
- **No external DDLPS.** 外部只加了 LMS 標籤，會把分界線往 LMS 推；§5 的 DDLPS 敏感度就是在查這件事。
- **OOD flag is simple.** k 近鄰距離加 95 百分位閾值，沒有在真正的多病人外部資料上校準。
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3",
                                "language": "python"}
nbf.write(nb, "09_finetune_multilab.ipynb")
print("wrote 09_finetune_multilab.ipynb with", len(cells), "cells")
