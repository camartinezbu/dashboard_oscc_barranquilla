from pathlib import Path
from html import escape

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
MAP_HEIGHT = 820
LOGO_WIDTH = 180


st.set_page_config(page_title=TITLE, layout="wide")

st.header(TITLE)

logo_left, logo_right, _ = st.columns([1, 1, 4], vertical_alignment="center")
with logo_left:
    st.image(ALCALDIA_LOGO_PATH, width=LOGO_WIDTH)
with logo_right:
    st.image(GOBERNACION_LOGO_PATH, width=LOGO_WIDTH)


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
