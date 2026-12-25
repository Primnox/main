"""The look of cards is the person's to pick, and the model is told of that one and no other."""
import pytest

from primnox2.chat import turns
from primnox2.context import cards, service as context
from primnox2.settings import service as settings


@pytest.fixture(autouse=True)
def calm_again():
    yield
    settings.set_many({cards.SETTING: "", cards.WAY_SETTING: ""})


def told() -> str:
    cid = turns.create_conversation("Dinner")["id"]
    return context.build(cid, "How much was dinner?", budget=32_000).messages[0]["content"]


@pytest.mark.parametrize("look, has, has_not", [
    ("", "lavender", "mango"), ("calm", "lavender", "mango"), ("loud", "mango", "lavender"),
    ("surprise", "one nobody would expect", "mango"), ("off", "Primnox", "Cards: when")])
def test_the_model_designs_inside_the_look_that_was_picked(look, has, has_not):
    assert not settings.set_many({cards.SETTING: look})["rejected"]
    said = told()
    assert has in said and has_not not in said
    assert ("```cards" in said) == (look != "off")


def test_and_for_what_the_cards_are_made_of():
    assert cards.LIQUID not in told() and cards.POURED not in told()
    settings.set_many({cards.SETTING: "loud", cards.WAY_SETTING: "liquid"})
    said = told()
    assert "mango" in said and cards.LIQUID in said and cards.POURED not in said
    settings.set_many({cards.SETTING: "off"})
    assert cards.LIQUID not in told()
    assert cards.WAY_SETTING in settings.set_many({cards.WAY_SETTING: "gas"})["rejected"]


def test_only_a_look_there_is_can_be_picked():
    assert cards.SETTING in settings.set_many({cards.SETTING: "neon"})["rejected"]
    assert cards.prompt("neon") == cards.prompt("calm") == cards.prompt()


def test_no_look_costs_much_more_than_another():
    sizes = [len(cards.prompt(k)) for k in cards.LOOKS]
    assert max(sizes) < 2_300 and max(sizes) - min(sizes) < 300
