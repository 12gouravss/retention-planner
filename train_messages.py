"""Which message for which customer? Six strategies, measured on the same randomised campaign."""
import json

from retention.data import ROOT, load_all_messages
from retention.messages import NONE, predict_visits, strategies, value_per_customer, with_interval

BEST_SINGLE, RULE = "Men's email to everybody", "Women's email only to buyers of women's products"

if __name__ == "__main__":
    x, group, y = load_all_messages()
    chance = predict_visits(x, group, y)
    chosen = strategies(x, chance)
    values = {name: value_per_customer(c, group, y, chance) for name, c in chosen.items()}
    result = {"customers": len(y), "strategies": {
        name: {"visits_per_100": with_interval(v), "emails_per_100": round(float((chosen[name] != NONE).mean() * 100), 1),
               "more_than_best_single": with_interval(v - values[BEST_SINGLE]),
               "more_than_simple_rule": with_interval(v - values[RULE])} for name, v in values.items()}}
    (ROOT / "artifacts" / "message_metrics.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=1))
