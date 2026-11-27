# Technical part: how the baseline model was built

The notebook `01_sarcoma_hne_triage.ipynb` section by section: data, tiling, features, training, errors, the browser demo, limitations, scope, and how to run it.

## 1. Pipeline at a glance

Everything in this section is in one notebook, `technical/01_sarcoma_hne_triage.ipynb`, which runs end to end on a laptop CPU in about an hour, most of it download time. Figure 10 shows the six steps. Each step is one notebook section, with the story above the code, a comment on every line, and the output explained below it.

![The six steps of the baseline, one notebook section each](technical/figures/fig0_pipeline.png)

The design choice behind every step is the same: the smallest thing that proves the overview image carries subtype signal, so that a reviewer can rerun it and get the same number. Nothing is trained from scratch, nothing needs a GPU, and the random seed is fixed at 42 in every notebook. `run_all.py` reruns all seven notebooks in order and prints an MD5 checksum for every figure and data file, so a reviewer can compare a rerun with the submitted outputs line by line (section 10).

## 2. Data, open TCGA-SARC slides

**Source.** The Cancer Genome Atlas sarcoma project (TCGA-SARC) holds diagnostic whole-slide images that are open access through the Genomic Data Commons API ([GDC TCGA-SARC](https://portal.gdc.cancer.gov/projects/TCGA-SARC)). Notebook section 2 lists every diagnostic slide with its file size, patient and primary diagnosis.

| Listed | Count |
|---|---|
| Diagnostic slides | 600 |
| Patients | 254 |
| Leiomyosarcoma (LMS) slides | 142 |
| Dedifferentiated liposarcoma (DDLPS) slides | 71 |

**Why these two subtypes.** They are the two largest well-defined groups in TCGA-SARC, and they lead to different first tests in practice: DDLPS is confirmed by MDM2 amplification, LMS by smooth-muscle immunohistochemistry. The fusion-defined subtypes that are the clinical goal of the project (Ewing, synovial, myxoid liposarcoma) have too few open slides to train on today.

**Cohort.** One slide per patient, so no patient can appear in both the training and the test fold. Thirty patients per class. We took the thirty smallest files per class because the lowest pyramid level scales with file size and reads faster. This is a selection bias and it is stated as such in section 8.

**What is read.** Only the lowest pyramid level of each slide, fetched over HTTP range requests with `fetch_overviews.py`, about 30 seconds per slide. The whole dataset is sixty small PNG files instead of sixty gigabytes, which is why anyone can rerun the notebook. Figure 11 shows two overviews per class.

![Slide overviews, lowest pyramid level, two per class](technical/figures/fig1_example_overviews.png)
**Patient characteristics.** Clinical data from the public GDC API (notebook 10): median age 60 years (IQR 52 to 67), 52 per cent female, 88 per cent white, 47 per cent retroperitoneal. Sex is unbalanced between classes, 73 per cent female for LMS against 30 per cent for DDLPS. The label is the primary diagnosis recorded in the GDC for each TCGA-SARC case ([Cancer Genome Atlas Research Network, Cell 2017](https://doi.org/10.1016/j.cell.2017.10.014)); the slides were not re-reviewed.

## 3. Tiling and tissue mask

ResNet50 expects 224 px squares, so notebook section 5 slides a 224 px window with no overlap across each overview. A tile is kept only if at least 40 per cent of its pixels are darker than near-white (grey value below 220), which removes glass and most pen marks. Slides with fewer than three tissue tiles would be dropped; none were.

| Class | Slides | Mean tiles | Min | Max |
|---|---|---|---|---|
| DDLPS | 30 | 70.5 | 3 | 129 |
| LMS | 30 | 48.1 | 6 | 105 |

DDLPS slides give more tiles because the tumours are larger and fattier. The count itself cannot leak into the classifier, because the next step averages all tiles into one vector per slide (Figure 12).

![Tissue tiles per slide by class](technical/figures/fig2_tiles_per_slide.png)

## 4. Features, frozen ResNet50

Notebook section 6 passes every tile through a ResNet50 with ImageNet weights (torchvision `IMAGENET1K_V2`), with the classification head removed, so each tile becomes a 2048-dimensional vector. The vectors of one slide are averaged, giving a 60 by 2048 matrix, one row per patient. The CNN is not trained or fine-tuned at any point.

This is the cheapest credible baseline. It runs on a CPU in minutes and has no hyperparameters to tune, so the result cannot be an artefact of tuning on sixty patients. The production model replaces this step with a pathology foundation model on full-resolution tiles (section 8).

## 5. Training and cross-validation

Sixty patients cannot support anything bigger than a linear model. Notebook section 7 fits a standard scaler and a logistic regression (C = 0.1, L2 penalty) inside a 5-fold stratified cross-validation, seed 42. Stratification keeps the class ratio in every fold, and one slide per patient means no patient is in both train and test. Every number reported is out-of-fold: the model that scored a patient never saw that patient.

| Fold | AUC |
|---|---|
| 0 | 0.778 |
| 1 | 0.722 |
| 2 | 1.000 |
| 3 | 0.917 |
| 4 | 0.611 |
| **Out-of-fold, all 60** | **0.822** |

The 95 per cent bootstrap interval on the out-of-fold AUC is 0.70 to 0.92, and the AUC across 20 different fold assignments ranges from 0.77 to 0.88 (section 9). At a 0.5 threshold 42 of 60 patients are correct, nine errors in each class (Figure 13). The spread between folds, 0.61 to 1.00, is what twelve-patient test folds look like. It is a limit of the cohort size, not a bug.

![ROC curve and confusion matrix, out-of-fold](technical/figures/fig3_roc_confusion.png)

## 6. Where it fails

Notebook section 8 ranks the patients by how confidently wrong the model was. All four worst cases are DDLPS slides scored as LMS with p(DDLPS) below 0.08 (Figure 14).

| Case | True | File size (MB) | Tiles | p(DDLPS) |
|---|---|---|---|---|
| TCGA-WK-A8XQ | DDLPS | 1043 | 48 | 0.02 |
| TCGA-3R-A8YX | DDLPS | 440 | 31 | 0.05 |
| TCGA-DX-A2IZ | DDLPS | 1789 | 86 | 0.05 |
| TCGA-IF-A3RQ | DDLPS | 889 | 46 | 0.07 |

The overviews show why. Large well-differentiated fatty regions or necrotic areas dominate the slide, and a plain mean over tiles cannot separate a small high-grade component from the rest. These four slides define the next iteration: full-resolution tiles so nuclear detail is visible, and attention pooling so the model can weight the informative tiles instead of averaging them away.

![Most confident errors, all DDLPS scored as LMS](technical/figures/fig4_worst_errors.png)

## 7. From notebook to browser demo

The trained baseline is also served as a browser demo at <https://iressa-sarcoma-triage-demo.static.hf.space/>, so a reviewer can watch the model run on a slide without installing anything. `demo/export_model.py` exports the same frozen ResNet50 to ONNX (opset 17), quantises it to 8-bit integers (23.7 MB), and writes the scaler and logistic coefficients fitted on all 60 patients to `head.json`. The page runs the identical pipeline in JavaScript with onnxruntime-web: tile at 224 px, keep tiles with at least 40 per cent tissue, extract features, average, apply the logistic head. The image never leaves the machine it is opened on. Quantisation shifts probabilities by a few hundredths compared with the notebook.

The demo shows what the surgeon or pathologist sees: the two subtype probabilities, the first test the model would order, and a low-confidence flag when the top probability is below 0.60, in which case the case follows the standard pathway.

![The browser demo after Start analysis: tissue tiles outlined on the slide, subtype probabilities, the panel to order first, and the processing details](business/fig_demo_screenshot.png)

Figure 15 is the demo after one bundled TCGA-SARC slide has been analysed.

## 8. Limitations and the production model

**Limitations, stated plainly.**

1. Sixty patients and two subtypes in the headline model, ninety and three in the extension (section 9). 
 This proves the pipeline runs end to end on open data. 
 It is not a clinical result. 
2. Overview resolution only, roughly 16 times downsampled from the scan. 
 Nuclear detail is invisible. 
 One level up changes nothing with the present pooling (section 9), so resolution must be raised together with attention pooling and pathology-trained features, not alone. 
3. Smallest-file selection bias. 
 The sixty slides are the smallest per class. 
 A random cohort of the same size gives the same AUC within its interval (section 9), so the bias did not make the result, but it is still a bias in which tumours were seen. 
4. A single scanning programme (TCGA) for training. 
 The external test across 30 NHS laboratories (section 11) found the model stable across laboratories and scanners but wrong on the external tumour, and that set holds one patient per tumour type. 
5. Mean pooling. 
 Informative regions are averaged with uninformative ones, which is exactly what section 6 shows.
6. Too few patients. 
 The minimum sample size of Riley and colleagues needs about 375 patients even for five parameters (section 14). 
7. Overconfident probabilities, calibration slope 0.42 (section 14). 
8. Sex is unbalanced between the classes: 73 per cent of LMS patients are female against 30 per cent of DDLPS, so part of the signal may follow sex (section 14).

**Scope.** The code in `technical/` is a proof of concept on open TCGA-SARC data, built so that any reviewer can rerun it on a laptop and get the same numbers. It shows that the H&E image alone separates common sarcoma subtypes. The production model is a larger version of the same pipeline, not a different product: moving to it changes the data and the model, not where the tool sits in the pathway or who acts on its output. The table maps each limitation to the change that removes it.

| Baseline (this notebook) | Production model |
|---|---|
| Overview, lowest pyramid level | Full-resolution tiles at 20x |
| Frozen ImageNet ResNet50 | Pathology foundation model (UNI or TITAN) |
| Mean pooling | Attention pooling, multiple-instance learning |
| 60 TCGA patients, 2 subtypes | Multi-hospital cohort, fusion-defined subtypes included |
| Cross-validation only | External validation on held-out hospitals, calibration, subgroup audit |

The multi-hospital validation set and the robustness gate before any clinical use are described in the business case. 
**Reporting standard.** The baseline is reported against the items of TRIPOD+AI, the 2024 reporting guideline for prediction models that use machine learning ([Collins and colleagues, BMJ 2024](https://doi.org/10.1136/bmj-2023-078378)): data source and eligibility (section 2), predictors and outcome (sections 3 to 5), sample size and its limits (section 8), model building and internal validation (section 5), performance, uncertainty, calibration and robustness (section 9), and the fairness items not yet assessable on sixty TCGA patients. The completed TRIPOD+AI self-assessment, and the fixes it led to, are in sections 13 and 14.

## 9. Robustness checks

One number, AUC 0.82 on 60 patients, invites eight questions about the data and five about the modelling. Notebook `technical/03_robustness_checks.ipynb` answers the first six with the cached features from notebook 01 and runs in minutes on a CPU; notebooks `05_more_data_checks.ipynb` and `07_fourth_class_and_resolution.ipynb` download more slides for the rest. All numbers below are from that run (seed 42).


**Highlights for the data scientist.** AUC 0.82 with a 95 per cent bootstrap interval of 0.70 to 0.92; a permutation null with p = 0.002; stable across 20 fold assignments; Macenko stain normalisation lifts the point estimate to 0.86; the result survives a random cohort and a third and fourth subtype; one level more resolution adds nothing with mean pooling; every number is out-of-fold and reproducible from `run_all.py`.

| Question | Method | Result |
|---|---|---|
| How wide is the error on 0.82 | Bootstrap, 2,000 resamples of the 60 patients | 95 per cent interval **0.70 to 0.92** |
| Was the split lucky | 5-fold cross-validation repeated with 20 seeds | mean 0.81, range 0.77 to 0.88; seed 42 is typical |
| Could 60 patients give 0.8 by chance | Permutation null, 500 label shuffles | null mean 0.50, 95th percentile 0.65; real 0.82, **p = 0.002** |
| Are the probabilities calibrated | Reliability diagram, 5 bins, Brier score | Brier **0.21**; overconfident, slope 0.42 (section 14) (Figure 17) |
| Colour or tissue | Hue, saturation and brightness perturbation, out-of-fold scoring | 2 to 4 of 60 calls flip; AUC 0.78 to 0.83 against 0.82 unperturbed |
| Did the smallest-file shortcut make the result | 30 + 30 patients drawn at random instead of the 30 smallest files per class, notebook 05 | AUC **0.81** (0.69 to 0.91) against 0.82 (0.70 to 0.92); 36 of the 60 patients overlap, because many patients only have one small slide |
| Does a third, harder class break it | 30 undifferentiated pleomorphic sarcoma (UPS) patients added, three-class logistic regression, notebook 05 | macro one-versus-rest AUC **0.83** on 90 patients (LMS 0.82, DDLPS 0.83, UPS 0.83), accuracy 0.67 against 0.33 chance (Figure 20) |
| Does a fourth class break it | 20 myxofibrosarcoma (MFS) patients added (10 of the 30 smallest files had too little tissue), four-class logistic regression, notebook 07 | macro one-versus-rest AUC **0.77** on 110 patients (LMS 0.81, DDLPS 0.82, UPS 0.73, MFS 0.73), accuracy 0.52 against 0.25 chance (Figure 24) |
| Does one level more resolution help | The same 60 patients read one pyramid level up, 16 times the pixels, median 276 tiles per slide instead of 57, notebook 07 | AUC **0.83** (0.72 to 0.93) against 0.82 (0.70 to 0.92): no measurable gain at this scale (Figure 25) |
| Where does it look | Tile-level probability maps, leave-one-patient-out head | the four worst DDLPS slides are a mix of red and blue tiles; the mean dilutes the DDLPS signal (Figure 18) |

![Permutation null from 500 label shuffles; the real AUC sits outside it](technical/figures/fig6_permutation_null.png)

**What the interval means.** The data support "clearly above chance", not "0.82". The honest headline is 0.82 (95 per cent interval 0.70 to 0.92), and the permutation test (Figure 16) rules out a chance result with 60 patients and 2,048 features.

![Reliability diagram, five quantile bins, Brier score 0.21](technical/figures/fig7_calibration.png)

**Calibration.** The reliability diagram is read correctly only with a calibration slope, which was added in V3 (section 14). The slope is 0.42 (95% CI 0.27 to 0.71), so the model is overconfident: its probabilities sit too close to 0 or 1. The October version of this paragraph called it mildly under-confident, which was wrong. Probabilities must be recalibrated on the production cohort before they are shown to a pathologist, together with the abstain threshold.

**Stain and scanner.** The synthetic perturbations shift the mean probability by 0.03 to 0.07 and flip at most 4 of 60 calls; brightening is the most damaging (AUC 0.78). At overview resolution the features are mostly tissue-driven, but this is a synthetic test, not real inter-laboratory variation. The 30-hospital, 3-scanner dataset in the business case is the real gate, and the published sarcoma foundation-model result that falls from 0.94 to 0.47 across institutions is why that gate exists.

![The four most confident errors, overview above and tile-level p(DDLPS) below, scored by a head that never saw that patient](technical/figures/fig8_tile_maps.png)

**Where it looks.** Scored tile by tile, the four worst DDLPS slides contain many DDLPS-like tiles (17 to 47 of 31 to 86 tiles above 0.5) next to large LMS-like regions. Averaging the features before classification lets the larger region win. This is the mean-pooling failure named in section 6 and the reason the production model uses attention pooling.

![Selection bias check: the smallest-file cohort and a random cohort give overlapping intervals](technical/figures/fig10_random_vs_smallest.png)

**Random patients instead of the smallest files.** The random cohort's files are 10 to 20 times larger on average (LMS mean 1,147 MB, DDLPS 1,559 MB, against 72 to 250 MB for the smallest), yet the out-of-fold AUC is 0.81 (0.69 to 0.91) against 0.82 (0.70 to 0.92) (Figure 19). The shortcut did not make the result. The overlap of 36 patients is a property of TCGA-SARC, where most patients have a single slide, so the two cohorts cannot be fully disjoint at 30 per class.

![Three classes, out-of-fold confusion matrix, 90 patients](technical/figures/fig11_three_class_confusion.png)

**A third class.** With UPS added, a diagnosis of exclusion with no defining molecular event, the three-class model keeps a macro one-versus-rest AUC of 0.83 on 90 patients and two thirds of patients are called correctly at the top probability (Figure 20). The overview carries subtype signal beyond the easiest pair. Fusion-defined subtypes remain out of reach on open data because too few slides exist, which is the reason for the RNOH and Taiwan cohorts.

**Modelling variants on the same 60 overviews.** Notebook `06_second_round_checks.ipynb` asks whether the modelling choices were the right ones. Every row is out-of-fold on the same folds with a bootstrap interval (Figure 21).

| Variant | AUC | 95 per cent interval | Reading |
|---|---|---|---|
| Mean pool + logistic regression (baseline) | 0.82 | 0.70 to 0.92 | reference |
| k-nearest neighbours, k = 7 | 0.82 | 0.70 to 0.92 | same |
| Random forest, 500 trees | 0.76 | 0.62 to 0.88 | lower |
| Linear SVM | 0.75 | 0.61 to 0.87 | lower |
| RBF SVM | 0.71 | 0.57 to 0.84 | lower |
| Gated attention MIL over tiles | 0.70 | 0.56 to 0.83 | lower; 48 training slides are too few to learn attention weights, so this does not test the production design, which rests on far more slides |
| Phikon pathology foundation model features + logistic | 0.80 | 0.67 to 0.90 | same; at overview resolution the pathology-pretrained features ([Filiot and colleagues 2023](https://doi.org/10.1101/2023.07.21.23292757)) do not beat ImageNet, which is expected because Phikon was trained on 20x tiles, not overviews |
| Macenko stain normalisation + baseline | 0.86 | 0.75 to 0.96 | highest point estimate, interval overlaps the baseline |

![Every modelling variant with its interval; the baseline was not a careless choice](technical/figures/fig14_variants.png)

**Learning curve.** Training on 16, 24, 32 and 40 patients gives mean AUCs of 0.77, 0.80, 0.82 and 0.83 over 30 random draws (Figure 22); at 48 the held-out set is only 12 patients and the estimate becomes too noisy to read. The curve is still rising at 40. More patients are worth more than any change of classifier, which is the case for the RNOH and Taiwan cohorts.

![Learning curve, mean AUC over 30 random draws per training size](technical/figures/fig12_learning_curve.png)

**Stain normalisation.** Macenko normalisation ([Macenko and colleagues 2009](https://doi.org/10.1109/ISBI.2009.5193250)) applied to every overview before feature extraction gives the highest point estimate of any variant, 0.86, with an interval that overlaps the baseline (Figure 23 shows one overview before and after). It costs nothing at inference and addresses the first risk in the business case directly, so it goes into the production pipeline; the 30-hospital dataset will say whether the gain is real.

![One overview before and after Macenko normalisation](technical/figures/fig13_macenko_example.png)

![Four classes, out-of-fold confusion matrix, 110 patients](technical/figures/fig15_four_class_confusion.png)

**A fourth class.** Adding myxofibrosarcoma lowers the macro AUC from 0.83 to 0.77 and the accuracy from 0.67 to 0.52 (Figure 24). The two fusion-free, pleomorphic subtypes, UPS and MFS, are the ones confused, each at 0.73 one-versus-rest, while LMS and DDLPS hold at 0.81 and 0.82. That is the expected shape: the subtypes without a defining molecular event are also the ones without a defining low-resolution appearance. Only 20 of the 30 smallest MFS files had three or more tissue tiles at overview resolution, which is itself a limit of the overview shortcut.

![Resolution check: the same 60 patients at the overview level and one level up](technical/figures/fig16_resolution.png)

**One level up in resolution.** Reading the pyramid level above the overview gives sixteen times the pixels and a median of 276 tissue tiles per slide instead of 57, yet the out-of-fold AUC moves from 0.82 to 0.83 with overlapping intervals (Figure 25). With mean pooling and a frozen ImageNet backbone, more tiles of the same kind add little; the gain from resolution is expected to come only when the pooling can weight tiles and the features are pathology-trained, which is why the production plan changes those two things together rather than resolution alone. The 60 level-1 images total 4 GB and took about half an hour to fetch, against a few megabytes for the overviews, which is why the baseline reads overviews.

## 10. How to run


```
conda create -n sarc python=3.12
pip install -r technical/requirements.txt
cd technical
jupyter lab 01_sarcoma_hne_triage.ipynb # run all, first run downloads ~60 overviews
jupyter lab 02_savings_model.ipynb
jupyter lab 03_robustness_checks.ipynb # uses the cache from 01, minutes on CPU
jupyter lab 04_competitor_landscape.ipynb # live PubMed counts, about one minute
jupyter lab 05_more_data_checks.ipynb # downloads about 60 more overviews
jupyter lab 06_second_round_checks.ipynb # learning curve, heads, attention MIL, Phikon, Macenko; Phikon weights download once
jupyter lab 07_fourth_class_and_resolution.ipynb # 30 MFS overviews and the 60 level-1 images, about two hours of download

# or everything in one go, with MD5 checksums of every output at the end
python run_all.py
python run_all.py --check # checksums only, no execution
```

To see the trained baseline run on a slide, open the live demo at <https://iressa-sarcoma-triage-demo.static.hf.space/> (hosted as a Hugging Face Space; the model runs in your browser and the image never leaves your machine), or run it locally:

```
cd demo
python -m http.server 8765
```

Then open <http://localhost:8765/>, drop an H&E overview image or click one of the six bundled TCGA-SARC slides. The model runs in the browser in a few seconds and shows the subtype probabilities and the panel it would order first. `demo/README.md` explains the files.

Seed 42 is fixed in every notebook. `requirements-lock.txt` lists the exact package versions of the submitted run, and `run_all.py --check` prints the MD5 of every figure and data file so a rerun can be compared line by line. Features and overviews are cached under `technical/data/` after the first run.

## 11. V2: external multi-lab, multi-scanner check

This section was added after submission, for the conference talk on 1 December 2026. Every number below comes from `technical/08_external_multilab_validation.ipynb` (built by `technical/build_external_notebook.py`, run with seed 42), and the section of that notebook is given for each result.

### 11.1 Method

**The V1 model was frozen.** The pipeline of notebook 01 (224 px tissue tiles, frozen ImageNet ResNet50, mean-pooled slide features, logistic regression with C = 0.1) was fitted once on all 60 TCGA-SARC patients (30 LMS, 30 DDLPS). It was then applied to the external slides with no retraining, recalibration or threshold change. The threshold stayed at 0.5, so P(DDLPS) < 0.5 counts as a call of LMS.

**External set.** We used the multi-lab, multi-scanner sarcoma dataset of Chai, Chen and colleagues at UCL and the Royal National Orthopaedic Hospital ([dataset page](https://bhchai.com/visualise_scan_stain_efffects/dataset.html); Kaggle, CC BY 4.0; Chai B, Chen J, Cool P, et al., Flanagan AM, *J Pathol Clin Res* 2026;12(2):e70080, [PMC12932120](https://pmc.ncbi.nlm.nih.gov/articles/PMC12932120/)). For each of 14 tumour types, serial sections were cut from one tissue block. Each section was H&E-stained in a different NHS laboratory and scanned on a Leica Aperio GT450, a Hamamatsu NanoZoomer S360 and a 3D-Histech Pannoramic 1000.

**Slides used.** LMS is the only tumour type shared with the baseline, and the dataset has no DDLPS. We therefore took the LMS block as the test case and the myxoid liposarcoma (MLS) block as an unseen-class probe, both on the Aperio and Hamamatsu scanners. That gave 119 slides: 29 LMS and 29 MLS on Aperio, 31 LMS and 30 MLS on Hamamatsu. Each slide was read one pyramid level at a time over HTTP range requests and resampled to 4.0 µm per pixel, close to the TCGA overview level (`technical/fetch_external.py`).

**Exclusions.**

| Slides | Count | Reason |
|---|---|---|
| Hamamatsu LMS h7, h12, h22 | 3 | Files over 4 GB; the NDPI header could not be parsed by `tifffile` |
| Aperio LMS h31, Aperio MLS h3 and h31 | 3 | Fewer than 3 tissue tiles, the exclusion rule of notebook 01 (0 tiles each) |
| All 3D-Histech slides | not read | `.mrxs` is a multi-file format that cannot be read one level at a time over HTTP |

That left **113 slides: 56 LMS (28 Aperio, 28 Hamamatsu) and 57 MLS (27 Aperio, 30 Hamamatsu)** (notebook 08, §2 and §3).

### 11.2 Results

#### 11.2.1 External LMS: 0 of 56 called LMS

| Scanner | n | Called LMS | Mean P(DDLPS) | SD | Range |
|---|---|---|---|---|---|
| Aperio | 28 | 0 | 0.956 | 0.052 | 0.819 to 0.998 |
| Hamamatsu | 28 | 0 | 0.870 | 0.092 | 0.613 to 0.985 |

The model called none of the 56 external LMS slides LMS (notebook 08, §4). All the slides come from one patient, so this is one external case seen 56 times. It is not an accuracy estimate.

Figure 26 shows this.

![Same LMS block stained in different NHS labs (Aperio)](technical/figures/fig17_external_lab_examples.png)

Figure 27 shows this.

![Baseline output for one LMS block across labs and scanners; the dashed line is the 0.5 threshold](technical/figures/fig18_external_lms_by_lab.png)

#### 11.2.2 Rescoring at 8 µm per pixel

About half the TCGA slides were scanned at 20x, so their overview level is nearer 8 µm per pixel than 4. When the external images were halved to about 8 µm per pixel, the result was still 0 of 56 called LMS. Mean P(DDLPS) was 0.964 at 8 µm per pixel against 0.913 at 4 µm per pixel (notebook 08, §4b). Image scale does not explain the failure.

#### 11.2.3 Same lab, different scanner

27 laboratories had the same glass slide scanned on both machines. Hamamatsu minus Aperio, P(DDLPS) shifted by −0.091 on average, 0.093 in absolute terms, and at most 0.229. **No call flipped between scanners** (notebook 08, §5). The scanner moves the probability, but this case sits far from the threshold.

#### 11.2.4 An unseen tumour type: myxoid liposarcoma

All 57 MLS slides were called DDLPS: 27 of 27 on Aperio (mean P(DDLPS) 0.990, SD 0.033) and 30 of 30 on Hamamatsu (mean 0.980, SD 0.021) (notebook 08, §6). MLS is not a class the model knows, so no call is correct. The model still gives no sign that it is outside its training range.

#### 11.2.5 Feature distances: tissue or lab

In standardised feature space, the mean distance between LMS slides across labs and scanners was 0.244 times the mean distance between LMS and MLS slides. The same ratio for MLS was 0.891 (notebook 08, §7). The LMS features stay tight across 28 labs and two scanners. The MLS features are spread out, because its pale myxoid stroma leaves between 3 and 316 tissue tiles per slide.

Figure 28 shows this.

![Slide features by tumour (colour) and scanner (shape), first two principal components](technical/figures/fig19_external_feature_pca.png)

#### 11.2.6 Macenko stain normalisation

To make the comparison fair, we retrained the model on the Macenko-normalised TCGA features cached in notebook 06 and normalised the external slides the same way. 5 of 56 LMS slides were then called LMS (4 Aperio, 1 Hamamatsu). However, the cross-lab SD of P(DDLPS) rose from 0.086 to 0.212 (notebook 08, §8). Normalisation moved the output towards uncertainty. It did not make the model more stable.

Figure 29 shows this.

![P(DDLPS) on the LMS slides, raw and Macenko-normalised, by scanner](technical/figures/fig20_external_macenko.png)

### 11.3 Interpretation

The baseline is stable across up to 28 NHS staining laboratories and two scanners, and no call flips between scanners. It is also stably wrong on this external case. The features keep the LMS slides close together, so the failure is not stain noise. The decision boundary learned from TCGA alone does not transfer to slides prepared in NHS laboratories. Two requirements follow for any deployment:

- **Local validation before go-live.** Each site checks the model on its own stained and scanned slides.
- **An out-of-distribution flag.** The model called an unseen tumour type DDLPS with probabilities near 0.99, so it must be able to say that a slide is outside what it knows.

### 11.4 Why this matters clinically

The James Lind Alliance Digital Health Technology in Trauma and Orthopaedics priority setting partnership placed this question third in its Top 10: "What is the best way to develop and test artificial intelligence and other digital health technologies so that they support safe, reliable and efficient patient care?" ([JLA](https://www.jla.nihr.ac.uk/priority-setting-partnerships/digital-health-technology-trauma-and-orthopaedics)). Omar Al-Doori's AIOM 2026 talk asks the same question for fracture imaging, in "Does a high AUC travel? External generalisability of AI for proximal femoral fracture detection: A systematic review". Our answer for H&E sarcoma triage is that a cross-validated AUC of 0.82 on TCGA did not travel to one external NHS case. That is the reason to test externally before any clinical claim is made.

### 11.5 Why the model was not retrained on this set

The external set has one patient per tumour type and no DDLPS. Training on it would put slides of the test patient into the training data, which is leakage, and there would be no independent patient left to evaluate on. The next step is multi-patient, multi-site data with both classes, from UCL and RNOH and from Taiwan (NBCT), with whole patients held out as the test set.

### 11.6 Limitations

- **One patient per tumour type.** We cannot tell domain shift apart from an atypical LMS case.
- **No DDLPS.** No external AUC, sensitivity or specificity can be computed.
- **Low resolution.** Like the baseline, the model reads about 4 µm per pixel, so nuclear detail is not visible.
- **Two of three scanners.** 3D-Histech was not read, and three large Hamamatsu files were lost.
- **Tissue mask.** The grey-level mask drops pale myxoid tissue, which leaves MLS slides with few tiles.
- **Macenko estimation.** On the external slides the stain vectors were estimated from a 200,000-pixel random sample, whereas notebook 06 used the whole TCGA image.

## 12. V2.1: fine-tuning on multi-lab data

Every number below comes from `technical/09_finetune_multilab.ipynb` (built by `technical/build_finetune_notebook.py`, seed 42), which reuses the cached features of notebooks 01 and 08.

**Read this first.** All 56 external LMS slides come from **one patient**, and so do all 57 MLS slides. A gain on held-out laboratories therefore measures robustness to laboratory staining and scanner. It does not measure generalisation to new patients, and the model may simply have learned this one patient.

### 12.1 Design

- **Leave-lab-out.** The 30 staining laboratories were split into 5 groups with GroupKFold, and both scanners' slides from a laboratory always stay together. Each split trains on four groups and tests on the held-out group. The laboratories were reshuffled 4 times, giving 20 splits, and every result is the mean ± SD over those splits. No laboratory appears in both training and test in any split (asserted in notebook 09, §3).
- **Fine-tuning.** The logistic-regression head is retrained on the 60 TCGA patients plus the training laboratories' external LMS slides, labelled LMS. ResNet50 stays frozen. There are two weightings: *unweighted*, where each external slide counts as one sample, and *one-patient weight*, where all external training slides together carry the weight of one patient, because they are one patient.
- **TCGA check.** The 5-fold out-of-fold cross-validation of notebook 01 is repeated with the external training slides added to every training fold.
- **Unlabelled mean alignment.** External features are shifted so that the training laboratories' mean, computed without labels, equals the TCGA mean. The frozen TCGA model then scores the shifted features.
- **Out-of-distribution flag.** A slide is flagged when its mean distance to its 5 nearest training slides, in standardised feature space, exceeds the 95th percentile of the training slides' own leave-one-out distances.

### 12.2 Results

| Method | Held-out-lab LMS called LMS | Held-out MLS called DDLPS | TCGA OOF AUC | TCGA DDLPS sensitivity at 0.5 |
|---|---|---|---|---|
| Frozen, V1 (before) | 0.000 ± 0.000 | 57 of 57 (§11.2.4) | 0.822 | 0.700 |
| Fine-tune, unweighted | **1.000 ± 0.000** | 0.723 | 0.754 ± 0.005 | 0.682 ± 0.017 |
| Fine-tune, one-patient weight | **0.941 ± 0.066** | 0.982 | 0.783 ± 0.002 | 0.750 ± 0.017 |
| Mean alignment, no labels | **0.824 ± 0.103** | 0.735 | 0.822 (model unchanged) | 0.700 |

The results come from notebook 09: §3 for the frozen model, §4 for held-out LMS and MLS, §5 for TCGA AUC and sensitivity, and §6 for mean alignment.

Figure 30 shows this.

![Held-out-lab LMS correct rate (left) and TCGA cross-validated AUC (right), mean ± SD over 20 leave-lab-out splits](technical/figures/fig21_finetune_leave_lab_out.png)

**Out-of-distribution flag (notebook 09, §7).** No held-out LMS slide was flagged (0.000), and 0.562 ± 0.076 of held-out MLS slides were flagged. The figures are identical whether the reference set is TCGA alone or TCGA plus the training laboratories' LMS.

### 12.3 Interpretation

- Once the model has seen the same patient stained in other laboratories, it calls LMS correctly in laboratories it has never seen. Laboratory and scanner differences can be learned away.
- Fine-tuning costs TCGA performance. The AUC falls from 0.822 to 0.754 unweighted, or 0.783 with one-patient weighting, because one patient's slides bend the decision boundary. With one-patient weighting, DDLPS sensitivity at 0.5 holds at 0.750 against 0.700.
- Mean alignment needs no labels and leaves TCGA untouched, and it lifts held-out LMS to 0.824. But it also sends 0.735 of MLS to DDLPS, so it mostly moves all external slides together.
- The simple flag never fires on the familiar LMS and catches just over half of the unseen MLS. That is useful, but it is not yet a safety net.

### 12.4 Limitations and next steps

- **One external patient per tumour type.** These are robustness numbers, not accuracy on new patients.
- **Head only.** The backbone was not fine-tuned.
- **External labels for LMS only.** There is no external DDLPS to balance them.
- **Simple flag.** The OOD flag is not calibrated on multi-patient external data.
- **Next steps.** Multi-patient, multi-site data with both classes and whole patients held out, from UCL and RNOH. NBCTSENTENCE

## 13. Self-assessment against AI reporting guidelines and innovation frameworks

We scored V1, V2 and V2.1 against the reporting guidelines that match each stage of AI research, following the stage table used by Vipin Asopa (stage 1–2 development and internal validation, stage 3 external validation: TRIPOD+AI; stage 4 early clinical evaluation: DECIDE-AI; stage 5 randomised trial: CONSORT-AI). Yes = done, Partly = partly done, No = not done.

**Where we are.** Stage 3, half done. The model is transparent and reproducible and has been tested externally, but the external set comes from one patient, and calibration measures, subgroup fairness and a comparison with pathologists are missing.

### 13.1 Summary

| Checklist | Result | In one line |
|---|---|---|
| TRIPOD+AI, 27 items (Collins et al., BMJ 2024;385:e078378) | 15 yes, 10 partly, 2 no | Complete reporting; missing sample-size justification, calibration and fairness |
| PROBAST+AI (Moons et al., BMJ 2025;388:e082505) | Overall high risk of bias | 60 training patients; one external patient |
| Asopa, five questions for evaluating AI research | 1 yes, 3 partly, 1 no | Clinical need strongest; clinical impact not yet shown |
| DECIDE-AI, SPIRIT-AI, CONSORT-AI | Not yet reached | Next stages |
| Stanford Biodesign | Identify yes, Invent partly, Implement partly | |
| IDEAL (McCulloch et al., Lancet 2009) | Stage 0, pre-clinical | |
| NASSS (Greenhalgh et al., JMIR 2017) | 3 complex domains | Condition, organisation, embedding over time |
| NICE Evidence Standards Framework | Tier C; evidence partial | |

### 13.2 TRIPOD+AI, item by item

| # | Item | Score | Evidence or gap |
|---|---|---|---|
| 1 | Title | Partly | Does not state "development and external validation of a prediction model" |
| 2 | Abstract | Partly | Executive summary exists, not in TRIPOD+AI for Abstracts form |
| 3 | Background | Yes | Medical part: up to 21-day fusion test wait, unplanned excision |
| 4 | Objectives | Yes | Development and external validation |
| 5 | Data source | Yes | TCGA-SARC; Chai et al. 2026 multi-lab dataset (CC BY 4.0) |
| 6 | Participants | Partly | Eligibility given; no table of patient characteristics |
| 7 | Data preparation | Yes | Tiling, tissue mask, Macenko (notebooks 01, 06) |
| 8 | Outcome | Partly | Labels from TCGA; reference standard not described |
| 9 | Predictors | Yes | ResNet50 features of 224 px tiles |
| 10 | Sample size | No | No justification for 60 patients |
| 11 | Missing data | Partly | Six excluded external slides reported; no general rule |
| 12 | Analytical methods | Yes | Stratified 5-fold CV, seed 42, bootstrap CI, permutation p = 0.002 |
| 13 | Class imbalance | Yes | Balanced 30/30 |
| 14 | Fairness | No | No performance by sex, age or ethnicity |
| 15 | Model output | Partly | P(DDLPS); threshold of 0.5 not justified |
| 16 | Training versus evaluation | Yes | External differences stated: labs, scanners, one patient (notebook 08) |
| 17 | Ethics | Partly | Open data; no statement on approval or exemption |
| 18 | Open science | Yes | Code, notebooks, lock file and data public; no registered protocol |
| 19 | Patient and public involvement | Partly | PPIE plan written; none during development |
| 20 | Participant flow | Partly | Counts given (119 to 113); no flow diagram |
| 21 | Model development | Yes | Notebook 01, sections 6 and 7 |
| 22 | Model specification | Yes | Full code public |
| 23 | Performance | Partly | Discrimination with CI; calibration shown only as a reliability diagram and Brier score (section 9), with no slope or intercept |
| 24 | Model updating | Yes | V2.1 fine-tuning (notebook 09) |
| 25 | Interpretation | Yes | "Stable but stably wrong" |
| 26 | Limitations | Yes | One external patient; no external DDLPS |
| 27 | Usability in context | Yes | Clinical implementation part, browser demo |

Item names follow the structure of TRIPOD+AI; they will be checked word for word against the published checklist before any journal submission.

### 13.3 PROBAST+AI

| Domain | Risk of bias | Reason |
|---|---|---|
| Participants and data | High | TCGA is a US research cohort; one external patient |
| Predictors | Low | H&E is available at referral |
| Outcome | Unclear | TCGA labels; confirmation method not reported |
| Analysis | High | n = 60; no calibration; tiny external sample |
| Overall | High | |
| Applicability | Some concern | Two subtypes; UK population untested |

### 13.4 Asopa's five questions

| Question | Score | Our answer |
|---|---|---|
| Clinical relevance | Yes | James Lind Alliance T&O Digital Health priority 3; fusion test up to 21 days |
| Data quality | Partly | Trusted public data, not representative of the UK; bias unchecked |
| Methodology | Partly | One slide per patient, so no patient-level leakage; no comparison with pathologists |
| Validation | Partly | External test across 30 labs done, one patient, and it failed |
| Clinical impact | No | Not yet shown |

### 13.5 What we fix next

1. **Multi-patient, multi-site external data** from UCL and RNOH, including DDLPS, with whole patients held out.
2. **Calibration, subgroup fairness and a sample-size justification**, partly possible with the current notebooks.
3. **A reader study against pathologists**, which answers "how does it compare with current practice" and opens stage 4 (DECIDE-AI).

## 14. V3: fixing what the guideline self-assessment found

**What happened, in order.** V1 built the model on TCGA. V2 tested it on 30 NHS laboratories and fine-tuned it (V2.1). We then marked ourselves against TRIPOD+AI and PROBAST+AI (section 13). That found 12 TRIPOD+AI items that were only partly reported or not reported. V3 fixes every item that can be fixed with the data we already have, and states plainly what cannot be fixed yet and what we will do next. Nothing was retrained. Every number below comes from `technical/10_tripod_gaps.ipynb` (built by `technical/build_tripod_notebook.py`, seed 42), which reads the out-of-fold predictions of notebook 01 and public clinical data from the GDC API (`technical/fetch_clinical.py`).

**Corrections made in this version.** PDF v4 summarised the TRIPOD+AI table as 16 done, 8 partly done and 3 not done; counting its rows gives 15, 10 and 2, as in section 13. Section 9 of the October submission read the reliability diagram as mildly under-confident; the calibration slope below shows the model is in fact overconfident, and section 9 now says so.

### 14.1 What V3 fixed, item by item

| TRIPOD+AI item | V2 | What V3 did | Result |
|---|---|---|---|
| 1 Title | Partly | New title, below | Done |
| 2 Abstract | Partly | TRIPOD+AI for Abstracts version, below | Done |
| 6 Participants | Partly | Patient characteristics table from GDC (notebook 10, section 2) | Median age 60 (IQR 52–67); 52% female; 88% white; 47% retroperitoneal. **Sex is unbalanced between classes: 73% of LMS patients are female against 30% of DDLPS**, a possible confounder |
| 8 Outcome | Partly | Reference standard stated, below | Done |
| 10 Sample size | No | Riley et al. 2020 minimum sample size (section 7) | Even 5 parameters need about 375 patients; 2048 features need about 153,000. **60 is far too small**; regularisation (C = 0.1) and cross-validation reduce, but do not remove, overfitting |
| 11 Missing data | Partly | One pre-set exclusion rule stated (section 3) | Unreadable file, or fewer than 3 tissue tiles. No imputation |
| 14 Fairness | No | AUC by sex, age and race with bootstrap 95% CI (section 6) | Female 0.90 (0.72–1.00), male 0.73 (0.48–0.94); under 60 years 0.90 (0.75–1.00), 60 and over 0.74 (0.56–0.89); white 0.84 (0.72–0.93); only 7 non-white or not-reported patients, too few for an AUC. **Intervals overlap; the data cannot show fairness or unfairness** |
| 15 Model output | Partly | Sensitivity and specificity from 0.2 to 0.8 (section 5) | At 0.5: 0.70 and 0.70. At 0.3: 0.83 and 0.60. At 0.7: 0.67 and 0.80. The threshold must be set with pathologists, with an abstain zone |
| 17 Ethics | Partly | Statement, below | Done |
| 20 Participant flow | Partly | Flow diagram, figure 22 | Done |
| 23 Performance | Partly | Calibration slope and intercept added to the October reliability diagram (notebook 10, section 4) | **Calibration slope 0.42 (95% CI 0.27–0.71): the model is overconfident.** Intercept −0.03, Brier score 0.206. Probabilities need recalibration before clinical use |

Figure 31 shows this.

![Participant and slide flow](technical/figures/fig22_participant_flow.png)

Figure 32 shows this.

![Calibration of out-of-fold predictions](technical/figures/fig23_calibration.png)

Figure 33 shows this.

![Discrimination by subgroup](technical/figures/fig24_fairness.png)

**New title (item 1).** *Development, internal validation and external multi-laboratory testing of an H&E-based prediction model to distinguish leiomyosarcoma from dedifferentiated liposarcoma: a proof of concept on open data.*

**Abstract in TRIPOD+AI form (item 2).** *Objective:* to predict dedifferentiated liposarcoma versus leiomyosarcoma from the routine H&E slide, to guide the first molecular test. *Design and data:* model development with 5-fold cross-validation on 60 TCGA-SARC patients (30 per class, one diagnostic slide each); external testing on 113 slides of one LMS and one myxoid liposarcoma block stained in 30 NHS laboratories and scanned on two scanners (Chai et al., 2026). *Predictors:* ImageNet ResNet50 features of 224-pixel tissue tiles, averaged per slide. *Model:* L2-regularised logistic regression. *Results:* out-of-fold AUC 0.82 (95% CI 0.70–0.92); calibration slope 0.42; external LMS called LMS on 0 of 56 slides, with no call changing between scanners; leave-laboratory-out fine-tuning raised this to 94% on unseen laboratories at a cost of TCGA AUC (0.78). *Conclusion:* the signal is real but the model is small, overconfident and has not been tested on new patients; it is not ready for clinical use.

**Outcome and reference standard (item 8).** The label is the primary diagnosis recorded for each case in the NCI Genomic Data Commons for the TCGA-SARC project ([Cancer Genome Atlas Research Network, Cell 2017](https://doi.org/10.1016/j.cell.2017.10.014)). We did not re-review the slides, so any labelling error in TCGA passes into our model.

**Ethics (item 17).** All data are public and de-identified: TCGA-SARC through the GDC open-access tier, and the Chai et al. 2026 dataset under CC BY 4.0. No new patients were recruited and no identifiable data were used, so no research ethics approval was needed for this proof of concept. Any study using NHS or Taiwanese tissue will need its own approvals.

### 14.2 TRIPOD+AI after V3

| | Done | Partly | Not done |
|---|---|---|---|
| V2 (section 13, corrected) | 15 | 10 | 2 |
| **V3** | **26** | **1** | **0** |

The one item still partly done is 19, patient and public involvement. "Done" in TRIPOD+AI means *reported*. It does not mean the result is good: the calibration, sample size and fairness results above are weaknesses that are now reported honestly. **PROBAST+AI stays at overall high risk of bias**, because the participants and analysis domains need new data, not new reporting.

### 14.3 What we cannot fix now, and the plan

| Gap | Why it cannot be fixed now | Next step |
|---|---|---|
| External data from many patients (PROBAST+AI participants; TRIPOD+AI 10, 23) | The multi-lab set has one patient per tumour type | Multi-patient, multi-site data from UCL and RNOH (Jianan Chen's team), with DDLPS, whole patients held out, and calibration measured externally |
| UK and Asian populations (PROBAST+AI applicability; TRIPOD+AI 14) | TCGA is a US research cohort, 88% white | UCL and RNOH first; Taiwan National Biobank Consortium application for diversity and molecular data |
| Sex imbalance between classes | Fixed by the TCGA cohort | Match or stratify by sex in the multi-patient set |
| Comparison with pathologists (Asopa's methodology question) | Needs pathologists to take part | Reader study at a sarcoma centre, which is the start of DECIDE-AI (stage 4) |
| Patient and public involvement during development (TRIPOD+AI 19) | Development is finished | PPIE group from the next stage onwards (business case, section B16) |
| Registered protocol | Cannot be registered after the fact | Register the multi-patient validation protocol on OSF before it starts |
| DECIDE-AI, SPIRIT-AI, CONSORT-AI | Earlier stages first | Stage 4, then a randomised trial (stage 5) |

