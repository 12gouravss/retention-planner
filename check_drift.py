"""Part 6: compare new customers with the training data.

    python check_drift.py new_customers.csv     # same columns as data/telco_churn.csv
    python check_drift.py --example             # pretends that prices rose by 25%

Exit code 1 means alarm, so a scheduled job can stop and warn someone.
"""
import sys

import pandas as pd

from retention.data import TARGET, add_features, clean, load_raw, split
from retention.drift import compare


def main(argument):
    train, _, test = split(add_features(clean(load_raw())))
    if argument == "--example":
        raw = load_raw().loc[test.index]
        raw["MonthlyCharges"] *= 1.25
        new = add_features(clean(raw))
    else:
        new = add_features(clean(pd.read_csv(argument)))
    report = compare(train.drop(columns=TARGET), new)
    print(report.head(8).round(3).to_string(index=False))
    alarms = report.loc[report["status"] == "alarm", "feature"].tolist()
    print(f"\nALARM: {', '.join(alarms)} changed a lot. Check the data, then test the model on new outcomes." if alarms
          else "\nNo large change.")
    return int(bool(alarms))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
