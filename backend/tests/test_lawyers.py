"""The lawyer directory ("Find a lawyer") and the free legal help list."""
import csv
import os
import uuid
from types import SimpleNamespace

from app.services import lawyers as directory
from app.services.lawyers import RowProblem, clean_row
from ingest import lawyers as loader
from ingest.seed_demo import DEMO_LAWYERS


def lawyer(**kw):
    base = dict(id=1, name="Adv. Test", specialties=["consumer"], city="Mathura", state="Uttar Pradesh", years_experience=10,
                languages=["Hindi"], phone=None, email=None, website=None, address=None, bio=None, lat=None, lon=None,
                coords_exact=False, bar_council_no=None, source="test", verified=False, active=True)
    base.update(kw)
    return SimpleNamespace(**base)


def _signup(client):
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/auth/signup", json={"name": "Asha Verma", "email": email, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---------- options and free legal help ----------
def test_specialties_and_free_help_are_available_in_both_languages():
    en, hi = directory.specialty_options("en"), directory.specialty_options("hi")
    assert [s["key"] for s in en] == [s["key"] for s in hi] and "consumer" in directory.specialty_keys()
    assert all(any("\u0900" <= ch <= "\u097f" for ch in s["label"]) for s in hi)
    aid_en, aid_hi = directory.legal_aid("en"), directory.legal_aid("hi")
    assert [a["id"] for a in aid_en] == [a["id"] for a in aid_hi] and len(aid_en) >= 5
    assert all(a["verified"] is False for a in aid_en)          # nothing is claimed as checked until a person checks it
    assert all(a["kind"] in ("legal_aid", "helpline", "emergency") for a in aid_en)
    assert all(a["website"] is None or a["website"].startswith("https://") for a in aid_en)
    assert all(any("\u0900" <= ch <= "\u097f" for ch in a["name"] + a["description"]) for a in aid_hi)


def test_language_labels():
    assert directory.language_label("Hindi", "hi") == "हिन्दी" and directory.language_label("Hindi", "en") == "Hindi"
    assert directory.language_label("Santali", "hi") == "Santali"   # unknown names are shown as they are


# ---------- searching ----------
def test_filters():
    rows = [
        lawyer(id=1, name="Adv. Alpha", specialties=["consumer", "rti"], city="Mathura", years_experience=12, languages=["Hindi", "English"]),
        lawyer(id=2, name="Adv. Beta", specialties=["criminal"], city="Agra", years_experience=3, languages=["Hindi"]),
        lawyer(id=3, name="Adv. Gamma", specialties=["consumer"], city="mathura ", years_experience=20, languages=["English"], active=False),
    ]
    ids = lambda **kw: [l.id for l in directory.search(rows, **kw)[1]]  # noqa: E731
    assert ids() == [1, 2]                                   # inactive entries never show
    assert ids(specialty="consumer") == [1] and ids(specialty="family") == []
    assert ids(city="MATHURA") == [1] and ids(city="Delhi") == []
    assert ids(min_experience=10) == [1] and ids(min_experience=0) == [1, 2]
    assert ids(language="english") == [1] and ids(language="Tamil") == []
    assert ids(q="alpha") == [1] and ids(q="ADV beta") == [2] and ids(q="mathura consumer") == [1] and ids(q="mathura criminal") == []
    assert ids(q="a") == [1, 2]                              # a single letter is ignored, not matched everywhere


def test_checked_entries_come_first_then_experience_and_pages():
    rows = [lawyer(id=i, name=f"Adv. {i}", years_experience=i, verified=(i == 1)) for i in range(1, 8)]
    total, first = directory.search(rows, limit=3)
    assert total == 7 and [l.id for l in first] == [1, 7, 6]          # the verified one first, then most experienced
    assert [l.id for l in directory.search(rows, limit=3, offset=3)[1]] == [5, 4, 3]
    assert directory.search(rows, limit=3, offset=9) == (7, [])


def test_cities_and_languages_come_only_from_active_entries():
    rows = [lawyer(city="Agra", languages=["Hindi"]), lawyer(city="Delhi", languages=["English"], active=False), lawyer(city="Agra", languages=["Urdu", "Hindi"])]
    assert directory.cities(rows) == ["Agra"]
    assert [x["key"] for x in directory.languages_in_use(rows, "en")] == ["Hindi", "Urdu"]


def test_serialize_shows_labels_flags_demo_and_never_invents_details():
    out = directory.serialize(lawyer(specialties=["consumer", "not_a_key"], languages=["Hindi"], source="demo", lat=27.5, lon=77.6), "hi")
    assert out["specialties"] == [{"key": "consumer", "label": "उपभोक्ता विवाद"}]      # unknown keys are dropped
    assert out["languages"] == ["हिन्दी"] and out["is_demo"] is True and out["verified"] is False and out["coords_exact"] is False
    plain = directory.serialize(lawyer(), "en")
    assert plain["phone"] is None and plain["lat"] is None and plain["is_demo"] is False and "gender" not in plain


# ---------- checking spreadsheet rows ----------
GOOD = {"name": "Adv. Real Name", "specialties": "consumer;rti", "city": "Mathura", "state": "UP", "years_experience": "12",
        "languages": "Hindi;English", "phone": "9999999999", "email": "a@b.co", "website": "https://example.org",
        "lat": "27.49", "lon": "77.67", "coords_exact": "yes", "source": "State Bar directory", "verified": "yes"}


def test_a_good_row_is_cleaned():
    row = clean_row(GOOD)
    assert row["specialties"] == ["consumer", "rti"] and row["languages"] == ["Hindi", "English"] and row["years_experience"] == 12
    assert row["lat"] == 27.49 and row["coords_exact"] is True and row["verified"] is True
    unchecked = clean_row({"name": "Adv. Someone", "specialties": "consumer", "city": "Agra"})
    assert unchecked["verified"] is False and unchecked["coords_exact"] is False and unchecked["source"] == "unknown"


def test_bad_rows_say_what_is_wrong():
    bad = [
        ({"name": "", "specialties": "consumer", "city": "A"}, "name"),
        ({"name": "Adv. X", "specialties": "consumer", "city": ""}, "city"),
        ({"name": "Adv. X", "specialties": "wizardry", "city": "A"}, "wizardry"),
        ({"name": "Adv. X", "specialties": "", "city": "A"}, "specialties"),
        ({**GOOD, "email": "not-an-email"}, "email"),
        ({**GOOD, "website": "javascript:alert(1)"}, "website"),
        ({**GOOD, "lon": ""}, "lat and lon"),
        ({**GOOD, "lat": "200", "lon": "10"}, "lat"),
        ({**GOOD, "years_experience": "200"}, "years_experience"),
        ({**GOOD, "years_experience": "many"}, "years_experience"),
    ]
    for row, word in bad:
        try:
            clean_row(row)
        except RowProblem as exc:
            assert word in str(exc), (row, exc)
        else:
            raise AssertionError(f"accepted a bad row: {row}")


def test_csv_file_is_read_and_bad_rows_are_skipped(tmp_path):
    path = tmp_path / "lawyers.csv"
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=loader.COLUMNS)
        writer.writeheader()
        writer.writerow({**GOOD})
        writer.writerow({**GOOD, "name": "Adv. Bad Mail", "email": "oops"})
        writer.writerow({**GOOD, "name": "Adv. Second"})
    rows, problems = loader.read_csv(str(path))
    assert [r["name"] for r in rows] == ["Adv. Real Name", "Adv. Second"]
    assert len(problems) == 1 and "row 3" in problems[0] and "email" in problems[0]
    nocols = tmp_path / "x.csv"
    nocols.write_text("name,city\nAdv. A,Agra\n", encoding="utf-8")
    assert "specialties" in loader.read_csv(str(nocols))[1][0]
    assert loader.main(["--template"]) == 0 and loader.main([str(path), "--check"]) == 0


def test_demo_lawyers_are_clearly_fictional_and_valid():
    assert len(DEMO_LAWYERS) >= 6
    for name, specialties, city, state, years, languages, lat, lon in DEMO_LAWYERS:
        assert "fictional" in name.lower()
        row = clean_row({"name": name, "specialties": specialties, "city": city, "years_experience": years, "languages": languages,
                         "lat": lat, "lon": lon, "source": "demo"})
        assert row["phone"] is None and row["verified"] is False and row["coords_exact"] is False


# ---------- the API ----------
def test_the_directory_needs_login(client):
    for path in ("/lawyers", "/lawyers/options", "/legal-aid"):
        assert client.get(path).status_code == 401


def test_search_options_and_free_help_over_the_api(client):
    from app.database import SessionLocal
    from ingest.seed_demo import remove_lawyers, seed_lawyers

    with SessionLocal() as db:
        seed_lawyers(db)
    try:
        h = _signup(client)
        options = client.get("/lawyers/options", headers=h).json()
        assert {"Mathura", "Delhi"} <= set(options["cities"]) and any(s["key"] == "consumer" for s in options["specialties"])
        everyone = client.get("/lawyers?limit=50", headers=h).json()
        assert everyone["total"] >= len(DEMO_LAWYERS) and all(i["is_demo"] and not i["verified"] for i in everyone["items"])
        one = client.get("/lawyers?specialty=consumer&city=Mathura", headers=h).json()
        assert one["total"] == 2 and all("consumer" in [s["key"] for s in i["specialties"]] for i in one["items"])
        assert [i["years_experience"] for i in one["items"]] == [12, 7]            # most experienced first
        assert client.get("/lawyers?min_experience=20", headers=h).json()["total"] == 1
        assert client.get("/lawyers?q=zzzz-nothing", headers=h).json() == {"total": 0, "items": []}
        page = client.get("/lawyers?limit=2&offset=2", headers=h).json()
        assert len(page["items"]) == 2 and page["total"] == everyone["total"]
        assert client.get("/lawyers?specialty=wizardry", headers=h).status_code == 422
        assert client.get("/lawyers?limit=500", headers=h).status_code == 422
        assert client.get("/lawyers?ui=fr", headers=h).status_code == 422
        hindi = client.get("/lawyers?ui=hi&specialty=consumer&city=Mathura", headers=h).json()["items"][0]
        assert any("\u0900" <= ch <= "\u097f" for ch in hindi["specialties"][0]["label"])
        aid = client.get("/legal-aid", headers=h).json()
        assert {a["id"] for a in aid} >= {"nalsa", "dlsa", "consumer_helpline"} and all(a["verified"] is False for a in aid)
    finally:
        with SessionLocal() as db:
            remove_lawyers(db)


def test_inactive_lawyers_are_hidden_and_loading_twice_updates(client):
    from app.database import SessionLocal
    from app.models import Lawyer
    from ingest.seed_demo import remove_lawyers
    from sqlalchemy import select

    unique = f"Adv. Hidden {uuid.uuid4().hex[:6]} (fictional)"
    row = clean_row({"name": unique, "specialties": "tax", "city": "Zzzville", "source": "demo"})
    try:
        with SessionLocal() as db:
            assert loader.upsert(db, [row]) == {"added": 1, "updated": 0}
            assert loader.upsert(db, [{**row, "years_experience": 30}]) == {"added": 0, "updated": 1}
            db.scalar(select(Lawyer).where(Lawyer.name == unique)).active = False
            db.commit()
        h = _signup(client)
        assert client.get("/lawyers?city=Zzzville", headers=h).json()["total"] == 0
        assert "Zzzville" not in client.get("/lawyers/options", headers=h).json()["cities"]
    finally:
        with SessionLocal() as db:
            remove_lawyers(db)
