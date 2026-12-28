# -*- coding: utf-8 -*-
"""
TSP-modell - webapp (Streamlit)
Brytdök valet "TSP" från kalkylmallen "TSP Kalkylmall_260921_1_test.xlsx"

Modell (samma formler som Excel-kalkylen, situation 4 - Kalkylhandboken):
  Cirkel Area  = D9 om > 0 | D8*PI/4 om D8 > 0 | area centralort | area tätort | areal kommun
  Diameter     = D10 om > 0 | 2*SQRT(C9/PI())
  Vägfaktor    = kommunens värde (om kommun vald & D13 blank) | D13 (om ingen kommun vald)
  Total Reslängd = vagfaktor * (0.7124*SQRT(C12*C9)*(1+0.726/C12) + 2*C15)
  RL per objekt  = Total Reslängd / Antal objekt
  Snitthastighet = kommunens värde (om kommun vald & D19 blank) | D19 om > 0
  RT per objekt  = RL per objekt / Snitthastighet (timmar) -> minuter
  Total Restid   = RT per objekt * Antal objekt (timmar) -> minuter
"""

import json
import math
import io
import os
from dataclasses import dataclass

import streamlit as st
import pandas as pd

st.set_page_config(page_title="TSP-modell", page_icon="🧭", layout="wide")

APP_DIR = os.path.dirname(os.path.abspath(__file__))

@st.cache_data
def load_kommun():
    with open(os.path.join(APP_DIR, "kommun_data.json"), "r", encoding="utf-8") as f:
        return json.load(f)

@st.cache_data
def load_tortor():
    with open(os.path.join(APP_DIR, "tortort_data.json"), "r", encoding="utf-8") as f:
        return json.load(f)

KOMMUN = load_kommun()
TORTORT = load_tortor()

KOMMUN_NAMN = [k["kommun"] for k in KOMMUN]

def kommun_dict():
    return {k["kommun"]: k for k in KOMMUN}

KOM_DICT = kommun_dict()

def tortor_for_kommun(kommun_namn):
    if not kommun_namn:
        return []
    kod = KOM_DICT[kommun_namn]["kod"]
    return [t for t in TORTORT if t["kod"] == kod]

# ---------- Modell ----------
def compute(kommun_name, tort_name, antal, d8, d9, d10, d13, d15, d19):
    kommun = KOM_DICT.get(kommun_name) if kommun_name else None
    land_area = 0.0
    area_centralort = 0.0
    tort_area = 0.0
    kommun_vagfaktor = 0.0
    kommun_snitt = 0.0

    if kommun:
        land_area = kommun.get("land") or 0.0
        area_centralort = kommun.get("area_centralort") or 0.0
        kommun_vagfaktor = kommun.get("vagfaktor") or 0.0
        kommun_snitt = kommun.get("snitthastighet") or 0.0
        if tort_name:
            kod = kommun["kod"]
            tort_area = sum(t["area"] for t in TORTORT
                            if t["kod"] == kod and t["tort"] == tort_name)

    # C8: Kvadrat Area
    c8 = d8 if (d8 is not None and d8 > 0) else 0.0

    # C9: Cirkel Area (IFNS: D9 > 0 | D8*PI/4 | centralort | tätort | land)
    if d9 is not None and d9 > 0:
        c9 = d9
    elif d8 is not None and d8 > 0:
        c9 = d8 * math.pi / 4
    elif kommun and tort_name and tort_name == kommun.get("centralort"):
        c9 = area_centralort
    elif kommun and tort_name:
        c9 = tort_area
    elif kommun and not tort_name:
        c9 = land_area
    else:
        c9 = 0.0

    # C10: Diameter
    if d10 is not None and d10 > 0:
        c10 = d10
    elif c9 > 0:
        c10 = 2 * math.sqrt(c9 / math.pi)
    else:
        c10 = 0.0

    # C13: Vägfaktor (kommun vald & D13 blank -> kommunvärde | ingen kommun & D13 > 0 -> D13)
    if kommun and d13 is None:
        c13 = kommun_vagfaktor
    elif (not kommun) and d13 is not None and d13 > 0:
        c13 = d13
    else:
        c13 = 0.0

    # C15: Transfer
    c15 = d15 if (d15 is not None and d15 > 0) else 0.0

    # C16: Total Reslängd
    if antal and antal > 0 and c9 > 0 and c13 > 0:
        c16 = c13 * (0.7124 * math.sqrt(antal * c9) * (1 + 0.726 / antal) + 2 * c15)
    else:
        c16 = 0.0

    # C17: RL per objekt
    c17 = c16 / antal if (antal and antal > 0) else 0.0

    # C19: Snitthastighet (kommun vald & D19 blank -> kommunvärde | D19 > 0 -> D19)
    if kommun and d19 is None:
        c19 = kommun_snitt
    elif d19 is not None and d19 > 0:
        c19 = d19
    else:
        c19 = 0.0

    # C23: RT per objekt (timmar)
    c23 = c17 / c19 if c19 > 0 else 0.0
    d23 = c23 * 60

    # C22: Total Restid (timmar)
    c22 = c23 * antal if (antal and antal > 0) else 0.0
    d22 = c22 * 60

    return {
        "c8": c8, "c9": c9, "c10": c10, "c12": antal,
        "c13": c13, "c15": c15, "c16": c16, "c17": c17,
        "c19": c19, "c22": c22, "d22": d22, "c23": c23, "d23": d23,
        "land_area": land_area, "area_centralort": area_centralort,
        "tort_area": tort_area,
    }

# ---------- App ----------
st.title("🧭 TSP-modell")
st.caption(
    "Beräkning av schablon för restid och reslängd (Traveling Salesman Problem). "
    "Används för kalkyler enligt situation 4 i Kalkylhandboken – Generella riktlinjer för reskostnader. "
    "Version 260921 · Källa: TSP Kalkylmall"
)

with st.expander("ℹ️ Så fungerar kalkylen", expanded=False):
    st.markdown(
        """
**Inputs (gula fält):** Kommun, Tätort, Antal objekt, samt valfria överstyrningar.
**Exempel:** välj kommun → tätort (eller 'Hel kommun') → antal objekt → lästsvaren visas automagiskt.

- **Kvadrat Area / Cirkel Area / Diameter**: om du anger kvadrat-area (D8) används den via 4·area/π = cirkel-area.
  Anger du cirkel-area (D9) används den direkt. Anger du diameter (D10) används den direkt.
- **Vägfaktor (D13)**: Excel-verktyget ignorerar överstyring när en kommun är vald (kalkylens beteende).
  Ange vägfaktor bara när ingen kommun är vald.
- **Transfer (km) (D15)**: extra distans som läggs till i total reslängd.
- **Snitthastighet (km/tim) (D19)**: kan överstyra kommunens värde.
        """
    )

col_in1, col_in2 = st.columns([1.1, 1.0], gap="large")

with col_in1:
    st.subheader("Inmatning")

    # Kommun
    kommun_options = ["(Ingen)"] + KOMMUN_NAMN
    kommun_val = st.selectbox("Kommun", kommun_options, index=1)
    kommun_namn = None if kommun_val == "(Ingen)" else kommun_val
    kommun = KOM_DICT.get(kommun_namn) if kommun_namn else None

    # Tätort – baseras på vald kommun
    if kommun:
        centralort = kommun.get("centralort") or ""
        orter_lista = sorted({t["tort"] for t in TORTORT if t["kod"] == kommun["kod"]})
        options = ["(Hel kommun)"]
        if centralort and centralort not in orter_lista:
            options.append(centralort)
        elif centralort and centralort in orter_lista:
            options.append(centralort)
        options += [o for o in orter_lista if o != centralort]
        # unique order, keep centralort first
        seen = set()
        uniq = []
        for o in options:
            if o not in seen:
                uniq.append(o)
                seen.add(o)
        options = uniq
        tort_val = st.selectbox("Tätort", options, index=0)
        tort_namn = None if tort_val == "(Hel kommun)" else tort_val
    else:
        tort_val = None
        tort_namn = None
        st.selectbox("Tätort", ["(Välj kommun först)"], disabled=True)
        st.caption("Välj en kommun för att se tätorterna.")

    antal = st.number_input("Antal objekt (st)", min_value=0, max_value=10000, value=10, step=1)

with col_in2:
    with st.expander("⚙️ Override-fälten (valfria)", expanded=True):
        st.caption("Lämna tomt (0) för att använda kalkylens standardvärden.")
        d10 = st.number_input("Diameter (km)", min_value=0.0, max_value=1000.0, value=0.0, step=0.5, format="%.2f")
        d9 = st.number_input("Cirkel Area (km²)", min_value=0.0, max_value=100000.0, value=0.0, step=5.0, format="%.2f")
        d8 = st.number_input("Kvadrat Area (km²)", min_value=0.0, max_value=100000.0, value=0.0, step=5.0, format="%.2f")
        st.markdown("*(Kvadrat Area → cirkel-area = D8·π/4)*")
        d15 = st.number_input("Transfer (km)", min_value=0.0, max_value=500.0, value=0.0, step=1.0, format="%.2f")
        d13 = st.number_input("Vägfaktor (endast utan vald kommun)", min_value=0.0, max_value=5.0, value=0.0, step=0.05, format="%.2f")
        d19 = st.number_input("Snitthastighet (km/tim)", min_value=0.0, max_value=120.0, value=0.0, step=1.0, format="%.0f")

# Normalisera overrides: 0 = tomt
d8_eff = d8 if d8 > 0 else None
d9_eff = d9 if d9 > 0 else None
d10_eff = d10 if d10 > 0 else None
d13_eff = d13 if d13 > 0 else None
d15_eff = d15 if d15 > 0 else None
d19_eff = d19 if d19 > 0 else None

# Vägfaktor: ignoreras (enligt Excel) om kommun är vald
if kommun and d13_eff is not None:
    st.warning("⚠️ Vägfaktor-override ignoreras när en kommun är vald (originalets beteende). "
               "Välj ingen kommun eller rensa fältet.")

res = compute(kommun_namn, tort_namn, antal, d8_eff, d9_eff, d10_eff,
              None if d13 is None else d13_eff, d15_eff, d19_eff)

# ---------- Resultat ----------
st.divider()
st.subheader("Resultat")

m1, m2, m3, m4 = st.columns(4)
m1.metric("Total reslängd", f"{res['c16']:.1f} km")
m2.metric("Total restid", f"{res['c22']:.2f} tim", f"{res['d22']:.0f} min")
m3.metric("RL per objekt", f"{res['c17']:.2f} km")
m4.metric("RT per objekt", f"{res['c23']:.2f} tim", f"{res['d23']:.0f} min")

col_r1, col_r2 = st.columns([1.2, 1.0])

with col_r1:
    st.markdown("**Detaljer**")
    detail = pd.DataFrame([
        ["Kvadrat Area (km²)", res["c8"]],
        ["Cirkel Area (km²)", res["c9"]],
        ["Diameter (km)", res["c10"]],
        ["Vägfaktor", res["c13"]],
        ["Transfer (km)", res["c15"]],
        ["Total Reslängd (km)", res["c16"]],
        ["RL per objekt (km)", res["c17"]],
        ["Snitthastighet (km/tim)", res["c19"]],
        ["Total Restid (timmar)", res["c22"]],
        ["Total Restid (minuter)", res["d22"]],
        ["RT per objekt (timmar)", res["c23"]],
        ["RT per objekt (minuter)", res["d23"]],
    ], columns=["Post", "Värde"])
    detail["Värde"] = detail["Värde"].apply(lambda v: f"{v:,.2f}" if isinstance(v, float) else v)
    st.dataframe(detail, hide_index=True, use_container_width=True)

with col_r2:
    st.markdown("**Kommuninfo**")
    if kommun:
        info = {
            "Kommun": kommun["kommun"],
            "Centralort": kommun.get("centralort") or "-",
            "Län": kommun.get("lan") or "-",
            "Folkmängd": f"{(kommun.get('folkmangd') or 0):,.0f}".replace(",", " "),
            "Area (km²)": f"{(kommun.get('area') or 0):,.2f}".replace(",", " "),
            "Land (km²)": f"{(kommun.get('land') or 0):,.2f}".replace(",", " "),
            "Täthet (inv/km²)": f"{(kommun.get('tatthet') or 0):,.1f}".replace(",", " "),
            "Vattenandel": f"{(kommun.get('vattenandel') or 0)*100:.1f} %",
            "Vägfaktor": f"{(kommun.get('vagfaktor') or 0):.3f}",
            "Snitthastighet": f"{(kommun.get('snitthastighet') or 0):.1f} km/tim",
            "Area centralort (km²)": f"{(kommun.get('area_centralort') or 0):,.2f}".replace(",", " "),
        }
        if tort_namn:
            info["Vald tätort"] = tort_namn
            info["Area vald tätort (km²)"] = f"{res['tort_area']:,.2f}".replace(",", " ")
        info_df = pd.DataFrame(list(info.items()), columns=["Post", "Värde"])
        st.dataframe(info_df, hide_index=True, use_container_width=True)
    else:
        st.info("Ingen kommun vald — ange värden och overrides manuellt för att få resultat.")

# ---------- Excel-export ----------
st.divider()
col_x1, col_x2, col_x3 = st.columns([1, 1, 2])

export_html = io.BytesIO()
with pd.ExcelWriter(export_html, engine="openpyxl") as writer:
    pd.DataFrame([
        ["Kommun", kommun_namn or "(ingen)"],
        ["Tätort", tort_namn or "(hela kommunen)"],
        ["Antal objekt (st)", antal],
        ["Kvadrat Area (km²)", res["c8"]],
        ["Cirkel Area (km²)", res["c9"]],
        ["Diameter (km)", res["c10"]],
        ["Vägfaktor", res["c13"]],
        ["Transfer (km)", res["c15"]],
        ["Snitthastighet (km/tim)", res["c19"]],
        ["Total Reslängd (km)", res["c16"]],
        ["RL per objekt (km)", res["c17"]],
        ["Total Restid (timmar)", res["c22"]],
        ["Total Restid (minuter)", res["d22"]],
        ["RT per objekt (timmar)", res["c23"]],
        ["RT per objekt (minuter)", res["d23"]],
    ], columns=["Post", "Värde"]).to_excel(writer, index=False, startrow=0, sheet_name="Resultat")
export_html.seek(0)

col_x1.download_button(
    "⬇️ Ladda ner resultat (.xlsx)",
    data=export_html.getvalue(),
    file_name="tsp_resultat.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    use_container_width=True,
)

st.caption("Ver. 260921 · Baserat på Excel-kalkylmallen TSP Kalkylmall_260921_1_test.xlsx · Gratis hosting via Streamlit Community Cloud")
