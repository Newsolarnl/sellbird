"""Dutch replies, opt-out lines and the language emails are written in.

Same shapes as the French tests in test_compliance_footer.py: a Dutch
"no thanks" or "meld me af" opts out before the model reads it; a Dutch
reply that only sounds like one ("geen interesse in het jaarcontract, wel
in maandelijks") reaches the model; a legal threat goes to a human. Every
business and person here is fictional.
"""

from types import SimpleNamespace

import pydantic
import pytest

from sellbird.agents.handler import (
    OurText,
    _escalates,
    _flat,
    _opt_out_reason,
    reply_language_block,
)
from sellbird.agents.writer import language_block, language_name
from sellbird.config import DUTCH_OPT_OUT_WORDS, ComplianceConfig, WriterConfig
from sellbird.integrations.mail_provider import strip_quoted_reply
from tests.test_compliance_footer import _reply
from tests.test_outbox_native import state  # noqa: F401  (a fixture)

# ── opt-outs ──

@pytest.mark.parametrize("reply", [
    "Nee bedankt.", "nee, bedankt", "Nee dank je", "Nee, dank u wel.",
    "STOP", "Afmelden", "Afmelden aub", "Afmelden graag", "Uitschrijven",
    "Meld me af.", "Meld mij af alstublieft", "Ik wil me afmelden.",
    "Ik wil me graag afmelden voor uw nieuwsbrief", "Graag afmelden.",
    "Kunt u mij verwijderen uit uw bestand?", "Kunt u mij verwijderen?",
    "Wilt u mij afmelden?", "Zou je me willen uitschrijven?",
    "Schrijf me uit.", "Haal me van jullie lijst.", "Verwijder mij uit uw mailinglijst.",
    "Verwijder mijn e-mailadres.",
    "Stop met mailen.", "Hou op met mailen aub", "Hou op met spammen!",
    "Stop met het sturen van deze mails.", "Mail me niet meer.", "Stuur me geen mails meer.",
    "Niet meer mailen graag.", "Niet meer contacteren a.u.b.", "Gelieve mij niet meer te mailen.",
    "Neem geen contact meer met mij op.", "Ik wil geen mails meer ontvangen.",
    "Ik wil niet meer gemaild worden.", "Ik wil niet meer benaderd worden.", "Geen mails meer aub",
    "Geen interesse.", "Geen interesse, bedankt.", "Ik heb geen interesse.",
    "Wij hebben geen interesse, dank u.", "Niet geïnteresseerd.", "Niet geinteresseerd",
    "Wij zijn niet geïnteresseerd.",
    "Goedemiddag, geen interesse. Met vriendelijke groet, Jan",
    "Geen interesse\n\nJan Voorbeeld\nTel. 030-0000000",
    "Geen interesse\n\nVerzonden vanaf mijn iPhone",
])
def test_dutch_opt_outs(reply):
    assert _opt_out_reason(reply, reply) is not None


@pytest.mark.parametrize("reply", [
    # narrowed to one product, or the other way round
    "Geen interesse in een jaarcontract, maar wel in een maandabonnement.",
    "Geen interesse in de batterij, wel in de laadpaal.",
    "Ik ben niet geïnteresseerd in subsidie, wel in de prijs.",
    # someone else, a condition, a question
    "Hij heeft geen interesse, maar ik wel.",
    "Mijn collega is niet geïnteresseerd, maar ik wel.",
    "Mocht ik geen interesse hebben, kan ik dan opzeggen?",
    "Waarom geen interesse? Dit klinkt goed.",
    "Is dat afmelden voor de nieuwsbrief?",
    "Ik wil me niet afmelden.",
    # a time, or another way to reach them
    "Mail me niet voor januari, dan hebben we budget.",
    "Niet meer mailen maar bellen graag.",
    "Neem geen contact op via de telefoon, mail me liever.",
    "Kunt u me afmelden voor het webinar van dinsdag?",
    # something other than our emails
    "Stop met het sturen van papieren facturen.",
    "Stuur me geen papieren post meer, mail is prima.",
    "Kunt u mij verwijderen als contactpersoon en mijn collega toevoegen?",
    "Wij willen stoppen met onze huidige leverancier.",
    "De bushalte is om de hoek, stop daar maar.",
    # thanks, not "no thanks"
    "Nee, bedankt voor de info, maar wat kost het?",
    "Geen probleem, bedankt!",
    "Nee, dat klopt niet: we hebben 40 panelen. Bedankt!",
    # plainly interested
    "Interessant, wat kost het?", "Ja graag, bel me maandag.", "Stuur me de offerte.",
    "Kunt u mij de prijs sturen?",
])
def test_dutch_that_is_not_an_opt_out(reply):
    assert _opt_out_reason(reply, reply) is None


def test_every_dutch_word_an_opt_out_line_can_ask_for_is_caught():
    for word in DUTCH_OPT_OUT_WORDS:
        assert _opt_out_reason(word, word), word


def test_a_long_dutch_reply_is_quick():
    import time
    text = "niet meld me af " * 20000
    started = time.monotonic()
    _opt_out_reason(text, text)
    assert time.monotonic() - started < 2


@pytest.mark.asyncio
async def test_a_dutch_opt_out_reaches_the_handler(state):  # noqa: F811
    status, _ = await _reply(state, "Nee bedankt.")
    assert status == "opted_out"


def test_dutch_mobile_signature_doesnt_hide_a_bare_opt_out():
    reply = "Afmelden\n\nVerzonden vanaf mijn iPhone"
    assert _opt_out_reason(reply, reply)["rule"] == "only_words"
    reply = "STOP\n\nOutlook voor Android downloaden"
    assert _opt_out_reason(reply, reply)["rule"] == "only_words"


def test_our_own_dutch_footer_quoted_back_is_not_an_opt_out():
    line = "Geen interesse? Laat het me weten en ik mail u niet meer."
    ours = OurText([line])
    their = ours.remove(f"Klinkt goed, wat kost het?\n> {line}")
    assert _opt_out_reason(their, "Klinkt goed, wat kost het?") is None


# ── escalation ──

@pytest.mark.asyncio
@pytest.mark.parametrize("body", [
    "Ik schakel mijn advocaat in.",
    "Hier ga ik juridische stappen tegen ondernemen.",
    "Ik doe aangifte bij de politie.",
    "Ik dien een klacht in bij de ACM.",
    "Dit is in strijd met de AVG.",
    "Dit is spam.",
    "Ongevraagde reclame, ik meld u bij de Autoriteit Persoonsgegevens.",
    "U overtreedt artikel 11.7 van de Telecommunicatiewet.",
    "Ik zie u bij de rechter.",
    "U krijgt een ingebrekestelling.",
], ids=["my-lawyer", "legal-steps", "police-report", "acm-complaint", "gdpr", "this-is-spam",
        "privacy-authority", "telecom-act", "see-you-in-court", "notice-of-default"])
async def test_dutch_legal_threats_escalate_without_the_model(state, body):  # noqa: F811
    status, prompts = await _reply(state, body)
    assert status != "opted_out" and prompts == []  # no model call, no auto-reply
    assert len(await state.get_conversations_by_status("needs_human")) == 1


@pytest.mark.parametrize("reply", [
    "Acme klinkt goed, wat kost het?",
    "Mijn dochter zit op de politie-academie.",
    "Wij zijn een advocatenkantoor, past dit bij ons?",
    "Uw mail kwam in mijn spammap, maar klinkt interessant.",
    "Is de installatie AVG-proof?",
])
def test_ordinary_dutch_does_not_escalate(reply):
    assert not _escalates(_flat(reply))


# ── quoted email in a Dutch reply ──

@pytest.mark.parametrize("body", [
    # Gmail
    ("Klinkt goed, stuur de prijs.\n\nOp wo 9 dec 2026 om 10:02 schreef Sellbird <a@example.com>:\n"
     "> Geen interesse? Laat het me weten."),
    # Gmail, the line wrapped
    ("Klinkt goed, stuur de prijs.\n\nOp wo 9 dec 2026 om 10:02 schreef Sellbird\n"
     "<a@example.com>:\n> Geen interesse? Laat het me weten."),
    # Apple Mail
    ("Klinkt goed, stuur de prijs.\n\nOp 9 dec 2026, om 10:02 heeft Sellbird <a@example.com> "
     "het volgende geschreven:\n> Geen interesse? Laat het me weten."),
    # Outlook
    ("Klinkt goed, stuur de prijs.\n\nVan: Sellbird <a@example.com>\n"
     "Verzonden: woensdag 9 december 2026\nAan: Jan\nOnderwerp: hallo\n\n"
     "Geen interesse? Laat het me weten."),
    ("Klinkt goed, stuur de prijs.\n\n-----Oorspronkelijk bericht-----\n"
     "Geen interesse? Laat het me weten."),
], ids=["gmail", "gmail-wrapped", "apple", "outlook", "outlook-original"])
def test_dutch_quote_headers_are_cut(body):
    assert strip_quoted_reply(body) == "Klinkt goed, stuur de prijs."


# ── opt-out lines ──

def test_dutch_opt_out_lines_are_accepted():
    for line in ("Geen interesse? Laat het me weten en ik mail u niet meer.",
                 "Geen interesse? Reageer met 'nee bedankt' en u hoort niets meer van mij.",
                 "Wilt u geen mails meer? Antwoord dan met STOP.",
                 "Liever geen berichten meer? Een kort 'afmelden' is genoeg.",
                 "Past dit niet bij u? Zeg het gerust, dan stop ik met mailen."):
        assert ComplianceConfig(opt_out_line=line).opt_out_line == line


def test_dutch_lines_that_dont_say_it_stops_or_have_a_link_are_refused():
    for bad in ("Met vriendelijke groet!", "Fijne dag nog.", "Bedankt voor het lezen.",
                "Klik hier om je af te melden.",
                "Afmelden: https://example.com/u"):
        with pytest.raises(pydantic.ValidationError):
            ComplianceConfig(opt_out_line=bad)


# ── the language emails are written in ──

def _config(language=""):
    return SimpleNamespace(writer=WriterConfig(language=language))


def test_no_language_set_adds_nothing_to_the_writer_prompt():
    assert language_block(_config()) == ""
    assert language_name(_config()) == ""


@pytest.mark.parametrize("code, name", [("nl", "Dutch"), ("NL", "Dutch"), ("Nederlands", "Nederlands")])
def test_writer_language_names_the_language(code, name):
    assert language_name(_config(code)) == name
    assert f"in {name}," in language_block(_config(code))


def test_replies_answer_in_the_prospects_language():
    assert "language of the prospect's latest message" in reply_language_block(_config())
    assert "If you can't tell, write in Dutch." in reply_language_block(_config("nl"))
    assert "If you can't tell" not in reply_language_block(_config())


def test_a_blank_language_means_none():
    assert WriterConfig(language="   ").language == ""
    assert WriterConfig(language=None).language == ""
    assert WriterConfig(language=" nl ").language == "nl"
