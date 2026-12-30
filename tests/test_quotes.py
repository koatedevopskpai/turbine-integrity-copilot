from __future__ import annotations

import pytest

from turbine_integrity_copilot.agents.quotes import resolve
from turbine_integrity_copilot.retrieval.store import load_passages

PASSAGE = (
    "Safe work matters. Never work on equipment that is energised. "
    "You should not: \u25a0 enter a tank without a permit; \u25a0 work alone inside it."
)


def test_a_fragment_is_widened_to_the_whole_sentence():
    assert resolve("work on equipment that is energised", PASSAGE) == (
        "Never work on equipment that is energised."
    )


def test_a_list_item_keeps_the_line_that_introduces_it():
    shown = resolve("enter a tank without a permit", PASSAGE)
    assert shown.startswith("You should not:") and "without a permit" in shown


@pytest.mark.parametrize(
    "quote",
    [
        "Always work on equipment that is energised",
        "work on equipment that is energised safely",
        "tank permit",
        "ever work on equip",
    ],
)
def test_text_that_is_not_in_the_source_word_for_word_is_refused(quote):
    assert resolve(quote, PASSAGE) is None


def test_sentences_cut_by_the_passage_edge_are_refused():
    assert resolve("be replaced while energised", "be replaced while energised. Next.") is None
    assert resolve("Do not ever remove the", "Stop. Do not ever remove the") is None
    # A list item whose introduction is in another passage.
    assert resolve("enter a tank alone", "\u25a0 enter a tank alone;") is None


def test_a_trailing_page_number_does_not_make_a_sentence_look_cut_off():
    text = "Intro. They should have access to first aid. 10"
    assert (
        resolve("should have access to first aid", text) == "They should have access to first aid."
    )


def test_the_source_wording_is_returned_not_the_model_wording():
    assert resolve("NEVER WORK ON equipment", PASSAGE).startswith("Never work on")


def test_quotes_resolve_against_the_real_corpus():
    passages = {p.chunk_id: p.text for p in load_passages("documents")}
    shown = resolve(
        "you should provide training, supervision, monitoring and support",
        passages["hse-indg73#001"],
    )
    assert shown == (
        "As an employer, you should provide training, supervision, monitoring and support "
        "for lone workers."
    )


def test_a_leftover_heading_does_not_hide_a_complete_first_sentence():
    passage = "isolation 49 For adequate isolation, use a suitable device. Then lock it off."
    assert resolve("use a suitable device", passage) == (
        "For adequate isolation, use a suitable device."
    )


def test_a_first_sentence_cut_in_half_is_still_rejected():
    passage = "not be energised unless the Safety Officer agrees. Lock it off."
    assert resolve("unless the Safety Officer agrees", passage) is None


@pytest.mark.parametrize(
    "quote",
    [
        "38 Faults often happen during testing.",
        "Work is planned. 39 Faults often happen during testing.",
    ],
)
def test_a_quote_copied_with_its_page_number_is_found(quote):
    passage = "Work is planned. 39 Faults often happen during testing. Stop the job."
    shown = resolve(quote, passage)
    assert shown and "Faults often happen during testing." in shown
    assert "39" not in shown


def test_dropping_a_page_number_does_not_accept_different_words():
    passage = "Work is planned. Faults rarely happen during testing."
    assert resolve("38 Faults often happen during testing.", passage) is None
