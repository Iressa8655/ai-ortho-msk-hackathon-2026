"""從公開的 GDC API 抓 60 位 TCGA-SARC 病人的臨床資料（不用登入）。

用途：TRIPOD+AI item 6（病人特徵表）和 item 14（fairness，分組表現）。
"""

import json
import urllib.request

import pandas as pd

GDC = "https://api.gdc.cancer.gov/cases"
FIELDS = ",".join([
    "submitter_id",
    "demographic.gender",
    "demographic.sex_at_birth",
    "demographic.race",
    "demographic.ethnicity",
    "demographic.age_at_index",
    "diagnoses.site_of_resection_or_biopsy",
    "diagnoses.tissue_or_organ_of_origin",
])


def fetch_cases(case_ids):
    """用 submitter_id 一次查回所有病人，回傳 DataFrame。"""
    filters = {"op": "in", "content": {"field": "submitter_id", "value": list(case_ids)}}
    body = json.dumps({
        "filters": filters,
        "fields": FIELDS,
        "format": "JSON",
        "size": len(case_ids),
    }).encode()
    request = urllib.request.Request(
        GDC, data=body, headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        hits = json.load(response)["data"]["hits"]
    rows = []
    for hit in hits:
        demo = hit.get("demographic", {}) or {}
        diag = (hit.get("diagnoses") or [{}])[0]
        rows.append({
            "case": hit["submitter_id"],
            "sex": demo.get("gender") or demo.get("sex_at_birth"),
            "race": demo.get("race"),
            "ethnicity": demo.get("ethnicity"),
            "age": demo.get("age_at_index"),
            "site": diag.get("site_of_resection_or_biopsy"),
            "organ": diag.get("tissue_or_organ_of_origin"),
        })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    cohort = pd.read_csv("data/cohort.csv")
    clinical = fetch_cases(cohort["case"].unique())
    clinical.to_csv("data/tcga_clinical.csv", index=False)
    print(len(clinical), "cases")
    print(clinical.describe(include="all").T[["count", "unique", "top"]])
