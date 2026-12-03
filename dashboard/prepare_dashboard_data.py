from __future__ import annotations

import hashlib
import html
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

DASHBOARD = Path(__file__).resolve().parent
ROOT = DASHBOARD.parent
RUN = ROOT / "generadoluegodeejecutar" / "Actividad3" / "resultados_modelado" / "20261101T002304658859Z"
SOURCE_PARQUET = ROOT / "generadoluegodeejecutar" / "Actividad3" / "unsm_textos_preparados.parquet"
PREP_SUMMARY = ROOT / "resultados_preparacion" / "resumen_preparacion.json"
LABELS = DASHBOARD / "etiquetas_temas.csv"
OUT = DASHBOARD / "data"

NIVEL_RENATI = {
    "https://purl.org/pe-repo/renati/level#tituloProfesional": "Título profesional",
    "https://purl.org/pe-repo/renati/level#maestro": "Maestría",
    "https://purl.org/pe-repo/renati/level#doctor": "Doctorado",
    "https://purl.org/pe-repo/renati/level#tituloSegundaEspecialidad": "Segunda especialidad",
    "https://purl.org/pe-repo/renati/level#bachiller": "Bachiller",
}

TIPO_DOCUMENTO = {
    "info:eu-repo/semantics/bachelorThesis": "Tesis de pregrado",
    "info:eu-repo/semantics/masterThesis": "Tesis de maestría",
    "info:eu-repo/semantics/doctoralThesis": "Tesis doctoral",
    "info:eu-repo/semantics/monograph": "Monografía",
    "info:eu-repo/semantics/article": "Artículo",
    "info:eu-repo/semantics/report": "Informe",
    "info:eu-repo/semantics/book": "Libro",
    "info:eu-repo/semantics/workingPaper": "Documento de trabajo",
    "info:eu-repo/semantics/openAccess": "Acceso abierto",
    "http://purl.org/coar/resource_type/c_7a1f": "Tesis",
    "http://purl.org/coar/resource_type/c_bdcc": "Tesis",
}


def leer_json(ruta: Path) -> dict:
    return json.loads(ruta.read_text(encoding="utf-8"))


def sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def normalizar(texto: object) -> str:
    if texto is None or (isinstance(texto, float) and pd.isna(texto)):
        return ""
    base = unicodedata.normalize("NFKD", str(texto))
    base = "".join(c for c in base if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", base.casefold()).strip()


def limpiar(texto: object) -> str:
    if texto is None or (isinstance(texto, float) and pd.isna(texto)):
        return ""
    valor = html.unescape(str(texto))
    valor = unicodedata.normalize("NFC", valor)
    valor = valor.replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", " ", valor).strip()


def nivel_renati(valor: object) -> str:
    return NIVEL_RENATI.get(str(valor).strip(), "No declarado")


def tipo_documento(valor: object) -> str:
    return TIPO_DOCUMENTO.get(str(valor).strip(), "No especificado")


def exigir(condicion: bool, mensaje: str) -> None:
    if not condicion:
        raise ValueError(mensaje)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    exigir(RUN.exists(), f"No existe la ejecución E2: {RUN}")
    exigir(SOURCE_PARQUET.exists(), f"No existe el parquet preparado: {SOURCE_PARQUET}")
    exigir(PREP_SUMMARY.exists(), f"No existe el resumen de preparación: {PREP_SUMMARY}")
    exigir(LABELS.exists(), f"No existe el archivo de etiquetas: {LABELS}")

    documentos_origen = pd.read_csv(
        RUN / "E2" / "documentos_temas.csv", encoding="utf-8-sig", dtype={"identifier": str}
    )
    temas_origen = pd.read_csv(RUN / "E2" / "temas_para_revision.csv", encoding="utf-8-sig")
    etiquetas = pd.read_csv(LABELS, encoding="utf-8", dtype={"tema_id": int})
    columnas_parquet = [
        "identifier",
        "dc.identifier.uri",
        "renati.level",
        "dc.type",
        "dc.language.iso",
        "setSpecs",
    ]
    metadatos_parquet = pd.read_parquet(SOURCE_PARQUET, columns=columnas_parquet)
    evolucion_origen = pd.read_csv(RUN / "E2" / "temas_por_anio.csv", encoding="utf-8-sig")
    emergencia_origen = pd.read_csv(RUN / "E2" / "indicadores_emergencia.csv", encoding="utf-8-sig")
    comparacion = pd.read_csv(RUN / "comparacion_modelos.csv", encoding="utf-8-sig")
    manifiesto = leer_json(RUN / "E2" / "manifiesto.json")
    estabilidad = leer_json(RUN / "E2" / "estabilidad.json")
    resumen_preparacion = leer_json(PREP_SUMMARY)

    exigir(len(documentos_origen) == 6399, "El corpus E2 no tiene 6.399 documentos.")
    exigir(documentos_origen["identifier"].is_unique, "Hay identificadores repetidos en E2.")
    exigir(len(metadatos_parquet) == 6399, "El parquet preparado no tiene 6.399 documentos.")
    exigir(metadatos_parquet["identifier"].is_unique, "Hay identificadores repetidos en el parquet.")
    exigir(
        set(documentos_origen["identifier"]) == set(metadatos_parquet["identifier"]),
        "Los identificadores de E2 y del parquet no coinciden.",
    )
    exigir(manifiesto["documentos"] == 6399, "El manifiesto no declara 6.399 documentos.")
    exigir(manifiesto["modelo_elegido"] == "E2", "El manifiesto no corresponde a E2.")
    exigir(
        sha256(SOURCE_PARQUET) == manifiesto["sha256_parquet"],
        "El SHA-256 del parquet no coincide con el manifiesto.",
    )
    exigir(
        documentos_origen["fecha_corte_extraccion"].nunique() == 1,
        "La fecha de corte no es única.",
    )
    exigir(
        set(documentos_origen["tema_id"].astype(int)) == set(range(-1, 44)),
        "Los temas de E2 no son -1 y 0..43.",
    )
    exigir(len(temas_origen) == 45, "La tabla de temas no tiene 45 filas.")
    exigir(temas_origen["tema_id"].is_unique, "Hay temas repetidos en la tabla de temas.")
    exigir(len(etiquetas) == 45, "El archivo de etiquetas no tiene 45 filas.")
    exigir(etiquetas["tema_id"].is_unique, "Hay etiquetas repetidas.")
    exigir(
        set(etiquetas["tema_id"]) == set(range(-1, 44)),
        "Las etiquetas no cubren exactamente los temas -1 y 0..43.",
    )
    exigir(etiquetas["etiqueta"].fillna("").str.strip().ne("").all(), "Hay etiquetas vacías.")
    exigir(
        etiquetas["descripcion"].fillna("").str.strip().ne("").all(),
        "Hay descripciones vacías.",
    )
    exigir(
        etiquetas["estado_revision"].isin(["borrador", "aprobada"]).all(),
        "Hay estados de revisión no admitidos.",
    )
    exigir(len(evolucion_origen) == 1710, "La evolución anual no tiene 1.710 filas.")
    exigir(len(emergencia_origen) == 44, "La tabla de emergencia no tiene 44 filas.")
    exigir(len(comparacion) == 3, "La comparación de modelos no tiene 3 filas.")

    enriquecido = documentos_origen.merge(
        metadatos_parquet, on="identifier", how="left", validate="one_to_one"
    )
    exigir(len(enriquecido) == 6399, "La unión alteró el número de documentos.")
    exigir(enriquecido["dc.identifier.uri"].notna().all(), "Hay documentos sin URI.")

    etiquetas_por_tema = etiquetas.set_index("tema_id")["etiqueta"]
    documentos = pd.DataFrame(
        {
            "identifier": enriquecido["identifier"].astype(str),
            "titulo": enriquecido["dc.title"].map(limpiar),
            "resumen": enriquecido["resumen_es"].map(limpiar),
            "palabras_clave": enriquecido["palabras_clave_limpias"].map(limpiar),
            "anio": pd.to_numeric(enriquecido["anio_publicacion"], errors="coerce").astype("Int64"),
            "coleccion": enriquecido["coleccion"].fillna("Sin colección").map(limpiar),
            "disciplina": enriquecido["thesis.degree.discipline"]
            .fillna("Sin disciplina")
            .map(limpiar),
            "tema_id": enriquecido["tema_id"].astype(int),
            "tema_etiqueta": enriquecido["tema_id"].astype(int).map(etiquetas_por_tema),
            "fuerza_pertenencia": enriquecido["fuerza_pertenencia"].astype(float),
            "handle": enriquecido["handle"].fillna("").map(limpiar),
            "uri": enriquecido["dc.identifier.uri"].map(limpiar),
            "nivel_renati": enriquecido["renati.level"].map(nivel_renati),
            "tipo_documento": enriquecido["dc.type"].map(tipo_documento),
            "idioma_declarado": enriquecido["dc.language.iso"].fillna("No declarado").map(limpiar),
            "set_specs": enriquecido["setSpecs"].fillna("").map(limpiar),
            "handle_repetido": enriquecido["handle_repetido"].astype(bool),
            "resumen_repetido": enriquecido["resumen_repetido"].astype(bool),
            "revision_idioma": enriquecido["revision_idioma"].astype(bool),
            "ingreso_posterior_al_corte": enriquecido["ingreso_posterior_al_corte"].astype(bool),
            "modelo_ejecucion": enriquecido["modelo_ejecucion"].astype(str),
            "fecha_corte_extraccion": enriquecido["fecha_corte_extraccion"].astype(str),
        }
    )
    documentos["texto_busqueda"] = (
        documentos["titulo"]
        + " "
        + documentos["resumen"]
        + " "
        + documentos["palabras_clave"]
        + " "
        + documentos["coleccion"]
        + " "
        + documentos["disciplina"]
        + " "
        + documentos["tema_etiqueta"]
    ).map(normalizar)

    exigir(len(documentos) == 6399, "La tabla final no tiene 6.399 documentos.")
    exigir(documentos["identifier"].is_unique, "La tabla final tiene identificadores repetidos.")
    exigir(documentos["titulo"].ne("").all(), "Hay títulos vacíos.")
    exigir(documentos["resumen"].ne("").all(), "Hay resúmenes vacíos.")
    exigir(documentos["tema_etiqueta"].notna().all(), "Hay documentos sin etiqueta de tema.")
    exigir(documentos["uri"].str.startswith("http").all(), "Hay URI inválidas.")
    exigir(documentos["handle"].ne("").all(), "Hay handles vacíos.")
    exigir(documentos["fuerza_pertenencia"].between(0, 1).all(), "Hay pertenencia fuera de [0, 1].")
    exigir(int(documentos["anio"].notna().sum()) == 6389, "El número de años utilizables cambió.")
    exigir(int(documentos["anio"].isna().sum()) == 10, "El número de años faltantes cambió.")
    exigir(int((documentos["anio"] == 2026).sum()) == 249, "El número de documentos de 2026 cambió.")
    exigir(int((documentos["tema_id"] == -1).sum()) == 1326, "El número de documentos sin tema cambió.")

    conteos = documentos.groupby("tema_id").size()
    for fila in temas_origen.itertuples(index=False):
        exigir(
            int(conteos.get(int(fila.tema_id), 0)) == int(fila.documentos),
            f"El conteo del tema {fila.tema_id} no coincide con la fuente.",
        )

    temas = temas_origen[["tema_id", "documentos", "etiqueta_automatica", "terminos"]].copy()
    temas = temas.merge(etiquetas, on="tema_id", how="left", validate="one_to_one")
    exigir(temas["etiqueta"].notna().all(), "Hay temas sin etiqueta asignada.")
    temas["porcentaje_corpus"] = temas["documentos"] / len(documentos)
    temas["es_ruido"] = temas["tema_id"].eq(-1)
    temas = temas[
        [
            "tema_id",
            "documentos",
            "porcentaje_corpus",
            "etiqueta_automatica",
            "terminos",
            "etiqueta",
            "descripcion",
            "estado_revision",
            "es_ruido",
        ]
    ].sort_values("tema_id")

    evolucion = evolucion_origen.merge(
        etiquetas[["tema_id", "etiqueta"]], on="tema_id", how="left", validate="many_to_one"
    )
    exigir(evolucion["etiqueta"].notna().all(), "Hay años sin etiqueta de tema.")
    exigir(
        (evolucion["documentos_corpus_anio"] >= 0).all(),
        "Hay denominadores anuales negativos.",
    )

    emergencia = emergencia_origen.merge(
        etiquetas[["tema_id", "etiqueta", "descripcion"]],
        on="tema_id",
        how="left",
        validate="one_to_one",
    )
    exigir(emergencia["etiqueta"].notna().all(), "Hay candidatos sin etiqueta.")
    emergencia = emergencia.sort_values(
        "incremento_puntos_porcentuales", ascending=False, na_position="last"
    )

    ruta_documentos = OUT / "documentos.parquet"
    ruta_temas = OUT / "temas.csv"
    ruta_evolucion = OUT / "evolucion_anual.csv"
    ruta_emergencia = OUT / "emergencia.csv"
    ruta_comparacion = OUT / "comparacion_modelos.csv"

    documentos.to_parquet(ruta_documentos, index=False, engine="pyarrow")
    temas.to_csv(ruta_temas, index=False, encoding="utf-8-sig")
    evolucion.to_csv(ruta_evolucion, index=False, encoding="utf-8-sig")
    emergencia.to_csv(ruta_emergencia, index=False, encoding="utf-8-sig")
    comparacion.to_csv(ruta_comparacion, index=False, encoding="utf-8-sig")

    estados = etiquetas["estado_revision"].value_counts().to_dict()
    metadatos = {
        "version_esquema": 1,
        "fecha_generacion_utc": datetime.now(timezone.utc).isoformat(),
        "ejecucion_modelo": manifiesto["ejecucion"],
        "modelo_elegido": manifiesto["modelo_elegido"],
        "fecha_corte": manifiesto["fecha_corte"],
        "documentos": len(documentos),
        "documentos_con_anio": int(documentos["anio"].notna().sum()),
        "documentos_sin_anio": int(documentos["anio"].isna().sum()),
        "documentos_2026": int((documentos["anio"] == 2026).sum()),
        "anio_min": int(documentos["anio"].min()),
        "anio_max": int(documentos["anio"].max()),
        "temas_unicos": int(documentos.loc[documentos["tema_id"] >= 0, "tema_id"].nunique()),
        "documentos_sin_asignar": int((documentos["tema_id"] == -1).sum()),
        "proporcion_sin_asignar": float((documentos["tema_id"] == -1).mean()),
        "etiquetas_estado": estados,
        "sha256_parquet_fuente": manifiesto["sha256_parquet"],
        "sha256_documentos": sha256(ruta_documentos),
        "sha256_temas": sha256(ruta_temas),
        "fuente_parquet": str(SOURCE_PARQUET.relative_to(ROOT)),
        "fuente_resultados": str(RUN.relative_to(ROOT)),
        "diagnostico_modelo": manifiesto["diagnostico"],
        "estabilidad": estabilidad,
        "versiones_modelo": manifiesto["versiones"],
        "config_embeddings": manifiesto["config_embeddings"],
        "resumen_preparacion": resumen_preparacion,
        "advertencias": [
            "Análisis retrospectivo y exploratorio; no es una validación predictiva.",
            "El año 2026 es parcial y se excluye por defecto de las tendencias.",
            "El tema -1 agrupa documentos sin asignación y no es un tema de investigación.",
            "Las etiquetas de temas requieren revisión humana antes de publicarse como definitivas.",
            "No se deben interpretar los candidatos emergentes como tendencias confirmadas.",
        ],
    }
    (OUT / "metadatos.json").write_text(
        json.dumps(metadatos, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("Datos del dashboard generados correctamente.")
    print(f"Documentos: {len(documentos)}")
    print(f"Temas: {metadatos['temas_unicos']} + ruido")
    print(f"Sin asignación: {metadatos['documentos_sin_asignar']}")
    print(f"Con año: {metadatos['documentos_con_anio']} | Sin año: {metadatos['documentos_sin_anio']}")
    print(f"Etiquetas: {estados}")
    print(f"Salida: {OUT}")


if __name__ == "__main__":
    main()
