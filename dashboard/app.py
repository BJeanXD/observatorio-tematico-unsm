from __future__ import annotations

import json
import math
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
PALETA = px.colors.qualitative.Alphabet + px.colors.qualitative.Dark24

st.set_page_config(
    page_title="Observatorio temático UNSM",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .chip {
        display: inline-block;
        padding: 0.18rem 0.55rem;
        margin: 0.12rem;
        border-radius: 999px;
        background: #eef3f1;
        color: #1f2933;
        font-size: 0.86rem;
    }
    .meta {
        color: #5b6770;
        font-size: 0.88rem;
    }
    .bloque {
        border-left: 4px solid #2f6f5e;
        padding: 0.7rem 1rem;
        background: #f6f9f8;
        border-radius: 0.3rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def normalizar(texto: object) -> str:
    if texto is None or (isinstance(texto, float) and pd.isna(texto)):
        return ""
    base = unicodedata.normalize("NFKD", str(texto))
    base = "".join(c for c in base if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", base.casefold()).strip()


def entero(valor: object) -> str:
    return f"{int(valor):,}".replace(",", ".")


def porcentaje(valor: object, decimales: int = 1) -> str:
    if valor is None or pd.isna(valor):
        return "—"
    return f"{float(valor) * 100:.{decimales}f} %".replace(".", ",")


def texto_anio(valor: object) -> str:
    if valor is None or pd.isna(valor):
        return "Sin año"
    return str(int(valor))


def color_tema(tema_id: int) -> str:
    if int(tema_id) == -1:
        return "#9aa5b1"
    return PALETA[int(tema_id) % len(PALETA)]


def color_por_etiqueta(vista: pd.DataFrame) -> dict[str, str]:
    return {
        str(fila.etiqueta): color_tema(int(fila.tema_id))
        for fila in vista[["tema_id", "etiqueta"]].drop_duplicates().itertuples(index=False)
    }


@st.cache_data(show_spinner=False)
def cargar_datos():
    requeridos = [
        DATA / "documentos.parquet",
        DATA / "temas.csv",
        DATA / "evolucion_anual.csv",
        DATA / "emergencia.csv",
        DATA / "comparacion_modelos.csv",
        DATA / "metadatos.json",
    ]
    faltantes = [ruta.name for ruta in requeridos if not ruta.exists()]
    if faltantes:
        raise FileNotFoundError(
            "Faltan datos del dashboard: "
            + ", ".join(faltantes)
            + ". Ejecuta python dashboard/prepare_dashboard_data.py."
        )
    documentos = pd.read_parquet(DATA / "documentos.parquet")
    temas = pd.read_csv(DATA / "temas.csv", encoding="utf-8-sig")
    evolucion = pd.read_csv(DATA / "evolucion_anual.csv", encoding="utf-8-sig")
    emergencia = pd.read_csv(DATA / "emergencia.csv", encoding="utf-8-sig")
    comparacion = pd.read_csv(DATA / "comparacion_modelos.csv", encoding="utf-8-sig")
    metadatos = json.loads((DATA / "metadatos.json").read_text(encoding="utf-8"))
    return documentos, temas, evolucion, emergencia, comparacion, metadatos


try:
    documentos, temas, evolucion, emergencia, comparacion, metadatos = cargar_datos()
except Exception as error:
    st.error(str(error))
    st.stop()

TEMAS_POR_ID = temas.set_index("tema_id")["etiqueta"].to_dict()
ESTADOS_ETIQUETAS = metadatos.get("etiquetas_estado", {})
ETIQUETAS_PENDIENTES = int(ESTADOS_ETIQUETAS.get("borrador", 0))
CORTE = metadatos["fecha_corte"]
VERSION_DATOS = metadatos["sha256_documentos"][:12]
ANIO_MIN = int(metadatos["anio_min"])
ANIO_MAX = int(metadatos["anio_max"])
TOTAL_DOCS = int(metadatos["documentos"])
TOTAL_TEMAS = int(metadatos["temas_unicos"])
PROPORCION_RUIDO = float(metadatos["proporcion_sin_asignar"])

st.sidebar.title("Filtros")
st.sidebar.caption("Afectan a las secciones de resumen, temas, evolución y documentos.")

rango_anios = st.sidebar.slider(
    "Año de publicación",
    min_value=ANIO_MIN,
    max_value=ANIO_MAX,
    value=(ANIO_MIN, ANIO_MAX),
    step=1,
)
incluir_sin_anio = st.sidebar.checkbox("Incluir documentos sin año", value=False)
colecciones_sel = st.sidebar.multiselect(
    "Colección",
    options=sorted(documentos["coleccion"].dropna().unique().tolist()),
    default=[],
    placeholder="Todas las colecciones",
)
disciplinas_sel = st.sidebar.multiselect(
    "Disciplina",
    options=sorted(documentos["disciplina"].dropna().unique().tolist()),
    default=[],
    placeholder="Todas las disciplinas",
)
busqueda = st.sidebar.text_input(
    "Buscar",
    placeholder="Título, resumen o palabra clave",
)
incluir_ruido = st.sidebar.checkbox("Incluir documentos sin tema", value=True)
st.sidebar.divider()
st.sidebar.caption(f"Corte de datos: {CORTE}")
st.sidebar.caption(f"Versión de datos: {VERSION_DATOS}")
if ETIQUETAS_PENDIENTES:
    st.sidebar.warning(f"{ETIQUETAS_PENDIENTES} etiquetas están en revisión.")


def filtrar_documentos(
    base: pd.DataFrame,
    rango: tuple[int, int],
    con_sin_anio: bool,
    colecciones: list[str],
    disciplinas: list[str],
    consulta: str,
    con_ruido: bool,
) -> pd.DataFrame:
    filtrado = base
    dentro_rango = filtrado["anio"].between(rango[0], rango[1]).fillna(False)
    if con_sin_anio:
        filtrado = filtrado[dentro_rango | filtrado["anio"].isna()]
    else:
        filtrado = filtrado[dentro_rango]
    if colecciones:
        filtrado = filtrado[filtrado["coleccion"].isin(colecciones)]
    if disciplinas:
        filtrado = filtrado[filtrado["disciplina"].isin(disciplinas)]
    termino = normalizar(consulta)
    if termino:
        filtrado = filtrado[
            filtrado["texto_busqueda"].str.contains(termino, regex=False, na=False)
        ]
    if not con_ruido:
        filtrado = filtrado[filtrado["tema_id"] != -1]
    return filtrado


filtrados = filtrar_documentos(
    documentos,
    rango_anios,
    incluir_sin_anio,
    colecciones_sel,
    disciplinas_sel,
    busqueda,
    incluir_ruido,
)

st.title("Observatorio temático del repositorio UNSM")
st.caption(
    "Explorador de temas, evolución anual y documentos del corpus de tesis y trabajos de investigación. "
    f"Análisis exploratorio con datos al {CORTE}."
)

if ETIQUETAS_PENDIENTES:
    st.warning(
        "Las etiquetas de los temas están en borrador y requieren validación humana antes de publicarse "
        "como definitivas. Esta versión permite revisar el contenido, pero no debe presentarse como "
        "una clasificación validada."
    )


def vista_temas(documentos_filtrados: pd.DataFrame) -> pd.DataFrame:
    conteo = documentos_filtrados.groupby("tema_id").size().rename("documentos_filtrados")
    vista = temas.merge(conteo, on="tema_id", how="left")
    vista["documentos_filtrados"] = vista["documentos_filtrados"].fillna(0).astype(int)
    vista["porcentaje_filtrado"] = vista["documentos_filtrados"] / max(
        len(documentos_filtrados), 1
    )
    return vista.sort_values(["es_ruido", "documentos_filtrados"], ascending=[True, False])


def grafico_temas(vista: pd.DataFrame, columna: str, titulo: str, top_n: int = 15):
    datos = vista.loc[~vista["es_ruido"], ["tema_id", "etiqueta", columna]].copy()
    datos = datos[datos[columna] > 0].nlargest(top_n, columna).sort_values(columna)
    if datos.empty:
        st.info("No hay temas con documentos para los filtros actuales.")
        return
    figura = px.bar(
        datos,
        x=columna,
        y="etiqueta",
        orientation="h",
        title=titulo,
        labels={columna: "Documentos", "etiqueta": ""},
        color="etiqueta",
        color_discrete_map=color_por_etiqueta(vista),
    )
    figura.update_layout(showlegend=False, margin=dict(l=0, r=10, t=45, b=10))
    figura.update_yaxes(categoryorder="total ascending")
    st.plotly_chart(figura, width="stretch")


def mostrar_documento(fila: pd.Series) -> None:
    with st.container(border=True):
        st.subheader(fila["titulo"])
        st.caption(
            f"{texto_anio(fila['anio'])} · {fila['coleccion']} · {fila['disciplina']} · "
            f"{fila['nivel_renati']}"
        )
        st.markdown(
            f"**Tema:** {fila['tema_etiqueta']} &nbsp;|&nbsp; "
            f"**Pertenencia:** {float(fila['fuerza_pertenencia']):.2f}"
        )
        if fila["palabras_clave"]:
            st.markdown(f"**Palabras clave:** {fila['palabras_clave']}")
        alertas = []
        if bool(fila["handle_repetido"]):
            alertas.append("handle repetido")
        if bool(fila["resumen_repetido"]):
            alertas.append("resumen repetido")
        if bool(fila["revision_idioma"]):
            alertas.append("revisión de idioma")
        if bool(fila["ingreso_posterior_al_corte"]):
            alertas.append("ingreso posterior al corte")
        if alertas:
            st.caption("Alertas de calidad: " + ", ".join(alertas))
        st.markdown(fila["resumen"])
        st.markdown(f"[Abrir en el repositorio]({fila['uri']})")


def seccion_resumen() -> None:
    st.header("Resumen del corpus")
    columnas = st.columns(4)
    columnas[0].metric("Documentos en el corpus", entero(TOTAL_DOCS))
    columnas[1].metric("Temas identificados", entero(TOTAL_TEMAS))
    columnas[2].metric("Sin asignación", porcentaje(PROPORCION_RUIDO))
    columnas[3].metric("Cobertura", f"{ANIO_MIN}–{ANIO_MAX}")
    st.caption(
        f"Documentos con los filtros actuales: {entero(len(filtrados))}. "
        "Los indicadores de temas y ruido son globales; los gráficos responden a los filtros."
    )
    if filtrados.empty:
        st.info("No hay documentos que cumplan los filtros actuales.")
        return

    anual = (
        filtrados.dropna(subset=["anio"])
        .groupby("anio", as_index=False)
        .size()
        .rename(columns={"size": "documentos"})
    )
    if not anual.empty:
        figura = px.bar(
            anual,
            x="anio",
            y="documentos",
            title="Documentos por año",
            labels={"anio": "Año de publicación", "documentos": "Documentos"},
        )
        figura.update_traces(marker_color="#2f6f5e")
        figura.update_xaxes(dtick=2)
        figura.update_layout(margin=dict(l=0, r=10, t=45, b=10))
        if (anual["anio"] == 2026).any():
            figura.add_vrect(
                x0=2025.5,
                x1=2026.5,
                fillcolor="#d97706",
                opacity=0.12,
                line_width=0,
            )
            figura.add_annotation(
                x=2026,
                y=float(anual["documentos"].max()),
                text="2026 parcial",
                showarrow=False,
                yshift=12,
            )
        st.plotly_chart(figura, width="stretch")

    izquierda, derecha = st.columns(2)
    with izquierda:
        grafico_temas(vista_temas(filtrados), "documentos_filtrados", "Temas con más documentos")
    with derecha:
        colecciones = (
            filtrados["coleccion"]
            .value_counts()
            .head(12)
            .rename_axis("coleccion")
            .reset_index(name="documentos")
            .sort_values("documentos")
        )
        figura_colecciones = px.bar(
            colecciones,
            x="documentos",
            y="coleccion",
            orientation="h",
            title="Colecciones con más documentos",
            labels={"documentos": "Documentos", "coleccion": ""},
        )
        figura_colecciones.update_traces(marker_color="#7c9a92")
        figura_colecciones.update_layout(
            showlegend=False, margin=dict(l=0, r=10, t=45, b=10)
        )
        figura_colecciones.update_yaxes(categoryorder="total ascending")
        st.plotly_chart(figura_colecciones, width="stretch")

    top_tema = (
        filtrados[filtrados["tema_id"] >= 0]
        .groupby("tema_id")
        .size()
        .sort_values(ascending=False)
    )
    if not top_tema.empty:
        tema_id = int(top_tema.index[0])
        etiqueta = TEMAS_POR_ID.get(tema_id, "Tema sin etiqueta")
        conteo = int(top_tema.iloc[0])
        st.markdown(
            f'<div class="bloque"><strong>Tema más frecuente:</strong> {etiqueta} '
            f"({entero(conteo)} documentos). El tema -1 no se incluye en este cálculo "
            "porque representa documentos sin asignación.</div>",
            unsafe_allow_html=True,
        )


def seccion_temas() -> None:
    st.header("Temas")
    if filtrados.empty:
        st.info("No hay documentos que cumplan los filtros actuales.")
        return
    vista = vista_temas(filtrados)
    grafico_temas(vista, "documentos_filtrados", "Temas con más documentos en los filtros", 20)
    st.caption(
        "Los términos y descripciones son globales del tema. Los conteos y porcentajes "
        "responden a los filtros de la barra lateral."
    )

    disponibles = vista[~vista["es_ruido"] & (vista["documentos_filtrados"] > 0)].sort_values(
        "documentos_filtrados", ascending=False
    )
    if disponibles.empty:
        st.info("No hay temas asignados en los filtros actuales.")
        return
    mapa = {
        f"{fila.etiqueta} ({entero(fila.documentos_filtrados)} documentos)": int(fila.tema_id)
        for fila in disponibles.itertuples(index=False)
    }
    seleccion = st.selectbox("Explorar un tema", list(mapa.keys()))
    tema_id = mapa[seleccion]
    fila = temas[temas["tema_id"] == tema_id].iloc[0]
    subconjunto = filtrados[filtrados["tema_id"] == tema_id]

    with st.container(border=True):
        st.subheader(str(fila["etiqueta"]))
        st.write(str(fila["descripcion"]))
        metrica_1, metrica_2, metrica_3 = st.columns(3)
        metrica_1.metric("Documentos con filtros", entero(len(subconjunto)))
        metrica_2.metric("Porcentaje del corpus filtrado", porcentaje(len(subconjunto) / len(filtrados)))
        metrica_3.metric(
            "Pertenencia media",
            f"{subconjunto['fuerza_pertenencia'].mean():.2f}" if not subconjunto.empty else "—",
        )
        terminos = [t.strip() for t in str(fila["terminos"]).split(",") if t.strip()]
        if terminos:
            st.markdown(
                " ".join(f'<span class="chip">{termino}</span>' for termino in terminos),
                unsafe_allow_html=True,
            )
        st.caption(f"Estado de la etiqueta: {fila['estado_revision']}.")
        if not subconjunto.empty:
            st.markdown("**Ejemplos con mayor pertenencia**")
            ejemplos = subconjunto.nlargest(min(5, len(subconjunto)), "fuerza_pertenencia")
            for ejemplo in ejemplos.itertuples(index=False):
                st.markdown(
                    f"- [{ejemplo.titulo}]({ejemplo.uri}) "
                    f"({texto_anio(ejemplo.anio)}; pertenencia {ejemplo.fuerza_pertenencia:.2f})"
                )

    tabla = vista[
        [
            "tema_id",
            "etiqueta",
            "documentos",
            "documentos_filtrados",
            "porcentaje_corpus",
            "porcentaje_filtrado",
            "estado_revision",
        ]
    ].copy()
    tabla = tabla.rename(
        columns={
            "tema_id": "Tema",
            "etiqueta": "Etiqueta",
            "documentos": "Documentos totales",
            "documentos_filtrados": "Documentos con filtros",
            "porcentaje_corpus": "Porcentaje del corpus",
            "porcentaje_filtrado": "Porcentaje filtrado",
            "estado_revision": "Estado",
        }
    )
    st.subheader("Todos los temas")
    st.dataframe(
        tabla,
        hide_index=True,
        width="stretch",
        column_config={
            "Porcentaje del corpus": st.column_config.NumberColumn(format="%.1f%%"),
            "Porcentaje filtrado": st.column_config.NumberColumn(format="%.1f%%"),
        },
    )
    st.caption(
        "El tema -1 no es un tema de investigación: agrupa documentos que HDBSCAN no asignó."
    )


def seccion_evolucion() -> None:
    st.header("Evolución temporal")
    control_1, control_2 = st.columns(2)
    incluir_2026 = control_1.checkbox("Incluir 2026 (año parcial)", value=False)
    incluir_ruido_evol = control_2.checkbox("Incluir tema -1 en la serie", value=False)

    base = filtrados.dropna(subset=["anio"]).copy()
    if not incluir_2026:
        base = base[base["anio"] < 2026]
    if not incluir_ruido_evol:
        base = base[base["tema_id"] >= 0]
    if base.empty:
        st.info("No hay documentos con año para los filtros actuales.")
        return

    opciones = vista_temas(filtrados)
    opciones = opciones[~opciones["es_ruido"]].sort_values(
        "documentos_filtrados", ascending=False
    )
    predeterminados = opciones.head(6)["etiqueta"].tolist()
    seleccionados = st.multiselect(
        "Temas a comparar",
        options=opciones["etiqueta"].tolist(),
        default=predeterminados,
    )
    if not seleccionados:
        st.info("Selecciona al menos un tema para ver la evolución.")
        return
    ids = [int(opciones.loc[opciones["etiqueta"] == etiqueta, "tema_id"].iloc[0]) for etiqueta in seleccionados]

    anios = sorted(int(a) for a in base["anio"].dropna().unique())
    conteo = (
        base[base["tema_id"].isin(ids)]
        .groupby(["tema_id", "anio"])
        .size()
        .rename("documentos_tema")
        .reset_index()
    )
    indice = pd.MultiIndex.from_product([ids, anios], names=["tema_id", "anio"])
    conteo = conteo.set_index(["tema_id", "anio"]).reindex(indice, fill_value=0).reset_index()
    totales = base.groupby("anio").size().rename("documentos_corpus").reset_index()
    serie = conteo.merge(totales, on="anio", how="left")
    serie["proporcion"] = serie["documentos_tema"] / serie["documentos_corpus"].replace(0, pd.NA)
    serie = serie.merge(temas[["tema_id", "etiqueta"]], on="tema_id", how="left")

    figura = px.line(
        serie,
        x="anio",
        y="proporcion",
        color="etiqueta",
        markers=True,
        title="Proporción anual de documentos por tema",
        labels={
            "anio": "Año de publicación",
            "proporcion": "Proporción del corpus anual",
            "etiqueta": "Tema",
        },
        color_discrete_map=color_por_etiqueta(temas),
    )
    figura.update_yaxes(tickformat=".1%")
    figura.update_xaxes(dtick=2)
    figura.update_layout(margin=dict(l=0, r=10, t=45, b=10))
    st.plotly_chart(figura, width="stretch")
    st.caption(
        f"Denominador: documentos con año y filtros actuales ({entero(len(base))}). "
        f"Se excluyeron {entero(len(filtrados) - len(base))} documentos por no tener año, "
        "por el tema -1 o por el año parcial."
    )

    st.subheader("Candidatos a tendencia emergente")
    st.caption(
        "Regla exploratoria con dos ventanas de dos años antes del corte. "
        "Estos indicadores se calculan sobre el corpus completo y no cambian con los filtros "
        "de la barra lateral."
    )
    candidatos = int(emergencia["candidato_exploratorio"].fillna(False).sum())
    persistentes = int(emergencia["persiste_sin_alertas"].fillna(False).sum())
    metrica_1, metrica_2, metrica_3 = st.columns(3)
    metrica_1.metric("Candidatos", entero(candidatos))
    metrica_2.metric("Persisten sin alertas", entero(persistentes))
    metrica_3.metric(
        "Ventana reciente",
        str(emergencia["ventana_reciente"].dropna().iloc[0])
        if emergencia["ventana_reciente"].notna().any()
        else "—",
    )

    solo_candidatos = st.checkbox("Mostrar solo candidatos", value=True)
    tabla_emergencia = emergencia.copy()
    if solo_candidatos:
        tabla_emergencia = tabla_emergencia[
            tabla_emergencia["candidato_exploratorio"].fillna(False)
        ]
    tabla_emergencia = tabla_emergencia[
        [
            "etiqueta",
            "documentos_base",
            "documentos_recientes",
            "incremento_puntos_porcentuales",
            "razon_proporciones",
            "candidato_exploratorio",
            "persiste_sin_alertas",
        ]
    ].rename(
        columns={
            "etiqueta": "Tema",
            "documentos_base": "Documentos base",
            "documentos_recientes": "Documentos recientes",
            "incremento_puntos_porcentuales": "Incremento (pp)",
            "razon_proporciones": "Razón",
            "candidato_exploratorio": "Candidato",
            "persiste_sin_alertas": "Persiste sin alertas",
        }
    )
    st.dataframe(
        tabla_emergencia,
        hide_index=True,
        width="stretch",
        column_config={
            "Incremento (pp)": st.column_config.NumberColumn(format="%.2f"),
            "Razón": st.column_config.NumberColumn(format="%.2f"),
        },
    )
    st.caption(
        "Un candidato emergente no demuestra novedad científica ni relevancia. "
        "Es una señal para revisión sustantiva."
    )


def seccion_documentos() -> None:
    st.header("Documentos")
    base = filtrados.copy()
    if base.empty:
        st.info("No hay documentos que cumplan los filtros actuales.")
        return

    filtro_temas = st.multiselect(
        "Filtrar por tema",
        options=sorted(base["tema_etiqueta"].dropna().unique().tolist()),
        default=[],
        placeholder="Todos los temas",
    )
    if filtro_temas:
        base = base[base["tema_etiqueta"].isin(filtro_temas)]

    orden = st.selectbox(
        "Ordenar por",
        options=[
            "Año (más reciente)",
            "Año (más antiguo)",
            "Título (A-Z)",
            "Pertenencia (mayor)",
        ],
    )
    if orden == "Año (más reciente)":
        base = base.sort_values(["anio", "titulo"], ascending=[False, True], na_position="last")
    elif orden == "Año (más antiguo)":
        base = base.sort_values(["anio", "titulo"], ascending=[True, True], na_position="last")
    elif orden == "Título (A-Z)":
        base = base.sort_values("titulo", ascending=True)
    else:
        base = base.sort_values("fuerza_pertenencia", ascending=False)

    total = len(base)
    if total == 0:
        st.info("No hay documentos con esos filtros.")
        return

    tamano = st.selectbox("Documentos por página", options=[25, 50, 100], index=0)
    paginas = max(1, math.ceil(total / tamano))
    pagina = int(
        st.number_input("Página", min_value=1, max_value=paginas, value=1, step=1)
    )
    inicio = (pagina - 1) * tamano
    vista = base.iloc[inicio : inicio + tamano]
    st.caption(f"{entero(total)} documentos. Página {pagina} de {paginas}.")

    st.dataframe(
        vista[["titulo", "anio", "coleccion", "tema_etiqueta", "fuerza_pertenencia"]],
        hide_index=True,
        width="stretch",
        column_config={
            "titulo": st.column_config.TextColumn("Título", width="large"),
            "anio": st.column_config.NumberColumn("Año", format="%d"),
            "coleccion": st.column_config.TextColumn("Colección", width="medium"),
            "tema_etiqueta": st.column_config.TextColumn("Tema", width="medium"),
            "fuerza_pertenencia": st.column_config.NumberColumn(
                "Pertenencia", format="%.2f"
            ),
        },
    )

    mapa_detalle = {}
    for posicion, fila in vista.iterrows():
        clave = f"{posicion + 1}. {fila['titulo'][:110]} ({texto_anio(fila['anio'])})"
        mapa_detalle[clave] = fila["identifier"]
    seleccion = st.selectbox("Ver ficha del documento", list(mapa_detalle.keys()))
    fila = base[base["identifier"] == mapa_detalle[seleccion]].iloc[0]
    mostrar_documento(fila)

    columnas_descarga = [
        "identifier",
        "titulo",
        "anio",
        "coleccion",
        "disciplina",
        "nivel_renati",
        "tipo_documento",
        "tema_etiqueta",
        "fuerza_pertenencia",
        "palabras_clave",
        "resumen",
        "uri",
    ]
    st.download_button(
        "Descargar resultados filtrados (CSV)",
        data=base[columnas_descarga].to_csv(index=False).encode("utf-8-sig"),
        file_name=f"documentos_unsm_{datetime.now():%Y%m%d}.csv",
        mime="text/csv",
    )
    st.caption("El CSV incluye el resumen completo y el enlace al repositorio.")


def seccion_metodo() -> None:
    st.header("Método y calidad")
    preparacion = metadatos["resumen_preparacion"]
    columnas = st.columns(4)
    columnas[0].metric("Registros de entrada", entero(preparacion["registros_entrada"]))
    columnas[1].metric("Documentos incluidos", entero(preparacion["documentos_para_modelado"]))
    columnas[2].metric("Excluidos o apartados", entero(preparacion["registros_excluidos"]))
    columnas[3].metric(
        "Con año utilizable", entero(preparacion["documentos_con_fecha_utilizable"])
    )

    st.subheader("Preparación de datos")
    motivos = pd.DataFrame(
        list(preparacion["excluidos_por_motivo"].items()), columns=["Motivo", "Registros"]
    )
    st.dataframe(motivos, hide_index=True, width="stretch")
    with st.expander("Estados de selección del español"):
        estados = pd.DataFrame(
            list(preparacion["seleccion_espanol_todos"].items()),
            columns=["Estado", "Registros"],
        )
        st.dataframe(estados, hide_index=True, width="stretch")

    st.subheader("Comparación de configuraciones")
    comparacion_vista = comparacion.copy()
    comparacion_vista = comparacion_vista.rename(
        columns={
            "experimento": "Experimento",
            "n_neighbors": "n_neighbors",
            "min_cluster_size": "min_cluster_size",
            "min_samples": "min_samples",
            "n_temas": "Temas",
            "proporcion_sin_asignar": "Sin asignar",
            "documentos_asignados": "Documentos asignados",
            "tamano_menor_tema": "Tema menor",
            "tamano_mayor_tema": "Tema mayor",
            "silueta_coseno_sin_ruido": "Silueta",
            "diversidad_top10": "Diversidad top 10",
            "recuperado_de_guardado": "Recuperado",
            "segundos_ajuste": "Segundos de ajuste",
        }
    )
    st.dataframe(
        comparacion_vista,
        hide_index=True,
        width="stretch",
        column_config={
            "Sin asignar": st.column_config.NumberColumn(format="%.1f%%"),
            "Silueta": st.column_config.NumberColumn(format="%.3f"),
        },
    )
    st.caption(
        "E2 fue el candidato inicial del trabajo. La comparación es diagnóstica y no "
        "sustituye una evaluación humana de la calidad temática."
    )

    st.subheader("Estabilidad")
    estabilidad = metadatos["estabilidad"]
    columnas_estabilidad = st.columns(3)
    columnas_estabilidad[0].metric(
        "ARI incluyendo ruido", f"{estabilidad['ari_incluyendo_ruido']:.3f}"
    )
    columnas_estabilidad[1].metric(
        "ARI sin ruido en ambas", f"{estabilidad['ari_sin_ruido_en_ambas']:.3f}"
    )
    columnas_estabilidad[2].metric(
        "Fracción asignada en ambas",
        porcentaje(estabilidad["fraccion_asignada_en_ambas"]),
    )
    st.caption(
        "ARI compara agrupaciones entre dos semillas; no mide si los temas son correctos."
    )

    st.subheader("Límites y advertencias")
    for advertencia in metadatos["advertencias"]:
        st.markdown(f"- {advertencia}")

    st.subheader("Trazabilidad")
    trazabilidad = pd.DataFrame(
        [
            ("Fecha de corte", CORTE),
            ("Ejecución del modelo", metadatos["ejecucion_modelo"]),
            ("Modelo elegido", metadatos["modelo_elegido"]),
            ("Versión de datos", VERSION_DATOS),
            ("SHA-256 del parquet fuente", metadatos["sha256_parquet_fuente"]),
            ("SHA-256 de documentos del dashboard", metadatos["sha256_documentos"]),
            ("Esquema de datos", str(metadatos["version_esquema"])),
        ],
        columns=["Elemento", "Valor"],
    )
    st.dataframe(trazabilidad, hide_index=True, width="stretch")

    with st.expander("Versiones del entorno de modelado"):
        versiones = pd.DataFrame(
            list(metadatos["versiones_modelo"].items()), columns=["Paquete", "Versión"]
        )
        st.dataframe(versiones, hide_index=True, width="stretch")

    st.subheader("Cómo actualizar")
    st.markdown(
        "1. Ejecutar la preparación y el modelado fuera de esta aplicación.\n"
        "2. Regenerar los datos del dashboard con "
        "`python dashboard/prepare_dashboard_data.py`.\n"
        "3. Revisar los conteos y volver a desplegar."
    )
    st.caption(
        "El modelo no se ejecuta en la aplicación: el dashboard solo lee resultados precalculados."
    )
    st.markdown("[Repositorio Institucional UNSM](https://repositorio.unsm.edu.pe)")


secciones = st.tabs(["Resumen", "Temas", "Evolución", "Documentos", "Método y calidad"])
with secciones[0]:
    seccion_resumen()
with secciones[1]:
    seccion_temas()
with secciones[2]:
    seccion_evolucion()
with secciones[3]:
    seccion_documentos()
with secciones[4]:
    seccion_metodo()

st.divider()
st.caption(
    "Datos del Repositorio Institucional de la Universidad Nacional de San Martín. "
    "Análisis exploratorio no validado; no debe usarse como evaluación predictiva ni "
    "como confirmación de tendencias."
)
