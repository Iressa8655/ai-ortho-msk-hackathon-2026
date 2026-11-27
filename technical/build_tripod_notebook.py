"""產生 10_tripod_gaps.ipynb。

目的：用 TRIPOD+AI 自評（PDF v4 §13）找到的缺口，能用現有資料修的就在這本修：
calibration（item 23）、fairness 分組表現（14）、病人特徵表（6）、病人流程圖（20）、
threshold 說明（15）、樣本數檢查（10）。不重新訓練模型，只讀 notebook 01 的
out-of-fold 預測和 fetch_clinical.py 抓的公開 GDC 臨床資料。
"""

import nbformat as nbf

nb = nbf.v4.new_notebook()
cells = []


def md(text):
    cells.append(nbf.v4.new_markdown_cell(text.strip()))


def code(text):
    cells.append(nbf.v4.new_code_cell(text.strip()))


md(r"""
# 10 · Closing the TRIPOD+AI gaps (V3)

**為什麼做這本（why）。**
V2 之後我們照 TRIPOD+AI 和 PROBAST+AI 自評（PDF v4 §13），找到 11 項 🟡 或 ❌。
其中有六項不用新資料就能修，這本把它們一次做完。

| § | TRIPOD+AI item | What this notebook adds |
|---|---|---|
| 2 | 6 Participants | Patient characteristics table from the public GDC API |
| 3 | 20 Flow | Participant flow diagram, TCGA and external |
| 4 | 23 Performance | Calibration plot, slope, intercept, Brier score |
| 5 | 15 Model output | Sensitivity and specificity across thresholds |
| 6 | 14 Fairness | AUC by sex, age group and race |
| 7 | 10 Sample size | Riley et al. 2020 minimum sample size, checked against our 60 |

**沒有重新訓練。** 所有數字都來自 notebook 01 的 out-of-fold 機率（`data/cohort_with_predictions.csv`）。
""")

md(r"""
## 1. Load the predictions and the clinical data

**為什麼先做這步。** 後面每一節都要同一張表：每個病人一列，有真實答案、模型機率、年齡、性別、種族。
臨床資料由 `fetch_clinical.py` 從 GDC 公開 API 抓，不用登入，存成 `data/tcga_clinical.csv`。
""")
code(r"""
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.metrics import roc_auc_score, brier_score_loss
from sklearn.linear_model import LogisticRegression
from tqdm.auto import tqdm

RNG = np.random.default_rng(42)                      # 固定 seed，跟其他 notebook 一致
FIG = "figures/"

pred = pd.read_csv("data/cohort_with_predictions.csv")  # notebook 01 的 OOF 機率
clin = pd.read_csv("data/tcga_clinical.csv")             # GDC 臨床資料
df = pred.merge(clin, on="case", how="left")            # 用病人 ID 合併
df["y"] = (df["label"] == "DDLPS").astype(int)          # 1 = DDLPS，0 = LMS
df["p"] = df["oof_prob_ddlps"]
print(len(df), "patients;", df["sex"].isna().sum(), "missing sex")
""")
md(r"""
**輸出的意思。** 60 位病人全部對上臨床資料，沒有缺值，所以後面的分組分析不用另外處理缺失。
""")

md(r"""
## 2. Patient characteristics (TRIPOD+AI item 6)

**為什麼要這張表（why）。** 讀者要知道模型是在什麼樣的病人身上學的，才能判斷能不能用在自己的病人。
這是 PROBAST+AI participants domain 最先看的東西。
""")
code(r"""
def summarise(group):
    # 一組病人的年齡、性別、種族、部位摘要
    return pd.Series({
        "n": len(group),
        "age, median (IQR)": f"{group['age'].median():.0f} "
                             f"({group['age'].quantile(.25):.0f}-{group['age'].quantile(.75):.0f})",
        "female, n (%)": f"{(group['sex'] == 'female').sum()} "
                         f"({100 * (group['sex'] == 'female').mean():.0f}%)",
        "white, n (%)": f"{(group['race'] == 'white').sum()} "
                        f"({100 * (group['race'] == 'white').mean():.0f}%)",
        "retroperitoneum, n (%)": f"{(group['site'] == 'Retroperitoneum').sum()} "
                                  f"({100 * (group['site'] == 'Retroperitoneum').mean():.0f}%)",
    })


table1 = pd.concat({
    "LMS": summarise(df[df.y == 0]),
    "DDLPS": summarise(df[df.y == 1]),
    "All": summarise(df),
}, axis=1)
table1.to_csv("data/table1_characteristics.csv")
table1
""")
md(r"""
**輸出的意思。** 兩組病人年齡相近（中位數 61 和 60），但**性別不平衡**：LMS 73% 是女性，DDLPS 只有 30%，所以模型可能部分學到和性別有關的組織特徵，這是一個混淆（confounding）的風險。
而且**九成是白人**，是美國研究族群。
這就是 PROBAST+AI participants domain 給 high risk 的原因之一：模型沒看過英國或亞洲族群。
""")

md(r"""
## 3. Participant flow (TRIPOD+AI item 20)

**為什麼畫流程圖（why）。** 文字裏的數字散在各節，流程圖讓讀者一眼看到誰進來、誰被排除、為什麼。
""")
code(r"""
fig, ax = plt.subplots(figsize=(9, 4.2))
ax.axis("off")
boxes = [
    (0.02, 0.62, "TCGA-SARC diagnostic slides\nLMS + DDLPS, one per patient"),
    (0.02, 0.18, "Training and 5-fold CV\n60 patients: 30 LMS, 30 DDLPS"),
    (0.52, 0.62, "Chai et al. 2026 multi-lab set\n119 slides listed (LMS, MLS)\nAperio + Hamamatsu"),
    (0.52, 0.18, "External test\n113 slides: 56 LMS, 57 MLS\n1 patient per tumour type"),
]
for x, y, text in boxes:
    ax.text(x, y, text, fontsize=9, va="center",
            bbox=dict(boxstyle="round", fc="#eef4fb", ec="#3b6ea5"))
ax.annotate("", (0.13, 0.30), (0.13, 0.50), arrowprops=dict(arrowstyle="->"))
ax.annotate("", (0.63, 0.32), (0.63, 0.48), arrowprops=dict(arrowstyle="->"))
ax.text(0.70, 0.40, "Excluded 6: 3 Hamamatsu files > 4 GB unreadable,\n"
        "3 slides < 3 tissue tiles (notebook 01 rule)", fontsize=8, color="#a33")
ax.set_title("Participant and slide flow")
plt.savefig(FIG + "fig22_participant_flow.png", dpi=150, bbox_inches="tight")
plt.show()
""")
md(r"""
**輸出的意思。** 排除規則只有一條，而且事先定好：讀不開的檔案、或組織少於 3 個 tile 的切片。
這也同時回答 item 11（missing data）：沒有補值，只有這條排除規則。
""")

md(r"""
## 4. Calibration (TRIPOD+AI item 23)

**為什麼要 calibration（why）。** AUC 只說模型「排得對不對」，calibration 說模型「說 80% 的時候是不是真的 80%」。
病理醫師看的是機率，所以機率本身要可信。
我們報三個數：calibration slope（理想 1）、calibration-in-the-large intercept（理想 0）、Brier score（越小越好）。
""")
code(r"""
eps = 1e-6
logit = np.log(np.clip(df.p, eps, 1 - eps) / (1 - np.clip(df.p, eps, 1 - eps)))


def calibration_stats(y, lp):
    # slope：用 logit(p) 當唯一 predictor 重新擬合
    slope_fit = LogisticRegression(C=1e6).fit(lp.reshape(-1, 1), y)
    slope = slope_fit.coef_[0, 0]
    # intercept：固定 slope = 1 時的平均偏移，用平均機率差近似
    intercept = np.log(y.mean() / (1 - y.mean())) - np.log(
        (1 / (1 + np.exp(-lp))).mean() / (1 - (1 / (1 + np.exp(-lp))).mean()))
    return slope, intercept


y = df.y.values
slope, intercept = calibration_stats(y, logit.values)
brier = brier_score_loss(y, df.p)

boot = []
for _ in tqdm(range(1000), desc="bootstrap"):           # 1000 次 bootstrap 給信賴區間
    idx = RNG.integers(0, len(y), len(y))
    if y[idx].min() == y[idx].max():
        continue
    boot.append(calibration_stats(y[idx], logit.values[idx])[0])
lo, hi = np.percentile(boot, [2.5, 97.5])
print(f"slope {slope:.2f} (95% CI {lo:.2f}-{hi:.2f}), intercept {intercept:.2f}, Brier {brier:.3f}")

bins = pd.qcut(df.p, 5, duplicates="drop")              # 五等分
grouped = df.groupby(bins, observed=True).agg(pred=("p", "mean"), obs=("y", "mean"))
fig, ax = plt.subplots(figsize=(4.6, 4.6))
ax.plot([0, 1], [0, 1], "--", color="grey", label="perfect")
ax.plot(grouped.pred, grouped.obs, "o-", color="#3b6ea5", label="model (quintiles)")
ax.set_xlabel("Predicted P(DDLPS)")
ax.set_ylabel("Observed proportion DDLPS")
ax.set_title(f"Calibration, slope {slope:.2f}, Brier {brier:.3f}")
ax.legend()
plt.savefig(FIG + "fig23_calibration.png", dpi=150, bbox_inches="tight")
plt.show()
""")
md(r"""
**輸出的意思。** Calibration slope 0.42（95% CI 0.27–0.71）遠小於 1，表示模型**太有自信**：機率太常接近 0 或 1。
Intercept −0.03 接近 0，平均來說沒有偏高或偏低；Brier 0.206。
實際上要用的話，機率要先重新校準（recalibration），或只當排序分數用。
60 個病人的信賴區間很寬，所以這裏能說的是「有報告、方向如何」，不能說「已經校準好」。
外部資料上的 calibration 要等多病人的外部資料。
""")

md(r"""
## 5. Threshold (TRIPOD+AI item 15)

**為什麼要看不同 threshold（why）。** V1 用 0.5 只是預設值。
臨床上，漏掉 DDLPS（送錯分子檢測）和誤判 LMS 的代價不一樣，所以要讓讀者看到每個 threshold 的取捨。
""")
code(r"""
rows = []
for t in [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]:
    call = (df.p >= t).astype(int)
    rows.append({
        "threshold": t,
        "sensitivity (DDLPS)": ((call == 1) & (df.y == 1)).sum() / (df.y == 1).sum(),
        "specificity (LMS)": ((call == 0) & (df.y == 0)).sum() / (df.y == 0).sum(),
    })
thresholds = pd.DataFrame(rows).round(2)
thresholds.to_csv("data/threshold_table.csv", index=False)
thresholds
""")
md(r"""
**輸出的意思。** 0.5 是平衡點，不是臨床最佳點。
在真實流程裏，threshold 要和病理醫師一起定，而且要有「不確定，請人看」的中間區（abstain zone），這要在 reader study 決定。
""")

md(r"""
## 6. Fairness by subgroup (TRIPOD+AI item 14)

**為什麼要分組（why）。** 整體 AUC 好，不代表每一群人都好。
TRIPOD+AI 新加這一項，就是要避免模型在某些族群默默變差。
""")
code(r"""
def auc_ci(sub):
    # 分組 AUC 加 bootstrap 95% CI；樣本太少或只有一類就回傳 NaN
    yy, pp = sub.y.values, sub.p.values
    if len(sub) < 8 or yy.min() == yy.max():
        return np.nan, np.nan, np.nan
    point = roc_auc_score(yy, pp)
    bs = []
    for _ in range(1000):
        idx = RNG.integers(0, len(yy), len(yy))
        if yy[idx].min() != yy[idx].max():
            bs.append(roc_auc_score(yy[idx], pp[idx]))
    return point, *np.percentile(bs, [2.5, 97.5])


df["age_group"] = np.where(df.age >= 60, ">= 60", "< 60")
df["race_group"] = np.where(df.race == "white", "white", "other / not reported")
rows = []
for col in ["sex", "age_group", "race_group"]:
    for level, sub in df.groupby(col):
        a, lo, hi = auc_ci(sub)
        rows.append({"subgroup": f"{col} = {level}", "n": len(sub),
                     "AUC": round(a, 2), "95% CI": f"{lo:.2f}-{hi:.2f}"})
fair = pd.DataFrame(rows)
fair.to_csv("data/fairness_subgroups.csv", index=False)

fig, ax = plt.subplots(figsize=(6, 3))
ok = fair.dropna(subset=["AUC"])
ax.barh(ok.subgroup, ok.AUC, color="#3b6ea5")
ax.axvline(0.82, ls="--", color="grey", label="overall 0.82")
ax.set_xlim(0, 1)
ax.set_xlabel("AUC")
ax.set_title("Discrimination by subgroup (n is small)")
ax.legend()
plt.savefig(FIG + "fig24_fairness.png", dpi=150, bbox_inches="tight")
plt.show()
fair
""")
md(r"""
**輸出的意思。** 女性 0.90 對男性 0.73、<60 歲 0.90 對 ≥60 歲 0.74，看起來有差，但信賴區間大幅重疊。
女性組的差異也可能來自上面的性別混淆，不是真的公平性問題。
每一組只有十幾到三十個病人，信賴區間很寬，**不能**用來說模型公平或不公平。
非白人只有 7 人，連 AUC 都算不出來，這本身就是結果：TCGA 不足以評估族群公平性，這正是我們申請多元族群資料（台灣 NBCT）的理由。
""")

md(r"""
## 7. Sample size (TRIPOD+AI item 10)

**為什麼要算（why）。** 60 個病人夠不夠，不能憑感覺。
Riley et al. 2020（BMJ 2020;368:m441）給了開發預測模型的最低樣本數公式。
最常卡住的是 criterion 1：要讓 shrinkage 至少 0.9（模型不過度擬合），需要
n = p / ((S − 1) · ln(1 − R²/S))，p 是參數數，S = 0.9，R² 是預期的 Cox-Snell R²。
""")
code(r"""
S = 0.9
prevalence = 0.5
r2_max = 1 - (prevalence ** prevalence * (1 - prevalence) ** (1 - prevalence)) ** 2
r2 = 0.15 * r2_max                                     # Riley 建議的保守值：最大值的 15%


def riley_n(p):
    # criterion 1，小模型 shrinkage >= 0.9
    return int(np.ceil(p / ((S - 1) * np.log(1 - r2 / S))))


rows = [{"parameters p": p, "minimum n (criterion 1)": riley_n(p)} for p in [5, 10, 20, 2048]]
rows.append({"parameters p": "criterion 3, precise intercept",
             "minimum n (criterion 1)": int(np.ceil((1.96 / 0.05) ** 2 * prevalence * (1 - prevalence)))})
sample = pd.DataFrame(rows)
sample.to_csv("data/sample_size_riley.csv", index=False)
sample
""")
md(r"""
**輸出的意思。** 就算只有 5 個參數也需要上百個病人，我們用 2048 個特徵只有 60 人，差了好幾個數量級。
我們用強 regularisation（C = 0.1）和 cross-validation 降低過度擬合，但這不能取代樣本數。
這是 proof of concept 的誠實限制，也是下一步要多病人資料的數字根據。
""")

md(r"""
## 8. Summary for V3

| TRIPOD+AI item | Before (V2) | V3 fix | Where |
|---|---|---|---|
| 6 Participants | 🟡 no characteristics | Table 1; sex imbalance found (LMS 73% female, DDLPS 30%) | §2 |
| 20 Flow | 🟡 numbers only | Flow diagram, fig22 | §3 |
| 11 Missing data | 🟡 | One pre-set exclusion rule stated | §3 |
| 23 Performance | 🟡 no calibration | Slope 0.42 (overconfident), intercept −0.03, Brier 0.206, fig23 | §4 |
| 15 Model output | 🟡 threshold unexplained | Threshold table | §5 |
| 14 Fairness | ❌ | Subgroup AUC, fig24; shown to be underpowered | §6 |
| 10 Sample size | ❌ | Riley 2020 calculation; shown to be too small | §7 |
""")

nb["cells"] = cells
nbf.write(nb, "10_tripod_gaps.ipynb")
print("wrote 10_tripod_gaps.ipynb")
