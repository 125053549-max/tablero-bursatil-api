import streamlit as st
import pandas as pd
import requests
import plotly.express as px
import plotly.graph_objects as go

# Configuración de página
st.set_page_config(page_title="Monitor Bursátil - IDIA224", layout="wide")

# Paleta oficial del curso
GRIS_CONTEXTO = "#B9C3D1"
AZUL_DESTACADO = "#1C4C9A"
PALETA_GRUPOS = ["#1C4C9A", "#E69F00", "#56B4E9", "#009E73", "#0072B2"]

st.title("Desempeño y volatilidad de acciones tecnológicas (2025–2026)")
st.caption("Fuente: Twelve Data API | Evaluación Unidad III - Herramientas de Visualización")

# 1. Validación segura del token (sin pantalla roja)
if "mi_token" not in st.secrets or not st.secrets["mi_token"]:
    st.error("Falta configurar el token de la API ('mi_token') en los Secrets de Streamlit.")
    st.stop()

TOKEN = st.secrets["mi_token"]

# 2. Consulta a la API con caché obligatorio
@st.cache_data(ttl=3600, show_spinner="Consultando datos financieros en la API...")
def cargar_datos(api_key: str) -> pd.DataFrame:
    simbolos = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA"]
    url = "https://api.twelvedata.com/time_series"
    params = {
        "symbol": ",".join(simbolos),
        "interval": "1day",
        "outputsize": 80,  # 80 días x 5 empresas = 400 registros (> 200 requeridos)
        "apikey": api_key,
    }
    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except requests.RequestException:
        raise RuntimeError("Error de conexión con el servidor de Twelve Data. Verifica tu red o tu llave.")

    if isinstance(data, dict) and data.get("status") == "error":
        raise RuntimeError(f"La API devolvió un error: {data.get('message', 'Token inválido o límite alcanzado')}")

    filas = []
    for sym in simbolos:
        bloque = data.get(sym, {})
        valores = bloque.get("values", [])
        for v in valores:
            cierre = float(v["close"])
            apertura = float(v["open"])
            filas.append({
                "fecha": pd.to_datetime(v["datetime"]),
                "empresa": sym,
                "precio_cierre": cierre,
                "volumen_millones": float(v["volume"]) / 1_000_000,
                "rendimiento_diario": ((cierre - apertura) / apertura) * 100
            })

    df = pd.DataFrame(filas)
    return df.dropna().sort_values("fecha")

try:
    df_raw = cargar_datos(TOKEN)
except Exception as err:
    st.warning(f"No se pudieron obtener los datos: {err}")
    st.stop()

if df_raw.empty:
    st.warning("La API no devolvió registros disponibles.")
    st.stop()

# 3. Controles en la barra lateral (modifican realmente los datos)
st.sidebar.header("Filtros de análisis")

empresas_disp = sorted(df_raw["empresa"].unique())
empresas_sel = st.sidebar.multiselect(
    "Selecciona empresas (mínimo 1):",
    options=empresas_disp,
    default=empresas_disp
)

empresa_foco = st.sidebar.selectbox(
    "Empresa a destacar en comparativas:",
    options=empresas_sel if empresas_sel else empresas_disp
)

fecha_min = df_raw["fecha"].min().date()
fecha_max = df_raw["fecha"].max().date()
rango_fechas = st.sidebar.date_input(
    "Rango de fechas:",
    value=(fecha_min, fecha_max),
    min_value=fecha_min,
    max_value=fecha_max
)

# Validación de filtros vacíos
if not empresas_sel or len(rango_fechas) != 2:
    st.info("Selecciona al menos una empresa y un rango válido de inicio y fin en la barra lateral.")
    st.stop()

df = df_raw[
    (df_raw["empresa"].isin(empresas_sel)) &
    (df_raw["fecha"].dt.date >= rango_fechas[0]) &
    (df_raw["fecha"].dt.date <= rango_fechas[1])
].copy()

if df.empty:
    st.warning("No existen registros para la combinación de filtros seleccionada. Amplía el rango de fechas.")
    st.stop()

# 4. Indicadores superiores (3 tarjetas st.metric)
col1, col2, col3 = st.columns(3)
precio_prom = df[df["empresa"] == empresa_foco]["precio_cierre"].mean()
vol_total = df["volumen_millones"].sum()
rend_max = df["rendimiento_diario"].max()

col1.metric(f"Precio promedio de {empresa_foco} (USD)", f"${precio_prom:,.2f}")
col2.metric("Volumen acumulado negociado", f"{vol_total:,.1f} M acciones")
col3.metric("Mayor ganancia diaria en el periodo", f"{rend_max:+.2f}%")

st.divider()

# 5. Cuatro gráficas (cubriendo Evolución, Comparación, Distribución y Relación)
c1, c2 = st.columns(2)

# GRÁFICA 1: EVOLUCIÓN
with c1:
    fig_evo = px.line(
        df,
        x="fecha",
        y="precio_cierre",
        color="empresa",
        color_discrete_sequence=PALETA_GRUPOS,
        title=f"Evolución del precio de cierre: trayectoria de {empresa_foco} frente al sector",
        labels={"fecha": "Fecha de cotización (día)", "precio_cierre": "Precio de cierre (USD)", "empresa": "Empresa"}
    )
    fig_evo.update_layout(legend_title_text="Empresa")
    st.plotly_chart(fig_evo, use_container_width=True)

# GRÁFICA 2: COMPARACIÓN (Destacando 1 grupo con Azul y el resto con Gris contexto)
with c2:
    df_comp = df.groupby("empresa", as_index=False)["volumen_millones"].mean().sort_values("volumen_millones")
    colores_barras = [AZUL_DESTACADO if emp == empresa_foco else GRIS_CONTEXTO for emp in df_comp["empresa"]]
    fig_comp = go.Figure(go.Bar(
        x=df_comp["volumen_millones"],
        y=df_comp["empresa"],
        orientation="h",
        marker_color=colores_barras
    ))
    fig_comp.update_layout(
        title=f"Comparación de liquidez: volumen diario promedio frente a {empresa_foco}",
        xaxis_title="Volumen promedio negociado (millones de acciones)",
        yaxis_title="Emisora bursátil",
        showlegend=False
    )
    st.plotly_chart(fig_comp, use_container_width=True)

c3, c4 = st.columns(2)

# GRÁFICA 3: DISTRIBUCIÓN
with c3:
    fig_dist = px.box(
        df,
        x="empresa",
        y="rendimiento_diario",
        color="empresa",
        color_discrete_sequence=PALETA_GRUPOS,
        title="Distribución de rendimientos diarios: dispersión y días extremos por emisora",
        labels={"empresa": "Emisora bursátil", "rendimiento_diario": "Variación diaria (%)"}
    )
    fig_dist.update_layout(showlegend=False)
    st.plotly_chart(fig_dist, use_container_width=True)

# GRÁFICA 4: RELACIÓN
with c4:
    df["es_foco"] = df["empresa"].apply(lambda x: empresa_foco if x == empresa_foco else "Otras emisoras")
    fig_rel = px.scatter(
        df,
        x="volumen_millones",
        y="rendimiento_diario",
        color="es_foco",
        color_discrete_map={empresa_foco: AZUL_DESTACADO, "Otras emisoras": GRIS_CONTEXTO},
        title=f"Relación entre volumen negociado y variación porcentual en {empresa_foco}",
        labels={"volumen_millones": "Volumen diario (millones de acciones)", "rendimiento_diario": "Rendimiento diario (%)", "es_foco": "Grupo"}
    )
    st.plotly_chart(fig_rel, use_container_width=True)