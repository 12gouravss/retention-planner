"""Draft an offer message, check it with fixed rules and ask a person before anything is sent.

The language model only writes the text. It does not decide who gets an offer or how much, and it cannot send anything.
Any OpenAI-compatible service works. Free on your own computer with Ollama:
    export LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=qwen2.5:14b
Without these settings, a fixed template is used.
"""
import os
import re

import httpx

# What we may say about each reason. Reasons without a text are never mentioned to the customer.
TOPICS = {"Contract": "a longer contract that suits you", "MonthlyCharges": "your monthly bill",
          "price_change": "the change in your bill", "TechSupport": "technical support",
          "OnlineSecurity": "online security", "InternetService": "your internet service"}

FORBIDDEN = {
    "talks about the prediction": r"\b(risk|churn|predict\w*|algorithm|model|score|likely to leave|about to leave|profil\w+)\b",
    "makes a promise we cannot keep": r"\b(guarantee\w*|forever|unlimited|for life|always|never pay)\b",
    "puts pressure on the customer": r"\b(last chance|only today|immediately|act now|or else|hurry)\b",
    "mentions a personal trait": r"\b(age|elderly|senior|pensioner|married|wife|husband|children|gender)\b",
    "contains a link": r"(https?://|www\.)",
    # The next four were added after reading 90 real drafts that had passed the rules above.
    "speaks as if it were the customer": r"\b(my (next |first )?bill|suits? me|I('m| am) interested|I (just )?(got|get|received))\b",
    "promises savings": r"\b(sav(e|es|ing|ings) (you |your )?(some )?money|savings|cheaper)\b",
    "leaves a blank to fill in": r"\[[^\]]*\]",
    "sells an upgrade nobody approved": r"\bupgrad\w+\b",
}

SYSTEM = """You write short, friendly customer messages for a telecom company.
You are the company and you write to the customer. Use only the facts you are given. State the credit exactly. Do not invent prices, dates, products or conditions.
Never say that the customer may leave or that a computer selected them. No pressure, no links.
Say that the customer gets the credit by replying to this message. Sign as: your customer team.
Write 40 to 80 words in plain English. Answer with the message only."""


def template(facts: dict) -> str:
    topic = f" If you have questions about {facts['topics'][0]}, our team is happy to help." if facts["topics"] else ""
    return (f"Dear customer, thank you for being with us. As a thank-you, we would like to give you a one-time credit of "
            f"{facts['credit']} euros on your next bill.{topic} If you would like the credit, just reply to this message. "
            f"Kind regards, your customer team")


def check(message: str, facts: dict) -> list[str]:
    """Fixed rules. An empty list means that no rule was broken, not that the text is perfect."""
    problems = [name for name, pattern in FORBIDDEN.items() if re.search(pattern, message, re.IGNORECASE)]
    numbers = {float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", message)}
    if float(facts["credit"]) not in numbers:
        problems.append("does not state the credit")
    if numbers - {float(facts["credit"])}:
        problems.append("contains a number that is not in the facts")
    if not re.search(r"\b(reply|replying|respond\w*|answer)\b", message, re.IGNORECASE):
        problems.append("does not say how to get the credit")
    if not 15 <= len(message.split()) <= 100:
        problems.append("is too short or too long")
    return problems


def ask_model(prompt: str, client=None) -> str:
    client = client or httpx.Client(timeout=300)
    answer = client.post(os.environ["LLM_BASE_URL"].rstrip("/") + "/chat/completions",
                         headers={"Authorization": f"Bearer {os.environ.get('LLM_API_KEY', 'local')}"},
                         json={"model": os.environ["LLM_MODEL"], "temperature": 0.3, "max_tokens": 300,
                               "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]})
    answer.raise_for_status()
    return answer.json()["choices"][0]["message"]["content"].strip()


def draft(facts: dict, ask=None) -> dict:
    """Up to two tries with the language model. If both break a rule or fail, use the template."""
    if ask is None and os.environ.get("LLM_BASE_URL") and os.environ.get("LLM_MODEL"):
        ask = ask_model
    problems: list[str] = []
    if ask:
        prompt = f"Facts: one-time credit of {facts['credit']} euros on the next bill. Topics you may offer help with: " \
                 f"{', '.join(facts['topics']) or 'none'}. The customer accepts by replying."
        for _ in range(2):
            try:
                message = ask(prompt)
            except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
                problems = [f"no usable answer ({type(e).__name__})"]
                break
            problems = check(message, facts)
            if not problems:
                return {"message": message, "written_by": "language model", "rejected_for": []}
            prompt += f"\nYour last text was rejected because it {' and '.join(problems)}. Write a new one."
    return {"message": template(facts), "written_by": "template", "rejected_for": problems}


def make_facts(reasons: list[str], credit: float) -> dict:
    return {"credit": int(credit) if float(credit).is_integer() else credit,
            "topics": [TOPICS[r] for r in reasons if r in TOPICS]}


class Approval:
    """Sends an offer to VierAugen (github.com/12gouravss/vieraugen), where a person decides."""

    def __init__(self, url, key, client=None):
        self.url, self.headers, self.http = url.rstrip("/"), {"x-api-key": key}, client or httpx.Client(timeout=60)

    def ask(self, customer_id, credit, message) -> str:
        # The key makes a repeated call return the same request instead of creating a second offer.
        r = self.http.post(f"{self.url}/actions/retention_offer",
                           headers={**self.headers, "Idempotency-Key": f"offer-{customer_id}"},
                           json={"item": {"customer_id": customer_id, "credit": credit, "message": message}})
        r.raise_for_status()
        return r.json()["id"]

    def status(self, action_id) -> dict:
        r = self.http.get(f"{self.url}/actions/{action_id}", headers=self.headers)
        r.raise_for_status()
        return r.json()

    def send(self, action_id, offer: dict, deliver) -> bool:
        """Calls deliver(offer) only if people approved. Everything else counts as no."""
        if self.status(action_id).get("may_execute") is not True:
            return False
        deliver(offer)
        return True
