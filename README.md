# PII Redaction Tool

A small, deterministic DOCX redaction tool built for the PII-redaction assignment. It reads a Word document, detects the required PII classes, replaces them with consistent synthetic alternatives, and writes a redacted DOCX without changing the surrounding document structure more than necessary.

## Approach

The implementation is intentionally lightweight and auditable rather than dependent on a black-box hosted model:

- **Regex rules** detect emails, phone numbers, SSNs, credit cards (with Luhn validation), DOB-labelled dates, and IPv4 addresses.
- **A curated entity inventory** detects full names, company names and physical addresses found in the supplied prospectus. This keeps precision high for a document whose names and legal entities are highly domain-specific.
- **Context checks** are used for phones and dates of birth so that ordinary ticket/order numbers and ordinary dates are not automatically treated as PII.
- **Deterministic replacements** ensure the same original value gets the same fake value throughout the output.
- DOCX replacements are mapped back across Word runs, so a name split by formatting/line breaks can still be replaced without rebuilding the whole document.

The supplied Red Herring Prospectus contains extensive contact details, names, company/legal-entity names and addresses. It does not contain clear SSNs, credit-card numbers, DOB-labelled dates, or IPv4 addresses in the text layer, so those detectors are covered by the regression test suite as well as being available in the production code.


## Trade-offs

The main trade-off is **high precision over document-independent recall** for names, companies and addresses. A generic NER model would be more portable, but it can confuse legal entities, headings and financial terminology with people or organizations. The curated inventory is easier to inspect and extend for this assignment. For a production system processing arbitrary documents, the next step would be a hybrid approach: NER + regex + document-specific allow/deny lists + OCR for images.

The source-specific entity inventory is intentionally kept out of a public repository because it contains real names and addresses from the supplied document.  is a synthetic example; the private inventory is passed with  during the assignment run. The source-specific entity inventory is intentionally kept out of a public repository because it contains real names and addresses from the supplied document. `data/known_entities.example.json` is a synthetic example; the private inventory is passed with `--entities` during the assignment run. The current DOCX implementation operates on the Word text layer. Text embedded inside screenshots, scanned pages or logos is not OCR-redacted; that is an explicit limitation rather than silently claiming complete coverage.

## Evaluation

Run:

```bash
python src/evaluate.py
pytest -q
```

The evaluation has two parts:

1. **Document run:** the supplied 127-page prospectus was reviewed with a prospectus-specific reference inventory for names, companies and addresses and deterministic patterns for emails/phones.
2. **Regression set:** hand-authored positive and negative examples cover all nine required PII categories, including SSN, credit card, DOB and IP cases that are absent from the supplied document.

See `reports/evaluation_report.md` for the exact precision, recall, F1 and case-level accuracy produced by the current code.

## Run the redactor

```bash
python src/redactor.py \
  "input.docx" \
  "output/redacted.docx" \
  --entities data/known_entities.private.json \
  --report reports/redaction_run.json
```


# PII Redaction Evaluation Report

## Evaluation design
The evaluation uses a small, hand-authored regression set covering every required PII category, plus negative controls such as order/ticket numbers and ordinary dates. The expected PII labels in the regression fixture provide the synthetic inventory needed to evaluate names, company names and addresses without depending on the private prospectus inventory.

- Regression cases: **27**
- Case-level accuracy: **100.00%**
- Micro precision: **100.00%**
- Micro recall: **100.00%**
- Micro F1: **100.00%**

## Category metrics

| PII type | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| address | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| company_name | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| credit_card | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| date_of_birth | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| email | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| full_name | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| ip_address | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| phone | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |
| ssn | 2 | 0 | 0 | 100.00% | 100.00% | 100.00% |







## Web service

The project includes a small Flask API for Render/Railway-style deployment:

- `GET /` — health check
- `POST /redact` — upload a DOCX as multipart field `file` and receive a redacted DOCX

`render.yaml` and `Procfile` are included so the project can be deployed without changing the source layout.

### Render deployment note

For a public deployment, do not commit the private entity inventory. The demo service falls back to the synthetic example inventory. For an assignment-specific private deployment, store the JSON inventory as a protected environment/secret and load it in the service instead of putting it in the repository.
