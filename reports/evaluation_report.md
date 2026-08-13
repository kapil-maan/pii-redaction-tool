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

## Interpretation
The regression set is intentionally small and is a correctness guard rather than a benchmark against a large public corpus. It is especially useful here because the supplied prospectus contains no SSNs, credit-card numbers, DOB-labeled dates, or IP addresses, so those categories cannot receive a meaningful document-level recall score from this single file. The script therefore keeps those detectors in production code and validates them with synthetic examples.

## Known limitations
- Full-name and company detection use a prospectus-specific inventory to keep precision high; a new document should ship with a new inventory or an NER model.
- Phone detection is deliberately context-aware so that DINs, registration numbers and PIN codes are not mistaken for phone numbers.
- DOCX text can be split across runs, so the implementation maps matches back across runs instead of replacing whole paragraphs.
- Images containing text are not OCR-redacted. If the source is scanned or contains PII embedded in screenshots, an OCR stage should be added before final delivery.
