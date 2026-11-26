---
title: Sarcoma H&E triage demo
emoji: 🔬
colorFrom: blue
colorTo: gray
sdk: static
app_file: index.html
pinned: false
license: mit
---

# Sarcoma H&E triage demo

**Live:** <https://iressa-sarcoma-triage-demo.static.hf.space/> (Hugging Face Space, runs in your browser).

A browser-only demo of the hackathon baseline model. Upload an H&E overview image, or click one of six real TCGA-SARC slides, and the model runs on your machine and returns a subtype probability in a few seconds.

What runs: the exact pipeline of `technical/01_sarcoma_hne_triage.ipynb`. The overview is cut into 224 px tiles, tiles with at least 40 per cent tissue go through a frozen ImageNet ResNet50 (exported to ONNX, int8), tile features are averaged, and a logistic regression head fitted on the 60 TCGA-SARC patients gives p(dedifferentiated liposarcoma) versus leiomyosarcoma. The int8 export shifts probabilities by a few hundredths compared with the notebook.

What it does not do yet: say whether the slide is a sarcoma at all, or recognise the fusion-defined subtypes. Those are the production model's tasks (business case §2). This is a proof of concept, not a clinical tool.

## V2: external multi-lab check (26 November 2026)

The side panel now reports an external robustness check from `technical/08_external_multilab_validation.ipynb`. The same frozen model was run on one leiomyosarcoma tissue block re-stained in up to 31 NHS laboratories and scanned on Aperio and Hamamatsu ([dataset](https://bhchai.com/visualise_scan_stain_efffects/dataset.html), CC BY 4.0; Chai et al., *J Pathol Clin Res* 2026;12(2):e70080, [PMC12932120](https://pmc.ncbi.nlm.nih.gov/articles/PMC12932120/)). It called 0 of 56 slides LMS. No call flipped between scanners in 27 paired labs, with a mean shift of −0.09 and a maximum of 0.23. The model is stable across labs but wrong on this external case, so do not trust it on non-TCGA slides without local validation. Notebook 09 then retrained the head with leave-lab-out splits. With one-patient weighting, held-out laboratories' LMS slides were called correctly at 0.941 ± 0.066, and TCGA out-of-fold AUC fell from 0.822 to 0.783 ± 0.002. All the external LMS slides are one patient, and the demo still runs the V1 model. The figure `v2_external_lms_by_lab.png` is a copy of `technical/figures/fig18_external_lms_by_lab.png`.

## Run locally

```
cd demo
python -m http.server 8765
```

Open <http://localhost:8765/>. Add `?sample=TCGA-3B-A9HL_DDLPS` to the URL to auto-run one bundled slide.

## Files

| Path | What |
|---|---|
| `index.html`, `app.js` | the page and the pipeline, onnxruntime-web from jsDelivr |
| `model/resnet50_int8.onnx` | frozen backbone, 23.7 MB, built by `export_model.py` |
| `model/head.json` | scaler mean and scale, logistic coefficients and intercept |
| `samples/*.jpg` | six TCGA-SARC overviews, three DDLPS and three LMS, from the open GDC portal |
| `export_model.py` | rebuilds `model/` from the notebook's cached features and torchvision weights |

The image never leaves the browser. No server receives it.
