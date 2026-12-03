# %% 0. Configuración y carga
from pathlib import Path
from datetime import date, datetime, timezone
import hashlib
import html
import importlib.metadata
import json
import os
import re
import unicodedata
import pandas as pd

ARCHIVO = Path(os.environ.get('UNSM_INPUT', 'unsm_metadatos.xlsx'))
SALIDA = Path(os.environ.get('UNSM_OUTPUT', 'resultados_preparacion'))
SALIDA.mkdir(parents=True, exist_ok=True)
# Regla de plausibilidad propuesta, no fecha fundacional de la institución.
ANIO_MINIMO = 1900
UMBRAL_RESUMEN_CORTO = 50  # palabras aproximadas; solo alerta, no exclusión

df = pd.read_excel(ARCHIVO, sheet_name='Registros', dtype='string', keep_default_na=False)
resumen_archivo = pd.read_excel(ARCHIVO, sheet_name='Resumen', keep_default_na=False)
metadatos_archivo = dict(zip(resumen_archivo['Campo'], resumen_archivo['Valor']))
FECHA_CORTE = date.fromisoformat(str(metadatos_archivo['Fecha de generacion'])[:10])
print(f'Entrada: {len(df)} registros, {len(df.columns)} columnas. Corte: {FECHA_CORTE}')

# %% 1. Selección de datos
# El texto para embeddings solo utiliza resumen y palabras clave.
# Los demás campos conservan trazabilidad, fechas y contexto del dashboard.
columnas_requeridas = ['identifier', 'dc.title', 'dc.description.abstract',
                       'dc.subject', 'dc.date.issued', 'deleted']
columnas_contexto = ['handle', 'dc.identifier.uri', 'dc.date.accessioned',
                    'dc.language.iso', 'coleccion', 'setSpecs', 'dc.type',
                    'dc.subject.ocde', 'thesis.degree.discipline',
                    'thesis.degree.name', 'renati.level']
faltantes = set(columnas_requeridas) - set(df.columns)
if faltantes:
    raise ValueError(f'Faltan columnas requeridas: {sorted(faltantes)}')
seleccionadas = columnas_requeridas + [c for c in columnas_contexto if c in df.columns]
base = df[seleccionadas].copy()
base.insert(0, 'fila_excel', df.index + 2)
base['identifier'] = base['identifier'].str.strip()
if base['identifier'].eq('').any() or base['identifier'].duplicated().any():
    raise ValueError('Revisar identificadores vacíos/repetidos antes de continuar.')
# No se excluye por idioma declarado: puede diferir del idioma real del resumen.
# No se incluyen DNI, nombres de autores ni otros datos ajenos al objetivo.
print(f'Seleccionadas {len(seleccionadas)} columnas de origen y fila_excel para trazabilidad.')

# %% 2. Limpieza y control de calidad
def limpiar_texto(valor):
    """Limpieza mínima; conserva mayúsculas, tildes, números y puntuación."""
    if pd.isna(valor):
        return ''
    texto = str(valor)
    # Decodificar entidades, incluidas hasta tres capas de codificación HTML.
    for _ in range(3):
        nuevo = html.unescape(texto)
        if nuevo == texto:
            break
        texto = nuevo
    # Solo etiquetas conocidas: no borrar expresiones como p < 0.05.
    texto = re.sub(r'<!--.*?-->', ' ', texto, flags=re.S)
    texto = re.sub(r'</?(?:p|br|div|span|b|i|em|strong|sup|sub|ul|ol|li|a|font|table|tr|td)\b[^>]*>', ' ', texto, flags=re.I)
    texto = unicodedata.normalize('NFC', texto)
    texto = texto.replace('\u200b', '').replace('\ufeff', '')
    texto = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', ' ', texto)
    return re.sub(r'\s+', ' ', texto).strip()

def contiene_letras(texto):
    return any(c.isalpha() for c in texto)

from seleccionar_espanol import seleccionar_espanol

base['resumen_limpio_completo'] = base['dc.description.abstract'].map(limpiar_texto)
seleccion_es = pd.DataFrame(
    base['resumen_limpio_completo'].map(seleccionar_espanol).tolist(),
    columns=['resumen_es', 'estado_seleccion_es', 'inicio_es', 'fin_es'], index=base.index)
base = pd.concat([base, seleccion_es], axis=1)
base['resumen_limpio'] = base['resumen_es']
base['revision_idioma'] = ~base['estado_seleccion_es'].isin(
    ['version_espanola_seleccionada', 'espanol_identificado'])
base['palabras_clave_limpias'] = base['dc.subject'].map(limpiar_texto)
base['tiene_resumen'] = base['resumen_limpio'].map(contiene_letras)
base['tiene_palabras_clave'] = base['palabras_clave_limpias'].map(contiene_letras)
estado = base['deleted'].str.strip().str.casefold()
base['registro_eliminado'] = estado.isin(['si', 'sí', 'yes', 'true', '1'])
base['estado_eliminacion_desconocido'] = ~estado.isin(['si', 'sí', 'yes', 'true', '1', 'no', 'false', '0', ''])
base['motivo_exclusion'] = ''
base.loc[base['registro_eliminado'], 'motivo_exclusion'] = 'Registro marcado como eliminado'
base.loc[~base['registro_eliminado'] & ~base['tiene_resumen'] & ~base['tiene_palabras_clave'], 'motivo_exclusion'] = 'Sin texto utilizable en resumen ni palabras clave'
sin_es = ~base['tiene_resumen'] & base['motivo_exclusion'].eq('')
base.loc[sin_es, 'motivo_exclusion'] = 'Resumen español no identificado con seguridad: revisión pendiente'
# No utilizar automáticamente solo las palabras clave si no se pudo recuperar
# la versión española. No traducir ni borrar el texto original.
excluidos = base.loc[base['motivo_exclusion'].ne('')].copy()
datos = base.loc[base['motivo_exclusion'].eq('')].copy().reset_index(drop=True)

def revisar_fecha_publicacion(valor):
    texto = str(valor).strip()
    if not texto:
        return (None, 'ausente', 'ausente')
    partes = re.fullmatch(r'(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?', texto)
    if not partes:
        return (None, 'formato_no_reconocido', 'desconocida')
    anio = int(partes[1])
    precision = 'dia' if partes[3] else ('mes' if partes[2] else 'anio')
    if not ANIO_MINIMO <= anio <= FECHA_CORTE.year:
        return (None, 'anio_fuera_de_rango', precision)
    try:
        inicio_periodo = date(anio, int(partes[2] or 1), int(partes[3] or 1))
    except ValueError:
        return (None, 'fecha_invalida', precision)
    if inicio_periodo > FECHA_CORTE:
        return (None, 'posterior_al_corte', precision)
    # Las partes ausentes se usan solo para validar; no se inventa una fecha diaria.
    return (anio, 'valida', precision)

fechas = pd.DataFrame(datos['dc.date.issued'].map(revisar_fecha_publicacion).tolist(),
                      columns=['anio_publicacion', 'estado_fecha', 'precision_fecha'], index=datos.index)
datos = pd.concat([datos, fechas], axis=1)
datos['anio_publicacion'] = datos['anio_publicacion'].astype('Int64')
datos['apto_analisis_temporal'] = datos['anio_publicacion'].notna()
datos['periodo_parcial'] = datos['anio_publicacion'].eq(FECHA_CORTE.year).fillna(False)

# Colisiones y posibles duplicados: se señalan, no se eliminan automáticamente.
if 'handle' in datos:
    h = datos['handle'].str.strip()
    datos['handle_repetido'] = h.ne('') & h.duplicated(keep=False)
else:
    datos['handle_repetido'] = False
normalizado = datos['resumen_limpio'].str.casefold()
datos['resumen_repetido'] = datos['tiene_resumen'] & normalizado.duplicated(keep=False)
datos['n_palabras_resumen'] = datos['resumen_limpio'].map(lambda x: len(re.findall(r'\b\w+\b', x)))
datos['resumen_corto'] = datos['tiene_resumen'] & datos['n_palabras_resumen'].lt(UMBRAL_RESUMEN_CORTO)
datos['contenia_entidades_html'] = datos['dc.description.abstract'].str.contains(r'&(?:[A-Za-z]+|#\d+|#x[0-9a-fA-F]+);', regex=True)
if 'dc.date.accessioned' in datos:
    ingreso = pd.to_datetime(datos['dc.date.accessioned'], errors='coerce', utc=True, format='mixed')
    limite = pd.Timestamp(FECHA_CORTE, tz='UTC') + pd.Timedelta(days=1)
    datos['ingreso_posterior_al_corte'] = ingreso.ge(limite)
else:
    datos['ingreso_posterior_al_corte'] = False
print(f'Excluidos: {len(excluidos)}. Conservados: {len(datos)}.')
print(datos['estado_fecha'].value_counts().to_string())

# %% 3. Construcción de nuevos datos
# Una fila sigue representando un documento. Solo se incorpora resumen_es.
def construir_documento(fila):
    partes = []
    if fila['tiene_palabras_clave']:
        partes.append('Palabras clave: ' + fila['palabras_clave_limpias'])
    if fila['tiene_resumen']:
        partes.append('Resumen: ' + fila['resumen_limpio'])
    return '\n'.join(partes)

datos['documento_modelo'] = datos.apply(construir_documento, axis=1)
datos['fuente_texto'] = datos.apply(lambda r: 'resumen_y_palabras_clave' if r['tiene_resumen'] and r['tiene_palabras_clave'] else ('solo_resumen' if r['tiene_resumen'] else 'solo_palabras_clave'), axis=1)
datos['n_palabras_documento'] = datos['documento_modelo'].map(lambda x: len(re.findall(r'\b\w+\b', x)))
datos['sha256_documento'] = datos['documento_modelo'].map(lambda x: hashlib.sha256(x.encode('utf-8')).hexdigest())
datos['fecha_corte_extraccion'] = FECHA_CORTE.isoformat()
# Por indicación del usuario, se selecciona únicamente la versión española.
# Elegir posteriormente embeddings adecuados para español.
# Antes de generar embeddings: medir tokens con el tokenizador elegido y tratar
# textos largos (p. ej., fragmentar y agregar embeddings por identifier).
# Los recuentos de palabras no son recuentos de tokens. No se trunca aquí.
print(datos['fuente_texto'].value_counts().to_string())

# %% 4. Integración y trazabilidad
# No se requiere unión con otras fuentes: texto y contexto ya están en Registros.
# Se conserva una tabla documental, con los atributos derivados en la misma fila.
# No confundir concatenar resumen/palabras clave (construcción) con unir tablas.
df_nlp = datos.copy()
if not df_nlp['identifier'].is_unique or len(df_nlp) + len(excluidos) != len(base):
    raise AssertionError('La integración alteró el número de registros o las claves.')
documentos_para_modelo = df_nlp['documento_modelo'].tolist()
identificadores_modelo = df_nlp['identifier'].tolist()
# En modelado, asignar temas a df_nlp usando ESTE orden o un join por identifier.
# Para temas por año, filtrar después las filas con apto_analisis_temporal=True.
assert len(documentos_para_modelo) == len(identificadores_modelo) == len(df_nlp)
assert all(isinstance(x, str) and x.strip() for x in documentos_para_modelo)
print('Correspondencia verificada: un texto y un identificador por fila.')

# %% 5. Formato, exportación y verificación
archivo_parquet = SALIDA / 'unsm_textos_preparados.parquet'
df_nlp.to_parquet(archivo_parquet, index=False, engine='pyarrow')
verificacion = pd.read_parquet(archivo_parquet, engine='pyarrow')
pd.testing.assert_frame_equal(df_nlp, verificacion)
columnas_alerta = ['handle_repetido', 'resumen_repetido', 'resumen_corto',
                  'ingreso_posterior_al_corte', 'estado_eliminacion_desconocido', 'revision_idioma']
necesita_revision = (~df_nlp['apto_analisis_temporal']) | df_nlp[columnas_alerta].any(axis=1)
cols_revision = ['fila_excel','identifier','dc.title','dc.date.issued','estado_fecha',
                 'precision_fecha','apto_analisis_temporal'] + columnas_alerta
if 'handle' in df_nlp:
    cols_revision.append('handle')
df_nlp.loc[necesita_revision, cols_revision].to_csv(SALIDA / 'incidencias_revision.csv', index=False, encoding='utf-8-sig')
excluidos[['fila_excel','identifier','dc.title','dc.date.issued','motivo_exclusion','estado_seleccion_es']].to_csv(SALIDA / 'registros_excluidos.csv', index=False, encoding='utf-8-sig')
# Auditoría completa: original, versión española y estado, incluidos pendientes.
base[['fila_excel','identifier','dc.title','dc.description.abstract','resumen_es',
      'estado_seleccion_es','inicio_es','fin_es','motivo_exclusion']].to_csv(
    SALIDA / 'auditoria_seleccion_espanol.csv', index=False, encoding='utf-8-sig')
base.loc[base['revision_idioma'] & ~base['registro_eliminado'],
    ['fila_excel','identifier','dc.description.abstract','resumen_es','estado_seleccion_es']].to_csv(
    SALIDA / 'revision_idioma.csv', index=False, encoding='utf-8-sig')
anual = df_nlp.loc[df_nlp['apto_analisis_temporal']].groupby('anio_publicacion').size().rename('documentos').reset_index()
anual['periodo_parcial'] = anual['anio_publicacion'].eq(FECHA_CORTE.year)
anual.to_csv(SALIDA / 'documentos_por_anio.csv', index=False, encoding='utf-8-sig')
muestra = df_nlp.sample(n=min(30, len(df_nlp)), random_state=42)
cols_muestra = ['fila_excel','identifier','dc.description.abstract','resumen_limpio','dc.subject','palabras_clave_limpias']
muestra[cols_muestra].to_csv(SALIDA / 'muestra_antes_despues.csv', index=False, encoding='utf-8-sig')

metricas = {
    'registros_entrada': len(base), 'columnas_originales': len(df.columns),
    'columnas_seleccionadas': len(seleccionadas), 'registros_excluidos': len(excluidos),
    'excluidos_por_motivo': excluidos['motivo_exclusion'].value_counts().to_dict(),
    'documentos_para_modelado': len(df_nlp),
    'documentos_con_fecha_utilizable': int(df_nlp['apto_analisis_temporal'].sum()),
    'estados_fecha': df_nlp['estado_fecha'].value_counts().to_dict(),
    'fuentes_texto': df_nlp['fuente_texto'].value_counts().to_dict(),
    'seleccion_espanol_todos': base['estado_seleccion_es'].value_counts().to_dict(),
    'regla_idioma': 'Solo versión española; no traducir; selección incierta fuera del corpus automático',
    'alertas_por_tipo_no_sumar': {c:int(df_nlp[c].sum()) for c in columnas_alerta},
    'registros_con_alguna_alerta': int(necesita_revision.sum()),
    'resumenes_con_entidades_html': int(df_nlp['contenia_entidades_html'].sum()),
    'mediana_palabras_resumen': float(df_nlp['n_palabras_resumen'].median()),
    'fecha_corte': FECHA_CORTE.isoformat(),
    'limite_anio_minimo': ANIO_MINIMO,
    'fecha_ejecucion_utc': datetime.now(timezone.utc).isoformat(),
    'sha256_archivo_origen': hashlib.sha256(ARCHIVO.read_bytes()).hexdigest(),
    'versiones': {p:importlib.metadata.version(p) for p in ['pandas','openpyxl','pyarrow','lingua-language-detector']},
    'lectura_parquet_verificada': True,
    'estado': 'Corpus para experimentación; revisión semántica, duplicados y estrategia de tokens pendientes',
}
(SALIDA / 'resumen_preparacion.json').write_text(json.dumps(metricas, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(metricas, ensure_ascii=False, indent=2))
print(f'Parquet exportado y reabierto sin cambios: {archivo_parquet}')
