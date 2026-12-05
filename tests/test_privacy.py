"""Names reviewers write about themselves are hidden; everything else stays."""

from src.privacy import HIDDEN, hide_names


def test_self_introductions_hidden():
    assert hide_names("Hello, this is KRISHNA I visited today") == f"Hello, this is {HIDDEN} I visited today"
    assert hide_names("My name is Priya Sharma and I loved it") == f"My name is {HIDDEN} and I loved it"
    assert hide_names("Myself Rahul, regular here") == f"Myself {HIDDEN}, regular here"


def test_sign_offs_hidden():
    assert hide_names("Great biryani.\nRegards, Anil") == f"Great biryani.\nRegards, {HIDDEN}"
    assert hide_names("Loved it - Meera") == f"Loved it - {HIDDEN}"


def test_ordinary_words_and_staff_names_kept():
    for text in ["I am very disappointed", "This is The best place", "I am Happy with the food",
                 "The waiter, Sandeep was great", "Thanks to Sandeep for the service, will come again",
                 "This is Meghana's best branch", "biryani was ok", ""]:
        assert hide_names(text) == text


def test_place_name_not_hidden():
    assert hide_names("This is Meghana at its best", exclude_words="Meghana Foods") == \
        "This is Meghana at its best"


def test_phone_numbers_and_emails_hidden():
    assert hide_names("call me on 98450 12345 please") == "call me on [phone hidden] please"
    assert hide_names("+91-9845012345") == "[phone hidden]"
    assert hide_names("mail me at a.b@gmail.com") == "mail me at [email hidden]"
    # prices, years and counts are not phone numbers
    for t in ["paid ₹415 for 2 biryanis in 2026", "waited 40 mins", "table 12, 4 people"]:
        assert hide_names(t) == t
