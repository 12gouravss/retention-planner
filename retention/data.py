"""Load, clean and split the customer data."""
import hashlib
from pathlib import Path

import httpx
import pandas as pd
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parents[1]
SEED = 42
TARGET = "churned"

ADDONS = ["OnlineSecurity", "OnlineBackup", "DeviceProtection", "TechSupport", "StreamingTV", "StreamingMovies"]
NUMERIC = ["tenure", "MonthlyCharges", "TotalCharges", "addon_count", "price_change"]
CATEGORICAL = ["PhoneService", "MultipleLines", "InternetService", *ADDONS, "Contract", "PaperlessBilling", "PaymentMethod"]
FEATURES = NUMERIC + CATEGORICAL


def load_raw() -> pd.DataFrame:
    return pd.read_csv(ROOT / "data" / "telco_churn.csv")


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    # 11 customers have a blank total. All have tenure 0: they joined this month and paid nothing yet.
    df["TotalCharges"] = pd.to_numeric(df["TotalCharges"], errors="coerce").fillna(0.0)
    if "Churn" in df:
        df[TARGET] = (df["Churn"] == "Yes").astype(int)
    # Personal traits should not decide who gets an offer.
    personal = ["Churn", "gender", "SeniorCitizen", "Partner", "Dependents"]
    return df.drop(columns=[c for c in personal if c in df])


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["addon_count"] = (df[ADDONS] == "Yes").sum(axis=1)
    # This month's bill minus the average bill so far. Positive means the customer pays more than before.
    average_bill = df["TotalCharges"] / df["tenure"].clip(lower=1)
    df["price_change"] = (df["MonthlyCharges"] - average_bill).where(df["tenure"] > 0, 0.0)
    return df


def load() -> pd.DataFrame:
    return add_features(clean(load_raw()))


def split(df: pd.DataFrame):
    """60% to train, 20% to choose and calibrate the model, 20% to test it once at the end."""
    rest, test = train_test_split(df, test_size=0.20, stratify=df[TARGET], random_state=SEED)
    train, valid = train_test_split(rest, test_size=0.25, stratify=rest[TARGET], random_state=SEED)
    return train, valid, test


CAMPAIGN_URL = "https://hillstorm1.s3.us-east-2.amazonaws.com/hillstorm_no_indices.csv.gz"      # copy used by scikit-uplift
CAMPAIGN_SHA256 = "bab6578f60db5d792f1c2372c502f029152a5249cf5ea84390f3b7f885d7234f"


def campaign_file() -> Path:
    """The email test has no clear licence, so it isn't part of this repository. It is downloaded once, when it is first needed."""
    path = ROOT / "data" / "hillstrom.csv.gz"
    if not path.exists():
        answer = httpx.get(CAMPAIGN_URL, timeout=60, follow_redirects=True)
        answer.raise_for_status()
        if hashlib.sha256(answer.content).hexdigest() != CAMPAIGN_SHA256:
            raise ValueError("The downloaded campaign file is not the expected one.")
        path.write_bytes(answer.content)
    return path


def load_campaign(arm: str = "Womens E-Mail"):
    """The Hillstrom email test. Customers were assigned at random to an email or to no email.

    Returns the customer features, treated (1 = got the email) and visited (1 = came to the website).
    """
    df = pd.read_csv(campaign_file())
    df = df[df["segment"].isin([arm, "No E-Mail"])].reset_index(drop=True)
    x = pd.get_dummies(df[["recency", "history", "mens", "womens", "newbie", "zip_code", "channel"]]).astype(float)
    return x, (df["segment"] == arm).astype(int).to_numpy(), df["visit"].to_numpy()


def load_all_messages():
    """The same test with all three groups: 0 = no email, 1 = men's products, 2 = women's products."""
    df = pd.read_csv(campaign_file())
    x = pd.get_dummies(df[["recency", "history", "mens", "womens", "newbie", "zip_code", "channel"]]).astype(float)
    group = df["segment"].map({"No E-Mail": 0, "Mens E-Mail": 1, "Womens E-Mail": 2}).to_numpy()
    return x, group, df["visit"].to_numpy()
