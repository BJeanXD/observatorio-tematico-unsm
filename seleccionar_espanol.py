"""Selección conservadora de una versión española contigua, sin traducción."""
import re
from lingua import Language, LanguageDetectorBuilder

DETECTOR = LanguageDetectorBuilder.from_languages(Language.SPANISH, Language.ENGLISH).build()

def numero_palabras(texto):
    return len(re.findall(r'[^\W\d_]+', texto, flags=re.UNICODE))

def _seleccionar_version(texto):
    """Devuelve (versión es, estado, inicio, fin) sobre el texto limpio.

    El detector propone tramos; solo se acepta una versión contigua, con
    frontera cercana a un separador y contexto en los dos idiomas. Un término
    científico inglés dentro de una oración española no se borra palabra a palabra.
    Los casos no resueltos no se incorporan automáticamente al modelo.
    """
    if not texto.strip():
        return '', 'sin_resumen', -1, -1
    tramos = DETECTOR.detect_multiple_languages_of(texto)
    largos = [t for t in tramos if numero_palabras(texto[t.start_index:t.end_index]) >= 20]
    if not largos:
        valores = DETECTOR.compute_language_confidence_values(texto)
        if valores and valores[0].language == Language.SPANISH and valores[0].value >= .98:
            return texto, 'espanol_corto_revisar', 0, len(texto)
        return '', 'sin_espanol_seguro', -1, -1
    idiomas = []
    for t in largos:
        if not idiomas or t.language != idiomas[-1]:
            idiomas.append(t.language)
    if idiomas == [Language.ENGLISH]:
        return '', 'sin_version_espanola_identificada', -1, -1
    if idiomas == [Language.SPANISH]:
        # No aceptar como monolingüe una segunda oración inglesa corta.
        ingles_corto = [t for t in tramos if t.language == Language.ENGLISH and
                         numero_palabras(texto[t.start_index:t.end_index]) >= 8]
        if ingles_corto:
            return '', 'frontera_ambigua_revisar', -1, -1
        return texto, 'espanol_identificado', 0, len(texto)
    if len(idiomas) != 2:
        return '', 'alternancia_compleja_revisar', -1, -1
    primero, segundo = idiomas
    cambio = next(t for t in largos if t.language == segundo)
    posicion = cambio.start_index
    anterior = [t for t in largos if t.end_index <= posicion][-1]
    # La extracción OAI-PMH suele unir los valores con ';'. No se supone que
    # el primer valor sea español ni se corta por el primer punto y coma.
    candidatos = [m.end() for m in re.finditer(r';\s*', texto)
                  if anterior.end_index - 180 <= m.end() <= posicion + 180]
    if not candidatos:
        candidatos = [m.end() for m in re.finditer(r'(?<=[.!?])\s+', texto)
                      if abs(m.end() - posicion) <= 80]
    for limite in sorted(candidatos, key=lambda i: abs(i-anterior.end_index)):
        izquierda, derecha = texto[:limite], texto[limite:]
        # Comprobar ventanas inmediatamente antes y después de la frontera.
        v1 = ' '.join(izquierda.split()[-45:])
        v2 = ' '.join(derecha.split()[:45])
        if (DETECTOR.compute_language_confidence(v1, primero) < .98 or
                DETECTOR.compute_language_confidence(v2, segundo) < .98):
            continue
        ini, fin = (0, limite) if primero == Language.SPANISH else (limite, len(texto))
        seleccion = texto[ini:fin].strip().rstrip(';').rstrip()
        # Revalidar la selección: no debe conservar un tramo inglés sustancial.
        partes_es = DETECTOR.detect_multiple_languages_of(seleccion)
        if any(t.language == Language.ENGLISH and
               numero_palabras(seleccion[t.start_index:t.end_index]) >= 20 for t in partes_es):
            continue
        if DETECTOR.compute_language_confidence(seleccion, Language.SPANISH) < .98:
            continue
        if contiene_ingles_residual(seleccion):
            continue
        return seleccion, 'version_espanola_seleccionada', ini, fin
    return '', 'frontera_ambigua_revisar', -1, -1

def contiene_ingles_residual(texto):
    """Comprobación complementaria de secuencias inglesas, no de palabras aisladas."""
    en = set('the and of with was were this that from by their our which these those has have been will would between within through results showed study aim concluded found'.split())
    es = set('el la los las del de con para por fue fueron este esta estos estas entre una un que se su sus como resultados investigación estudio objetivo concluyó'.split())
    palabras = re.findall(r'\b[^\W\d_]+\b', texto.casefold())
    for i in range(0, len(palabras), 30):
        ventana = palabras[i:i+60]
        n_en = sum(p in en for p in ventana)
        n_es = sum(p in es for p in ventana)
        if n_en >= 10 and n_en > 3*n_es:
            return True
    return False

def seleccionar_espanol(texto):
    resultado = _seleccionar_version(texto)
    if resultado[0] and contiene_ingles_residual(resultado[0]):
        return '', 'posible_ingles_residual_revisar', -1, -1
    return resultado
