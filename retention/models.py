"""Churn models: a simple one, a stronger one, honest probabilities and reasons."""
import numpy as np
import optuna
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.frozen import FrozenEstimator
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from retention.data import CATEGORICAL, FEATURES, NUMERIC, SEED

CV = StratifiedKFold(5, shuffle=True, random_state=SEED)


def prepare():
    # Inside a pipeline, so it only ever learns from the training part of each fold (no leakage).
    return ColumnTransformer([("num", StandardScaler(), NUMERIC),
                              ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL)],
                             verbose_feature_names_out=False).set_output(transform="pandas")


def simple_model():
    return make_pipeline(prepare(), LogisticRegression(max_iter=3000, alpha=2.0))


def strong_model(**params):
    return make_pipeline(prepare(), LGBMClassifier(random_state=SEED, verbose=-1, n_jobs=2, **params))


def cv_auc(model, x, y):
    return cross_val_score(model, x[FEATURES], y, cv=CV, scoring="roc_auc")


def tune(x, y, trials=25) -> dict:
    """Optuna tries settings, remembers what worked and looks closer there."""
    def objective(t):
        return cv_auc(strong_model(
            n_estimators=t.suggest_int("n_estimators", 80, 400),
            learning_rate=t.suggest_float("learning_rate", 0.01, 0.1, log=True),
            num_leaves=t.suggest_int("num_leaves", 4, 24),
            min_child_samples=t.suggest_int("min_child_samples", 20, 100),
            colsample_bytree=t.suggest_float("colsample_bytree", 0.4, 1.0)), x, y).mean()
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=SEED))
    study.optimize(objective, n_trials=trials)
    return study.best_params


def calibrate(fitted, valid, y_valid):
    """After this, a risk of 0.30 should mean that about 30 of 100 such customers leave."""
    return CalibratedClassifierCV(FrozenEstimator(fitted), method="sigmoid").fit(valid[FEATURES], y_valid)


def risk(model, df) -> np.ndarray:
    return model.predict_proba(df[FEATURES])[:, 1]


def contributions(model, df, background) -> pd.DataFrame:
    """SHAP values in log-odds: how much each feature raises or lowers this customer's risk.

    For LightGBM they come from the model itself. For logistic regression the exact formula is
    coefficient x (value - average value).
    """
    pipeline = model.calibrated_classifiers_[0].estimator.estimator
    encoder, clf = pipeline[0], pipeline[-1]
    z = encoder.transform(df[FEATURES])
    if isinstance(clf, LGBMClassifier):
        values = clf.predict(z, pred_contrib=True)[:, :-1]
    else:
        values = (z - encoder.transform(background[FEATURES]).mean()).to_numpy() * clf.coef_[0]
    source = [c if c in NUMERIC else c.rsplit("_", 1)[0] for c in z.columns]
    return pd.DataFrame(values, columns=source, index=df.index).T.groupby(level=0).sum().T[FEATURES]


def top_reasons(contribution: pd.Series, n=3) -> list[str]:
    raising = contribution[contribution > 0.05].sort_values(ascending=False)
    return raising.index[:n].tolist()
