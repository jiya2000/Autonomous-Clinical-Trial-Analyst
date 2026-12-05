"""Index actual ClinicalTrials.gov study records; these are not PDF page counts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from app.ingestion.clinical_ingest import index_protocol_markdown


def _trial_to_payload(study: dict) -> dict:
    protocol = study.get("protocolSection", {})
    ident = protocol.get("identificationModule", {})
    title = ident.get("officialTitle") or ident.get("briefTitle") or ident.get("nctId")
    parts = [f"# {title}"]
    modules = [
        ("Summary", protocol.get("descriptionModule", {}).get("briefSummary", "")),
        ("Description", protocol.get("descriptionModule", {}).get("detailedDescription", "")),
        ("Eligibility", protocol.get("eligibilityModule", {}).get("eligibilityCriteria", "")),
        ("Interventions", json.dumps(protocol.get("armsInterventionsModule", {}), ensure_ascii=False)),
        ("Outcomes", json.dumps(protocol.get("outcomesModule", {}), ensure_ascii=False)),
    ]
    for name, text in modules:
        if text and text != "{}":
            parts.append(f"## {name}\n{text}")
    return {"nct_id": ident["nctId"], "title": title, "content": "\n\n".join(parts)}


def ingest_diabetes_trials(path: Path | None = None) -> dict:
    path = path or Path(__file__).resolve().parents[3] / "diabetes_trials.json"
    studies = json.loads(path.read_text())["studies"]
    results = []
    for study in studies:
        payload = _trial_to_payload(study)
        result = index_protocol_markdown(payload["content"], payload["nct_id"],
            source_id="ctgov:" + payload["nct_id"], metadata={"title": payload["title"],
            "parser": "clinicaltrials-json", "source_url": f"https://clinicaltrials.gov/study/{payload['nct_id']}"})
        results.append(result)
        print(f"Indexed {payload['nct_id']}: {result['chunks']} chunks", flush=True)
    report = {"source_type": "study-records", "documents": len(results), "physical_pdf_pages": 0,
              "chunks": sum(r["chunks"] for r in results), "sources": results}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path)
    parser.add_argument("--report", type=Path, default=Path("../docs/study-ingestion-report.json"))
    args = parser.parse_args()
    report = ingest_diabetes_trials(args.input)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2))
    print(f"Indexed {report['documents']} study records, {report['chunks']} chunks")
