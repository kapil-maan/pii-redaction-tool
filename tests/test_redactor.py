from pathlib import Path
import sys

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))

from redactor import detect, load_entities  # noqa: E402


ENTITIES = load_entities(ROOT / "data" / "known_entities.json")


def kinds(text):
    return {(m.kind, m.value) for m in detect(text, ENTITIES)}


def test_email():
    assert ("email", "john.doe@example.com") in kinds("Email: john.doe@example.com")


def test_phone_requires_context():
    assert not any(k == "phone" for k, _ in kinds("Ticket 1234567890"))
    assert ("phone", "+91 22 40094400") in kinds("Telephone: +91 22 40094400")


def test_ssn_and_credit_card():
    assert ("ssn", "123-45-6789") in kinds("SSN: 123-45-6789")
    assert ("credit_card", "4111 1111 1111 1111") in kinds("Card: 4111 1111 1111 1111")


def test_dob_requires_label():
    assert ("date_of_birth", "January 12, 1990") in kinds("Date of Birth: January 12, 1990")
    assert not any(k == "date_of_birth" for k, _ in kinds("Meeting date: January 12, 1990"))


def test_ip():
    assert ("ip_address", "203.0.113.42") in kinds("Client IP: 203.0.113.42")
