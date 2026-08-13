from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from docx import Document


@dataclass(frozen=True)
class Match:
    start: int
    end: int
    kind: str
    value: str


EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
IP_RE = re.compile(r"\b(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}\b")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CC_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
DATE_RE = re.compile(
    r"\b(?:"
    r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|"
    r"Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}"
    r")\b",
    re.I,
)

# Indian/international telephone forms. We deliberately require either +country-code
# or a nearby phone label for 10-digit numbers to avoid treating DIN/registration
# numbers and postal codes as phone numbers.
PHONE_RE = re.compile(
    r"(?<!\d)(?:"
    r"\+\s?91[\s.-]?(?:\(\d{2,4}\)|\d{2,4})[\s.-]?\d{3,4}[\s.-]?\d{3,4}|"
    r"\+?\s?91[\s.-]?\d{10}|"
    r"0\d{2}[-\s]?\d{8}|"
    r"\d{10}"
    r")(?!\d)"
)
PHONE_CONTEXT_RE = re.compile(r"(?i)(?:telephone|tel\.?|phone|mobile|contact\s*no\.?)")
PHONE_LABEL_RE = re.compile(r"(?i)(?:telephone|tel\.?|phone|mobile|contact\s*no\.?)\s*[:\-]?[^\n]{0,140}")

# Legal-entity suffixes make a high-precision company detector for this prospectus.
COMPANY_RE = re.compile(
    r"\b[A-Z][A-Za-z&.\-]*(?:\s+[A-Z][A-Za-z&.\-]*){0,10}\s+"
    r"(?:Private\s+Limited|Limited|LLP|Bank(?:\s+Limited)?|Corporation|Foundation|Trust)\b"
)

ADDRESS_CONTEXT_RE = re.compile(
    r"(?i)(?:registered\s+office|corporate\s+office|address|contact\s+details|"
    r"residential\s+address|office\s+of|situated\s+at|located\s+at)"
)

DOB_CONTEXT_RE = re.compile(r"(?i)(?:date\s+of\s+birth|dob|born\s+on)\b")


def load_entities(path: Path) -> dict[str, list[str]]:
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return {k: list(v) for k, v in data.items()}


def _find_known(text: str, values: Iterable[str], kind: str) -> list[Match]:
    matches: list[Match] = []
    for value in sorted(set(values), key=len, reverse=True):
        if not value:
            continue
        parts = re.split(r"\s+", value.strip())
        pattern = re.compile(r"\s+".join(re.escape(part) for part in parts), re.I)
        for m in pattern.finditer(text):
            matches.append(Match(m.start(), m.end(), kind, m.group(0)))
    return matches


def detect(text: str, entities: dict[str, list[str]]) -> list[Match]:
    matches: list[Match] = []

    for m in EMAIL_RE.finditer(text):
        matches.append(Match(m.start(), m.end(), "email", m.group(0)))

    for m in IP_RE.finditer(text):
        left = text[max(0, m.start() - 30):m.start()]
        if re.search(r"(?i)\bversion\s*$", left):
            continue
        matches.append(Match(m.start(), m.end(), "ip_address", m.group(0)))

    for m in SSN_RE.finditer(text):
        matches.append(Match(m.start(), m.end(), "ssn", m.group(0)))

    # Credit cards: only keep 13-19 digit candidates that pass a Luhn check.
    for m in CC_RE.finditer(text):
        raw = re.sub(r"[ -]", "", m.group(0))
        if 13 <= len(raw) <= 19 and luhn_valid(raw):
            matches.append(Match(m.start(), m.end(), "credit_card", m.group(0)))

    for m in DATE_RE.finditer(text):
        left = text[max(0, m.start() - 80):m.start()]
        if DOB_CONTEXT_RE.search(left):
            matches.append(Match(m.start(), m.end(), "date_of_birth", m.group(0)))

    for m in PHONE_RE.finditer(text):
        candidate = m.group(0).strip()
        digits = re.sub(r"\D", "", candidate)
        left = text[max(0, m.start() - 100):m.start()]
        is_country_phone = candidate.lstrip().startswith("+")
        is_context_phone = bool(PHONE_CONTEXT_RE.search(left))
        if (is_country_phone and 10 <= len(digits) <= 13) or (is_context_phone and 10 <= len(digits) <= 13):
            matches.append(Match(m.start(), m.end(), "phone", m.group(0)))

    matches.extend(_find_known(text, entities.get("person_names", []), "full_name"))
    matches.extend(_find_known(text, entities.get("addresses", []), "address"))
    matches.extend(_find_known(text, entities.get("company_names", []), "company_name"))

    return resolve_overlaps(matches)


def resolve_overlaps(matches: list[Match]) -> list[Match]:
    # Prefer structured PII and longer spans. This prevents a person's name inside
    # an address/company name from creating nested replacements.
    priority = {
        "address": 100,
        "email": 90,
        "phone": 80,
        "ssn": 80,
        "credit_card": 80,
        "ip_address": 80,
        "date_of_birth": 80,
        "company_name": 60,
        "full_name": 50,
    }
    ordered = sorted(matches, key=lambda m: (priority.get(m.kind, 0), m.end - m.start), reverse=True)
    chosen: list[Match] = []
    for candidate in ordered:
        if any(candidate.start < x.end and x.start < candidate.end for x in chosen):
            continue
        chosen.append(candidate)
    return sorted(chosen, key=lambda m: m.start)


def luhn_valid(value: str) -> bool:
    total = 0
    parity = len(value) % 2
    for i, ch in enumerate(value):
        n = int(ch)
        if i % 2 == parity:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


class ReplacementMap:
    def __init__(self) -> None:
        self.maps: dict[str, dict[str, str]] = {k: {} for k in [
            "full_name", "email", "phone", "company_name", "address", "ssn",
            "credit_card", "date_of_birth", "ip_address"
        ]}
        self.counters = {k: 0 for k in self.maps}
        self.name_pool = [
            "Aarav Mehta", "Priya Nair", "Rohan Kapoor", "Neha Sharma", "Vikram Rao",
            "Ananya Iyer", "Kabir Malhotra", "Meera Shah", "Arjun Desai", "Ishita Menon",
        ]
        self.company_pool = [
            "Northstar Components Limited", "BlueRiver Industries Private Limited",
            "Summit Advisory LLP", "Cedarline Finance Limited", "Maplecrest Holdings Private Limited",
            "Harborview Bank Limited", "Silveroak Technologies Private Limited",
        ]
        self.address_pool = [
            "101 Example Avenue, Pune – 411001, Maharashtra, India",
            "42 Market Road, Mumbai – 400001, Maharashtra, India",
            "18 Lakeview Street, Bengaluru – 560001, Karnataka, India",
            "7 Parkside Lane, Hyderabad – 500001, Telangana, India",
        ]

    def get(self, kind: str, original: str) -> str:
        key = original.strip()
        if key in self.maps[kind]:
            return self.maps[kind][key]
        self.counters[kind] += 1
        n = self.counters[kind]
        if kind == "full_name":
            replacement = self.name_pool[(n - 1) % len(self.name_pool)]
        elif kind == "email":
            replacement = f"redacted.user{n}@example.com"
        elif kind == "phone":
            replacement = f"+91 90000 {n:05d}"[-15:]
        elif kind == "company_name":
            replacement = self.company_pool[(n - 1) % len(self.company_pool)]
        elif kind == "address":
            replacement = self.address_pool[(n - 1) % len(self.address_pool)]
        elif kind == "ssn":
            replacement = f"000-00-{n:04d}"
        elif kind == "credit_card":
            replacement = f"4111 1111 1111 {1110 + n:04d}"
        elif kind == "date_of_birth":
            replacement = f"January {n if n <= 28 else ((n - 1) % 28) + 1}, 1990"
        elif kind == "ip_address":
            replacement = f"198.51.100.{n}"
        else:
            replacement = f"[REDACTED-{kind.upper()}-{n}]"
        self.maps[kind][key] = replacement
        return replacement


def replace_text_in_paragraph(paragraph, replacer: ReplacementMap, entities: dict[str, list[str]]) -> list[Match]:
    runs = paragraph.runs
    if not runs:
        return []
    full = "".join(r.text for r in runs)
    matches = detect(full, entities)
    if not matches:
        return []

    # Work right-to-left so character offsets remain valid for untouched spans.
    for m in sorted(matches, key=lambda x: x.start, reverse=True):
        replacement = replacer.get(m.kind, m.value)
        offsets = []
        pos = 0
        for idx, run in enumerate(runs):
            start, end = pos, pos + len(run.text)
            offsets.append((idx, start, end))
            pos = end

        first = next((x for x in offsets if x[1] <= m.start < x[2]), None)
        last = next((x for x in offsets if x[1] < m.end <= x[2]), None)
        if first is None or last is None:
            continue
        fi, fs, fe = first
        li, ls, le = last
        if fi == li:
            local_start = m.start - fs
            local_end = m.end - fs
            runs[fi].text = runs[fi].text[:local_start] + replacement + runs[fi].text[local_end:]
        else:
            first_local = m.start - fs
            last_local = m.end - ls
            runs[fi].text = runs[fi].text[:first_local] + replacement
            for j in range(fi + 1, li):
                runs[j].text = ""
            runs[li].text = runs[li].text[last_local:]
    return matches


def iter_paragraphs(doc: Document):
    for p in doc.paragraphs:
        yield p
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                yield from cell.paragraphs
                for nested in cell.tables:
                    for nrow in nested.rows:
                        for ncell in nrow.cells:
                            yield from ncell.paragraphs
    for section in doc.sections:
        for hf in [section.header, section.first_page_header, section.even_page_header,
                   section.footer, section.first_page_footer, section.even_page_footer]:
            for p in hf.paragraphs:
                yield p
            for table in hf.tables:
                for row in table.rows:
                    for cell in row.cells:
                        yield from cell.paragraphs


def redact_docx(input_path: Path, output_path: Path, entities_path: Path, report_path: Path | None = None) -> dict[str, int]:
    doc = Document(input_path)
    entities = load_entities(entities_path)
    replacer = ReplacementMap()
    counts = {k: 0 for k in replacer.maps}

    for paragraph in iter_paragraphs(doc):
        matches = replace_text_in_paragraph(paragraph, replacer, entities)
        for m in matches:
            counts[m.kind] += 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output_path)

    if report_path:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps({"redactions": counts, "mappings": replacer.maps}, indent=2), encoding="utf-8")
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="PII redaction for DOCX files")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    default_entities = Path(__file__).parents[1] / "data" / "known_entities.json"
    if not default_entities.exists():
        default_entities = Path(__file__).parents[1] / "data" / "known_entities.example.json"
    parser.add_argument("--entities", type=Path, default=default_entities)
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args()
    counts = redact_docx(args.input, args.output, args.entities, args.report)
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
