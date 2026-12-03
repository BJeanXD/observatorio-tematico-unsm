import json
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data"


def test_datos_empaquetados():
    documentos = pd.read_parquet(DATA / "documentos.parquet")
    temas = pd.read_csv(DATA / "temas.csv", encoding="utf-8-sig")
    metadatos = json.loads((DATA / "metadatos.json").read_text(encoding="utf-8"))

    assert len(documentos) == 6399
    assert documentos["identifier"].is_unique
    assert documentos["tema_id"].nunique() == 45
    assert int(documentos["anio"].notna().sum()) == 6389
    assert int((documentos["tema_id"] == -1).sum()) == 1326
    assert len(temas) == 45
    assert temas["tema_id"].is_unique
    assert set(temas["estado_revision"]).issubset({"borrador", "aprobada"})
    assert metadatos["documentos"] == 6399
    assert metadatos["temas_unicos"] == 44
    assert metadatos["fecha_corte"] == "2026-09-18"


def test_app_carga_sin_errores():
    at = AppTest.from_file(str(BASE / "app.py"), default_timeout=90)
    at.run()
    assert not at.exception
    assert any("Observatorio" in titulo.value for titulo in at.title)
    assert len(at.metric) >= 4


def test_filtros_de_anio_y_busqueda():
    at = AppTest.from_file(str(BASE / "app.py"), default_timeout=90)
    at.run()
    at.slider[0].set_value((2020, 2026))
    at.run()
    assert not at.exception
    at.text_input[0].set_value("cacao")
    at.run()
    assert not at.exception
    assert any("Documentos" in titulo.value for titulo in at.header)
