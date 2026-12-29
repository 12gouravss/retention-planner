import httpx
import pytest

from retention.agent import Approval, check, draft, make_facts, template

FACTS = make_facts(["Contract", "tenure"], 40)
GOOD = ("Dear customer, thank you for being with us. We would like to give you a one-time credit of 40 euros on your next "
        "bill. If you would like it, just reply to this message. Kind regards, your customer team")


def test_reasons_without_an_approved_text_are_never_used():
    assert FACTS["topics"] == ["a longer contract that suits you"]


def test_good_messages_pass():
    assert check(GOOD, FACTS) == [] and check(template(FACTS), FACTS) == [] and check(template(make_facts([], 40)), make_facts([], 40)) == []


@pytest.mark.parametrize("change, problem", [
    (("40 euros", "50 euros"), "does not state the credit"),
    (("next bill", "next 3 bills"), "number that is not in the facts"),
    (("thank you for being with us", "our model shows that you may leave"), "talks about the prediction"),
    (("one-time credit", "guaranteed credit"), "promise"),
    (("just reply", "reply immediately"), "pressure"),
    (("Dear customer", "Dear senior customer"), "personal trait"),
    (("just reply to this message", "open www.offer.example"), "link"),
])
def test_each_bad_message_is_caught(change, problem):
    assert any(problem in p for p in check(GOOD.replace(*change), FACTS))


def test_model_gets_one_more_try_and_hears_what_was_wrong():
    prompts, answers = [], iter([GOOD.replace("40", "400"), GOOD])
    out = draft(FACTS, ask=lambda p: (prompts.append(p), next(answers))[1])
    assert out["written_by"] == "language model" and out["message"] == GOOD
    assert "does not state the credit" in prompts[1]


def test_template_is_used_when_the_model_keeps_failing_or_is_down():
    out = draft(FACTS, ask=lambda p: "Act now or lose everything!")
    assert out["written_by"] == "template" and out["rejected_for"] and check(out["message"], FACTS) == []

    def down(_):
        raise httpx.ConnectError("no connection")
    assert draft(FACTS, ask=down)["written_by"] == "template"


@pytest.mark.parametrize("answer, sent", [({"may_execute": True}, True), ({"may_execute": False}, False),
                                          ({"status": "approved"}, False), ({"may_execute": "true"}, False)])
def test_nothing_is_sent_without_a_clear_yes(answer, sent):
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=answer)))
    outbox = []
    assert Approval("http://desk", "key", client).send("1", {"customer_id": "A"}, outbox.append) is sent
    assert bool(outbox) is sent


@pytest.mark.parametrize("text, problem", [
    ("Hello! I just got my first 40 euros off my next bill. What would you recommend for a longer contract? Please reply soon, thank you.",
     "speaks as if it were the customer"),
    ("You get a one-time credit of 40 euros on your next bill. A longer contract could save you money. Just reply to this message.", "promises savings"),
    ("You get a one-time credit of 40 euros on your next bill. Would you like to upgrade your internet? Just reply to this message.",
     "sells an upgrade nobody approved"),
    ("We offer you a one-time credit of 40 euros on your next bill. Simply reply to this message. Best regards, [Your Company]",
     "leaves a blank to fill in"),
    ("Great news! You'll get a one-time credit of 40 euros on your next bill. Let us know if you need help.", "does not say how to get the credit"),
])
def test_mistakes_that_real_models_made(text, problem):
    assert problem in check(text, {"credit": 40, "topics": []})
