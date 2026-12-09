"""Who decides at a Dutch-language small business.

Same shapes as test_people_finder_fr.py, in Dutch: an owner on a card, a
directeur-eigenaar named in a sentence, a founder in "opgericht door", a
customer quoted in a review. Every business and person here is fictional.
"""

import pytest

from sellbird.agents.scout import Scout
from sellbird.collectors import people
from sellbird.collectors.profile import ProfileCollector, title_looks_like_role

detect_people = ProfileCollector(state=None).detect_people

DOMAIN = "voorbeeldinstallatie.test"
SITE = "Voorbeeld Installatie"


def prose(html):
    return [(p["full_name"], p["title"]) for p in people.people_from_prose(html, DOMAIN, SITE)]


# ── names with particles ──

@pytest.mark.parametrize("text, expected", [
    ("Jan van den Berg", ("Jan", "van den Berg")),
    ("Sanne ter Horst", ("Sanne", "ter Horst")),
    ("Pieter van 't Hof", ("Pieter", "van 't Hof")),
    ("Femke de Vries", ("Femke", "de Vries")),
    ("Dhr. Kees de Boer", ("Kees", "de Boer")),
    ("Mevr. Anouk Jansen", ("Anouk", "Jansen")),
    ("Ing. Ruud van Dijk", ("Ruud", "van Dijk")),
])
def test_dutch_names_with_particles_are_names(text, expected):
    assert people.split_person_name(text) == expected


@pytest.mark.parametrize("text", [
    "Over Ons", "Neem Contact Op", "Ons Team", "Offerte Aanvragen", "Zonnepanelen Installeren",
    "Wie Zijn Wij", "Gratis Advies",
])
def test_dutch_headings_are_not_a_person(text):
    assert not people.is_person_name(text)


# ── titles ──

@pytest.mark.parametrize("title", [
    "Eigenaar", "Mede-eigenaar", "Eigenaresse", "Oprichter", "Mede-oprichter", "Oprichtster",
    "Directeur-eigenaar", "Eigenaar-directeur", "DGA", "Directeur-grootaandeelhouder",
    "Algemeen directeur", "Zaakvoerder", "Vennoot", "Firmant",
    "Eigenaar en oprichter",
])
def test_dutch_owner_titles(title):
    assert people.is_owner_title(title)


@pytest.mark.parametrize("title", [
    "Adjunct-directeur", "Plaatsvervangend directeur", "Assistent van de eigenaar",
    "Secretaresse van de directie", "Voormalig eigenaar", "Oud-directeur",
    "Commercieel medewerker", "Monteur", "Projectleider",
])
def test_dutch_titles_that_are_not_the_owner(title):
    assert not people.is_owner_title(title)


@pytest.mark.parametrize("title, targets, expected", [
    ("Eigenaresse", ["Eigenaar"], True),
    ("Eigenaar", ["Owner"], True),
    ("Owner", ["Eigenaar"], True),
    ("Oprichtster", ["Oprichter"], True),
    ("Directeur-eigenaar", ["Eigenaar"], True),
    ("Plaatsvervangend directeur", ["Directeur"], False),
    ("Assistent van de eigenaar", ["Eigenaar"], False),
    ("Monteur", ["Eigenaar", "Directeur"], False),
])
def test_title_matches_dutch_and_feminine(title, targets, expected):
    assert people.title_matches(title, targets) is expected


def test_a_bare_directeur_ranks_high_without_being_taken_for_the_owner():
    # A small Dutch business's "Directeur" usually runs it, but may not own it.
    assert not people.is_owner_title("Directeur")
    assert people.owner_rank("Directeur") > people.owner_rank("Bedrijfsleider")


def test_owner_rank_puts_the_owner_before_the_manager():
    assert people.owner_rank("Directeur-eigenaar") > people.owner_rank("Algemeen directeur") \
        > people.owner_rank("Directeur") > people.owner_rank("Bedrijfsleider") \
        > people.owner_rank("Monteur")
    assert people.owner_rank("DGA") == people.owner_rank("Eigenaar")
    assert people.owner_rank("Vennoot") >= people.owner_rank("Algemeen directeur")


@pytest.mark.parametrize("text", [
    "Directeur-eigenaar", "Eigenaar", "Oprichter", "Bedrijfsleider", "Energieadviseur",
    "Zonnepanelenmonteur",
])
def test_dutch_titles_read_as_roles(text):
    assert title_looks_like_role(text)


@pytest.mark.parametrize("title, expected", [
    ("Eigenaar", "c_suite"),
    ("Directeur-eigenaar", "c_suite"),
    ("Oprichtster", "c_suite"),
    ("DGA", "c_suite"),
    ("Algemeen directeur", "c_suite"),
    ("Adjunct-directeur", "director"),
    ("Voormalig eigenaar", "individual"),
    ("Monteur", "individual"),
    # English unchanged
    ("Owner", "c_suite"),
    ("Operations Manager", "manager"),
])
def test_infer_seniority_reads_dutch(title, expected):
    assert Scout._infer_seniority(None, title) == expected


# ── owners named in sentences ──

@pytest.mark.parametrize("html, expected", [
    ("<p>Voorbeeld Installatie is in 1994 opgericht door Kees de Boer.</p>",
     ("Kees de Boer", "Founder")),
    ("<p>Het bedrijf is in handen van Femke de Vries.</p>", ("Femke de Vries", "Owner")),
    ("<p>Met directeur-eigenaar Jan van den Berg aan het roer groeide het team.</p>",
     ("Jan van den Berg", "Directeur-eigenaar")),
    ("<p>Sanne ter Horst, eigenaar van Voorbeeld Installatie, helpt u graag.</p>",
     ("Sanne ter Horst", "Eigenaar")),
    ("<p>Ruud van Dijk is sinds 2010 eigenaar van het bedrijf.</p>",
     ("Ruud van Dijk", "Eigenaar")),
    ("<p>Pieter Bos richtte het bedrijf op in 1988.</p>", ("Pieter Bos", "Founder")),
    ("<p>Anouk Jansen heeft Voorbeeld Installatie in 2015 opgericht.</p>",
     ("Anouk Jansen", "Founder")),
])
def test_dutch_owner_sentences(html, expected):
    assert prose(html) == [expected]


@pytest.mark.parametrize("html", [
    # a customer who owns another business
    "<p>Femke de Vries, eigenaar van Bakkerij Voorbeeldstad, is zeer tevreden.</p>",
    # a title with no word making it this business's
    "<p>Directeur Ruud van Dijk bezocht de beurs.</p>",
])
def test_dutch_sentences_about_someone_else(html):
    assert prose(html) == []


def test_a_departed_dutch_founder_is_dropped():
    html = ("<p>Voorbeeld Installatie is in 1962 opgericht door Kees de Boer en is nu "
            "in handen van Femke de Vries.</p><p>Kees de Boer is in 2009 overleden.</p>")
    found = people.find_people([("https://voorbeeldinstallatie.test/over-ons", html)], DOMAIN, SITE)
    assert [p["full_name"] for p in found] == ["Femke de Vries"]


def test_first_person_bio_in_dutch():
    html = ("<html><head><title>Sanne ter Horst | Voorbeeld Installatie</title></head><body>"
            "<p>Ik heb het bedrijf in 2012 opgericht na tien jaar als monteur.</p></body></html>")
    assert prose(html) == [("Sanne ter Horst", "Founder")]


# ── a whole team page ──

TEAM_PAGE = """
<nav><a href="/">Home</a> <a href="/contact">Neem contact op</a></nav>
<h2>Ons team</h2>
<div class="card"><h3>Thijs van der Voort</h3><p>Directeur-eigenaar</p></div>
<div><strong>Lotte Smits</strong><br>Commercieel medewerker</div>
<span>Bram de Wit<br>Hoofd montage</span>
<div class="reviews">
  <p>"Netjes geïnstalleerd, echt een aanrader!"</p>
  <p>Ilse Kramer, eigenaresse bij Bakkerij Voorbeeldstad</p>
</div>
"""


def test_dutch_team_page_finds_the_owner_first():
    found = people.find_people([("https://voorbeeldinstallatie.test/ons-team", TEAM_PAGE)],
                               DOMAIN, SITE)
    names = [(p["full_name"], p["title"], p["owner"]) for p in found]
    assert names[0] == ("Thijs van der Voort", "Directeur-eigenaar", True)
    assert "Ilse Kramer" not in [n for n, _, _ in names]


def test_detect_people_flags_dutch_decision_makers():
    by_name = {p["full_name"]: p for p in detect_people(TEAM_PAGE, domain=DOMAIN, site_name=SITE)}
    assert by_name["Thijs van der Voort"]["is_decision_maker"]
    assert not by_name.get("Lotte Smits", {}).get("is_decision_maker")
    assert "Ilse Kramer" not in by_name


def test_a_quoted_customer_with_a_dutch_title_is_not_staff():
    assert people.title_names_other_org("Eigenaresse bij Bakkerij Voorbeeldstad", DOMAIN, SITE)
    assert people.title_names_other_org("Eigenaar van Bakkerij Voorbeeldstad", DOMAIN, SITE)
    assert not people.title_names_other_org("Eigenaar van Voorbeeld Installatie", DOMAIN, SITE)
    assert not people.title_names_other_org("Eigenaar en oprichter", DOMAIN, SITE)


def test_name_and_title_on_one_line_with_a_particle():
    html = "<p>Jan van den Berg, Eigenaar</p>"
    found = people.people_from_lines(html, DOMAIN, SITE)
    assert [(p["full_name"], p["title"]) for p in found] == [("Jan van den Berg", "Eigenaar")]


# ── which pages to read ──

def test_menu_links_follow_dutch_team_and_about_pages():
    nav = ('<a href="/over-ons">Over ons</a><a href="/ons-team">Ons team</a>'
           '<a href="/contact">Contact</a><a href="/nieuws/subsidie-2026">Nieuws</a>'
           '<a href="/vacatures">Vacatures</a><a href="/diensten/warmtepompen">Warmtepompen</a>')
    links = people.menu_links(nav, "https://voorbeeldinstallatie.test/")
    assert links[:2] == ["https://voorbeeldinstallatie.test/ons-team",
                         "https://voorbeeldinstallatie.test/over-ons"]
    assert not any("nieuws" in link or "vacatures" in link for link in links)
