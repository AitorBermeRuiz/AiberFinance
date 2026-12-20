"""What trimming keeps and cuts in any text: a made-up private number among the tokens
a bank's text is made of, at any place. The pinned examples are in
test_trimming_a_text.py; these look for the text nobody thought of.

The texts stay out of the shapes trim is known not to handle, each named where the
strategy avoids it (the "Known limits" of PR #45).
"""

import re

from hypothesis import given, settings
from hypothesis import strategies as st

from aiberfinance.shared.trimming import trim


def digits(count: int) -> st.SearchStrategy[str]:
    return st.text("0123456789", min_size=count, max_size=count)


def written(pattern: str) -> st.SearchStrategy[str]:
    """A text of that shape: '#' is any digit, '@' any capital letter."""
    return st.tuples(
        *(
            digits(1)
            if c == "#"
            else st.sampled_from("BCDFGHJK")
            if c == "@"
            else st.just(c)
            for c in pattern
        )
    ).map("".join)


# Two letters or more: an 8-digit number before a one-letter word is cut as a tax id
# (known limit). The labels of a mandate reference are not words of their own here.
word = st.text("ABEGMORSTaeilnort", min_size=2, max_size=8).filter(
    lambda w: w.upper() not in ("REF", "MANDATO")
)
amount = written("#,##") | written("##,##") | written("###,##") | written("#.###,##")
day = written("##/##") | written("#/##") | written("####-##-##") | written("##-##-####")
time = written("##:##")
# What may touch the private number: an amount, a date and a time are where trimming
# went wrong before.
beside = word | amount | day | time
# A short number of its own right beside a long one is cut with it (known limit): a word
# ending in digits and a masked card stay one token away.
anywhere = beside | st.tuples(word, written("##")).map("".join) | st.just("**0000")

# Never written with dashes or dots, and an IBAN with its prefix in capitals against
# its digits: other ways are not cut (known limit).
private = st.one_of(
    written("#### #### #### ####"),  # a card, grouped
    written("################"),  # and in one run
    written("ES## #### #### #### #### ####"),  # an IBAN, in fours
    written("ES## ####################"),
    written("ES######################"),
    written("#### #### ## ##########"),  # an account in the old form
    written("########@"),  # tax ids: NIF, NIE and CIF
    written("X#######@"),
    written("B########"),
    written("REF. MANDATO ####@@@@####"),  # a mandate reference, with its label
    written("+###########"),  # a phone number
)

# The tokens on one side of the private number: none, or some ending in one that may
# touch it.
before: st.SearchStrategy[list[str]] = st.just([]) | st.tuples(
    st.lists(anywhere, max_size=3), beside
).map(lambda side: [*side[0], side[1]])
after: st.SearchStrategy[list[str]] = st.just([]) | st.tuples(
    beside, st.lists(anywhere, max_size=3)
).map(lambda side: [side[0], *side[1]])
# The tokens to keep, the private number, and the text that holds them all.
texts = st.tuples(before, private, after).map(
    lambda t: (t[0] + t[2], t[1], " ".join([*t[0], t[1], *t[2]]))
)

# Cheap examples: many more than the profile's default.
many = settings(max_examples=settings().max_examples * 10)


@many
@given(texts)
def test_trimming_a_trimmed_text_changes_nothing(
    drawn: tuple[list[str], str, str],
) -> None:
    _, _, text = drawn

    assert trim(trim(text)) == trim(text)


@many
@given(texts)
def test_nothing_of_a_private_number_is_left(drawn: tuple[list[str], str, str]) -> None:
    kept, number, text = drawn

    trimmed = trim(text)

    left = set(number.split()) & set(trimmed.split()) - set(kept)
    assert not left
    assert not re.search(r"\d{10,}", trimmed)


@many
@given(texts)
def test_every_other_token_is_kept_whole_and_in_order(
    drawn: tuple[list[str], str, str],
) -> None:
    kept, _, text = drawn

    assert trim(text) == " ".join(kept)
