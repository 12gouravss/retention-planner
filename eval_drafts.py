"""How good are the drafts of a real language model? Start one first, for example with Ollama:

    export LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=qwen2.5:7b
    python eval_drafts.py 30        # a second number picks other customers: python eval_drafts.py 30 2

Writes every draft to artifacts/drafts_<model>.csv, so that a person can read them. The rules can't judge everything.
"""
import json
import os
import re
import sys
import time
from collections import Counter

import pandas as pd

from retention.agent import ask_model, check, draft, make_facts
from retention.data import ROOT


def main(count, seed=1):
    if not (os.environ.get("LLM_BASE_URL") and os.environ.get("LLM_MODEL")):
        sys.exit(__doc__)
    customers = pd.read_csv(ROOT / "artifacts" / "customers.csv", keep_default_na=False).nlargest(400, "risk").sample(count, random_state=seed)
    rows, first_problems = [], Counter()
    for i, reasons in enumerate(customers["reasons"]):
        facts, tries = make_facts(reasons.split(";"), [25, 40, 55][i % 3]), []

        def ask(prompt, tries=tries):
            tries.append(ask_model(prompt))
            return tries[-1]

        start = time.perf_counter()
        result = draft(facts, ask)
        problems = check(tries[0], facts) if tries else ["no answer"]
        first_problems.update(problems)
        rows.append({"credit": facts["credit"], "topics": "; ".join(facts["topics"]), "tries": len(tries), "written_by": result["written_by"],
                     "seconds": round(time.perf_counter() - start, 1), "first_problems": "; ".join(problems), "first_try": tries[0] if tries else "",
                     "final": result["message"]})
    out = pd.DataFrame(rows)
    by_model = out["written_by"] == "language model"
    summary = {"model": os.environ["LLM_MODEL"], "drafts": count, "fine_at_first_try": int((out["first_problems"] == "").sum()),
               "fine_after_second_try": int(by_model.sum()), "template_used": int((~by_model).sum()),
               "median_seconds": float(out["seconds"].median()), "first_problems": dict(first_problems)}
    name = re.sub(r"\W+", "-", summary["model"])
    out.to_csv(ROOT / "artifacts" / f"drafts_{name}.csv", index=False)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(*(int(a) for a in sys.argv[1:] or ["30"]))
