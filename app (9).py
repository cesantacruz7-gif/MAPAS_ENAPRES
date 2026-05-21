# =============================================================================
#  MAPA GPS INTERACTIVO  ·  Streamlit + Folium
#  Instalacion:  pip install streamlit folium streamlit-folium pandas openpyxl
#  Ejecucion:    streamlit run app.py
# =============================================================================

import io
import warnings
import streamlit as st
import pandas as pd
import folium
from folium.plugins import MarkerCluster, Fullscreen, MiniMap, MeasureControl
from streamlit_folium import st_folium

warnings.filterwarnings("ignore")

# ── Pagina ─────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Mapa GPS Interactivo",
    page_icon="🗺️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap');
    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
    .main-title {
        font-size: 2rem; font-weight: 700; color: #1a1a2e;
        border-bottom: 3px solid #3498db; padding-bottom: .4rem; margin-bottom: 1rem;
    }
    .stat-card {
        background: linear-gradient(135deg, #1a1a2e, #16213e);
        color: white; border-radius: 12px; padding: 1rem 1.4rem;
        text-align: center; box-shadow: 0 4px 15px rgba(0,0,0,.2);
    }
    .stat-card .num { font-size: 1.8rem; font-weight: 700; color: #3498db; }
    .stat-card .lbl { font-size: .75rem; opacity: .8; letter-spacing: .05em; text-transform: uppercase; }
    .sec { font-size: .68rem; font-weight: 700; text-transform: uppercase;
           letter-spacing: .08em; color: #aaa; margin: .9rem 0 .15rem; }
    div[data-testid="stFileUploader"] { border: 2px dashed #3498db !important; border-radius: 10px; }
</style>
""", unsafe_allow_html=True)

# ── Constantes ─────────────────────────────────────────────────────────────────
REQUIRED_COLS = [
    "ANIO", "MES", "CONGLOMERADO", "VIVIENDA", "HOGAR",
    "DEPARTAMENTO", "PROVINCIA", "DISTRITO", "CENTRO_POBLADO",
    "AGUA", "DESAGUE", "LUZ", "P135", "P170", "P113",
    "GPSLATITUDE", "GPSLONGITUDE", "GPSALTITUDE",
]
POPUP_COLS = [
    "ANIO", "MES", "CONGLOMERADO", "VIVIENDA", "HOGAR",
    "DEPARTAMENTO", "PROVINCIA", "DISTRITO", "CENTRO_POBLADO",
    "AGUA", "DESAGUE", "LUZ", "P135", "P170", "P113",
]
MAX_POINTS  = 8_000
YEAR_COLORS = ["blue", "red"]
YEAR_HEX    = {"blue": "#2980b9", "red": "#e74c3c", "gray": "#7f8c8d"}

ICON_FA = {"AGUA": "tint", "DESAGUE": "male", "LUZ": "lightbulb-o"}
IND_NOMBRE = {"AGUA": "Agua", "DESAGUE": "Desague", "LUZ": "Luz"}

MES_NOMBRES = {
    1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril",
    5: "Mayo", 6: "Junio", 7: "Julio", 8: "Agosto",
    9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre",
}

TILE_LAYERS = {
    "Satelite + Calles (Google Hybrid)": {
        "tiles": "https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}",
        "attr" : "Map data: Google",
    },
    "Solo Satelite (ESRI)": {
        "tiles": (
            "https://server.arcgisonline.com/ArcGIS/rest/services/"
            "World_Imagery/MapServer/tile/{z}/{y}/{x}"
        ),
        "attr": "Tiles: Esri, Maxar, GeoEye",
    },
    "OpenStreetMap (calles)": {
        "tiles": "OpenStreetMap",
        "attr" : "OpenStreetMap contributors",
    },
    "CartoDB (mapa limpio)": {
        "tiles": "CartoDB positron",
        "attr" : "CartoDB, OpenStreetMap contributors",
    },
}

# ── Funciones ──────────────────────────────────────────────────────────────────
@st.cache_data(show_spinner="Cargando datos...")
def load_data(raw: bytes, ext: str) -> pd.DataFrame:
    if ext == "csv":
        for enc in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
            for sep in (",", ";", "\t"):
                try:
                    df = pd.read_csv(io.BytesIO(raw), encoding=enc, sep=sep, low_memory=False)
                    if df.shape[1] > 2:
                        return df
                except Exception:
                    pass
        raise ValueError("No se pudo leer el CSV. Verifica el formato.")
    return pd.read_excel(io.BytesIO(raw))


def clean_gps(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in ("GPSLATITUDE", "GPSLONGITUDE", "GPSALTITUDE"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["GPSLATITUDE", "GPSLONGITUDE"])
    df = df[(df["GPSLATITUDE"]  != 0) & (df["GPSLONGITUDE"] != 0)]
    df = df[(df["GPSLATITUDE"]  >= -90)  & (df["GPSLATITUDE"]  <= 90)]
    df = df[(df["GPSLONGITUDE"] >= -180) & (df["GPSLONGITUDE"] <= 180)]
    df["GPSALTITUDE"] = df["GPSALTITUDE"].fillna(0)
    return df.reset_index(drop=True)


def build_popup(row: pd.Series) -> str:
    rows_html = ""
    for i, col in enumerate(POPUP_COLS):
        val = row.get(col, "")
        val = "—" if pd.isna(val) else val
        bg  = "#f0f4f8" if i % 2 == 0 else "white"
        rows_html += (
            f"<tr style='background:{bg}'>"
            f"<td style='padding:4px 8px;font-weight:600;color:#444;white-space:nowrap'>{col}</td>"
            f"<td style='padding:4px 8px;color:#111'>{val}</td></tr>"
        )
    alt = row.get("GPSALTITUDE", 0)
    rows_html += (
        "<tr style='background:#eaf4fb'>"
        "<td style='padding:4px 8px;font-weight:700;color:#2471a3;white-space:nowrap'>ALTITUD (m)</td>"
        f"<td style='padding:4px 8px;font-weight:700;color:#2471a3'>{alt:.0f} m</td></tr>"
    )
    return (
        "<div style='font-family:Inter,sans-serif;font-size:12px;"
        "min-width:270px;max-height:400px;overflow-y:auto'>"
        "<table style='border-collapse:collapse;width:100%'>"
        f"{rows_html}</table></div>"
    )


def make_icon_marker(color_hex: str, icon_fa: str) -> folium.DivIcon:
    """Circulo relleno con icono FontAwesome y borde negro — valor = 1."""
    html = (
        f"<div style='"
        f"display:flex;align-items:center;justify-content:center;"
        f"width:30px;height:30px;border-radius:50%;"
        f"background:{color_hex};border:2.5px solid #111;"
        f"box-shadow:0 2px 6px rgba(0,0,0,0.55);'>"
        f"<i class='fa fa-{icon_fa}' style='"
        f"color:white;font-size:14px;"
        f"text-shadow:-1px -1px 0 #000,1px -1px 0 #000,"
        f"-1px 1px 0 #000,1px 1px 0 #000;'></i>"
        f"</div>"
    )
    return folium.DivIcon(html=html, icon_size=(30, 30), icon_anchor=(15, 15))


def make_circle_marker(color_hex: str) -> folium.DivIcon:
    """Circulo relleno sin icono — valor = 0. Mismo tamaño que el marcador con icono."""
    html = (
        f"<div style='"
        f"width:30px;height:30px;border-radius:50%;"
        f"background:{color_hex};border:2.5px solid #111;"
        f"box-shadow:0 2px 6px rgba(0,0,0,0.55);'>"
        f"</div>"
    )
    return folium.DivIcon(html=html, icon_size=(30, 30), icon_anchor=(15, 15))


def build_map(df, selected_years, indicador, use_cluster):
    center_lat = df["GPSLATITUDE"].median()
    center_lon = df["GPSLONGITUDE"].median()

    # Capa principal: Google Hybrid (satelite + calles)
    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=7,
        tiles=TILE_LAYERS["Satelite + Calles (Google Hybrid)"]["tiles"],
        attr=TILE_LAYERS["Satelite + Calles (Google Hybrid)"]["attr"],
        control_scale=True,
    )

    # FontAwesome en el head del mapa
    m.get_root().header.add_child(folium.Element(
        '<link rel="stylesheet" href="https://cdnjs.cloudflare.com/'
        'ajax/libs/font-awesome/4.7.0/css/font-awesome.min.css"/>'
    ))

    # Capas alternativas disponibles en el control de capas
    for name, cfg in TILE_LAYERS.items():
        if name != "Satelite + Calles (Google Hybrid)":
            folium.TileLayer(
                tiles=cfg["tiles"], attr=cfg["attr"],
                name=name, show=False,
            ).add_to(m)

    # CSS para corregir color de texto del control de medicion y ocultar area
    m.get_root().header.add_child(folium.Element("""
    <style>
        /* Texto legible en el panel de medicion */
        .leaflet-control-measure { background: #fff !important; color: #222 !important; }
        .leaflet-control-measure * { color: #222 !important; }
        .leaflet-control-measure .tasks a,
        .leaflet-control-measure .tasks a:hover { color: #2980b9 !important; }
        .leaflet-control-measure .result-text { color: #222 !important; }
        /* Ocultar seccion de area en resultados */
        .leaflet-control-measure .result .area { display: none !important; }
        .leaflet-control-measure .result .area + .caret { display: none !important; }
    </style>
    """))

    Fullscreen(position="topright").add_to(m)
    MiniMap(toggle_display=True, position="bottomleft", zoom_level_offset=-6).add_to(m)
    MeasureControl(
        position="topleft",
        primary_length_unit="kilometers",
        secondary_length_unit="meters",
        primary_area_unit=None,
        secondary_area_unit=None,
    ).add_to(m)

    # Color por año
    year_color = {
        yr: YEAR_COLORS[i] if i < len(YEAR_COLORS) else "gray"
        for i, yr in enumerate(sorted(selected_years))
    }

    # Capa de marcadores
    if use_cluster:
        layer = MarkerCluster(
            name="Puntos GPS",
            options={
                "spiderfyOnMaxZoom": True,
                "showCoverageOnHover": False,
                "zoomToBoundsOnClick": True,
                "maxClusterRadius": 60,
            },
        )
    else:
        layer = folium.FeatureGroup(name="Puntos GPS")
    layer.add_to(m)

    icon_fa   = ICON_FA[indicador]
    total_ok  = 0
    total_bad = 0

    for _, row in df.iterrows():
        # Coordenadas
        try:
            lat = float(row["GPSLATITUDE"])
            lon = float(row["GPSLONGITUDE"])
        except (ValueError, TypeError):
            total_bad += 1
            continue

        # Color segun año — se define ANTES de usarlo
        color     = year_color.get(row["ANIO"], "gray")
        color_hex = YEAR_HEX.get(color, "#7f8c8d")

        # Valor del indicador
        try:
            ind_val = int(row[indicador])
        except (ValueError, TypeError):
            ind_val = -1

        # Icono segun valor
        if ind_val == 1:
            icon = make_icon_marker(color_hex, icon_fa)   # circulo relleno + icono FA
        elif ind_val == 0:
            icon = make_circle_marker(color_hex)            # circulo relleno sin icono
        else:
            continue                                       # valor desconocido → omitir

        alt     = row.get("GPSALTITUDE", 0)
        tooltip = (
            f"{row.get('DEPARTAMENTO','?')} > {row.get('PROVINCIA','?')} > "
            f"{row.get('DISTRITO','?')} | {indicador}={ind_val} | Alt: {alt:.0f} m"
        )

        folium.Marker(
            location=[lat, lon],
            popup=folium.Popup(build_popup(row), max_width=320),
            tooltip=tooltip,
            icon=icon,
        ).add_to(layer)
        total_ok += 1

    # ── Leyenda ────────────────────────────────────────────────────────────────
    year_html = ""
    for yr in sorted(selected_years):
        c     = year_color.get(yr, "gray")
        hex_c = YEAR_HEX.get(c, "#888")
        year_html += (
            f"<div style='display:flex;align-items:center;gap:8px;margin:4px 0'>"
            f"<span style='width:14px;height:14px;border-radius:50%;"
            f"background:{hex_c};border:2px solid #fff;"
            f"flex-shrink:0;display:inline-block'></span>"
            f"<span style='font-size:13px'>{yr}</span></div>"
        )

    ind_nombre = IND_NOMBRE.get(indicador, indicador)
    ind_icon_html = {
        "AGUA":    "<i class='fa fa-tint'></i>&nbsp; Agua",
        "DESAGUE": "<i class='fa fa-male'></i>&nbsp; Desague",
        "LUZ":     "<i class='fa fa-lightbulb-o'></i>&nbsp; Luz",
    }

    legend_html = (
        "<link rel='stylesheet' href='https://cdnjs.cloudflare.com/"
        "ajax/libs/font-awesome/4.7.0/css/font-awesome.min.css'/>"
        "<div style='"
        "position:fixed;bottom:65px;right:12px;z-index:9999;"
        "background:#1a1a2e;color:#ecf0f1;"
        "border-radius:12px;padding:14px 18px;"
        "border:2px solid #3498db;"
        "box-shadow:0 6px 20px rgba(0,0,0,.5);"
        "font-family:Inter,Arial,sans-serif;font-size:13px;min-width:145px;'>"
        "<div style='font-weight:700;font-size:14px;margin-bottom:10px;color:#3498db;'>"
        "Leyenda</div>"
        + year_html +
        "<div style='border-top:1px solid #2c3e50;margin:9px 0;'></div>"
        "<div style='font-size:14px;margin-bottom:6px'>"
        + ind_icon_html.get(indicador, indicador) + " = 1</div>"
        "<div style='display:flex;align-items:center;gap:8px;'>"
        "<span style='width:14px;height:14px;border-radius:50%;"
        "border:2.5px solid #111;display:inline-block;"
        "flex-shrink:0;background:#ecf0f1;'></span>"
        f"<span style='font-size:13px'>{ind_nombre} = 0</span>"
        "</div></div>"
    )
    m.get_root().html.add_child(folium.Element(legend_html))
    folium.LayerControl(collapsed=True).add_to(m)

    return m, total_ok, total_bad


# ══════════════════════════════════════════════════════════════════════════════
#  INTERFAZ
# ══════════════════════════════════════════════════════════════════════════════
st.markdown('<div class="main-title">Mapa GPS Interactivo</div>', unsafe_allow_html=True)
st.caption("Visualizacion geoespacial de datos censales con filtros dinamicos")

uploaded = st.file_uploader(
    "Carga tu archivo de datos (CSV o Excel .xlsx)",
    type=["csv", "xlsx"],
)

if uploaded is None:
    c1, c2, c3 = st.columns(3)
    for col, icon, lbl in [
        (c1, "CSV / Excel", "Formatos soportados"),
        (c2, "Filtros", "Ano, Mes, Depto, Conglomerado"),
        (c3, "4 capas", "Google Hybrid, ESRI, OSM, CartoDB"),
    ]:
        col.markdown(
            f"<div class='stat-card'><div class='num'>{icon}</div>"
            f"<div class='lbl'>{lbl}</div></div>",
            unsafe_allow_html=True,
        )
    st.info(
        "Sube tu archivo CSV o Excel para comenzar.\n\n"
        "Columnas requeridas: ANIO, MES, CONGLOMERADO, VIVIENDA, HOGAR, "
        "DEPARTAMENTO, PROVINCIA, DISTRITO, CENTRO_POBLADO, AGUA, DESAGUE, "
        "LUZ, P135, P170, P113, GPSLATITUDE, GPSLONGITUDE, GPSALTITUDE"
    )
    st.stop()

# ── Cargar y validar ───────────────────────────────────────────────────────────
ext = "csv" if uploaded.name.lower().endswith(".csv") else "xlsx"
raw = uploaded.read()

try:
    df_raw = load_data(raw, ext)
except ValueError as e:
    st.error(f"Error al leer el archivo: {e}")
    st.stop()

missing = [c for c in REQUIRED_COLS if c not in df_raw.columns]
if missing:
    st.error(f"Columnas faltantes: {', '.join(missing)}")
    st.stop()

df_clean  = clean_gps(df_raw)
n_total   = len(df_raw)
n_valid   = len(df_clean)
n_invalid = n_total - n_valid

mc1, mc2, mc3, mc4 = st.columns(4)
for col, num, lbl in [
    (mc1, f"{n_total:,}",                         "Total registros"),
    (mc2, f"{n_valid:,}",                         "Con GPS valido"),
    (mc3, f"{n_invalid:,}",                        "Sin GPS / nulos"),
    (mc4, str(df_clean["DEPARTAMENTO"].nunique()), "Departamentos"),
]:
    col.markdown(
        f"<div class='stat-card'><div class='num'>{num}</div>"
        f"<div class='lbl'>{lbl}</div></div>",
        unsafe_allow_html=True,
    )
st.markdown("<br>", unsafe_allow_html=True)

# ── SIDEBAR — FILTROS ──────────────────────────────────────────────────────────
st.sidebar.header("Filtros")

# Temporal
st.sidebar.markdown("<div class='sec'>Temporal</div>", unsafe_allow_html=True)
all_years = sorted(df_clean["ANIO"].dropna().unique().tolist())
selected_years = st.sidebar.multiselect(
    "ANO (max 2)", options=all_years, default=all_years[:2],
    help="Ano 1 = Azul | Ano 2 = Rojo",
)
if len(selected_years) > 2:
    st.sidebar.warning("Se usaran los primeros 2 anos.")
    selected_years = selected_years[:2]
if not selected_years:
    st.sidebar.error("Selecciona al menos 1 ano.")
    st.stop()

all_months   = sorted(df_clean["MES"].dropna().unique().tolist())
month_labels = {m: f"{int(m):02d} - {MES_NOMBRES.get(int(m), str(m))}" for m in all_months}
selected_months = st.sidebar.multiselect(
    "MES", options=all_months, default=all_months,
    format_func=lambda m: month_labels.get(m, str(m)),
)

# Geografia
st.sidebar.markdown("<div class='sec'>Geografia</div>", unsafe_allow_html=True)
all_deptos = sorted(df_clean["DEPARTAMENTO"].dropna().unique().tolist())
selected_deptos = st.sidebar.multiselect(
    "DEPARTAMENTO", options=all_deptos, default=all_deptos,
)

df_for_congl = df_clean[df_clean["DEPARTAMENTO"].isin(selected_deptos)] if selected_deptos else df_clean
all_congls   = sorted(df_for_congl["CONGLOMERADO"].dropna().unique().tolist())
selected_congls = st.sidebar.multiselect(
    "CONGLOMERADO", options=all_congls, default=[],
    help="Vacio = todos",
)

# Indicador
st.sidebar.markdown("<div class='sec'>Indicador</div>", unsafe_allow_html=True)
indicador = st.sidebar.selectbox(
    "INDICADOR",
    options=["AGUA", "DESAGUE", "LUZ"],
    format_func=lambda x: {"AGUA": "Agua", "DESAGUE": "Desague", "LUZ": "Luz"}[x],
)

# Mapa
st.sidebar.markdown("<div class='sec'>Mapa</div>", unsafe_allow_html=True)
use_cluster = st.sidebar.checkbox("Agrupar puntos (clustering)", value=True)
st.sidebar.caption("La capa de mapa se cambia desde el control de capas dentro del mapa.")

# ── APLICAR FILTROS ────────────────────────────────────────────────────────────
df_f = df_clean.copy()
df_f = df_f[df_f["ANIO"].isin(selected_years)]
if selected_months:
    df_f = df_f[df_f["MES"].isin(selected_months)]
if selected_deptos:
    df_f = df_f[df_f["DEPARTAMENTO"].isin(selected_deptos)]
if selected_congls:
    df_f = df_f[df_f["CONGLOMERADO"].isin(selected_congls)]

n_filtered = len(df_f)

if n_filtered > MAX_POINTS:
    st.warning(
        f"{n_filtered:,} puntos encontrados. "
        f"Se muestran {MAX_POINTS:,} aleatorios. "
        "Aplica mas filtros para reducir el conjunto."
    )
    df_f = df_f.sample(MAX_POINTS, random_state=42)

if n_filtered == 0:
    st.warning("No hay datos para los filtros seleccionados.")
    st.stop()

n_ind1 = int((pd.to_numeric(df_f[indicador], errors="coerce") == 1).sum())
n_ind0 = int((pd.to_numeric(df_f[indicador], errors="coerce") == 0).sum())

fm1, fm2, fm3, fm4 = st.columns(4)
fm1.metric("Total filtrado",   f"{len(df_f):,}")
fm2.metric(f"{indicador} = 1", f"{n_ind1:,}")
fm3.metric(f"{indicador} = 0", f"{n_ind0:,}")
fm4.metric("Distritos",        f"{df_f['DISTRITO'].nunique():,}")

# ── MAPA ───────────────────────────────────────────────────────────────────────
st.caption(
    "📐 Medir distancias: icono de regla arriba a la izquierda del mapa  |  "
    "⛶ Pantalla completa: icono arriba a la derecha  |  "
    "🗺️ Cambiar capa: control de capas (esquina superior derecha del mapa)"
)

with st.spinner("Generando mapa..."):
    mapa, ok, bad = build_map(
        df=df_f,
        selected_years=selected_years,
        indicador=indicador,
        use_cluster=use_cluster,
    )

if bad > 0:
    st.caption(f"Se omitieron {bad} filas con coordenadas invalidas.")
if ok == 0:
    st.info(
        f"No se encontraron puntos validos con {indicador} en la seleccion actual."
    )

st_folium(mapa, use_container_width=True, height=660, returned_objects=[])

# ── TABLA ──────────────────────────────────────────────────────────────────────
with st.expander("📊 Ver tabla de datos filtrados"):
    show_cols = POPUP_COLS + ["GPSLATITUDE", "GPSLONGITUDE", "GPSALTITUDE"]
    df_show   = df_f[show_cols].copy()
    df_show.index = range(1, len(df_show) + 1)
    st.dataframe(df_show, use_container_width=True, height=300)
    st.download_button(
        "Descargar datos filtrados (CSV)",
        data=df_f[show_cols].to_csv(index=False).encode("utf-8"),
        file_name="datos_filtrados.csv",
        mime="text/csv",
    )

st.markdown(
    "<hr><center style='color:#aaa;font-size:.8rem'>"
    "Mapa GPS Interactivo · Streamlit + Folium</center>",
    unsafe_allow_html=True,
)
