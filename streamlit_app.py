from pathlib import Path

import folium
import geopandas as gpd
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium


TITLE = "Seguimiento al Homicidio Intencional en Atlántico"
DATA_PATH = Path("geo/vector_atlantico.gpkg")
EXCEL_PATH = Path("data/datos_homicidio.xlsx")
ALCALDIA_LOGO_PATH = Path("assets/logo_alcaldia_barranquilla.svg")
GOBERNACION_LOGO_PATH = Path("assets/logo_gobernacion_atlantico.png")
LAYER_NAME = "mgn_adm_mpio_grafico"
MAP_HEIGHT = 820
LOGO_WIDTH = 180


st.set_page_config(page_title=TITLE, layout="wide")

st.header(TITLE)

logo_left, logo_right, _ = st.columns([1, 1, 4], vertical_alignment="center")
with logo_left:
    st.image(ALCALDIA_LOGO_PATH, width=LOGO_WIDTH)
with logo_right:
    st.image(GOBERNACION_LOGO_PATH, width=LOGO_WIDTH)


@st.dialog("Bienvenida", width="medium")
def show_welcome_message() -> None:
    st.write(
        "Bienvenido al tablero de visualización de homicidios del Observatorio de "
        "Seguridad y Convivencia Ciudadana de la Alcaldía de Barranquilla. En este "
        "tablero podrá ver un resumen de los registros de homicidio en el año actual "
        "en comparación con el año anterior."
    )


if "welcome_shown" not in st.session_state:
    st.session_state.welcome_shown = True
    show_welcome_message()


@st.cache_data
def load_boundaries() -> gpd.GeoDataFrame:
    boundaries = gpd.read_file(DATA_PATH, layer=LAYER_NAME).to_crs(epsg=4326)
    records = pd.read_excel(EXCEL_PATH, sheet_name="Sheet1")

    records.columns = records.columns.map(str)
    records = records.rename(
        columns={
            "2025": "registros_2025",
            "2026": "registros_2026",
        }
    )

    boundaries["mpio_cdpmp"] = boundaries["mpio_cdpmp"].astype(str).str.zfill(5)
    records["dpmp"] = records["dpmp"].astype(str).str.zfill(5)
    records["registros_2025"] = pd.to_numeric(
        records["registros_2025"], errors="coerce"
    ).fillna(0)
    records["registros_2026"] = pd.to_numeric(
        records["registros_2026"], errors="coerce"
    ).fillna(0)

    boundaries = boundaries.merge(
        records[["dpmp", "registros_2025", "registros_2026"]],
        left_on="mpio_cdpmp",
        right_on="dpmp",
        how="left",
    )
    boundaries["registros_2025"] = boundaries["registros_2025"].fillna(0).astype(int)
    boundaries["registros_2026"] = boundaries["registros_2026"].fillna(0).astype(int)
    boundaries["variacion_2026_2025"] = boundaries.apply(format_variation, axis=1)

    return boundaries


def format_variation(row: pd.Series) -> str:
    previous = row["registros_2025"]
    current = row["registros_2026"]

    if previous == 0 and current == 0:
        return "0%"
    if previous == 0:
        return "Nuevo registro"

    variation = ((current - previous) / previous) * 100
    return f"{variation:.1f}%"


boundaries = load_boundaries()
selected_municipality = st.selectbox(
    "Localizar municipio",
    sorted(boundaries["mpio_cnmbr"].unique()),
    index=None,
    placeholder="Seleccione un municipio...",
    format_func=str.title,
    help="Seleccione un municipio para resaltarlo en el mapa.",
)
min_x, min_y, max_x, max_y = boundaries.total_bounds
center = [(min_y + max_y) / 2, (min_x + max_x) / 2]

map_view = folium.Map(
    location=center,
    tiles=None,
    zoom_start=10,
    control_scale=True,
)

folium.TileLayer(
    tiles="https://{s}.basemaps.cartocdn.com/light_nolabels/{z}/{x}/{y}{r}.png",
    attr="&copy; OpenStreetMap contributors &copy; CARTO",
    name="Carto Positron No Labels",
    subdomains="abcd",
    max_zoom=20,
).add_to(map_view)

folium.GeoJson(
    boundaries,
    name="Municipios",
    style_function=lambda feature: {
        "color": "#15803d"
        if feature["properties"]["mpio_cnmbr"] == selected_municipality
        else "#1d4ed8",
        "fillColor": "#22c55e"
        if feature["properties"]["mpio_cnmbr"] == selected_municipality
        else "#3b82f6",
        "fillOpacity": 0.55
        if feature["properties"]["mpio_cnmbr"] == selected_municipality
        else 0.25,
        "weight": 4
        if feature["properties"]["mpio_cnmbr"] == selected_municipality
        else 1.5,
    },
    tooltip=folium.GeoJsonTooltip(
        fields=["mpio_cnmbr"],
        aliases=["Municipio"],
        sticky=False,
    ),
    popup=folium.GeoJsonPopup(
        fields=[
            "mpio_cnmbr",
            "registros_2025",
            "registros_2026",
            "variacion_2026_2025",
        ],
        aliases=[
            "Municipio",
            "Registros 2025 (Año corrido)",
            "Registros 2026 (Año corrido)",
            "Variación 2026 vs 2025 (Año corrido)",
        ],
        labels=True,
        localize=True,
        max_width=320,
    ),
).add_to(map_view)

map_view.fit_bounds([[min_y, min_x], [max_y, max_x]])

st_folium(
    map_view,
    height=MAP_HEIGHT,
    use_container_width=True,
    returned_objects=[],
)

st.markdown(
    "<p style='text-align: center;'>Fuente: Elaboración Observatorio de Seguridad y "
    "Convivencia Ciudadana con base en información reportada por autoridades de "
    "Seguridad.</p>",
    unsafe_allow_html=True,
)
