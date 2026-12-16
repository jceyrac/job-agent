"""Typographic apostrophes and ligatures lost upstream become "?" in some Indeed postings (about 2% of the
French ones): the "?" is already in the HTML Indeed's API returns, before any code of ours runs. The scraper
repairs the unambiguous cases (spec 054 bug, staging feedback)."""
import pandas as pd

from core.scrapers.boards._jobspy_helpers import dataframe_to_postings
from core.text_repair import repair_lost_marks


def test_a_lost_apostrophe_after_a_french_elision_letter_is_restored():
    assert repair_lost_marks("Chez nous, l?assurance et d?argent") == "Chez nous, l’assurance et d’argent"
    assert repair_lost_marks("Nous cherchons un expert de l?IA, j?aime, qu?il, jusqu?à, aujourd?hui") == \
        "Nous cherchons un expert de l’IA, j’aime, qu’il, jusqu’à, aujourd’hui"
    assert repair_lost_marks("30 ans d?expérience, d?IA") == "30 ans d’expérience, d’IA"


def test_the_oe_ligature_is_restored_in_the_common_words():
    assert repair_lost_marks("au c?ur de la s?ur, une ?uvre") == "au cœur de la sœur, une œuvre"


def test_english_contractions_are_restored():
    assert repair_lost_marks("we don?t know, it isn?t easy, we?ll see, they?ve, you?re") == \
        "we don’t know, it isn’t easy, we’ll see, they’ve, you’re"


def test_real_question_marks_and_urls_are_left_alone():
    for s in ("Why Join Us?Our team is great", "Is it ok?Yes", "https://x.com/t?a=1&s?e=2", "page?id=3",
              "Vous cherchez ? Nous aussi", "What?", "a ? b", ""):
        assert repair_lost_marks(s) == s


def test_text_that_already_has_the_marks_is_untouched():
    s = "l’assurance et cœur"
    assert repair_lost_marks(s) == s


def test_the_scraper_repairs_the_description_and_the_markdown_alike():
    df = pd.DataFrame([{"title": "PM", "company": "X", "job_url": "https://fr.indeed.com/viewjob?jk=1",
                        "description": "**Mission** : l?assurance au c?ur de d?argent", "location": "Paris, France"}])
    p = dataframe_to_postings(df, "Indeed")[0]
    assert "’" in p.description and "?" not in p.description
    assert p.description_md == "**Mission** : l’assurance au cœur de d’argent"
