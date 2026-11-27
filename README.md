# AI in Orthopaedics & MSK 2026 — Hackathon

Team workspace for the **AI in Orthopaedics and MSK 2026** conference hackathon (5th Conference), organised by Clockwork Medical.

## Live demo

**Try it:** <https://iressa-sarcoma-triage-demo.static.hf.space/> (Hugging Face Space, runs in your browser). Upload an H&E overview image or click one of six TCGA-SARC slides to get a subtype probability. Source and details in [`demo/`](demo/).

## Hackathon brief

> **"Formulate an AI based project to improve efficiency in your country's Healthcare system for MSK patients"**

## Key dates

| Milestone | Date |
|---|---|
| Hackathon registration closes | **1 August 2026** |
| All work submitted | **1 October 2026** |
| Best solutions announced | 15 November 2026 |
| Conference (Millennium Point, Birmingham) | 1–2 December 2026 |

## Submission requirements

- Python code in **Jupyter notebook** format
- Documentation describing the analysis, results, and **clinical implementation strategy**
- Team member list with contribution details
- Open-source data preferred
- Submit to: **samuel@clockwork-uk.com**
- All accepted hackathon presenters must register for the conference

## Repository structure

| Folder | Contents |
|---|---|
| [`medicine/`](medicine/) | Clinical background, MSK problem definition, clinical implementation strategy |
| [`technical/`](technical/) | Jupyter notebooks, code, data notes, model documentation |
| [`business/`](business/) | Efficiency/health-economics case, pitch material, presentation |
| [`group-member-contact/`](group-member-contact/) | Team member list, contact details, contribution log |

## Event links

- Event page: <https://clockworkmedical.com/meeting/ai-in-orthopaedics-and-msk-2026-birmingham/>
- Conference registration: <https://clockworkmedical.com/product/jonathan-test-meeting/#register> (early bird until 1 September 2026)
- Guest checkout: <https://clockworkmedical.com/aiom-guest-booking-form/>
- Abstract submission (closes 1 October 2026): <https://app.oxfordabstracts.com/stages/82879/submitter>
- Essay competition "The good, the bad and the ugly about AI" (max 1,000 words, deadline 31 October 2026): <https://www.dropbox.com/request/z8yalm7v9rwmmdpdukmm>

## Venue

Millennium Point, Curzon Street, Birmingham, B4 7AP (nearest stations: Moor Street, New Street, Snow Hill).

## Conference fees

- 1-day £150 / 2-day £285
- Medical students: 1-day £25 / 2-day £45

## Convenors

- Keith Tucker (Chairman of ODEP, past president British Hip Society)
- Vipin Asopa (Consultant Orthopaedic and Trauma Surgeon)

## V1 → V2

V1 is the submission of 8 October 2026 (`submission_document_v2.pdf`). The latest write-up is `submission_document_v4.pdf` (V2, V2.1 and the guideline self-assessment). V2 adds one experiment, an external multi-lab, multi-scanner check, for the talk on 1 December 2026. It is organised by the four marking criteria of the Info Pack (p.3).

### 1. Understanding of the problem statement

V1: sarcoma subtype decides surgery and oncology, the fusion test that confirms it takes up to 21 days, and unplanned excision is the costliest failure (Executive summary and Medical part of the PDF). V2: unchanged, plus one new point. A triage tool used across the NHS must give the same answer whichever lab stains the slide and whichever scanner reads it.

### 2. Quality of the proposed solution and results (reproducible), the focus of V2

#### How V1 was built

- **Data.** 60 open TCGA-SARC patients, 30 leiomyosarcoma (LMS) and 30 dedifferentiated liposarcoma (DDLPS), one diagnostic slide each, lowest pyramid level only (`technical/01_sarcoma_hne_triage.ipynb`).
- **Model.** 224 px tissue tiles, frozen ImageNet ResNet50, mean of tile features per slide, logistic regression (C = 0.1), 5-fold stratified cross-validation, seed 42 (notebook 01, §6 and §7).
- **Results, all out-of-fold.** AUC 0.82, 95 per cent bootstrap interval 0.70 to 0.92, permutation p = 0.002 (notebook 03). Random cohort 0.81, three classes macro AUC 0.83, four classes 0.77 (notebooks 05 and 07). Macenko normalisation 0.86 (notebook 06). One pyramid level up 0.83 (notebook 07).
- **What V1 could not show.** Every slide came from TCGA, so training and testing shared the same hospitals' staining.

![V1 ROC and confusion matrix](technical/figures/fig3_roc_confusion.png)

#### How V2 was built

- **New data.** The multi-lab sarcoma dataset of Jianan Chen and colleagues at UCL and the Royal National Orthopaedic Hospital: serial sections of one tissue block per tumour type, H&E-stained in up to 31 NHS laboratories and scanned on Leica Aperio GT450, Hamamatsu NanoZoomer S360 and 3D-Histech ([dataset page](https://bhchai.com/visualise_scan_stain_efffects/dataset.html), Kaggle, CC BY 4.0). Citation: Chai B, Chen J, Cool P, et al., Flanagan AM. *J Pathol Clin Res* 2026;12(2):e70080, [PMC12932120](https://pmc.ncbi.nlm.nih.gov/articles/PMC12932120/).
- **Subset used.** The only overlapping class is LMS, and there is no DDLPS. We used the LMS block and, as an unseen-class probe, the myxoid liposarcoma (MLS) block, on Aperio and Hamamatsu. That is 119 slides listed, read one pyramid level each over HTTP range requests and resampled to 4.0 µm/px (`technical/fetch_external.py`). Three Hamamatsu LMS files over 4 GB could not be parsed, and three Aperio slides had fewer than 3 tissue tiles (the notebook 01 rule), which leaves **113 slides: 56 LMS, 57 MLS**. 3D-Histech `.mrxs` was not read.
- **What changed.** Nothing in the model. It was trained once on all 60 TCGA patients, then frozen and applied unchanged (`technical/08_external_multilab_validation.ipynb`, built by `build_external_notebook.py`).

#### V2 results (notebook 08, section given for each)

| Question | Result | Notebook 08 |
|---|---|---|
| Is the external LMS called LMS | **0 of 56** slides. Mean P(DDLPS) 0.96 on Aperio (SD 0.05), 0.87 on Hamamatsu (SD 0.09) | §4 |
| Is it the image scale | At 8 µm/px still 0 of 56. Mean P(DDLPS) 0.96 | §4b |
| Does the scanner move the output | 27 labs on both scanners. Hamamatsu minus Aperio mean −0.09, max absolute 0.23, **0 calls flip** | §5 |
| Unseen myxoid liposarcoma | 57 of 57 called DDLPS | §6 |
| Do features separate tissue from lab | Within-LMS distance across labs and scanners is 0.24 × the LMS to MLS distance. MLS 0.89 | §7 |
| Does Macenko help (retrained on Macenko TCGA) | 5 of 56 called LMS, but cross-lab SD rises from 0.09 to 0.21 | §8 |

![Same LMS block stained in different labs](technical/figures/fig17_external_lab_examples.png)

![Baseline output for one LMS block across labs and scanners](technical/figures/fig18_external_lms_by_lab.png)

![Slide features by tumour and scanner](technical/figures/fig19_external_feature_pca.png)

![Macenko normalisation and cross-lab spread](technical/figures/fig20_external_macenko.png)

**Reading.** The baseline is *consistent* across 30 labs and two scanners, with no call flipping between scanners, but it is *consistently wrong* on this external case. The features keep the LMS slides tightly together across labs, so the failure is the TCGA decision boundary not transferring. It is not stain noise. With one patient per tumour we cannot tell domain shift from an atypical case. This is a robustness test, not an accuracy estimate.

**Interpretation.** The model is stable across labs but stably wrong, so TCGA-only training does not transfer. Two things follow. Each site validates locally before go-live, and the model needs an out-of-distribution flag.

**Clinical need.** This is James Lind Alliance T&O Digital Health Top 10 priority 3: "What is the best way to develop and test artificial intelligence and other digital health technologies so that they support safe, reliable and efficient patient care?" ([JLA](https://www.jla.nihr.ac.uk/priority-setting-partnerships/digital-health-technology-trauma-and-orthopaedics)). It is also the question in Omar Al-Doori's AIOM 2026 talk, "Does a high AUC travel?"

**Why no retraining yet.** The external set has one patient per tumour type and no DDLPS. Retraining on it would leak the test patient into training and leave nothing to evaluate on. The next step is multi-patient, multi-site data from UCL and RNOH. The full write-up is in `submission_document_v3.pdf`, Technical §11.

**Taiwan (application in progress).** We are applying for sarcoma tissue from the Taiwan National Biobank Consortium (NBCT); this is an application in progress, not data in hand. In its formal reply of 2 October 2026, to a query covering collection years 2010 to 2025, NBCT listed for osteogenic sarcoma (M91803) 5 blood, 9 frozen tissue and 1 paraffin block specimens, and for chondrosarcoma (M92203) 6 blood, 8 frozen tissue and 1 paraffin block specimens. NBCT noted that these are specimen totals and that fewer may be usable once quality is checked, that imaging and pathology reports can be provided, and that the application must go through a Taiwan-based researcher. With only one paraffin block per tumour type, H&E-based validation from NBCT alone would be very small; the frozen tissue could support molecular and omics work.

#### V2.1: fine-tuning on the multi-lab data (notebook 09)

All 56 external LMS slides come from **one patient**, so the gains below measure robustness to laboratory staining and scanner. They do not measure generalisation to new patients. The 30 laboratories were split with GroupKFold, so a laboratory is never in both training and test: 5 folds × 4 shuffles = 20 splits, reported as mean ± SD. Only the logistic-regression head was retrained; ResNet50 stays frozen.

| Method | Held-out-lab LMS called LMS | Held-out MLS called DDLPS | TCGA OOF AUC |
|---|---|---|---|
| Frozen, V1 | 0.000 ± 0.000 | 57 of 57 (notebook 08) | 0.822 |
| Fine-tune, unweighted | 1.000 ± 0.000 | 0.723 | 0.754 ± 0.005 |
| Fine-tune, one-patient weight | 0.941 ± 0.066 | 0.982 | 0.783 ± 0.002 |
| Mean alignment, no labels | 0.824 ± 0.103 | 0.735 | 0.822 |

The k-nearest-neighbour out-of-distribution flag fired on 0.000 of held-out LMS and 0.562 ± 0.076 of held-out MLS (notebook 09, §7). Laboratory and scanner differences can be learned away, but one patient's slides cost TCGA AUC. Full write-up in PDF v3 Technical §12.

![Leave-lab-out fine-tuning](technical/figures/fig21_finetune_leave_lab_out.png)

#### V2.2: self-assessment against AI reporting guidelines and innovation frameworks

We scored V1, V2 and V2.1 against the reporting guidelines that match each stage of AI research, following the stage table used by Vipin Asopa (stage 1–2 development and internal validation, stage 3 external validation: TRIPOD+AI; stage 4 early clinical evaluation: DECIDE-AI; stage 5 randomised trial: CONSORT-AI). ✅ done, 🟡 partly done, ❌ not done.

**Where we are.** Stage 3, half done. The model is transparent and reproducible and has been tested externally, but the external set comes from one patient, and calibration, subgroup fairness and a comparison with pathologists are missing.

##### 13.1 Summary

| Checklist | Result | In one line |
|---|---|---|
| TRIPOD+AI, 27 items (Collins et al., BMJ 2024;385:e078378) | 16 ✅ · 8 🟡 · 3 ❌ | Complete reporting; missing sample-size justification, calibration and fairness |
| PROBAST+AI (Moons et al., BMJ 2025;388:e082505) | Overall high risk of bias | 60 training patients; one external patient |
| Asopa, five questions for evaluating AI research | 1 ✅ · 3 🟡 · 1 ❌ | Clinical need strongest; clinical impact not yet shown |
| DECIDE-AI, SPIRIT-AI, CONSORT-AI | Not yet reached | Next stages |
| Stanford Biodesign | Identify ✅ · Invent 🟡 · Implement 🟡 | |
| IDEAL (McCulloch et al., Lancet 2009) | Stage 0, pre-clinical | |
| NASSS (Greenhalgh et al., JMIR 2017) | 3 complex domains | Condition, organisation, embedding over time |
| NICE Evidence Standards Framework | Tier C; evidence partial | |

##### 13.2 TRIPOD+AI, item by item

| # | Item | Score | Evidence or gap |
|---|---|---|---|
| 1 | Title | 🟡 | Does not state "development and external validation of a prediction model" |
| 2 | Abstract | 🟡 | Executive summary exists, not in TRIPOD+AI for Abstracts form |
| 3 | Background | ✅ | Medical part: up to 21-day fusion test wait, unplanned excision |
| 4 | Objectives | ✅ | Development and external validation |
| 5 | Data source | ✅ | TCGA-SARC; Chai et al. 2026 multi-lab dataset (CC BY 4.0) |
| 6 | Participants | 🟡 | Eligibility given; no table of patient characteristics |
| 7 | Data preparation | ✅ | Tiling, tissue mask, Macenko (notebooks 01, 06) |
| 8 | Outcome | 🟡 | Labels from TCGA; reference standard not described |
| 9 | Predictors | ✅ | ResNet50 features of 224 px tiles |
| 10 | Sample size | ❌ | No justification for 60 patients |
| 11 | Missing data | 🟡 | Six excluded external slides reported; no general rule |
| 12 | Analytical methods | ✅ | Stratified 5-fold CV, seed 42, bootstrap CI, permutation p = 0.002 |
| 13 | Class imbalance | ✅ | Balanced 30/30 |
| 14 | Fairness | ❌ | No performance by sex, age or ethnicity |
| 15 | Model output | 🟡 | P(DDLPS); threshold of 0.5 not justified |
| 16 | Training versus evaluation | ✅ | External differences stated: labs, scanners, one patient (notebook 08) |
| 17 | Ethics | 🟡 | Open data; no statement on approval or exemption |
| 18 | Open science | ✅ | Code, notebooks, lock file and data public; no registered protocol |
| 19 | Patient and public involvement | 🟡 | PPIE plan written; none during development |
| 20 | Participant flow | 🟡 | Counts given (119 to 113); no flow diagram |
| 21 | Model development | ✅ | Notebook 01, sections 6 and 7 |
| 22 | Model specification | ✅ | Full code public |
| 23 | Performance | 🟡 | Discrimination with CI; calibration not reported |
| 24 | Model updating | ✅ | V2.1 fine-tuning (notebook 09) |
| 25 | Interpretation | ✅ | "Stable but stably wrong" |
| 26 | Limitations | ✅ | One external patient; no external DDLPS |
| 27 | Usability in context | ✅ | Clinical implementation part, browser demo |

Item names follow the structure of TRIPOD+AI; they will be checked word for word against the published checklist before any journal submission.

##### 13.3 PROBAST+AI

| Domain | Risk of bias | Reason |
|---|---|---|
| Participants and data | High | TCGA is a US research cohort; one external patient |
| Predictors | Low | H&E is available at referral |
| Outcome | Unclear | TCGA labels; confirmation method not reported |
| Analysis | High | n = 60; no calibration; tiny external sample |
| Overall | High | |
| Applicability | Some concern | Two subtypes; UK population untested |

##### 13.4 Asopa's five questions

| Question | Score | Our answer |
|---|---|---|
| Clinical relevance | ✅ | James Lind Alliance T&O Digital Health priority 3; fusion test up to 21 days |
| Data quality | 🟡 | Trusted public data, not representative of the UK; bias unchecked |
| Methodology | 🟡 | One slide per patient, so no patient-level leakage; no comparison with pathologists |
| Validation | 🟡 | External test across 30 labs done, one patient, and it failed |
| Clinical impact | ❌ | Not yet shown |

##### 13.5 What we fix next

1. **Multi-patient, multi-site external data** from UCL and RNOH, including DDLPS, with whole patients held out.
2. **Calibration, subgroup fairness and a sample-size justification**, partly possible with the current notebooks.
3. **A reader study against pathologists**, which answers "how does it compare with current practice" and opens stage 4 (DECIDE-AI).

Full scoring also in `submission_document_v4.pdf`, Technical §13.

### 3. Implementation in the clinical setting

V1: NHS pathway, DCB0129/0160 clinical safety, a browser demo, a viewer mock-up (Medical part). V2: the external result makes local validation on each site's own staining and scanner a precondition before go-live. It also adds an out-of-distribution flag to the requirements, because the model called an unseen tumour type DDLPS with high confidence.

### 4. Creativity and business acumen

V1: H&E-first triage at the referral stage, the thinnest stage of MSK AI research, with a savings model and business plan (Business case). V2: unchanged. The external failure strengthens the case for the funded step in the plan, which is multi-site training data, over selling the 60-patient model.
