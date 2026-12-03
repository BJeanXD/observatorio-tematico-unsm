# Preparación de los datos requeridos para el modelo

Documento de trabajo actualizado para utilizar únicamente la versión española de los resúmenes. Las cifras proceden de la ejecución sobre el Excel suministrado, con fecha de corte 2026-09-18. No se atribuye validación al jefe de prácticas ni revisión humana completa de las incidencias.

## Compatibilidad con Google Colab

La celda de instalación utiliza `pandas==2.2.3`, de acuerdo con el requisito comunicado por google-colab. No se fuerzan las versiones locales de openpyxl ni pyarrow. Si se ejecutó la celda antigua con pandas 3.0.1, ejecutar primero la celda corregida y después reiniciar la sesión antes de importar pandas o cargar el Excel. La instalación no modifica los datos de origen.

Los resultados guardados del corpus proceden de la ejecución histórica local con pandas 3.0.1, según su registro de versiones. No se cambia esa evidencia al corregir la instalación; una nueva ejecución generará su propio registro.

## Introducción

La actividad construye un corpus de resúmenes en español y palabras clave para el modelado temático, conservando fechas e identificadores para estudiar posteriormente la evolución de los temas e integrar resultados en el dashboard. Por aclaración del practicante, las versiones inglesas incorporadas en la misma celda responden a un problema histórico de registro. Por ello se selecciona el resumen español y no se traduce ni se utiliza la versión inglesa.

La fuente es la hoja Registros de unsm_metadatos.xlsx, con 6550 registros y 64 columnas. Se mantiene una fila por registro documental. Las posibles duplicidades de contenido permanecen señaladas hasta su evaluación.

## 1. Selección de datos

Se conservan 17 campos de origen: resumen y palabras clave como insumos semánticos; identifier, handle, URI, título y fila del Excel para trazabilidad; fecha de publicación, fecha de ingreso y estado de eliminación para controles; idioma declarado, colección, setSpecs, tipo, clasificación OCDE, disciplina, nombre del grado y nivel RENATI como contexto. Los campos de contexto no se concatenan al texto del modelo.

Se incluyen registros no eliminados con una versión española identificable del resumen. Si el procedimiento no puede seleccionar esa versión con seguridad, el registro se aparta del corpus automático y se conserva en los archivos de revisión. No se utiliza un resumen inglés ni se reemplaza por una traducción automática. La selección tampoco se basa únicamente en dc.language.iso: su valor puede no describir todo el contenido de la celda.

La ausencia de una fecha utilizable no elimina un documento con resumen español del modelado temático, pero impide incorporarlo al análisis temporal hasta resolver la incidencia.

## 2. Limpieza de datos

Primero se decodifican entidades HTML y se normalizan espacios y Unicode, conservando tildes, mayúsculas, puntuación, números y términos breves. No se lematiza ni se eliminan stopwords del texto para embeddings. El filtrado de palabras vacías puede configurarse posteriormente en la representación léxica de los temas [2].

Después se aplica detección local de idioma con Lingua 2.2.0, configurado para español e inglés, los idiomas indicados para este problema. El detector propone tramos lingüísticos. Se busca una versión española contigua, validando la frontera entre versiones cerca de separadores y comprobando el contexto a ambos lados. No se presupone que el español vaya primero ni se corta por el primer punto y coma. Se conservan los términos científicos que forman parte de la versión española, en lugar de eliminar palabras aisladas por su origen.

Los umbrales de selección son reglas del proyecto, no garantías estadísticas de exactitud. La detección de idiomas en textos mixtos es imperfecta; los casos con frontera ambigua, alternancia compleja o ausencia de español seguro quedan señalados y fuera del corpus automático. Los resúmenes españoles muy breves conservados también quedan marcados para revisión. No se considera que esta comprobación automática sustituya una evaluación manual [4].

El resumen original permanece en dc.description.abstract; resumen_limpio_completo conserva el contenido completo después de la limpieza mínima; resumen_es contiene la versión seleccionada; resumen_limpio es la versión española que se utiliza en el modelo. La auditoría registra estado_seleccion_es e índices de la selección sobre el texto limpio completo.

Las palabras clave mantienen el tratamiento de limpieza mínima anterior. Esta modificación selecciona la versión española de los resúmenes; no traduce ni aplica un filtro de idioma a palabras clave aisladas, que pueden incluir nombres científicos, siglas o términos técnicos.

Las fechas de publicación se comprueban con una regla de plausibilidad desde 1900 hasta la fecha de corte, validando calendario y precisión disponible. No se imputa día, mes ni año ni se sustituye la fecha de publicación por la de ingreso. El umbral inferior es una decisión explícita revisable. Se conservan los textos y fechas originales.

Los handles compartidos, los resúmenes repetidos tras la selección, los resúmenes de menos de 50 palabras y las fechas de ingreso posteriores al corte generan alertas. No se eliminan automáticamente documentos por esas alertas.

## 3. Construcción de nuevos datos

Se construye documento_modelo mediante palabras clave limpias seguidas de resumen_es. No se incorpora resumen_limpio_completo a la entrada del modelo. Se derivan el año de publicación, la precisión y estado de la fecha, apto_analisis_temporal, periodo_parcial, longitud aproximada y banderas de calidad. Se conserva una huella SHA-256 del texto preparado para identificar cambios en futuras versiones.

La selección del español reduce la repetición que producía incluir el resumen y su traducción. Antes de generar embeddings se debe medir la longitud con el tokenizador del modelo elegido y definir cómo tratar los documentos largos. Contar palabras no equivale a contar tokens. Si se fragmenta el texto, se debe recuperar una representación por identifier antes de agrupar o contar publicaciones [3].

## 4. Integración de datos

No se requiere una unión con fuentes externas: textos y contexto ya están en la hoja Registros. Los atributos derivados permanecen asociados al identificador de origen. La concatenación de resumen y palabras clave se documenta como construcción de un atributo, no como unión de fuentes. La hoja Comunidades_y_Colecciones no se utiliza en esta versión.

Se verifica la unicidad de identifier y que incluidos más excluidos sea igual al número de registros de entrada. Los catálogos de colección, nivel y disciplina deberán revisarse antes de emplearlos como filtros consolidados en el dashboard.

## 5. Formato y verificación

Se exporta unsm_textos_preparados.parquet y se reabre para comparar íntegramente valores, tipos, filas y columnas con la tabla preparada. Se construyen documentos_para_modelo e identificadores_modelo en idéntico orden. Las asignaciones temáticas posteriores deben respetar esa correspondencia o unirse por identifier.

Las pruebas comprueban textos solo españoles, solo ingleses, versiones en ambos órdenes, preservación de siglas y expresiones científicas, fechas inválidas y consistencia del Parquet. Se inspeccionan ejemplos reales de las fronteras seleccionadas. Estas pruebas no equivalen a revisar manualmente todos los documentos.

## Resultados de la ejecución actualizada

| Indicador | Resultado |
|---|---:|
| Registros de entrada | 6550 |
  | Registros en el corpus automático con resumen español | 6399 |
| Registros excluidos o apartados para revisión | 151 |
| Incluidos con año utilizable | 6389 |
| Incluidos sin año utilizable | 10 |
| Incluidos con alguna alerta de calidad | 139 |
| Mediana de palabras del resumen español | 276.0 |

### Selección de español en los registros de entrada

| Estado | Registros |
|---|---:|
| version_espanola_seleccionada | 6159 |
| espanol_identificado | 225 |
| alternancia_compleja_revisar | 47 |
| frontera_ambigua_revisar | 47 |
| sin_version_espanola_identificada | 46 |
| espanol_corto_revisar | 15 |
| sin_resumen | 7 |
| sin_espanol_seguro | 4 |

### Motivos de exclusión o revisión fuera del corpus

| Estado | Registros |
|---|---:|
| Resumen español no identificado con seguridad: revisión pendiente | 144 |
| Registro marcado como eliminado | 5 |
| Sin texto utilizable en resumen ni palabras clave | 2 |

Los indicadores de calidad se recalculan después de seleccionar el español. No deben reutilizarse los recuentos del corpus bilingüe anterior. Las alertas se solapan y no equivalen a duplicados confirmados.

## Evidencias, límites y siguientes pasos

- Preparacion_datos_UNSM_Colab.ipynb: notebook autónomo; cargar el Excel y ejecutar las celdas en orden.
- unsm_textos_preparados.parquet: corpus automático actualizado.
- auditoria_seleccion_espanol.csv: comparación de original y español, estado y localización por registro, incluidos los apartados.
- revision_idioma.csv: casos lingüísticos que requieren revisión, incluidos resúmenes cortos conservados.
- registros_excluidos.csv: motivo de cada exclusión o separación para revisión.
- incidencias_revision.csv: otras alertas del corpus incluido.
- muestra_antes_despues.csv: muestra reproducible de 30 registros para comparar original y resultado.
- documentos_por_anio.csv: recuentos por año del corpus actual; no representan tendencias temáticas.
- resumen_preparacion.json: cifras, versiones, reglas y hash del archivo de origen.

Se debe revisar la selección lingüística en una muestra y resolver los casos apartados antes de considerar definitiva la cobertura del corpus. Si se corrige una selección, debe documentarse la decisión por identifier y volver a generar los resultados. No se ha realizado una traducción ni se ha demostrado aún la calidad temática del modelo. La definición de emergencia y relevancia corresponde a las actividades posteriores y debe acordarse con el jefe de prácticas. El año del corte de extracción es parcial.

La preparación se verificó localmente. No se ejecutó dentro de una cuenta de Colab ni se modificó el Excel original.

## Referencias

1. [IBM SPSS Modeler CRISP-DM Guide, capítulo 4](https://public.dhe.ibm.com/software/analytics/spss/documentation/modeler/18.0/en/ModelerCRISPDM.pdf).
2. [BERTopic: tratamiento de stopwords](https://maartengr.github.io/BERTopic/faq.html#how-do-i-remove-stop-words).
3. [Sentence Transformers: max_seq_length](https://sbert.net/docs/package_reference/base/model.html).
4. [Lingua: detección de idiomas en textos mixtos y limitaciones](https://github.com/pemistahl/lingua-py#117-detection-of-multiple-languages-in-mixed-language-texts).
