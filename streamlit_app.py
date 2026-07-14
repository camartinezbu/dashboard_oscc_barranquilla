from pathlib import Path
from html import escape

import altair as alt
import folium
import geopandas as gpd
import pandas as pd
import streamlit as st
from folium.features import DivIcon
from streamlit_folium import st_folium


TITLE = "Seguimiento al Homicidio Intencional en Atlántico 2026"
DATA_PATH = Path("geo/vector_atlantico.gpkg")
HOMICIDE_DATA_URL = "https://docs.google.com/spreadsheets/d/1xU94rJdPjOC6vtsk-DjBTm5qn9wZwtkt/export?format=xlsx"
ALCALDIA_LOGO_PATH = Path("assets/logo_alcaldia_barranquilla.svg")
GOBERNACION_LOGO_PATH = Path("assets/logo_gobernacion_atlantico.png")
LAYER_NAME = "mgn_adm_mpio_grafico"
MAP_HEIGHT = 650
LOGO_WIDTH = 180
DECREASE_COLOR = "#15803d"
NEUTRAL_COLOR = "#f3f4f6"
INCREASE_COLOR = "#dc2626"


st.set_page_config(page_title=TITLE, layout="wide")

logo_left, title_column, logo_right = st.columns([1, 4, 1], vertical_alignment="center")
with logo_left:
    st.image(ALCALDIA_LOGO_PATH, width=LOGO_WIDTH)
with title_column:
    st.title(TITLE)
    st.caption("Comparativo año corrido 2025 vs. 2026 por municipio")
with logo_right:
    st.image(GOBERNACION_LOGO_PATH, width=LOGO_WIDTH)


def interpolate_color(start: str, end: str, ratio: float) -> str:
    ratio = max(0, min(1, ratio))
    start_rgb = tuple(int(start[index : index + 2], 16) for index in (1, 3, 5))
    end_rgb = tuple(int(end[index : index + 2], 16) for index in (1, 3, 5))
    rgb = tuple(
        round(start_channel + (end_channel - start_channel) * ratio)
        for start_channel, end_channel in zip(start_rgb, end_rgb)
    )

    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def variation_color(delta: int, max_abs_delta: int) -> str:
    if max_abs_delta == 0 or delta == 0:
        return NEUTRAL_COLOR

    intensity = abs(delta) / max_abs_delta
    if delta < 0:
        return interpolate_color(NEUTRAL_COLOR, DECREASE_COLOR, intensity)

    return interpolate_color(NEUTRAL_COLOR, INCREASE_COLOR, intensity)


@st.cache_data(ttl=600)
def load_boundaries() -> gpd.GeoDataFrame:
    boundaries = gpd.read_file(DATA_PATH, layer=LAYER_NAME).to_crs(epsg=4326)
    records = pd.read_excel(HOMICIDE_DATA_URL, sheet_name="Sheet1")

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
    boundaries["diferencia_2026_2025"] = (
        boundaries["registros_2026"] - boundaries["registros_2025"]
    )
    boundaries["variacion_2026_2025"] = boundaries.apply(format_variation, axis=1)

    max_abs_delta = boundaries["diferencia_2026_2025"].abs().max()
    boundaries["color_variacion"] = boundaries["diferencia_2026_2025"].apply(
        lambda delta: variation_color(delta, max_abs_delta)
    )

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

total_2025 = int(boundaries["registros_2025"].sum())
total_2026 = int(boundaries["registros_2026"].sum())
total_delta = total_2026 - total_2025
if total_2025 == 0 and total_2026 > 0:
    total_variation = "Nuevo registro"
elif total_2025 == 0:
    total_variation = "0%"
else:
    total_variation = f"{((total_2026 - total_2025) / total_2025) * 100:.1f}%"

metric_2025, metric_2026, metric_delta, metric_variation = st.columns(4)
metric_2025.metric("Homicidios 2025", total_2025)
metric_2026.metric("Homicidios 2026", total_2026)
metric_delta.metric("Cambio absoluto", total_delta)
metric_variation.metric("Variación", total_variation)

selector_column, legend_column = st.columns([2, 3], vertical_alignment="bottom")
with selector_column:
    selected_municipality = st.selectbox(
        "Localizar municipio",
        sorted(boundaries["mpio_cnmbr"].unique()),
        index=None,
        placeholder="Seleccione un municipio...",
        format_func=str.title,
        help="Seleccione un municipio para resaltarlo en el mapa.",
    )
with legend_column:
    st.markdown(
        f"""
        <div style="font-size: 0.9rem; margin-bottom: 0.45rem;">Cambio 2026 vs. 2025</div>
        <div style="height: 12px; border-radius: 999px; background: linear-gradient(90deg, {DECREASE_COLOR}, {NEUTRAL_COLOR}, {INCREASE_COLOR}); border: 1px solid #d1d5db;"></div>
        <div style="display: flex; justify-content: space-between; color: #4b5563; font-size: 0.78rem; margin-top: 0.2rem;">
            <span>Bajó</span><span>Sin cambio</span><span>Subió</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

min_x, min_y, max_x, max_y = boundaries.total_bounds
center = [(min_y + max_y) / 2, (min_x + max_x) / 2]

map_view = folium.Map(
    location=center,
    tiles=None,
    zoom_start=10,
    control_scale=True,
    keyboard=False,
)

folium.TileLayer(
    tiles="https://{s}.basemaps.cartocdn.com/light_nolabels/{z}/{x}/{y}{r}.png",
    attr="&copy; OpenStreetMap contributors &copy; CARTO",
    name="Carto Positron No Labels",
    subdomains="abcd",
    max_zoom=20,
).add_to(map_view)

municipalities_layer = folium.GeoJson(
    boundaries,
    name="Municipios",
    style_function=lambda feature: {
        "color": "#111827"
        if feature["properties"]["mpio_cnmbr"] == selected_municipality
        else "#6b7280",
        "fillColor": feature["properties"]["color_variacion"],
        "fillOpacity": 0.72,
        "weight": 4
        if feature["properties"]["mpio_cnmbr"] == selected_municipality
        else 1.2,
    },
    on_each_feature=folium.utilities.JsCode(
        """
        function(feature, layer) {
            layer.on('click', function(event) {
                if (window.activeMunicipalityTooltipLayer) {
                    window.activeMunicipalityTooltipLayer.closeTooltip();
                    window.activeMunicipalityTooltipLayer.unbindTooltip();
                }

                var properties = feature.properties;
                var tooltipHtml = '<div style="' +
                    'width: 200px;' +
                    'font-size: 13px;' +
                    'overflow-wrap: break-word;' +
                    'line-height: 1.3;' +
                    'white-space: normal;' +
                    '">' +
                    '<div style="font-size: 14px; font-weight: 700; margin-bottom: 6px;">' + properties.mpio_cnmbr + '</div>' +
                    '<table style="border-collapse: collapse; width: 100%;">' +
                        '<tr>' +
                            '<td style="padding: 2px 8px 2px 0;">Registros 2025</td>' +
                            '<td style="font-weight: 700; padding: 2px 0; text-align: right;">' + properties.registros_2025 + '</td>' +
                        '</tr>' +
                        '<tr>' +
                            '<td style="padding: 2px 8px 2px 0;">Registros 2026</td>' +
                            '<td style="font-weight: 700; padding: 2px 0; text-align: right;">' + properties.registros_2026 + '</td>' +
                        '</tr>' +
                        '<tr>' +
                            '<td style="padding: 2px 8px 2px 0;">Variación</td>' +
                            '<td style="font-weight: 700; padding: 2px 0; text-align: right;">' + properties.variacion_2026_2025 + '</td>' +
                        '</tr>' +
                    '</table>' +
                    '<div style="color: #6b7280; font-size: 11px; margin-top: 6px;">Año corrido</div>' +
                    '</div>';

                layer.bindTooltip(tooltipHtml, {
                    direction: 'center',
                    permanent: true,
                    sticky: false,
                    opacity: 0.95
                }).openTooltip(event.latlng);

                window.activeMunicipalityTooltipLayer = layer;

                if (event.originalEvent) {
                    L.DomEvent.preventDefault(event.originalEvent);
                    L.DomEvent.stopPropagation(event.originalEvent);
                }

                return false;
            });
        }
        """
    ),
)
municipalities_layer.add_to(map_view)

for _, municipality in boundaries.iterrows():
    label_point = municipality.geometry.representative_point()
    label = escape(municipality["mpio_cnmbr"].title())

    folium.Marker(
        location=[label_point.y, label_point.x],
        interactive=False,
        icon=DivIcon(
            icon_size=(130, 24),
            icon_anchor=(65, 12),
            html=f"""
            <div style="
                color: #111827;
                font-size: 10px;
                font-weight: 700;
                pointer-events: none;
                text-align: center;
                text-shadow: 0 1px 2px white, 0 -1px 2px white, 1px 0 2px white, -1px 0 2px white;
                white-space: nowrap;
            ">{label}</div>
            """,
        ),
    ).add_to(map_view)

map_view.fit_bounds([[min_y, min_x], [max_y, max_x]])

st.subheader("Mapa de variación municipal")
st_folium(
    map_view,
    height=MAP_HEIGHT,
    use_container_width=True,
    returned_objects=[],
)

st.subheader("Municipios que explican el cambio")
chart_data = boundaries[
    [
        "mpio_cnmbr",
        "registros_2025",
        "registros_2026",
        "diferencia_2026_2025",
        "color_variacion",
    ]
].copy()
chart_data["municipio"] = chart_data["mpio_cnmbr"].str.title()
chart_data = chart_data.sort_values("diferencia_2026_2025", ascending=False)
municipality_order = chart_data["municipio"].tolist()

bars = (
    alt.Chart(chart_data)
    .mark_bar(cornerRadiusEnd=3)
    .encode(
        x=alt.X(
            "diferencia_2026_2025:Q",
            title="Cambio absoluto de homicidios",
            axis=alt.Axis(grid=True),
        ),
        y=alt.Y("municipio:N", sort=municipality_order, title=None),
        color=alt.Color("color_variacion:N", scale=None, legend=None),
        tooltip=[
            alt.Tooltip("municipio:N", title="Municipio"),
            alt.Tooltip("registros_2025:Q", title="Registros 2025"),
            alt.Tooltip("registros_2026:Q", title="Registros 2026"),
            alt.Tooltip("diferencia_2026_2025:Q", title="Cambio absoluto"),
        ],
    )
    .properties(height=max(320, len(chart_data) * 22))
)

zero_line = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color="#374151").encode(x="x:Q")
change_chart = bars + zero_line

st.altair_chart(change_chart, width="stretch")

st.caption(
    "Fuente: Elaboración Observatorio de Seguridad y Convivencia Ciudadana con base "
    "en información reportada por autoridades de Seguridad."
)
