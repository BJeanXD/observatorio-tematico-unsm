# Observatorio temático del repositorio UNSM

Dashboard público para explorar los temas, la evolución anual y los documentos del corpus de tesis y trabajos de investigación del Repositorio Institucional de la Universidad Nacional de San Martín.

El dashboard usa resultados precalculados. No carga BERTopic, PyTorch ni el modelo serializado en tiempo de ejecución.

## Contenido

- 6.399 documentos con resumen en español y palabras clave.
- 44 temas identificados con BERTopic.
- 1.326 documentos sin asignación temática, tratados como ruido.
- 6.389 documentos con año utilizable y 10 sin año.
- Cobertura 1989–2026, con corte de extracción al 2026-09-18.
- 9 candidatos exploratorios a tendencia emergente, 8 de ellos persistentes al excluir alertas.

## Estructura

```text
dashboard/
  app.py
  prepare_dashboard_data.py
  etiquetas_temas.csv
  data/
    documentos.parquet
    temas.csv
    evolucion_anual.csv
    emergencia.csv
    comparacion_modelos.csv
    metadatos.json
  tests/
    test_app.py
requirements.txt
runtime.txt
.streamlit/config.toml
```

## Diccionario de datos

`dashboard/data/documentos.parquet` contiene una fila por documento:

| Campo | Descripción |
|---|---|
| `identifier` | Identificador OAI del registro. |
| `titulo` | Título del documento. |
| `resumen` | Resumen en español. |
| `palabras_clave` | Palabras clave limpias. |
| `anio` | Año de publicación; puede ser nulo. |
| `coleccion` | Colección declarada en el repositorio. |
| `disciplina` | Disciplina declarada. |
| `tema_id` | Tema BERTopic; `-1` significa sin asignación. |
| `tema_etiqueta` | Etiqueta legible del tema. |
| `fuerza_pertenencia` | Intensidad de pertenencia de HDBSCAN. |
| `uri` | Enlace al registro original. |
| `nivel_renati` | Nivel declarado, traducido a una etiqueta legible. |
| `tipo_documento` | Tipo declarado, traducido a una etiqueta legible. |
| `texto_busqueda` | Texto normalizado para búsqueda sin tildes. |
| `handle_repetido`, `resumen_repetido`, `revision_idioma`, `ingreso_posterior_al_corte` | Alertas de calidad del registro. |

`dashboard/data/temas.csv` contiene una fila por tema, con conteos, términos, etiqueta propuesta, descripción y estado de revisión. `evolucion_anual.csv` contiene los conteos por tema y año. `emergencia.csv` contiene los indicadores exploratorios de tendencia. `comparacion_modelos.csv` conserva la comparación E1/E2/E3.

## Ejecutar localmente

```powershell
python dashboard/prepare_dashboard_data.py
streamlit run dashboard/app.py
```

El primer comando solo es necesario si se actualizan los resultados del modelado o las etiquetas. El segundo inicia la aplicación.

## Etiquetas de temas

Las 44 etiquetas fueron validadas y están en `dashboard/etiquetas_temas.csv` con estado `aprobada`. Si se corrige una etiqueta:

1. Editar la etiqueta o la descripción en `dashboard/etiquetas_temas.csv`.
2. Mantener `estado_revision` en `aprobada` o volver a `borrador` mientras se revisa.
3. Ejecutar de nuevo `python dashboard/prepare_dashboard_data.py`.

La aplicación muestra un aviso si alguna etiqueta vuelve al estado `borrador`.

## Datos públicos

La aplicación muestra el resumen completo y el enlace al registro original del repositorio. Antes de una publicación institucional, confirmar que el repositorio autoriza la difusión de los resúmenes completos en este formato. Si no fuera así, se puede cambiar a fragmento de resumen más enlace sin modificar el modelo ni los datos de origen.

## Despliegue en Streamlit Community Cloud

1. Crear un repositorio en GitHub y subir el proyecto. La carpeta `dashboard/data` debe incluirse; los artefactos pesados del modelado están excluidos por `.gitignore`.
2. Verificar que `requirements.txt` y `runtime.txt` estén en la raíz del repositorio.
3. En Streamlit Community Cloud, crear una aplicación nueva, seleccionar el repositorio y usar `dashboard/app.py` como archivo principal.
4. Desplegar. No se necesitan secretos ni GPU.

La aplicación queda disponible en una URL pública de Streamlit. La primera carga puede tardar mientras la instancia se inicia.

## Actualizar los datos

1. Ejecutar la preparación y el modelado con el flujo de las actividades anteriores.
2. Regenerar los datos del dashboard con `python dashboard/prepare_dashboard_data.py`.
3. Revisar los conteos y volver a desplegar.

El script de empaquetado valida documentos, identificadores, temas, años, etiquetas y hashes antes de escribir los archivos. Si una comprobación falla, no genera datos nuevos.

## Límites

- El análisis es retrospectivo y exploratorio; no es una evaluación predictiva.
- El año 2026 es parcial y se excluye por defecto de las tendencias.
- El tema `-1` no es un tema de investigación: agrupa documentos sin asignación.
- La silueta de E2 es baja y no demuestra calidad temática.
- Los candidatos a tendencia emergente requieren revisión sustantiva.
- La clasificación de documentos nuevos en tiempo real queda fuera de esta aplicación.

## Fuente

Repositorio Institucional UNSM: https://repositorio.unsm.edu.pe
