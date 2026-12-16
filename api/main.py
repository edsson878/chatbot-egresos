"""API de egresos hospitalarios (Secretaría de Salud) - consulta sobre MongoDB."""
import json
import os
import threading
import time
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from pymongo import MongoClient

import catalogos as cat

MONGO_URI = os.getenv("MONGO_URI", "mongodb://mongo:27017")
BD = os.getenv("MONGO_BD", "egresos")
COLECCION = os.getenv("MONGO_COLECCION", "egresos")
ANIO_DEFAULT = int(os.getenv("ANIO_DEFAULT", "2024"))
MAX_MS = 60_000

col = MongoClient(MONGO_URI)[BD][COLECCION]
app = FastAPI(title="Egresos hospitalarios - Secretaría de Salud", version="1.0")


def filtro(anio, mes, entidad, municipio, sexo, grupo_edad, derhab, agrupacion, motivo, cie3):
    try:
        return cat.construir_filtro(anio, mes, entidad, municipio, sexo, grupo_edad, derhab, agrupacion, motivo, cie3)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# Caché en memoria: los datos de un año no cambian, así que una consulta repetida se responde al instante.
# Se vacía al reiniciar la API (hacerlo si se vuelve a cargar la base).
CACHE_MAX = 512
CACHE_TTL = 3600          # segundos
_cache = {}
_cache_lock = threading.Lock()


def con_cache(clave, calcular):
    k = json.dumps(clave, sort_keys=True, default=str)
    ahora = time.time()
    with _cache_lock:
        hit = _cache.get(k)
        if hit and ahora - hit[0] < CACHE_TTL:
            return hit[1]
    valor = calcular()
    with _cache_lock:
        if len(_cache) >= CACHE_MAX:
            _cache.pop(next(iter(_cache)))
        _cache[k] = (ahora, valor)
    return valor


def agrupar(f, campo_o_expr, orden=None, limite=None):
    etapas = [{"$match": f}, {"$group": {"_id": campo_o_expr, "n": {"$sum": 1}}}]
    etapas.append({"$sort": orden or {"_id": 1}})
    if limite:
        etapas.append({"$limit": limite})
    return con_cache(["agrupar", etapas], lambda: list(col.aggregate(etapas, maxTimeMS=MAX_MS)))


# Parámetros de filtro comunes (todos opcionales)
def F(anio: int = ANIO_DEFAULT, mes: Optional[int] = None, entidad: Optional[int] = None,
      municipio: Optional[int] = None, sexo: Optional[str] = None, grupo_edad: Optional[str] = None,
      derhab: Optional[str] = None, agrupacion: Optional[str] = None,
      motivo: Optional[str] = None, cie3: Optional[str] = None):
    return filtro(anio, mes, entidad, municipio, sexo, grupo_edad, derhab, agrupacion, motivo, cie3), \
           {k: v for k, v in dict(anio=anio, mes=mes, entidad=entidad, municipio=municipio, sexo=sexo,
                                  grupo_edad=grupo_edad, derhab=derhab, agrupacion=agrupacion,
                                  motivo=motivo, cie3=cie3).items() if v is not None}


NOTA = ("Egresos de personas residentes (entidad y municipio de residencia habitual). "
        f"Conteos menores a {cat.UMBRAL} se muestran como 'menos de {cat.UMBRAL}'. Fuente: DGIS, Secretaría de Salud.")


@app.get("/salud")
def salud():
    return {"ok": True, "documentos": col.estimated_document_count()}


# ---------- Catálogos para los menús del bot ----------
@app.get("/catalogos/entidades")
def c_entidades():
    return [{"codigo": k, "nombre": v} for k, v in cat.ENTIDADES.items()]


@app.get("/catalogos/municipios")
def c_municipios(entidad: int = Query(..., ge=1, le=32)):
    return sorted(cat.MUNICIPIOS_POR_ENTIDAD.get(entidad, []), key=lambda m: m["nombre"])


@app.get("/catalogos/derechohabiencia")
def c_derhab():
    return {"agrupaciones": cat.AGRUPACIONES,
            "instituciones": [{"codigo": k, **v} for k, v in cat.DERHAB.items()]}


@app.get("/catalogos/sexo")
def c_sexo():
    return [{"codigo": k, "nombre": v} for k, v in cat.SEXO.items() if k in ("1", "2")]


@app.get("/catalogos/grupos-edad")
def c_edad():
    return [g["grupo"] for g in cat.GRUPOS_EDAD]


@app.get("/catalogos/motivos")
def c_motivos():
    return [{"codigo": k, "nombre": v} for k, v in cat.MOTIVOS.items()]


# ---------- Preguntas de Prioridad 1 ----------
@app.get("/egresos/total")
def total(p=Depends(F)):
    f, usados = p
    n = con_cache(["total", f], lambda: col.count_documents(f, maxTimeMS=MAX_MS))
    return {"filtros": usados, "total": cat.conteo(n), "nota": NOTA}


@app.get("/egresos/por-mes")
def por_mes(p=Depends(F)):
    f, usados = p
    por = {x["_id"]: x["n"] for x in agrupar(f, "$mes")}
    meses = [{"mes": m, "total": cat.conteo(por.get(m, 0))} for m in range(1, 13)]
    return {"filtros": usados, "meses": meses, "nota": NOTA}


@app.get("/egresos/por-derechohabiencia")
def por_derhab(p=Depends(F), nivel: str = Query("agrupacion", pattern="^(agrupacion|institucion)$")):
    f, usados = p
    filas = agrupar(f, "$derhab")
    if nivel == "institucion":
        datos = [(cat.nombre_derhab(x["_id"]), x["n"]) for x in filas]
    else:   # se suma primero y se enmascara después
        suma = {}
        for x in filas:
            g = cat.agrupacion_derhab(x["_id"])
            suma[g] = suma.get(g, 0) + x["n"]
        datos = list(suma.items())
    datos.sort(key=lambda t: -t[1])
    total_n = sum(n for _, n in datos)
    return {"filtros": usados, "nivel": nivel,
            "categorias": [{"nombre": nombre, "total": cat.conteo(n)} for nombre, n in datos],
            "total": cat.conteo(total_n), "nota": NOTA}


@app.get("/egresos/por-sexo-edad")
def por_sexo_edad(p=Depends(F)):
    f, usados = p
    filas = agrupar(f, {"sexo": "$sexo", "grupo": cat.pipeline_grupo_edad()})
    tabla = {}
    for x in filas:
        g, s = x["_id"]["grupo"], x["_id"]["sexo"]
        tabla.setdefault(g, {})[s] = tabla.get(g, {}).get(s, 0) + x["n"]
    orden = [g["grupo"] for g in cat.GRUPOS_EDAD] + ["Sin edad"]
    sexos = [("1", "Hombre"), ("2", "Mujer")]
    resultado = []
    for g in orden:
        if g not in tabla:
            continue
        fila = {"grupo_edad": g}
        for cod, nombre in sexos:
            fila[nombre] = cat.conteo(tabla[g].get(cod, 0))
        otros = sum(n for s, n in tabla[g].items() if s not in ("1", "2"))
        fila["Otro o sin dato"] = cat.conteo(otros)
        resultado.append(fila)
    return {"filtros": usados, "filas": resultado, "nota": NOTA}


@app.get("/egresos/top-diagnosticos")
def top_diag(p=Depends(F), limite: int = Query(10, ge=1, le=10)):
    f, usados = p
    f = {**f, "cie3": f.get("cie3", {"$ne": None})}
    filas = agrupar(f, "$cie3", orden={"n": -1}, limite=limite)
    return {"filtros": usados,
            "diagnosticos": [{"codigo": x["_id"], "nombre": cat.nombre_diagnostico(x["_id"]),
                              "total": cat.conteo(x["n"])} for x in filas],
            "nota": NOTA}
