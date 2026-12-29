"""See all trained models and switch between them.

    python release.py            # list
    python release.py use 1      # go back to version 1, then restart the API
"""
import sys

from retention.release import history, use

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "use":
        use(sys.argv[2])
    elif len(sys.argv) != 1:
        sys.exit(__doc__)
    for row in history():
        print(f"version {row['version']}   validation AUC {row['valid_auc']:.4f}   {'in use' if row['in_use'] else ''}")
