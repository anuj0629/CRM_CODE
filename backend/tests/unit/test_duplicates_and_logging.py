from __future__ import annotations

from app.core.logging import redact, redact_text
from app.domain.duplicates import CandidateCustomer, find_duplicates, score_pair


def c(id_, first="", last="", email=None, phone=None, city=None, woo=None) -> CandidateCustomer:
    return CandidateCustomer(id=id_, email=email, phone=phone, first_name=first, last_name=last, city=city,
                             woo_customer_id=woo)


class TestScorePair:
    def test_plus_tag_email_and_same_name(self):
        score, reasons = score_pair(c(1, "Priya", "Nair", "priya.nair@example.com"),
                                    c(2, "Priya", "Nair", "priya.nair+orders@example.com"))
        assert score == 100
        assert "Same name" in reasons
        assert any("+tags" in r for r in reasons)

    def test_same_phone_different_formats_and_similar_name(self):
        score, reasons = score_pair(c(1, "Jonathan", "Harper", phone="+1 503 555 0131", city="Portland"),
                                    c(2, "Jon", "Harper", phone="503-555-0131", city="Portland"))
        assert score >= 50
        assert "Same phone number" in reasons
        assert "Same city" in reasons

    def test_unrelated_people_score_zero(self):
        score, reasons = score_pair(c(1, "Emma", "Walker", "emma@example.com", "+1 503 555 0101"),
                                    c(2, "Liam", "Bennett", "liam@example.org", "+44 20 7946 0002"))
        assert score == 0
        assert reasons == []

    def test_city_alone_is_not_a_signal(self):
        score, _ = score_pair(c(1, "A", "B", city="Oslo"), c(2, "C", "D", city="Oslo"))
        assert score == 0


class TestFindDuplicates:
    def test_finds_pairs_and_sorts_by_score(self):
        people = [
            c(1, "Priya", "Nair", "priya.nair@example.com"),
            c(2, "Priya", "Nair", "priya.nair+x@example.com"),
            c(3, "Jonathan", "Harper", phone="503 555 0131"),
            c(4, "Jon", "Harper", phone="(503) 555-0131"),
            c(5, "Emma", "Walker", "emma@example.com"),
        ]
        matches = find_duplicates(people)
        assert [(m.a_id, m.b_id) for m in matches] == [(1, 2), (3, 4)]
        assert matches[0].score >= matches[1].score

    def test_two_woocommerce_accounts_are_never_duplicates(self):
        people = [c(1, "Sam", "Lee", "sam@example.com", woo=10), c(2, "Sam", "Lee", "sam+a@example.com", woo=11)]
        assert find_duplicates(people) == []

    def test_threshold(self):
        people = [c(1, "Ana", "Silva", city="Lyon"), c(2, "Ana", "Silva", city="Lyon")]
        assert find_duplicates(people, threshold=50) == []          # name + city = 40
        assert len(find_duplicates(people, threshold=40)) == 1


class TestRedaction:
    def test_sensitive_keys_masked_recursively(self):
        out = redact({"consumer_secret": "cs_abc", "nested": {"Authorization": "Basic x", "ok": 1},
                      "list": [{"password": "p"}]})
        assert out == {"consumer_secret": "***", "nested": {"Authorization": "***", "ok": 1},
                       "list": [{"password": "***"}]}

    def test_emails_and_keys_masked_in_text(self):
        text = redact_text("user jane.doe@example.com used ck_1234567890abcdef and sk-ant-abcdefghij")
        assert "jane.doe@" not in text
        assert "j***@example.com" in text
        assert "ck_1234567890abcdef" not in text
        assert "sk-ant-abcdefghij" not in text
