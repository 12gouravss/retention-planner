"""Find customer groups on the training customers and check them on customers they have never seen."""
import json

import numpy as np
from sklearn.metrics import roc_auc_score

from retention.data import ROOT, TARGET, load, split
from retention.evaluate import bootstrap
from retention.segments import best_size, compare_sizes, grouping, measures, rate_as_score, simple_groups


def main():
    train, _, test = split(load())
    y_train, y_test = train[TARGET].to_numpy(), test[TARGET].to_numpy()
    x, x_test = measures(train), measures(test)

    sizes = compare_sizes(x)
    model = grouping(best_size(sizes)).fit(x)
    old, new = model.predict(x), model.predict(x_test)

    # Largest churn first, so the numbers of the groups always mean the same.
    order = sorted(set(old), key=lambda g: -y_train[old == g].mean())
    groups = []
    for g in order:
        mine = test[new == g]
        groups.append({
            "share": round(float((new == g).mean()), 3), "customers": int((new == g).sum()),
            "left_training": round(float(y_train[old == g].mean()), 3),
            "left_unseen": bootstrap(np.mean, y_test[new == g]),
            "tenure": round(float(mine["tenure"].median())), "bill": round(float(mine["MonthlyCharges"].median()), 2),
            "addons": round(float(mine["addon_count"].mean()), 1),
            "monthly_contract": round(float((mine["Contract"] == "Month-to-month").mean()), 2),
            "no_internet": round(float((mine["InternetService"] == "No").mean()), 2),
            "fiber": round(float((mine["InternetService"] == "Fiber optic").mean()), 2)})

    # Is a group a good way to choose who gets an offer? Compared with a table that needs no model.
    by_group = rate_as_score(old, y_train, new)
    by_table = rate_as_score(simple_groups(train), y_train, simple_groups(test))
    result = {
        "sizes": sizes, "groups": groups,
        "auc_groups": bootstrap(roc_auc_score, y_test, by_group), "auc_simple_table": bootstrap(roc_auc_score, y_test, by_table),
        "table_minus_groups": bootstrap(lambda y, a, b: roc_auc_score(y, b) - roc_auc_score(y, a), y_test, by_group, by_table)}
    (ROOT / "artifacts" / "segment_metrics.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
