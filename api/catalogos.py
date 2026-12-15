"""Tablas de traducción (código -> nombre), validación de filtros y regla de privacidad.
No depende de FastAPI ni de Mongo, así se puede probar sola."""
import csv
import os
import re

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lookups")
UMBRAL = 5   # conteos de 1 a 4 se muestran como "menos de 5"


def _leer(archivo):
    with open(os.path.join(DIR, archivo), encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


# --- Tablas ---
ENTIDADES_TODAS = {int(r["codigo"]): r["nombre"] for r in _leer("entidades.csv")}
ENTIDADES = {k: v for k, v in ENTIDADES_TODAS.items() if 1 <= k <= 32}   # las que se ofrecen en menús

MUNICIPIOS = {}                      # clave de 5 dígitos -> nombre
MUNICIPIOS_POR_ENTIDAD = {}          # entidad -> [{clave, nombre}]
for _r in _leer("municipios.csv"):
    _clave = int(_r["entidad"]) * 1000 + int(_r["munic"])
    MUNICIPIOS[_clave] = _r["nombre"]
    MUNICIPIOS_POR_ENTIDAD.setdefault(int(_r["entidad"]), []).append({"clave": _clave, "nombre": _r["nombre"]})

DERHAB = {r["codigo"].upper(): {"institucion": r["institucion"], "agrupacion": r["nueva_agrupacion"]}
          for r in _leer("derechohabiencia_2024.csv")}
AGRUPACIONES = sorted({v["agrupacion"] for v in DERHAB.values()})
SEXO = {r["codigo"]: r["nombre"] for r in _leer("sexo.csv")}
MOTIVOS = {r["codigo"]: r["nombre"] for r in _leer("motivo_egreso.csv")}
GRUPOS_EDAD = [{"grupo": r["grupo"], "min": int(r["edad_min"]), "max": int(r["edad_max"])} for r in _leer("grupos_edad.csv")]
CIE10 = {r["clave"]: r["nombre"] for r in _leer("cie10.csv")}


# --- Nombres ---
def nombre_entidad(codigo):
    return ENTIDADES_TODAS.get(int(codigo), f"Entidad código {codigo}") if codigo is not None else "Sin dato"

def nombre_derhab(codigo):
    return DERHAB.get(str(codigo).upper(), {}).get("institucion", f"Código {codigo}")

def agrupacion_derhab(codigo):
    return DERHAB.get(str(codigo).upper(), {}).get("agrupacion", "NO ESPECIFICADO")

def nombre_diagnostico(cie3):
    return CIE10.get(str(cie3).upper(), "Sin descripción")


# --- Privacidad ---
def enmascarar(n):
    """Devuelve None si el conteo está entre 1 y UMBRAL-1."""
    return None if n is not None and 0 < n < UMBRAL else n

def texto_conteo(n):
    return f"menos de {UMBRAL}" if n is None else f"{n:,}"

def conteo(n):
    """Estructura estándar de un conteo para la respuesta."""
    m = enmascarar(n)
    return {"n": m, "texto": texto_conteo(m)}


# --- Filtros ---
def construir_filtro(anio, mes=None, entidad=None, municipio=None, sexo=None, grupo_edad=None,
                     derhab=None, agrupacion=None, motivo=None, cie3=None):
    """Valida los filtros y arma el $match de Mongo. Lanza ValueError con un mensaje claro."""
    f = {"anio": anio}
    if mes is not None:
        if not 1 <= mes <= 12:
            raise ValueError("mes debe estar entre 1 y 12")
        f["mes"] = mes
    if entidad is not None:
        if entidad not in ENTIDADES:
            raise ValueError("entidad debe estar entre 1 y 32")
        f["entidad"] = entidad
    if municipio is not None:
        if municipio not in MUNICIPIOS:
            raise ValueError("municipio no existe (use la clave de 5 dígitos: entidad*1000 + municipio)")
        if entidad is not None and municipio // 1000 != entidad:
            raise ValueError("el municipio no pertenece a la entidad indicada")
        f["mun_clave"] = municipio
    if sexo is not None:
        if sexo not in SEXO:
            raise ValueError(f"sexo debe ser uno de: {', '.join(SEXO)}")
        f["sexo"] = sexo
    if grupo_edad is not None:
        g = next((x for x in GRUPOS_EDAD if x["grupo"] == grupo_edad), None)
        if g is None:
            raise ValueError(f"grupo_edad debe ser uno de: {', '.join(x['grupo'] for x in GRUPOS_EDAD)}")
        f["edad_anios"] = {"$gte": g["min"], "$lt": g["max"] + 1}
    if derhab is not None and agrupacion is not None:
        raise ValueError("use derhab o agrupacion, no ambos")
    if derhab is not None:
        if derhab.upper() not in DERHAB:
            raise ValueError(f"derhab debe ser uno de: {', '.join(DERHAB)}")
        f["derhab"] = derhab.upper()
    if agrupacion is not None:
        codigos = [c for c, v in DERHAB.items() if v["agrupacion"] == agrupacion]
        if not codigos:
            raise ValueError(f"agrupacion debe ser una de: {', '.join(AGRUPACIONES)}")
        f["derhab"] = {"$in": codigos}
    if motivo is not None:
        if motivo not in MOTIVOS:
            raise ValueError(f"motivo debe ser uno de: {', '.join(MOTIVOS)}")
        f["motegre"] = motivo
    if cie3 is not None:
        if not re.fullmatch(r"[A-Za-z][0-9]{2}", cie3):
            raise ValueError("cie3 debe tener el formato letra + 2 dígitos (p. ej. E11)")
        f["cie3"] = cie3.upper()
    return f


def pipeline_grupo_edad():
    """Expresión de Mongo que asigna el grupo de edad (o 'Sin edad')."""
    ramas = [{"case": {"$and": [{"$gte": ["$edad_anios", g["min"]]}, {"$lt": ["$edad_anios", g["max"] + 1]}]},
              "then": g["grupo"]} for g in GRUPOS_EDAD]
    return {"$switch": {"branches": ramas, "default": "Sin edad"}}
