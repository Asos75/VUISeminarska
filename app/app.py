"""Interaktivna aplikacija (točka 4): napoved zamude vlakov ÖBB, simulacija in optimizacija.

Zagon (iz korenske mape repozitorija):
    streamlit run app/app.py

Pred zagonom morajo biti izvedeni zvezki 01–04 (ustvarijo data/processed/ in modele).
"""
import json
import sys
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "notebooks"))
from skupno import (LABELS, LATE_MIN, MODEL_DIR, OUT_DIR, TARGET_PUNCT, TASKS, ZN_ORDER, dpmo,  # noqa: E402
                    load_config, load_data, prep_X, sigma_level)

st.set_page_config(page_title="Zamude vlakov ÖBB – simulacija", layout="wide")

if not (MODEL_DIR / "seznam.json").exists():
    st.error("Manjkajo modeli. Najprej izvedite zvezke 01–04 v mapi notebooks/.")
    st.stop()


# ------------------------------------------------------------------ nalaganje
@st.cache_resource
def load_models():
    with open(MODEL_DIR / "seznam.json", encoding="utf-8") as f:
        lst = json.load(f)
    return {t: {e["model"]: joblib.load(MODEL_DIR / e["datoteka"]) for e in entries} for t, entries in lst.items()}


@st.cache_data
def load_all():
    df, train, test = load_data()
    cfg = {t: load_config(t) for t in TASKS}
    with open(OUT_DIR / "najboljsi_modeli.json", encoding="utf-8") as f:
        best = json.load(f)
    opt = None
    if (OUT_DIR / "optimalni_ukrep.json").exists():
        with open(OUT_DIR / "optimalni_ukrep.json", encoding="utf-8") as f:
            opt = json.load(f)
    return train, test, cfg, best, opt


MODELS = load_models()
train, test, CFG, BEST, OPT = load_all()
THRESHOLD = BEST["prag"]
MED_HIST = {"hist_mean_delay": float(train.hist_mean_delay.median()),
            "hist_late_share": float(train.hist_late_share.median())}
ALL_FEATURES = sorted(set(CFG["reg"]["znacilke"]) | set(CFG["cls"]["znacilke"]),
                      key=lambda v: list(LABELS).index(v))


def predict(task, name, data):
    X = prep_X(data, CFG[task]["znacilke"])
    m = MODELS[task][name]
    return m.predict(X) if task == "reg" else m.predict_proba(X)[:, 1]


def fmt_pred(task, v):
    return f"{v:.2f} min" if task == "reg" else f"{v:.1%}"


# ------------------------------------------------------------------ stranska vrstica: 4.1 izbira modela
st.sidebar.title("Nastavitve")
task = st.sidebar.radio("Primer", list(TASKS), format_func=lambda t: {
    "reg": "a) regresija – zamuda ob prihodu (min)", "cls": "b) klasifikacija – verjetnost zamude > 5 min"}[t])
names = CFG[task]["izbor"]
name = st.sidebar.selectbox("Model (eden od treh najboljših)", names,
                            index=names.index(BEST[task]),
                            format_func=lambda n: n + ("  ★ najboljši na testni množici" if n == BEST[task] else ""))
st.sidebar.caption(f"Spremenljivke modela: {', '.join(CFG[task]['znacilke'])}")
st.sidebar.caption("Vir podatkov: ÖBB-Infrastruktur AG, Zuglaufdaten (CC BY 3.0 AT).")
unit = "napovedana zamuda (min)" if task == "reg" else "verjetnost zamude > 5 min"

st.title("Zamude potniških vlakov ÖBB – napoved, simulacija in optimizacija")
st.write(f"Izbrani model: **{name}** ({TASKS[task]['naslov']}). Cilj: **{TARGET_PUNCT:.0%} voženj z zamudo "
         f"≤ {LATE_MIN} min**.")

tab1, tab2, tab3 = st.tabs(["1 · Posamezna vožnja", "2 · Skupina voženj", "3 · Globalna optimizacija (cilj 95 %)"])


# ------------------------------------------------------------------ 4.2 / 4.3 posamezna vožnja
def input_widgets(prefix, defaults):
    vals = {}
    c1, c2 = st.columns(2)
    with c1:
        vals["dep_delay"] = st.slider("Zamuda ob odhodu (min)", -5.0, 60.0, float(defaults["dep_delay"]), 0.5, key=prefix + "dep")
        vals["plan_runtime"] = st.slider("Načrtovani čas vožnje (min)", 1.0, 600.0, float(defaults["plan_runtime"]), 1.0, key=prefix + "rt")
        vals["hist_mean_delay"] = st.slider("Povpr. zamuda vlaka v zadnjih 28 dneh (min)", -2.0, 30.0,
                                            float(defaults["hist_mean_delay"]), 0.1, key=prefix + "hmd")
    with c2:
        vals["hist_late_share"] = st.slider("Delež zamud vlaka v zadnjih 28 dneh", 0.0, 1.0,
                                            float(defaults["hist_late_share"]), 0.01, key=prefix + "hls")
        vals["zn_band"] = st.selectbox("Razred številke vlaka", ZN_ORDER, index=ZN_ORDER.index(defaults["zn_band"]), key=prefix + "zn")
        vals["is_weekend"] = int(st.checkbox("Vikend", value=bool(defaults["is_weekend"]), key=prefix + "we"))
        vals["hist_missing"] = int(st.checkbox("Vlak nima zgodovine (redko vozi)", value=bool(defaults["hist_missing"]), key=prefix + "hm"))
    return vals


with tab1:
    st.subheader("Vnos vrednosti spremenljivk")
    defaults = {"dep_delay": 1.0, "plan_runtime": 60.0, "hist_mean_delay": 1.3, "hist_late_share": 0.05,
                "zn_band": "2000-4999", "is_weekend": 0, "hist_missing": 0}
    st.caption("Izhodiščna vožnja (stanje PRED spremembo)")
    base = input_widgets("b_", defaults)
    base_df = pd.DataFrame([base])
    p_base = predict(task, name, base_df)[0]

    st.markdown("---")
    st.caption("Simulacija spremembe (stanje PO): spremenite vrednosti in opazujte novo napoved")
    sim = input_widgets("s_", base)
    sim_df = pd.DataFrame([sim])
    p_sim = predict(task, name, sim_df)[0]

    c1, c2, c3 = st.columns(3)
    c1.metric(f"Napoved PRED ({unit})", fmt_pred(task, p_base))
    c2.metric(f"Napoved PO ({unit})", fmt_pred(task, p_sim),
              delta=(f"{p_sim - p_base:+.2f} min" if task == "reg" else f"{(p_sim - p_base) * 100:+.1f} odst. točke"),
              delta_color="inverse")
    late_txt = (p_sim > LATE_MIN) if task == "reg" else (p_sim >= THRESHOLD)
    c3.metric("Ocena po spremembi", "TVEGANA (zamuda > 5 min)" if late_txt else "točna")

    st.subheader("Vpliv posamezne spremenljivke")
    var = st.selectbox("Spremenljivka", [v for v in CFG[task]["znacilke"]], format_func=lambda v: LABELS[v])
    grids = {"dep_delay": np.linspace(-2, 40, 85), "plan_runtime": np.linspace(5, 400, 80),
             "hist_mean_delay": np.linspace(-1, 15, 65), "hist_late_share": np.linspace(0, 1, 51),
             "zn_band": np.array(ZN_ORDER), "is_weekend": np.array([0, 1]), "hist_missing": np.array([0, 1])}
    g = grids[var]
    curve_df = pd.concat([sim_df] * len(g), ignore_index=True)
    curve_df[var] = g
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ys = {n: predict(task, n, curve_df) for n in names}
    for n, y in ys.items():
        y_plot = y if task == "reg" else y * 100
        style = dict(lw=2.5) if n == name else dict(lw=1, alpha=0.6)
        if var in ("zn_band", "is_weekend", "hist_missing"):
            ax.plot([str(x) for x in g], y_plot, "o-", label=n, **style)
        else:
            ax.plot(g, y_plot, label=n, **style)
    cur = sim[var]
    ax.axvline(str(cur) if var in ("zn_band", "is_weekend", "hist_missing") else cur, color="k", ls=":", lw=1,
               label="trenutna vrednost")
    if task == "reg":
        ax.axhline(LATE_MIN, color="red", lw=1, label="meja 5 min")
    else:
        ax.axhline(THRESHOLD * 100, color="red", lw=1, label=f"prag {THRESHOLD:.3f}")
    ax.set_xlabel(LABELS[var])
    ax.set_ylabel(unit if task == "reg" else "verjetnost zamude (%)")
    ax.legend(fontsize=8)
    st.pyplot(fig)

    export = pd.DataFrame([{**{f"PRED_{k}": v for k, v in base.items()}, **{f"PO_{k}": v for k, v in sim.items()},
                            "model": name, "napoved_PRED": p_base, "napoved_PO": p_sim}])
    st.download_button("Izvozi rezultat (CSV)", export.to_csv(index=False).encode("utf-8"),
                       "simulacija_voznja.csv", "text/csv")


# ------------------------------------------------------------------ skupinski vzorec
def apply_changes(data, cap=None, t=None, red=0.0):
    d = data.copy()
    if red:
        d["dep_delay"] = np.where(d.dep_delay > 0, d.dep_delay * (1 - red), d.dep_delay)
    if cap is not None:
        d["dep_delay"] = d["dep_delay"].clip(upper=cap)
    if t is not None:
        g = d["hist_late_share"] >= t
        for col, med in MED_HIST.items():
            d.loc[g, col] = np.minimum(d.loc[g, col], med)
    return d


def group_tab():
    st.subheader("Skupinski vzorec voženj")
    src = st.radio("Vir vzorca", ["testna množica (filter)", "naloži CSV"], horizontal=True)
    if src == "naloži CSV":
        up = st.file_uploader("CSV s stolpci " + ", ".join(ALL_FEATURES), type="csv")
        if up is None:
            st.info("Naložite datoteko ali izberite testno množico.")
            return
        group = pd.read_csv(up)
        missing = [c for c in CFG[task]["znacilke"] if c not in group]
        if missing:
            st.error(f"Manjkajo stolpci: {missing}")
            return
    else:
        c1, c2, c3 = st.columns(3)
        zns = c1.multiselect("Razred številke vlaka", ZN_ORDER, default=ZN_ORDER)
        dmin, dmax = test.betriebstag.min().date(), test.betriebstag.max().date()
        dates = c2.date_input("Obdobje", (dmin, dmax), min_value=dmin, max_value=dmax)
        only_chronic = c3.checkbox("Samo kronično zamudni vlaki (delež zamud ≥ 20 %)")
        group = test[test.zn_band.isin(zns)]
        if isinstance(dates, tuple) and len(dates) == 2:
            group = group[(group.betriebstag.dt.date >= dates[0]) & (group.betriebstag.dt.date <= dates[1])]
        if only_chronic:
            group = group[group.hist_late_share >= 0.2]
    if group.empty:
        st.warning("Vzorec je prazen.")
        return

    st.caption(f"Vožnje v vzorcu: {len(group):,}")
    st.markdown("**Simulacija sprememb za celoten vzorec**")
    c1, c2, c3 = st.columns(3)
    red = c1.slider("Zmanjšanje zamude ob odhodu (%)", 0, 100, 0, 5) / 100
    cap_on = c2.checkbox("Omeji zamudo ob odhodu", value=False)
    cap = c2.slider("največ (min)", 0.0, 15.0, 2.0, 0.5, disabled=not cap_on) if cap_on else None
    t_on = c3.checkbox("Sanacija kronično zamudnih vlakov", value=False)
    t = c3.slider("prag deleža zamud", 0.05, 0.8, 0.2, 0.05, disabled=not t_on) if t_on else None

    after_df = apply_changes(group, cap, t, red)
    pb, pa = predict(task, name, group), predict(task, name, after_df)
    c1, c2, c3 = st.columns(3)
    if task == "reg":
        c1.metric("Povpr. napovedana zamuda PRED", f"{pb.mean():.2f} min")
        c2.metric("Povpr. napovedana zamuda PO", f"{pa.mean():.2f} min", f"{pa.mean() - pb.mean():+.2f} min", delta_color="inverse")
        if "arr_delay" in group:
            new = group.arr_delay.to_numpy() + pa - pb
            c3.metric("Točnost ≤ 5 min (dejanska → po)", f"{np.mean(group.arr_delay <= LATE_MIN):.1%} → {np.mean(new <= LATE_MIN):.1%}")
    else:
        c1.metric("Pričakovani delež zamud PRED", f"{pb.mean():.1%}")
        c2.metric("Pričakovani delež zamud PO", f"{pa.mean():.1%}", f"{(pa.mean() - pb.mean()) * 100:+.1f} odst. točke", delta_color="inverse")
        c3.metric("Razvrščene kot tvegane (PRED → PO)", f"{np.mean(pb >= THRESHOLD):.1%} → {np.mean(pa >= THRESHOLD):.1%}")

    fig, axes = plt.subplots(1, 2, figsize=(12, 3.6))
    if task == "reg":
        bins = np.linspace(-3, 30, 67)
        axes[0].hist(np.clip(pb, -3, 30), bins, alpha=0.6, label="PRED")
        axes[0].hist(np.clip(pa, -3, 30), bins, alpha=0.6, label="PO")
        axes[0].axvline(LATE_MIN, color="red", lw=1)
        axes[0].set_xlabel("napovedana zamuda (min)")
    else:
        bins = np.linspace(0, 1, 41)
        axes[0].hist(pb, bins, alpha=0.6, label="PRED")
        axes[0].hist(pa, bins, alpha=0.6, label="PO")
        axes[0].axvline(THRESHOLD, color="red", lw=1)
        axes[0].set_xlabel("verjetnost zamude")
    axes[0].set_yscale("log")
    axes[0].legend()
    axes[0].set_title("Porazdelitev napovedi")
    by = pd.DataFrame({"zn_band": group.zn_band.astype(str).values, "PRED": pb, "PO": pa}).groupby("zn_band")[["PRED", "PO"]].mean()
    by = by.reindex([z for z in ZN_ORDER if z in by.index])
    (by if task == "reg" else by * 100).plot.bar(ax=axes[1])
    axes[1].set_ylabel("min" if task == "reg" else "%")
    axes[1].set_title("Povprečna napoved po razredu številke vlaka")
    plt.tight_layout()
    st.pyplot(fig)

    out = group.copy()
    out["napoved_PRED"], out["napoved_PO"] = pb, pa
    out["dep_delay_PO"] = after_df["dep_delay"].values
    st.dataframe(out.head(200), width="stretch")
    st.download_button("Izvozi rezultate vzorca (CSV)", out.to_csv(index=False).encode("utf-8"),
                       "simulacija_vzorec.csv", "text/csv")


with tab2:
    group_tab()


# ------------------------------------------------------------------ globalna optimizacija
with tab3:
    st.subheader("Globalni ukrepi na celotni testni množici in cilj 95 % točnosti")
    st.write("Nastavite ukrepe A, B in C ter opazujte, ali točnost doseže 95 %. Regresija upošteva tudi nepredvidene "
             "težave med vožnjo, zato je njena ocena previdnejša. Klasifikacija uporabi povprečno verjetnost zamude.")
    d = OPT or {"c_max_zamuda_odhod": 2.0, "t_prag_kronicnosti": 0.2, "r_rezerva_min": 7}
    c1, c2, c3 = st.columns(3)
    cap_g = c1.slider("A – največja zamuda ob odhodu c (min)", 0.0, 15.0, float(d["c_max_zamuda_odhod"]), 0.5)
    t_g = c2.slider("B – uredimo vlake z deležem zamud vsaj t", 0.05, 1.0, float(d["t_prag_kronicnosti"]), 0.05)
    r_g = c3.slider("C – časovna rezerva za te vlake r (min)", 0, 15, int(d["r_rezerva_min"]), 1)
    if OPT:
        st.caption(f"Optimalna kombinacija iz zvezka 05: c = {OPT['c_max_zamuda_odhod']} min, "
                   f"t = {OPT['t_prag_kronicnosti']}, r = {OPT['r_rezerva_min']} min.")

    after = apply_changes(test, cap_g, t_g)
    chronic = (test.hist_late_share >= t_g).to_numpy()
    p_before = test.late.mean()
    if task == "reg":
        new = test.arr_delay.to_numpy() + predict(task, name, after) - predict(task, name, test) - r_g * chronic
        p_after = np.mean(new > LATE_MIN)
    else:
        p_after = p_before + predict(task, name, after).mean() - predict(task, name, test).mean()
        st.info("Klasifikacijski model rezerve ne upošteva. Če želite videti učinek rezerve, izberite regresijo.")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Točnost PRED", f"{1 - p_before:.2%}")
    c2.metric("Točnost PO", f"{1 - p_after:.2%}", f"{(p_before - p_after) * 100:+.2f} odst. točke")
    c3.metric("Sigma PRED → PO", f"{sigma_level(p_before):.2f} → {sigma_level(p_after):.2f}")
    c4.metric("DPMO PRED → PO", f"{dpmo(p_before):,.0f} → {dpmo(p_after):,.0f}")
    if 1 - p_after >= TARGET_PUNCT:
        st.success("Cilj 95 % je dosežen.")
    else:
        st.warning(f"Cilj 95 % ni dosežen (manjka {(TARGET_PUNCT - (1 - p_after)) * 100:.2f} odst. točke).")
    dep_min = (test.dep_delay - test.dep_delay.clip(upper=cap_g)).mean()
    st.write(f"Obseg ukrepa: ukrep A pri {np.mean(test.dep_delay > cap_g):.1%} voženj "
             f"({dep_min:.2f} min odpravljene zamude na vožnjo), ukrep B/C pri {chronic.mean():.1%} voženj "
             f"({r_g * chronic.mean():.2f} min dodane rezerve na vožnjo).")

    fig, ax = plt.subplots(figsize=(9, 3.4))
    caps = np.arange(0, 15.5, 0.5)
    base_pred = predict(task, name, test)
    pts = []
    for c in caps:
        a = predict(task, name, apply_changes(test, c, t_g))
        if task == "reg":
            pts.append(np.mean(test.arr_delay.to_numpy() + a - base_pred - r_g * chronic <= LATE_MIN))
        else:
            pts.append(1 - (p_before + a.mean() - base_pred.mean()))
    ax.plot(caps, np.array(pts) * 100, "o-", ms=3)
    ax.axhline(TARGET_PUNCT * 100, color="red", lw=1, label="cilj 95 %")
    ax.axvline(cap_g, color="k", ls=":", lw=1)
    ax.set_xlabel("največja zamuda ob odhodu c (min), pri izbranih t in r")
    ax.set_ylabel("točnost ≤ 5 min (%)")
    ax.legend()
    st.pyplot(fig)

    st.markdown("**Ali cilj drži skozi čas?** (točnost po tednih in mesecih testnega obdobja)")
    if task == "reg":
        days = pd.to_datetime(test.betriebstag)
        ok_after = pd.Series(new <= LATE_MIN)
        ok_before = pd.Series(test.arr_delay.to_numpy() <= LATE_MIN)
        weeks = days.dt.to_period("W").dt.start_time.to_numpy()
        months = days.dt.to_period("M").astype(str).to_numpy()
        wk = pd.DataFrame({"pred": ok_before.groupby(weeks).mean(), "po": ok_after.groupby(weeks).mean()}) * 100
        mo = pd.DataFrame({"pred": ok_before.groupby(months).mean(), "po": ok_after.groupby(months).mean()}) * 100
        c1, c2 = st.columns(2)
        c1.metric("Tednov z ≥ 95 %", f"{(wk.po >= 95).sum()} / {len(wk)}", f"najslabši teden {wk.po.min():.2f} %",
                  delta_color="off")
        c2.metric("Mesecev z ≥ 95 %", f"{(mo.po >= 95).sum()} / {len(mo)}", f"najslabši mesec {mo.po.min():.2f} %",
                  delta_color="off")
        fig, ax = plt.subplots(figsize=(9, 3.2))
        ax.plot(wk.index, wk.pred, "o-", color="grey", label="pred")
        ax.plot(wk.index, wk.po, "o-", label="po ukrepu")
        ax.axhline(TARGET_PUNCT * 100, color="red", lw=1, label="cilj 95 %")
        ax.set_ylabel("točnost ≤ 5 min (%)")
        ax.set_xlabel("teden")
        ax.legend(fontsize=8)
        fig.autofmt_xdate()
        st.pyplot(fig)
        st.caption("Tedenska točnost temelji na približno 2.000 vožnjah vzorca na teden, zato niha za približno "
                   "±1 odst. točke zgolj zaradi vzorčenja. V celotnih podatkih ÖBB je voženj na teden približno 20-krat več.")
    else:
        st.info("Prikaz po tednih je na voljo za regresijski model (klasifikacija ocenjuje le povprečni delež).")

    res = pd.DataFrame([{"model": name, "c": cap_g, "t": t_g, "r": r_g, "tocnost_pred": 1 - p_before,
                         "tocnost_po": 1 - p_after, "dpmo_pred": dpmo(p_before), "dpmo_po": dpmo(p_after),
                         "sigma_pred": sigma_level(p_before), "sigma_po": sigma_level(p_after)}])
    st.download_button("Izvozi rezultat scenarija (CSV)", res.to_csv(index=False).encode("utf-8"),
                       "scenarij.csv", "text/csv")
