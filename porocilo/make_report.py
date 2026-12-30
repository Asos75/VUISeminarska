"""Ustvari končno poročilo porocilo/Porocilo_VUI_zamude_vlakov.docx.

Tabele in grafi se preberejo iz izvedenih zvezkov (notebooks/*.ipynb) in iz data/processed/.
Zagon (iz korenske mape):  python porocilo/make_report.py
"""
import io
import re
import json
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

ROOT = Path(__file__).resolve().parent.parent
NB = ROOT / "notebooks"
DATA = ROOT / "data" / "processed"
FIG = ROOT / "porocilo" / "slike"
OUT = ROOT / "porocilo" / "Porocilo_VUI_zamude_vlakov.docx"


# ---------------------------------------------------------------- branje zvezkov
def nb_tables(name):
    """Vse tabele (DataFrame) iz izhodov zvezka, po vrsti."""
    nb = json.loads((NB / name).read_text(encoding="utf-8"))
    out = []
    for c in nb["cells"]:
        for o in c.get("outputs", []):
            if "data" in o and "text/html" in o["data"]:
                try:
                    out.append(pd.read_html(io.StringIO("".join(o["data"]["text/html"])))[0])
                except ValueError:
                    pass
    return out


def nb_markdown(name, startswith):
    nb = json.loads((NB / name).read_text(encoding="utf-8"))
    for c in nb["cells"]:
        src = "".join(c["source"])
        if c["cell_type"] == "markdown" and src.lstrip().startswith(startswith):
            return src
    raise ValueError(f"{name}: ni celice, ki se začne z »{startswith}«")


def nb_ugotovitev(name, vsebuje):
    """Razlaga rezultata: celica, ki se začne s »Kaj prikazuje« in vsebuje dani izraz."""
    nb = json.loads((NB / name).read_text(encoding="utf-8"))
    zadetki = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "markdown"
               and "".join(c["source"]).startswith("**Kaj prikazuje") and vsebuje in "".join(c["source"])]
    assert len(zadetki) == 1, f"{name}: »{vsebuje}« najden {len(zadetki)}-krat"
    return zadetki[0]


def flat(df):
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [next((x for x in col if not str(x).startswith("Unnamed")), "") for col in df.columns]
    df = df.rename(columns={c: "" for c in df.columns if str(c).startswith("Unnamed")})
    return df


# ---------------------------------------------------------------- pomožne funkcije za docx
doc = Document()
st = doc.styles["Normal"]
st.font.name = "Calibri"
st.font.size = Pt(10.5)
for s in doc.sections:
    s.left_margin = s.right_margin = Cm(2)
    s.top_margin = s.bottom_margin = Cm(2)


def h(text, level=1):
    doc.add_heading(text, level=level)


def p(text, bold=False, italic=False):
    par = doc.add_paragraph()
    add_runs(par, text, bold, italic)
    return par


def add_runs(par, text, bold=False, italic=False):
    # podpora za **krepko** in `kodo`
    parts = text.split("**")
    for i, part in enumerate(parts):
        sub = part.split("`")
        for j, s in enumerate(sub):
            # *ležeče* (le izven kode)
            pieces = re.split(r"(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])", s) if j % 2 == 0 else [s]
            for k, piece in enumerate(pieces):
                if not piece:
                    continue
                r = par.add_run(piece)
                r.bold = bold or i % 2 == 1
                r.italic = italic or k % 2 == 1
                if j % 2 == 1:
                    r.font.name = "Consolas"


def bullets(items):
    for it in items:
        par = doc.add_paragraph(style="List Bullet")
        add_runs(par, it)


def md_block(text):
    """Preprost pretvornik markdown → docx (odstavki, alineje, naslovi, tabele)."""
    lines = text.strip().splitlines()
    buf, table = [], []

    def flush():
        if buf:
            p(" ".join(x.strip() for x in buf))
            buf.clear()

    def flush_table():
        if table:
            rows = [[c.strip() for c in r.strip().strip("|").split("|")] for r in table if not set(r.strip()) <= set("|-: ")]
            table_from_rows(rows[0], rows[1:])
            table.clear()

    for ln in lines:
        s = ln.strip()
        if s.startswith("|"):
            flush()
            table.append(s)
            continue
        flush_table()
        if not s:
            flush()
        elif s.startswith("#"):
            flush()
            lvl = len(s) - len(s.lstrip("#"))
            h(s.lstrip("#").strip(), min(lvl + 1, 4))
        elif ln.startswith("  ") and doc.paragraphs and not buf:
            add_runs(doc.paragraphs[-1], " " + s)
        elif s.startswith("- "):
            flush()
            add_runs(doc.add_paragraph(style="List Bullet"), s[2:].strip())
        elif re.match(r"^\d+\.\s", s):
            flush()
            # ročno oštevilčenje: slog »List Number« v Wordu nadaljuje številke čez cel dokument
            par = doc.add_paragraph()
            par.paragraph_format.left_indent = Cm(0.9)
            par.paragraph_format.first_line_indent = Cm(-0.6)
            num, rest = s.split(" ", 1)
            add_runs(par, f"{num}\t{rest.strip()}")
        else:
            buf.append(s)
    flush()
    flush_table()


def table_from_rows(header, rows, font=8, widths=None):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Light Grid Accent 1"
    for i, c in enumerate(header):
        t.rows[0].cells[i].text = str(c)
    for r in rows:
        cells = t.add_row().cells
        for i, c in enumerate(r):
            cells[i].text = ""
            add_runs(cells[i].paragraphs[0], "" if pd.isna(c) else str(c))
    for row in t.rows:
        for cell in row.cells:
            for par in cell.paragraphs:
                for run in par.runs:
                    run.font.size = Pt(font)
    doc.add_paragraph()
    return t


def table(df, caption=None, font=8, round_=3):
    if caption:
        cp = doc.add_paragraph()
        r = cp.add_run(caption)
        r.bold = True
        r.font.size = Pt(9)
    df = df.copy()
    for c in df.columns:
        if pd.api.types.is_float_dtype(df[c]):
            df[c] = df[c].round(round_)
    table_from_rows(list(df.columns), df.values.tolist(), font)


def fig(name, caption, width=16.5):
    path = FIG / name
    if not path.exists():
        return
    doc.add_picture(str(path), width=Cm(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    c = doc.add_paragraph()
    r = c.add_run(caption)
    r.italic = True
    r.font.size = Pt(9)
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER


# ---------------------------------------------------------------- podatki
T01, T02, T03 = nb_tables("01_podatki.ipynb"), nb_tables("02_regresija.ipynb"), nb_tables("03_klasifikacija.ipynb")
CFG = {t: json.loads((DATA / f).read_text(encoding="utf-8")) for t, f in
       [("reg", "model_regresija.json"), ("cls", "model_klasifikacija.json")]}
OPT = json.loads((DATA / "optimalni_ukrep.json").read_text(encoding="utf-8"))
BEST = json.loads((DATA / "najboljsi_modeli.json").read_text(encoding="utf-8"))
test_reg = pd.read_csv(DATA / "test_regresija.csv")
test_cls = pd.read_csv(DATA / "test_klasifikacija.csv")
prepo = pd.read_csv(DATA / "pred_potem.csv")
six = pd.read_csv(DATA / "six_sigma.csv")
six_sc = pd.read_csv(DATA / "six_sigma_scenariji.csv")
vpliv = pd.read_csv(DATA / "vpliv_spremenljivk.csv")


def find(tables, col):
    for t in tables:
        t2 = flat(t.copy())
        if col in t2.columns:
            return t2
    return None


# ================================================================ POROČILO
title = doc.add_heading("Zamude potniških vlakov ÖBB: napovedni modeli in optimizacija za 95 % točnost", 0)
p("Seminarska naloga pri predmetu VUI – celovita podatkovna analiza in optimizacija procesa", italic=True)
p("Podatki: ÖBB-Infrastruktur AG, Zuglaufdaten (MMTIS, EU 2024/490), licenca CC BY 3.0 AT. "
  "Datenquelle: ÖBB-Infrastruktur AG.", italic=True)

h("Povzetek za vodstvo", 1)
md_block(nb_markdown("05_optimizacija.ipynb", "## 8.").replace("## 8. Končni povzetek", ""))

h("Kratek slovar pojmov", 1)
md_block(nb_markdown("01_podatki.ipynb", "# Seminarska").split("### Kratek slovar pojmov")[1])

# ---------------------------------------------------------------- 1. del
h("1. Priprava podatkov in osnovna analiza", 1)
h("1.1 Izbor podatkov", 2)
md_block(nb_markdown("01_podatki.ipynb", "## 1.1").replace("## 1.1 Izbor podatkov", ""))
p("**Cilj optimizacije (potrjena ideja):** z najmanjšim možnim posegom doseči, da vsaj 95 % voženj prispe z "
  "zamudo največ 5 min (merilo točnosti ÖBB). Izhodišče na testnem obdobju je 88,7 %. "
  "Mejo ≤ 5 min uporablja ÖBB (https://www.oebb.at/de/rechtliches/puenktlichkeit), 95 % pa je cilj te naloge. "
  "ÖBB za leto 2025 objavlja 94,1 % točnih vlakov; z našimi deleži to ni neposredno primerljivo, ker tu štejemo "
  "vse vožnje v podatkih in le prihod na zadnjo točko.")
md_block(nb_markdown("01_podatki.ipynb", "## Izpeljane spremenljivke"))

h("1.2 Pregled in čiščenje podatkov", 2)
t = find(T01, "manjkajoče (n)")
if t is not None:
    table(t.rename(columns={"": "stolpec"}), "Tabela 1: Manjkajoče vrednosti v izvornih podatkih (2.060.447 voženj)")
t = find(T01, "vrstic")
if t is not None:
    table(t.rename(columns={"": "pravilo"}), "Tabela 2: Pravila čiščenja (skupaj odstranjenih 2,85 % voženj)")
md_block(nb_markdown("01_podatki.ipynb", "### Odločitve pri čiščenju"))
md_block(nb_markdown("01_podatki.ipynb", "## Vzorec in časovna delitev"))
fig("01_01.png", "Slika 1: Dnevni delež zamujenih vlakov, ogrevalno obdobje in začetek testne množice")

h("1.3 Opisna statistika", 2)
t = find(T01, "statistika")
if t is not None:
    table(t.rename(columns={"": "spremenljivka"}), "Tabela 3: Skupna tabela opisne statistike (vzorec 100.000 voženj)", font=7)
fig("01_02.png", "Slika 2: Porazdelitve numeričnih spremenljivk (histogram in škatla z brki)")
md_block(nb_ugotovitev("01_podatki.ipynb", "Večina vlakov pride skoraj točno"))
fig("01_03.png", "Slika 3: Porazdelitve binarnih in kategorialnih spremenljivk")
md_block(nb_ugotovitev("01_podatki.ipynb", "koliko voženj je v vsaki skupini"))
fig("01_04.png", "Slika 4: Tedenska povprečna zamuda in delež zamujenih voženj")
md_block(nb_ugotovitev("01_podatki.ipynb", "po tednih"))

for case, nb, T, pre in [("a) regresija – zamuda ob prihodu (min)", "02_regresija.ipynb", T02, "02"),
                         ("b) klasifikacija – zamuda > 5 min", "03_klasifikacija.ipynb", T03, "03")]:
    tag = "a" if pre == "02" else "b"
    h(f"1.4 Bivariatna analiza: {case}", 2)
    md_block(nb_markdown(nb, "## 1.4").replace("## 1.4 Bivariatna analiza", ""))
    t = flat(T[0].copy())
    keep = [c for c in ["spremenljivka", "test", "statistika", "p", "učinek", "mera", "referenca", "opis povezave", "velikost učinka"] if c in t.columns]
    table(t[keep], f"Tabela: Bivariatna analiza ({tag}), učna množica", font=7)
    fig(f"{pre}_01.png", f"Slika: Odvisna spremenljivka ({tag}) glede na neodvisne spremenljivke")
    md_block(nb_ugotovitev(nb, "povezavo vsakega dejavnika"))

    h(f"1.5 Izbor spremenljivk: {case}", 2)
    fig(f"{pre}_02.png", "Slika: Spearmanove korelacije neodvisnih spremenljivk", width=10)
    fig(f"{pre}_03.png", "Slika: Permutacijska pomembnost spremenljivk (naključni gozd)", width=12)
    t = find(T, "odločitev")
    if t is not None:
        table(t.rename(columns={"": "spremenljivka"}), f"Tabela: Odločitev o izboru spremenljivk ({tag})", font=7)
    md_block(nb_ugotovitev(nb, "**Izbrani dejavniki:**"))

# ---------------------------------------------------------------- 2. del
h("2. Gradnja in ocenjevanje modelov", 1)
md_block(nb_markdown("02_regresija.ipynb", "## 2.1").replace("## 2.1 Priprava podatkov za modeliranje", "**2.1 Priprava podatkov.**"))
md_block(nb_markdown("02_regresija.ipynb", "## 2.2").replace("## 2.2 Gradnja modelov na učni množici in validacija", "**2.2 Gradnja modelov in validacija.**"))
for case, T, pre, tag in [("a) regresija", T02, "02", "a"), ("b) klasifikacija", T03, "03", "b")]:
    h(f"2.3 Metrike napovedne uspešnosti: {case}", 2)
    t = find(T, "Izbor")
    if t is not None:
        t = t.drop(columns=[""], errors="ignore")
        table(t, f"Tabela: Primerjava algoritmov (10-fold CV), {case} – mean ± SD", font=6.5)
    fig(f"{pre}_04.png", f"Slika: Metrike po pregibih navzkrižnega preverjanja ({case})")
    fig(f"{pre}_05.png", f"Slika: Napovedi izpuščenih pregibov ({case})")
    nb = "02_regresija.ipynb" if tag == "a" else "03_klasifikacija.ipynb"
    md_block(nb_ugotovitev(nb, "**Najboljši trije so:**"))

# ---------------------------------------------------------------- 3
h("3. Izbor najboljših algoritmov in testiranje na testni množici", 1)
md_block(nb_markdown("04_testiranje.ipynb", "# Seminarska").split("\n", 1)[1])
table(test_reg, "Tabela: Primerjava modelov na testni množici – a) regresija (n = 20.000)", font=7)
fig("f30_regresija_test.png", "Slika: a) regresija – napovedi na testni množici in primerjava s CV")
fig("f31_regresija_ostanki.png", "Slika: Ostanki in umerjenost najboljšega regresijskega modela")
md_block(nb_ugotovitev("04_testiranje.ipynb", "**Ugotovitev (a):**"))
table(test_cls, "Tabela: Primerjava modelov na testni množici – b) klasifikacija (n = 20.000)", font=7)
fig("f32_klasifikacija_test.png", "Slika: b) klasifikacija – ROC, umerjenost, metrike")
fig("f33_matrike_zmede.png", "Slika: Matrike zmede na testni množici")
md_block(nb_ugotovitev("04_testiranje.ipynb", "**Ugotovitev (b):**"))
md_block(nb_markdown("04_testiranje.ipynb", "## Povzetek 3. točke"))

# ---------------------------------------------------------------- 4
h("4. Interaktivna aplikacija (simulacija in optimizacija)", 1)
md_block("""
Aplikacija je narejena v knjižnici Streamlit (`app/app.py`). Zagon iz korenske mape repozitorija, po
izvedbi zvezkov 01–04:

`streamlit run app/app.py`

- **4.1 Izbira modela:** v stranski vrstici uporabnik izbere primer (regresija ali klasifikacija) in enega
  od treh najboljših modelov; najboljši na testni množici je označen.
- **4.2 Napoved za posamezno vožnjo ali skupino:** zavihek »Posamezna vožnja« (drsniki, izbirna polja) in
  zavihek »Skupina voženj« (filtriran del testne množice ali naložen CSV); prikaz napovedi, porazdelitve in
  povprečij po razredih vlakov.
- **4.3 Simulacija sprememb:** stanje PRED in PO, graf vpliva izbrane spremenljivke za vse tri modele, nova
  napoved, izvoz rezultatov v CSV. Zavihek »Globalna optimizacija« omogoča nastavljanje vzvodov A, B in C ter
  sproti prikaže točnost, DPMO in sigma nivo glede na cilj 95 %.
""")

# ---------------------------------------------------------------- 5
h("5. Povzetek ugotovitev in priporočila za optimizacijo", 1)
fig("f50_pomembnost_test.png", "Slika: Permutacijska pomembnost na testni množici (najboljša modela)")
fig("f51_delna_odvisnost.png", "Slika: Delna odvisnost – smer in oblika vpliva spremenljivk")
table(vpliv[["primer", "spremenljivka", "pomembnost", "smer vpliva", "procesno vodljiva"]],
      "Tabela: Vpliv spremenljivk, smer in procesna vodljivost", font=7, round_=4)
md_block(nb_markdown("05_optimizacija.ipynb", "### 5.3").replace("### 5.3 Povzetek ugotovitev in priporočila (točka 5)", ""))

# ---------------------------------------------------------------- 6
h("6. Testiranje globalnih sprememb (simulacije)", 1)
md_block(nb_markdown("05_optimizacija.ipynb", "## 6. ").split("### 6.1 Ukrepi (vzvodi) in kako jih simuliramo")[1])
fig("f60_posamezni_vzvodi.png", "Slika: Učinek posameznega vzvoda na točnost")
md_block(nb_ugotovitev("05_optimizacija.ipynb", "Noben ukrep sam ne doseže"))
md_block(nb_markdown("05_optimizacija.ipynb", "### 6.3").replace("### 6.3 Iskanje najmanjšega ukrepa za 95 % točnost", "**Iskanje najmanjšega ukrepa.**"))
fig("f61_pareto.png", "Slika: Vse kombinacije vzvodov in Paretova meja", width=13)
md_block(nb_ugotovitev("05_optimizacija.ipynb", "Brez rezerve cilja"))
pp = prepo[prepo.Metrika.str.startswith("točnost")].copy()
pp["Interpretacija"] = pp["Cilj 95 %"].map({"dosežen": "cilj dosežen", "ni dosežen": "cilj ni dosežen"})
table(pp.drop(columns=["Cilj 95 %", "Metrika"]), "Tabela: Pred–potem – točnost ≤ 5 min (%) po modelih in scenarijih", font=7, round_=2)
table(prepo[~prepo.Metrika.str.startswith("točnost")].drop(columns=["Cilj 95 %"]),
      "Tabela: Pred–potem – dodatni metriki (povprečna zamuda, razvrščene kot zamuda)", font=7, round_=2)
fig("f62_pred_po.png", "Slika: Točnost po scenarijih in porazdelitev zamude pred in po S4")
md_block(nb_ugotovitev("05_optimizacija.ipynb", "**S1**"))

h("6.6 Kje nastajajo zamude in ali lahko ukrep še bolj usmerimo", 2)
md_block(nb_markdown("05_optimizacija.ipynb", "### 6.6").replace("### 6.6 Kje nastajajo zamude in ali lahko ukrep še bolj usmerimo", ""))
_t66 = nb_tables("05_optimizacija.ipynb")
table(find(_t66, "kazalnik"), "Tabela: Razgradnja zamude (testna množica, dejanski podatki)", round_=2)
table(find(_t66, "delež zamud – zgornjih 10 %"), "Tabela: Zgoščenost zamud", round_=1)
fig("f63_kje_zamude.png", "Slika: Zgoščenost zamud, delež zamud po urah in izhodne postaje z največ zamudami")
_usm = find(_t66, "skupina z rezervo")
table(_usm, "Tabela: Najmanjši ukrep po načinu usmerjanja rezerve (r ≤ 15 min)", font=7, round_=3)
md_block(nb_ugotovitev("05_optimizacija.ipynb", "Polovica zamujenih vlakov"))

h("Prepozni odhodi: konica, vikendi in prazniki", 3)
md_block(nb_markdown("05_optimizacija.ipynb", "#### Prepozni odhodi").replace("#### Prepozni odhodi: konica, vikendi in prazniki", ""))
table(find(_t66, "odhod > 5 min (%)"), "Tabela: Zamuda ob odhodu in prihodu po vrsti dneva in konici (celoten vzorec)", font=6.5, round_=2)
table(find(_t66, "ukrep A (odhod ≤ 2 min) velja za"), "Tabela: Ukrep A le v delu dneva (ob ukrepih B in C)", round_=2)
md_block(nb_ugotovitev("05_optimizacija.ipynb", "V konici je prepoznih odhodov"))

h("6.7 Ali cilj drži skozi čas (po mesecih in tednih)", 2)
md_block(nb_markdown("05_optimizacija.ipynb", "### 6.7").replace("### 6.7 Ali cilj drži skozi čas (po mesecih in tednih)", ""))
table(find(_t66, "merilo"), "Tabela: Najmanjši ukrep glede na merilo doseganja cilja", font=7, round_=2)
fig("f64_tedni.png", "Slika: Tedenska točnost pred in po ukrepih", width=15)
md_block(nb_ugotovitev("05_optimizacija.ipynb", "v vsakem mesecu"))

_n06 = "06_prazniki_in_delitev.ipynb"
_t06 = nb_tables(_n06)
h("6.8 Ali so vikendi in prazniki bolj problematični", 2)
md_block(nb_markdown(_n06, "## 6.8").split("\n", 1)[1])
table(find(_t06, "vrsta dneva"), "Tabela: Točnost po vrsti dneva (vse očiščene vožnje, n = 2.001.818)", font=7, round_=2)
fig("f65_vrsta_dneva.png", "Slika: Delež zamujenih voženj po vrsti dneva in po mesecih")
md_block(nb_ugotovitev(_n06, "Vikendi in prazniki niso"))

h("6.9 Ali se splača dolge vožnje razdeliti na krajše", 2)
md_block(nb_markdown(_n06, "## 6.9").split("\n", 1)[1])
table(find(_t06, "trajanje vožnje"), "Tabela: Zamude po načrtovanem času vožnje", font=8, round_=1)
table(find(_t06, "meja za dolgo vožnjo"), "Tabela: Zgornja meja učinka ukrepov pri dolgih vožnjah", font=8, round_=1)
md_block(nb_markdown(_n06, "### Ali krajša"))
table(find(_t06, "izvedba istega vlaka"), "Tabela: Isti vlak v običajni in skrajšani izvedbi (439 vlakov)", font=8, round_=1)
md_block(nb_markdown(_n06, "### Simulacija delitve"))
table(find(_t06, "možnost"), "Tabela: Delitev proti rezervi (vožnje nad 120 min, b = 10 min, φ = 0,5)", font=8, round_=1)
fig("f66_delitev.png", "Slika: Zgornja meja učinka in točnost potnika po možnostih")
table(find(_t06, "rezerva (ob ukrepih A in B)"), "Tabela: Komu dodati rezervo (ob ukrepih A in B)", font=8, round_=2)
md_block(nb_ugotovitev(_n06, "Dolge vožnje res"))

h("6.10 Primerjava rešitev in izbira", 2)
md_block(nb_markdown(_n06, "## 6.10").split("\n", 1)[1])

# ---------------------------------------------------------------- 7
h("7. Six Sigma analiza – PREJ in POTEM", 1)
md_block(nb_markdown("05_optimizacija.ipynb", "## 7.").replace("## 7. Six Sigma analiza – PREJ in POTEM", ""))
table(six, "Tabela: Primerjava sigma stopnje (scenarij S4)", font=7)
table(six_sc, "Tabela: DPMO in sigma nivo po scenarijih (R = regresija, K = klasifikacija)", font=8)
fig("f70_sigma.png", "Slika: Sigma nivo pred in po scenarijih", width=12)
md_block(nb_markdown("05_optimizacija.ipynb", "**Interpretacija Six Sigma"))

# ---------------------------------------------------------------- 8
h("8. Končni povzetek", 1)
md_block(nb_markdown("05_optimizacija.ipynb", "## 8.").replace("## 8. Končni povzetek", ""))

h("Priloge in oddaja", 1)
bullets([
    "Zvezki: `notebooks/01_podatki.ipynb` (1.1–1.3), `02_regresija.ipynb` in `03_klasifikacija.ipynb` (1.4–2.3), "
    "`04_testiranje.ipynb` (3), `05_optimizacija.ipynb` (5–8), `06_prazniki_in_delitev.ipynb` (6.8–6.10); skupna koda `notebooks/skupno.py`.",
    "Aplikacija: `app/app.py` (Streamlit), zagon `streamlit run app/app.py`.",
    "Poročilo ustvari `python porocilo/make_report.py`.",
])

doc.save(OUT)
print("Shranjeno:", OUT)
