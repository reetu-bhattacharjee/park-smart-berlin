# Park Smart: a bike theft risk check for Berlin
# Run it from the repository folder:
#   streamlit run app/streamlit_app.py
# Reads three files from the data/ folder next to this file and writes nothing.
# Layout: a website on a wide screen; on a narrow screen (phone) the columns stack into one column by themselves.

import io                                                                 # io: keep a drawn map in memory as a picture
import math                                                               # math: angle -> compass direction
import os                                                                 # os: read an optional setting from the environment
from pathlib import Path                                                  # Path: builds folder and file paths

import geopandas as gpd                                                   # map shapes (region outlines)
import matplotlib.pyplot as plt                                           # drawing the maps
import numpy as np                                                        # maths on whole columns
import pandas as pd                                                       # tables
import streamlit as st                                                    # the app framework
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm       # colour scale for the maps
from shapely.geometry import Point                                        # one map point (the address)
from shapely.ops import nearest_points                                    # nearest point of a region to the address

HERE = Path(__file__).parent                                              # the folder of this file (app/)
DATA = Path(os.environ.get("PARKSMART_DATA", HERE / "data"))             # the data folder next to this file
SCORES = DATA / "score_table.csv"                                         # from the notebook, step 11
SHAPES = DATA / "regions.geojson"                                         # from the notebook, step 4
LOOKUP = DATA / "address_lookup.parquet"                                  # from the notebook, step 13 (address -> region, map position)

BANDS = {"day": "Day (06:00–18:00)", "night": "Night (18:00–06:00)"}      # app labels for the two time bands
CLASSES = {"<300": "under €300", "300-999": "€300–999", "1000-1999": "€1,000–1,999",
           "2000-2999": "€2,000–2,999", "3000+": "€3,000 or more"}         # app labels for the five price classes
ADVICE = [("Polizei Berlin: Fahrraddiebstahl verhindern (Preventing bike theft, in German)",
           "https://www.berlin.de/polizei/aufgaben/praevention/diebstahl-und-einbruch/artikel.228483.php"),
          ("ProPK leaflet: Räder richtig sichern (Lock bikes properly, in German)",
           "https://www.polizei-beratung.de/medienangebot/detail/25-raeder-richtig-sichern/")]   # links only, no copied text
CREDITS = """
- Bike thefts: Polizei Berlin, ["Fahrraddiebstahl in Berlin"](https://daten.berlin.de/datensaetze/fahrraddiebstahl-in-berlin),
  licence [CC BY](https://opendefinition.org/licenses/cc-by/) (licence link as given by the Berlin open data register);
  version of 2 Nov 2026; cleaned and aggregated.
- Regions and residents: Amt für Statistik Berlin-Brandenburg /
  [Lebensweltlich orientierte Räume (LOR) (01.01.2021)](https://daten.berlin.de/datensaetze/lebensweltlich-orientierte-raume-lor-01-01-2021-wfs-34c86848)
  and Amt für Statistik Berlin-Brandenburg /
  [Einwohnerdichte 2024 (Umweltatlas)](https://daten.berlin.de/datensaetze/einwohnerdichte-2024-umweltatlas-wfs-c085adc5),
  licence [CC BY 3.0 DE](https://creativecommons.org/licenses/by/3.0/de/); aggregated per region.
- Stations and stops: VBB Verkehrsverbund Berlin-Brandenburg GmbH,
  ["VBB-Fahrplandaten via GTFS"](https://daten.berlin.de/datensaetze/vbb-fahrplandaten-via-gtfs),
  licence [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); stations and stop points counted per region.
- Bike stands: GB infraVelo GmbH,
  [Fahrradabstellanlagen (seit 2021)](https://daten.berlin.de/datensaetze/fahrradabstellanlagen-seit-2021-wfs-4f226c23),
  licence [dl-de/zero-2.0](https://www.govdata.de/dl-de/zero-2-0).
- Addresses (address search and map pin): Amt für Statistik Berlin-Brandenburg,
  [Adressen Berlin](https://daten.berlin.de/datensaetze/adressen-berlin-wfs-634ab8ba),
  licence [dl-de/zero-2.0](https://www.govdata.de/dl-de/zero-2-0).
"""
MAP_CREDIT = ("Region outlines: Amt für Statistik Berlin-Brandenburg / Lebensweltlich orientierte Räume (LOR) (01.01.2021), "
              "[CC BY 3.0 DE](https://creativecommons.org/licenses/by/3.0/de/).")

INK, GREEN = "#1a1a19", "#0f6e3c"                                         # text colour; colour of the lower-score marks
COLOURS = LinearSegmentedColormap.from_list(
    "score", ["#1c5cab", "#86b6ef", "#f0efec", "#ec8b85", "#c23b3a"])     # blue = below Berlin, grey = 1.0, red = above
NORM = TwoSlopeNorm(vcenter=0, vmin=-2, vmax=2)                           # doubling scale: ¼ × … 4 ×, Berlin (1 ×) in the middle

st.set_page_config(page_title="Park Smart", page_icon="🚲", layout="wide")   # browser tab title, wide page
st.markdown("""
<style>
.title {font-family: Georgia, 'Times New Roman', serif; font-weight: 700; font-size: 2.4rem; color: #1b3a4b; margin: 0;}
.bubble {position: relative; display: inline-block; border: 2px solid #1b3a4b; border-radius: 16px; padding: 12px 22px;
  margin: 8px 0 22px 0; font-family: Georgia, 'Times New Roman', serif; font-style: italic; font-size: 1.25rem; color: #1b3a4b;}
.bubble:after {content: ""; position: absolute; left: 40px; bottom: -12px; width: 20px; height: 20px; background: #fff;
  border-right: 2px solid #1b3a4b; border-bottom: 2px solid #1b3a4b; transform: rotate(45deg);}
[data-testid="stBaseButton-primary"] {font-weight: 700; font-size: 1.05rem; border-radius: 10px; padding: 0.5rem 1.6rem;}
.verdict {border-radius: 14px; padding: 20px 26px; margin: 10px 0 6px 0;}
.verdict .where {font-size: 0.95rem; color: #5f5e5a;}
.verdict .big {font-family: Georgia, 'Times New Roman', serif; font-size: 3rem; font-weight: 700; line-height: 1.1;}
.verdict .word {font-size: 1.3rem; font-weight: 600; color: #1a1a19;}
.verdict .line {font-size: 1.02rem; margin-top: 8px; color: #1a1a19;}
.card {border: 1px solid #e1e0d9; border-radius: 12px; padding: 14px 18px; margin-bottom: 10px;}
.card .label {font-size: 0.85rem; color: #5f5e5a;}
.card .value {font-size: 1.45rem; font-weight: 700; color: #1a1a19; line-height: 1.25;}
.card .note {font-size: 0.85rem; color: #5f5e5a;}
.small {font-size: 0.82rem; color: #5f5e5a;}
@media (max-width: 640px) {                                    /* phone: smaller headings and numbers */
  .title {font-size: 1.9rem;} .bubble {font-size: 1.05rem; display: block;} .verdict .big {font-size: 2.3rem;}
}
</style>
""", unsafe_allow_html=True)                                              # page styles


# ------------------------------------------------------------------ reading the files (once per start, then kept in memory)
@st.cache_data
def load_scores():
    table = pd.read_csv(SCORES, dtype={"region": str, "lower_neighbour": str})   # region codes stay text
    table["district_name"] = table["district"].str.split(" - ").str[1]    # "01 - Mitte" -> "Mitte"
    return table


@st.cache_resource
def load_shapes():
    shapes = gpd.read_file(SHAPES).to_crs(25833)[["bzr_id", "geometry"]]  # outlines in metres (true shapes)
    touching = gpd.sjoin(shapes.assign(geometry=shapes.buffer(1)), shapes, predicate="intersects")   # regions that touch
    touching = touching[touching["bzr_id_left"] != touching["bzr_id_right"]]   # not a region with itself
    neighbours = touching.groupby("bzr_id_left")["bzr_id_right"].apply(list).to_dict()   # region -> list of neighbours
    shapes["geometry"] = shapes.simplify(5)                               # drop corner points closer than 5 m: faster maps
    return shapes.set_index("bzr_id"), neighbours


@st.cache_resource
def load_addresses():
    if not LOOKUP.exists():                                               # notebook 5 not run yet: no address search
        return None
    table = pd.read_parquet(LOOKUP, columns=["str_name", "label", "region", "x", "y"])   # street, house-number label, region, position
    return table.set_index("str_name").sort_index()                       # sorted by street: finding one street is fast


scores = load_scores()
shapes, neighbours = load_shapes()
streets = load_addresses()                                                # None if notebook 5 has not written the file
names = (scores.drop_duplicates("region")
         .assign(label=lambda t: t["region_name"] + "  (" + t["district_name"] + ")")
         .sort_values("label"))                                           # one entry per region, alphabetical


def compass(dx, dy):                                                      # direction of a step east (dx) and north (dy) in words
    words = ["east", "north-east", "north", "north-west", "west", "south-west", "south", "south-east"]
    return words[int(((math.degrees(math.atan2(dy, dx)) + 22.5) % 360) // 45)]


@st.cache_data(max_entries=200)                                           # the same answer again -> worked out only once
def lower_area(region, band, price, x=None, y=None):
    """The lower-scoring place to show: from an address, the nearest region with a lower score anywhere in Berlin;
    from the area list, the bordering region with the lowest score (both only if lower than the chosen region)."""
    same = scores[(scores["time_band"] == band) & (scores["price_class"] == price)].set_index("region")
    mine = same.loc[region, "score"]
    if mine < 0.8:                                                        # already clearly below the Berlin average:
        return None                                                       # no reason to send anyone elsewhere
    if x is None:                                                         # area list: from the score table (notebook 4)
        r = same.loc[region]
        if not isinstance(r["lower_neighbour"], str):
            return None
        code = r["lower_neighbour"]
        p = shapes.loc[code, "geometry"].representative_point()
        return {"code": code, "name": same.loc[code, "region_name"], "score": same.loc[code, "score"],
                "x": p.x, "y": p.y, "metres": None, "direction": None}
    lower = same[same["score"] < mine].index                              # every region with a lower score
    if len(lower) == 0:
        return None
    home = Point(x, y)
    dist = shapes.loc[lower, "geometry"].distance(home)                   # straight-line distance to each region's edge (m)
    code = dist.idxmin()                                                  # the nearest one
    near_pt = nearest_points(home, shapes.loc[code, "geometry"])[1]       # where that region begins
    return {"code": code, "name": same.loc[code, "region_name"], "score": same.loc[code, "score"],
            "x": near_pt.x, "y": near_pt.y, "metres": int(round(dist[code] / 50) * 50),
            "direction": compass(near_pt.x - x, near_pt.y - y)}


def as_picture(fig):                                                      # a drawn map -> picture bytes (so it can be remembered)
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return buffer.getvalue()


@st.cache_data(max_entries=200)
def close_up_map(region, band, price, x=None, y=None, address=None):      # your area (or address) and what is around it
    same = scores[(scores["time_band"] == band) & (scores["price_class"] == price)].set_index("region")
    m = shapes.join(same[["score", "region_name"]])                       # outline + score
    m["log2"] = np.log2(m["score"]).clip(-2, 2)                           # doubling scale for the colours
    alt = lower_area(region, band, price, x, y)
    show = [region] + neighbours.get(region, []) + ([alt["code"]] if alt else [])   # regions the zoom box must contain
    x0, y0, x1, y1 = m.loc[show].total_bounds
    if x is not None:                                                     # address: zoom around the pin and the lower area
        x0, y0, x1, y1 = min(x, alt["x"] if alt else x), min(y, alt["y"] if alt else y), \
                         max(x, alt["x"] if alt else x), max(y, alt["y"] if alt else y)
        half = max(x1 - x0, y1 - y0, 2500) / 2 * 1.6                      # at least 2.5 km across, with room around
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        x0, x1, y0, y1 = cx - half, cx + half, cy - half, cy + half
    pad = 0.08 * max(x1 - x0, y1 - y0)
    fig, ax = plt.subplots(figsize=(7, 6.4))
    m.plot(column="log2", cmap=COLOURS, norm=NORM, edgecolor="white", linewidth=1.0, ax=ax)   # every region by score
    ax.set_xlim(x0 - pad, x1 + pad)
    ax.set_ylim(y0 - 2.5 * pad, y1 + 2.5 * pad)                           # room on top and bottom for the two labels
    for code_, r in m.iterrows():                                         # names of the regions inside the box
        p = r.geometry.representative_point()
        if code_ not in (region, alt["code"] if alt else None) and x0 - pad < p.x < x1 + pad and y0 - pad < p.y < y1 + pad:
            ax.annotate(f"{r['region_name']}\n{r['score']:.1f} ×", (p.x, p.y), ha="center", va="center", fontsize=7,
                        color=INK, bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.7))
    gpd.GeoSeries([m.loc[region, "geometry"]]).boundary.plot(ax=ax, color=INK, linewidth=2.6)   # thick outline: chosen region
    if x is None:                                                         # area list: dot in the region
        q = m.loc[region, "geometry"].representative_point()
        px, py, text = q.x, q.y, f"Your choice: {m.loc[region, 'region_name']}\n{m.loc[region, 'score']:.1f} × Berlin"
    else:                                                                 # address: the pin
        px, py, text = x, y, f"Your address: {address}\n{m.loc[region, 'region_name']}, {m.loc[region, 'score']:.1f} × Berlin"
    ax.plot(px, py, marker="o", markersize=11, color=INK, markeredgecolor="white", markeredgewidth=2, zorder=6)
    ax.annotate(text, (px, py), xytext=(0.02, 0.02), textcoords="axes fraction", ha="left", va="bottom", fontsize=9,
                fontweight="bold", color="white", bbox=dict(boxstyle="round,pad=0.4", fc=INK, ec="none"),
                arrowprops=dict(arrowstyle="-", color=INK, lw=1.3), zorder=7)
    if alt:                                                               # the lower-scoring place: dashed outline and star
        gpd.GeoSeries([m.loc[alt["code"], "geometry"]]).boundary.plot(ax=ax, color=GREEN, linewidth=2.6, linestyle="--")
        if x is not None:                                                 # address: dashed line from the pin to where it begins
            ax.plot([x, alt["x"]], [y, alt["y"]], color=GREEN, linewidth=2, linestyle=":", zorder=5)
            where = f"about {alt['metres']:,} m {alt['direction']}"
        else:
            where = "borders your area"
        ax.plot(alt["x"], alt["y"], marker="*", markersize=24, color=GREEN, markeredgecolor="white", markeredgewidth=1.5, zorder=6)
        ax.annotate(f"★ Lower score: {alt['name']}\n{alt['score']:.1f} × Berlin, {where}", (alt["x"], alt["y"]),
                    xytext=(0.98, 0.98), textcoords="axes fraction", ha="right", va="top", fontsize=9, fontweight="bold",
                    color="white", bbox=dict(boxstyle="round,pad=0.4", fc=GREEN, ec="none"),
                    arrowprops=dict(arrowstyle="-", color=GREEN, lw=1.3), zorder=7)
    ax.set_axis_off()
    return as_picture(fig)


@st.cache_data(max_entries=200)
def berlin_map(region, band, price, x=None, y=None):                      # all 143 regions, your place marked
    same = scores[(scores["time_band"] == band) & (scores["price_class"] == price)].set_index("region")
    m = shapes.join(same[["score"]])
    m["log2"] = np.log2(m["score"]).clip(-2, 2)
    alt = lower_area(region, band, price, x, y)
    fig, ax = plt.subplots(figsize=(6.5, 6.4))
    m.plot(column="log2", cmap=COLOURS, norm=NORM, edgecolor="white", linewidth=0.4, ax=ax)
    gpd.GeoSeries([m.loc[region, "geometry"]]).boundary.plot(ax=ax, color=INK, linewidth=2.2)
    if x is not None:
        ax.plot(x, y, marker="o", markersize=8, color=INK, markeredgecolor="white", markeredgewidth=1.5, zorder=5)
    if alt:
        ax.plot(alt["x"], alt["y"], marker="*", markersize=16, color=GREEN, markeredgecolor="white", markeredgewidth=1.2, zorder=5)
    ax.set_axis_off()
    bar = fig.colorbar(plt.cm.ScalarMappable(norm=NORM, cmap=COLOURS), ax=ax, shrink=0.6, ticks=[-2, -1, 0, 1, 2],
                       orientation="horizontal", pad=0.02)
    bar.ax.set_xticklabels(["¼ ×", "½ ×", "1 × Berlin", "2 ×", "4 ×"])
    bar.outline.set_visible(False)
    return as_picture(fig)


# ------------------------------------------------------------------ title, question, choices, button
st.markdown('<div class="title">🚲 Park Smart</div><div class="bubble">How risky is it to leave my bike here?</div>',
            unsafe_allow_html=True)


@st.fragment                                                              # changing a choice re-runs only this part, not the maps
def choices():
    ways = ["Address", "Area list"] if streets is not None else ["Area list"]   # address search only if notebook 5 has run
    way = st.radio("Find my place by", ways, horizontal=True)
    left, mid, right = st.columns([2.2, 1.4, 1.4])                        # side by side on a laptop, stacked on a phone
    with left:
        if way == "Address":                                              # street first, then its house numbers
            street = st.selectbox("Street", streets.index.unique(), index=None, placeholder="Type a street name …")
            numbers = streets.loc[[street]] if street else None           # the addresses of that street
            number = st.selectbox("House number", [] if numbers is None else list(numbers["label"]), index=None,
                                  placeholder="Pick the house number" if street else "Pick a street first",
                                  disabled=street is None)
        else:                                                             # the list of 143 regions
            label = st.selectbox("Area", names["label"],
                                 index=int(np.flatnonzero(names["region_name"].eq("Alexanderplatz"))[0]))
    with mid:
        band = st.radio("Time", list(BANDS), format_func=BANDS.get, index=1, horizontal=True)
    with right:
        price = st.selectbox("Bike price", list(CLASSES), format_func=CLASSES.get, index=2)
    if st.button("Check my risk", type="primary"):                       # only now is the answer worked out
        if way == "Address" and not (street and number):                  # address incomplete
            st.warning("Please pick a street and a house number first.")
            return
        if way == "Address":                                              # region and map position of that address (notebook 5)
            hit = numbers[numbers["label"] == number].iloc[0]
            st.session_state["choice"] = (hit["region"], band, price, int(hit["x"]), int(hit["y"]), f"{street} {number}")
        else:                                                             # the region from the list
            st.session_state["choice"] = (names.loc[names["label"].eq(label), "region"].iloc[0], band, price, None, None, None)
        st.rerun()                                                        # now redraw the whole page with the new answer


choices()
if "choice" not in st.session_state:                                      # before the first press: only a hint
    st.markdown('<p class="small">Type your address (or pick an area), choose the time and your bike\'s price, then press '
                '<b>Check my risk</b>. Scores compare reported street thefts per resident with Berlin on average. '
                'The app does not save what you type.</p>', unsafe_allow_html=True)
    st.stop()                                                             # nothing more to show yet
region, band, price, x, y, address = st.session_state["choice"]           # the choice from the last press

row = scores[(scores["region"] == region) & (scores["time_band"] == band) & (scores["price_class"] == price)].iloc[0]
same = scores[(scores["time_band"] == band) & (scores["price_class"] == price)]   # all 143 regions for this band and class
alt = lower_area(region, band, price, x, y)                               # the lower-scoring place to show, if any

# ------------------------------------------------------------------ the answer: verdict and three cards
score = row["score"]
if score < 0.8:                                                           # clearly below Berlin
    word, background, accent = "Lower than the Berlin average", "#e3eefb", "#1c5cab"
elif score <= 1.25:                                                       # close to Berlin
    word, background, accent = "About the Berlin average", "#f0efec", "#5f5e5a"
else:                                                                     # clearly above Berlin
    word, background, accent = "Higher than the Berlin average", "#fbe5e3", "#a8302f"
st.markdown(f"""
<div class="verdict" style="background:{background}; border-left: 10px solid {accent};">
  <div class="where">{(address + " → region ") if address else ""}{row['region_name']} ({row['district_name']}) · {BANDS[band].split(' (')[0].lower()} · {CLASSES[price]}</div>
  <div class="big" style="color:{accent};">{score:.1f} × Berlin</div>
  <div class="word">{word}</div>
  <div class="line">About <b>{row['expected_per_month']:.1f}</b> such thefts are reported in this region in a typical month.</div>
</div>
""", unsafe_allow_html=True)                                              # the coloured verdict banner

a, b, c = st.columns(3)                                                   # three cards; stacked on a phone
a.markdown(f"""<div class="card"><div class="label">Rank in Berlin</div>
<div class="value">{row['rank']} of {len(same)}</div><div class="note">1 = highest score for this time and price</div></div>""",
           unsafe_allow_html=True)
b.markdown(f"""<div class="card"><div class="label">In a typical month</div>
<div class="value">{row['likely_low']} to {row['likely_high']} bikes</div>
<div class="note">reported stolen in this region in 9 of 10 months; not the chance that your bike is stolen</div></div>""",
           unsafe_allow_html=True)
if alt and address:                                                       # from an address: the nearest lower-scoring region
    c.markdown(f"""<div class="card"><div class="label">★ Nearest lower score (on the map)</div>
<div class="value">{alt['name']}</div>
<div class="note">{alt['score']:.1f} × Berlin; begins about {alt['metres']:,} m {alt['direction']} of your address</div></div>""",
               unsafe_allow_html=True)
elif alt:                                                                 # from the area list: the lowest bordering region
    c.markdown(f"""<div class="card"><div class="label">★ Lower score nearby (on the map)</div>
<div class="value">{alt['name']}</div><div class="note">{alt['score']:.1f} × Berlin, borders your area</div></div>""",
               unsafe_allow_html=True)
elif score < 0.8:                                                         # already clearly below Berlin
    c.markdown("""<div class="card"><div class="label">Lower score nearby</div><div class="value">not needed</div>
<div class="note">this region is already below the Berlin average for this time and price</div></div>""", unsafe_allow_html=True)
else:
    c.markdown("""<div class="card"><div class="label">Lower score nearby</div><div class="value">none</div>
<div class="note">no region nearby has a lower score for this time and price</div></div>""", unsafe_allow_html=True)

# ------------------------------------------------------------------ the maps (each one drawn once, then remembered)
close_up, overview = st.columns([1.25, 1])                                # side by side on a laptop, stacked on a phone
with close_up:
    st.markdown("**Your address and the regions around it**" if address else "**Your area and the regions around it**")
    st.image(close_up_map(region, band, price, x, y, address), width="stretch")
    st.markdown('<p class="small">Black: your ' + ("address and its region" if address else "choice") +
                ' · ★ dashed green: ' + ("the nearest region with a lower score (straight-line distance to its edge)"
                                         if address else "the bordering region with the lowest score, if lower than yours") +
                ' · numbers: score × Berlin average. Scores are for whole regions, not single streets.</p>',
                unsafe_allow_html=True)
with overview:
    st.markdown(f"**All 143 regions** · {BANDS[band].split(' (')[0].lower()} · {CLASSES[price]}")
    st.image(berlin_map(region, band, price, x, y), width="stretch")
    st.markdown('<p class="small">Blue: lower than the Berlin average · grey: about average · red: higher.</p>',
                unsafe_allow_html=True)
st.caption(MAP_CREDIT)

# ------------------------------------------------------------------ table, advice, limits, credits
with st.expander("All 143 regions as a table"):
    st.dataframe(same.sort_values("rank")[["rank", "region_name", "district_name", "score", "likely_low", "likely_high"]]
                 .rename(columns={"region_name": "region", "district_name": "district",
                                  "likely_low": "low", "likely_high": "high"}),
                 hide_index=True, width="stretch")

st.markdown("**Official advice on locking your bike**")
for text, url in ADVICE:
    st.markdown(f"- [{text}]({url})")

with st.expander("What this score can and cannot say"):
    st.markdown("""
- It compares **reported street thefts per resident** between regions, for one time of day and one bike price.
- Scores exist for the **143 regions**, not for single streets: an address gets the score of its region.
- It is **not** the chance that your bike is stolen: the data do not say how many bikes are parked anywhere.
- "Lower score" means a lower score in the data, not a guarantee. It is shown only when your place is not already below the
  Berlin average (score under 0.8). Distances are straight lines to the edge of a region.
- It does not compare price classes with each other: a class with more thefts may simply have more bikes.
- Thefts that were never reported to the police are missing.
- Bikes stolen from cellars and attics are not part of the score (street thefts only).
- Based on """ + scores["period"].iloc[0] + ".")

st.markdown("**Data credits**")                                          # always visible (the licences ask for credit)
st.markdown(CREDITS)
st.markdown('<p class="small">This app is not an official service of Polizei Berlin.</p>', unsafe_allow_html=True)
