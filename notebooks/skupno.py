"""Skupne funkcije za zvezke 04, 05 in aplikacijo.

Gradnja modelov je enaka kot v zvezkih 02 (regresija) in 03 (klasifikacija); izbrane spremenljivke,
hiperparametri in izbor treh najboljših modelov se preberejo iz `data/processed/model_*.json`.
"""
from pathlib import Path
import json

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.ensemble import (HistGradientBoostingClassifier, HistGradientBoostingRegressor,
                              RandomForestClassifier, RandomForestRegressor)
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (brier_score_loss, confusion_matrix, mean_absolute_error,
                             mean_squared_error, r2_score, roc_auc_score)
from sklearn.neighbors import KNeighborsClassifier, KNeighborsRegressor
from sklearn.neural_network import MLPClassifier, MLPRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, SplineTransformer, StandardScaler
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "processed"
MODEL_DIR = OUT_DIR / "modeli"

LATE_MIN = 5          # meja točnosti ÖBB (min)
TARGET_PUNCT = 0.95   # cilj: 95 % voženj z zamudo <= 5 min

NUMERIC = ["dep_delay", "plan_runtime", "origin_density", "hist_mean_delay", "hist_late_share"]
BINARY = ["is_weekend", "is_holiday", "is_peak", "hist_missing"]
CATEGORICAL = ["dep_hour", "weekday", "month", "zn_band", "start_hub", "ziel_hub"]
ZN_ORDER = ["0-999", "1000-1999", "2000-4999", "5000-9999", "10000-19999", "20000-29999", "30000+"]

LABELS = {
    "dep_delay": "Zamuda ob odhodu (min)",
    "plan_runtime": "Načrtovani čas vožnje (min)",
    "origin_density": "Odhodi z iste točke v uri",
    "hist_mean_delay": "Povpr. zamuda vlaka, 28 dni (min)",
    "hist_late_share": "Delež zamud vlaka, 28 dni",
    "is_weekend": "Vikend",
    "is_holiday": "Praznik",
    "is_peak": "Prometna konica",
    "hist_missing": "Brez zgodovine vlaka",
    "dep_hour": "Ura odhoda",
    "weekday": "Dan v tednu (0 = pon.)",
    "month": "Mesec",
    "zn_band": "Razred številke vlaka",
    "start_hub": "Izhodiščna točka",
    "ziel_hub": "Ciljna točka",
    "arr_delay": "Zamuda ob prihodu (min)",
    "late": "Zamuda > 5 min",
}

TASKS = {
    "reg": {"json": "model_regresija.json", "target": "arr_delay", "naslov": "a) regresija"},
    "cls": {"json": "model_klasifikacija.json", "target": "late", "naslov": "b) klasifikacija"},
}


def load_data():
    df = pd.read_csv(OUT_DIR / "oebb_vzorec.csv", parse_dates=["betriebstag"])
    train = df[df.split == "train"].reset_index(drop=True)
    test = df[df.split == "test"].reset_index(drop=True)
    return df, train, test


def load_config(task):
    with open(OUT_DIR / TASKS[task]["json"], encoding="utf-8") as f:
        return json.load(f)


class QuantileSpline(BaseEstimator, TransformerMixin):
    """Kubični zlepki z vozli v kvantilih (enako kot v zvezkih 02 in 03)."""

    def __init__(self, quantiles=(0, 0.5, 0.9, 0.99, 1)):
        self.quantiles = quantiles

    def fit(self, X, y=None):
        X = np.asarray(X, dtype=float)
        knots = np.quantile(X, self.quantiles, axis=0)
        knots = np.maximum.accumulate(knots + np.arange(len(self.quantiles))[:, None] * 1e-6, axis=0)
        self.spline_ = SplineTransformer(knots=knots, degree=3, extrapolation="linear", include_bias=False).fit(X)
        return self

    def transform(self, X):
        return self.spline_.transform(np.asarray(X, dtype=float))


NUM_TRANSFORMS = {
    "linearno": lambda: StandardScaler(),
    "zlepki": lambda: Pipeline([("spl", QuantileSpline((0, 0.5, 0.9, 0.99, 1))), ("sc", StandardScaler())]),
    "zlepki_gosti": lambda: Pipeline([("spl", QuantileSpline((0, 0.25, 0.5, 0.75, 0.9, 0.99, 1))),
                                      ("sc", StandardScaler())]),
}


def split_features(selected):
    return ([f for f in selected if f in NUMERIC], [f for f in selected if f in BINARY],
            [f for f in selected if f in CATEGORICAL])


def make_preprocessor(selected, transform="linearno"):
    num, binr, cat = split_features(selected)
    return ColumnTransformer([
        ("num", NUM_TRANSFORMS[transform](), num),
        ("bin", "passthrough", binr),
        ("cat", OneHotEncoder(drop="first", handle_unknown="ignore", sparse_output=False), cat),
    ])


def make_estimator(task, name, p, seed=42):
    if task == "reg":
        return {
            "Linearna regresija": lambda: Ridge(**p),
            "Odločitveno drevo": lambda: DecisionTreeRegressor(random_state=seed, **p),
            "Naključni gozd": lambda: RandomForestRegressor(random_state=seed, n_jobs=-1, **p),
            "Gradientno pospeševanje": lambda: HistGradientBoostingRegressor(
                random_state=seed, max_iter=500, early_stopping=True, **p),
            "k-najbližjih sosedov": lambda: KNeighborsRegressor(**p),
            "Nevronska mreža (MLP)": lambda: TransformedTargetRegressor(
                regressor=MLPRegressor(random_state=seed, early_stopping=True, max_iter=300, batch_size=256, **p),
                transformer=StandardScaler()),
        }[name]()
    return {
        "Logistična regresija": lambda: LogisticRegression(max_iter=3000, **p),
        "Odločitveno drevo": lambda: DecisionTreeClassifier(random_state=seed, **p),
        "Naključni gozd": lambda: RandomForestClassifier(random_state=seed, n_jobs=-1, **p),
        "Gradientno pospeševanje": lambda: HistGradientBoostingClassifier(
            random_state=seed, max_iter=500, early_stopping=True, **p),
        "k-najbližjih sosedov": lambda: KNeighborsClassifier(**p),
        "Nevronska mreža (MLP)": lambda: MLPClassifier(
            random_state=seed, early_stopping=True, max_iter=300, batch_size=256, **p),
    }[name]()


def build(task, name, params, selected, seed=42):
    p = dict(params)
    transform = p.pop("transform", "linearno")
    if "hidden_layer_sizes" in p:
        p["hidden_layer_sizes"] = tuple(p["hidden_layer_sizes"])
    return Pipeline([("pre", make_preprocessor(selected, transform)),
                     ("model", make_estimator(task, name, p, seed))])


def prep_X(data, selected):
    """Stolpci v pravem vrstnem redu; kategorialne kot v učenju (zn_band je niz)."""
    X = data[selected].copy()
    if "zn_band" in X:
        X["zn_band"] = X["zn_band"].astype(str)
    return X


def predict(task, model, X):
    return model.predict(X) if task == "reg" else model.predict_proba(X)[:, 1]


# ---------------------------------------------------------------- metrike
REG_METRICS = ["R²", "RMSE", "MAE", "MAPE (%)"]
CLS_METRICS = ["AUC", "Accuracy", "Sensitivity", "Specificity", "PPV", "NPV", "F1", "Brier"]


def reg_metrics(y, pred):
    y, pred = np.asarray(y, dtype=float), np.asarray(pred, dtype=float)
    mask = np.abs(y) >= 1   # MAPE samo za |zamudo| >= 1 min (kot v zvezku 02)
    return {
        "R²": r2_score(y, pred),
        "RMSE": np.sqrt(mean_squared_error(y, pred)),
        "MAE": mean_absolute_error(y, pred),
        "MAPE (%)": np.mean(np.abs((y[mask] - pred[mask]) / y[mask])) * 100,
    }


def cls_metrics(y, proba, threshold):
    y = np.asarray(y)
    yhat = (np.asarray(proba) >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, yhat, labels=[0, 1]).ravel()
    return {
        "AUC": roc_auc_score(y, proba),
        "Accuracy": (tp + tn) / len(y),
        "Sensitivity": tp / (tp + fn),
        "Specificity": tn / (tn + fp),
        "PPV": tp / (tp + fp) if tp + fp else np.nan,
        "NPV": tn / (tn + fn) if tn + fn else np.nan,
        "F1": 2 * tp / (2 * tp + fp + fn),
        "Brier": brier_score_loss(y, proba),
    }


# ---------------------------------------------------------------- six sigma
def sigma_level(p_defect):
    """Kratkoročni sigma nivo z običajnim premikom 1,5 σ."""
    p = float(np.clip(p_defect, 1e-9, 1 - 1e-9))
    return norm.ppf(1 - p) + 1.5


def dpmo(p_defect):
    return p_defect * 1_000_000
