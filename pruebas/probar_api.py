"""Pruebas automáticas de la API de egresos (y, de rebote, del bot, que solo llama a la API).
Compara las respuestas contra (a) los conteos que verificaste directo en Mongo y (b) consultas
independientes a Mongo. Escribe un reporte en Markdown y CSV para compartirlo.
Requisitos: la API corriendo y (opcional) Mongo accesible."""
import csv
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

# --- Parámetros (copia y pega aquí) ---
API = "http://localhost:8000"
MONGO_URI = "mongodb://mongo:27017"
BD, COLECCION, ANIO = "egresos", "egresos", 2024
CARPETA_SALIDA = "."          # aquí se guardan resultados_pruebas_api.md y .csv
# --------------------------------------

# Verdades verificadas por ti con verificar carga.py (no dependen del código de la API)
TOTAL = 2_649_236
K_ENTIDAD = {0: 13460, 1: 34781, 2: 45989, 3: 32511, 4: 24428, 5: 35026, 6: 15288, 7: 153675, 8: 70630,
             9: 143260, 10: 59275, 11: 162273, 12: 70839, 13: 61159, 14: 155462, 15: 267260, 16: 111705,
             17: 42863, 18: 29559, 19: 49232, 20: 84939, 21: 131027, 22: 74057, 23: 32841, 24: 59060,
             25: 61769, 26: 82668, 27: 137059, 28: 59365, 29: 45672, 30: 159180, 31: 52079, 32: 39429,
             88: 26327, 99: 25089}
K_MES = {1: 214802, 2: 205949, 3: 208605, 4: 219060, 5: 228754, 6: 216376,
         7: 230030, 8: 233922, 9: 227434, 10: 241796, 11: 217327, 12: 205181}
K_DERHAB = {"0": 529807, "1": 1063592, "10": 452618, "11": 27789, "14": 268048, "2": 39572, "3": 10015,
            "4": 179, "5": 629, "6": 292, "8": 42604, "99": 187201, "G": 26890}
K_INST = {"NO ESPECIFICADO": 529807, "NINGUNA": 1063592, "IMSS": 39572, "ISSSTE": 10015, "PEMEX": 179,
          "SEDENA": 629, "SEMAR": 292, "OTRO": 42604, "IMSS BIENESTAR (OPORT)": 452618, "ISSFAM": 27789,
          "OPD IMSS BIENESTAR (SP)": 268048, "GRATUIDAD": 26890, "SE IGNORA": 187201}
K_AGRUP = {"DERECHOHABIENTE": 39572 + 10015 + 179 + 629 + 292 + 42604 + 27789,
           "IMSS BIENESTAR (OPORT)": 452618 + 268048 + 26890,
           "NINGUNA": 1063592, "NO ESPECIFICADO": 529807 + 187201}
K_SEXO = {"1": 913909, "2": 1734178}
K_SEXO_OTRO = 1108 + 41
K_MOTEGRE5 = 68194
K_TOP = [("O80", 301868), ("N18", 139492), ("O82", 113394), ("Z49", 60919), ("C50", 51640),
         ("K80", 44554), ("E11", 44157), ("J18", 37449), ("O06", 36763), ("A97", 34818)]
COD_INST = {"0": "NO ESPECIFICADO", "1": "NINGUNA", "2": "IMSS", "3": "ISSSTE", "4": "PEMEX", "5": "SEDENA",
            "6": "SEMAR", "8": "OTRO", "10": "IMSS BIENESTAR (OPORT)", "11": "ISSFAM",
            "14": "OPD IMSS BIENESTAR (SP)", "G": "GRATUIDAD", "99": "SE IGNORA"}

resultados = []
respuestas = []        # todas las respuestas JSON, para revisar la regla de "menos de 5"
col = None


def api(ruta, **params):
    """Devuelve (status, json, segundos)."""
    q = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    url = f"{API}{ruta}" + (f"?{q}" if q else "")
    t = time.time()
    try:
        with urllib.request.urlopen(url, timeout=180) as r:
            st, cuerpo = r.status, r.read()
    except urllib.error.HTTPError as e:
        st, cuerpo = e.code, e.read()
    js = json.loads(cuerpo.decode("utf-8")) if cuerpo else None
    seg = time.time() - t
    if st == 200:
        respuestas.append(js)
    return st, js, seg


def registrar(id_, desc, consulta, esperado, obtenido, ok, seg=0.0, nota=""):
    resultados.append({"id": id_, "descripcion": desc, "consulta": consulta, "esperado": esperado,
                       "obtenido": obtenido, "ok": "OK" if ok else "FALLA", "seg": f"{seg:.1f}", "nota": nota})
    print(f"[{'OK' if ok else 'FALLA':5}] {id_} {desc}")


def n_total(js):
    return js["total"]["n"]


def caso_total(id_, desc, esperado, **p):
    st, js, seg = api("/egresos/total", anio=ANIO, **p)
    obtenido = n_total(js) if st == 200 else f"HTTP {st}"
    registrar(id_, desc, f"/egresos/total {p}", f"{esperado:,}" if isinstance(esperado, int) else esperado,
              f"{obtenido:,}" if isinstance(obtenido, int) else obtenido, obtenido == esperado, seg)
    return obtenido


def mongo_n(filtro):
    return col.count_documents({"anio": ANIO, **filtro}) if col is not None else None


def caso_total_mongo(id_, desc, filtro_mongo, **p):
    st, js, seg = api("/egresos/total", anio=ANIO, **p)
    obtenido = n_total(js) if st == 200 else f"HTTP {st}"
    esperado = mongo_n(filtro_mongo)
    if esperado is None:
        registrar(id_, desc, f"/egresos/total {p}", "(sin Mongo)", str(obtenido), True, seg, "Solo informativo: Mongo no disponible")
        return
    if 0 < esperado < 5:
        esperado_txt, ok = "menos de 5", js["total"]["n"] is None and st == 200
    else:
        esperado_txt, ok = f"{esperado:,}", obtenido == esperado
    registrar(id_, desc, f"/egresos/total {p}", esperado_txt,
              js["total"]["texto"] if st == 200 else f"HTTP {st}", ok, seg)


def correr():
    # ---------- Totales con valores conocidos ----------
    caso_total("T01", "Total nacional", TOTAL)
    caso_total("T02", "Total Morelos (entidad 17)", K_ENTIDAD[17], entidad=17)
    caso_total("T03", "Total Zacatecas (entidad 32)", K_ENTIDAD[32], entidad=32)
    caso_total("T04", "Total hombres", K_SEXO["1"], sexo="1")
    caso_total("T05", "Total mujeres", K_SEXO["2"], sexo="2")
    caso_total("T06", "Motivo de egreso 5 (defunción)", K_MOTEGRE5, motivo="5")
    caso_total("T07", "Derechohabiencia código G (gratuidad)", K_DERHAB["G"], derhab="G")
    caso_total("T08", "Diagnóstico O80", 301868, cie3="O80")
    caso_total("T09", "Agrupación IMSS BIENESTAR", K_AGRUP["IMSS BIENESTAR (OPORT)"], agrupacion="IMSS BIENESTAR (OPORT)")
    caso_total("T10", "Mes 1 (enero)", K_MES[1], mes=1)
    caso_total("T11", "Mes 12 (diciembre)", K_MES[12], mes=12)

    # Todas las entidades contra lo verificado
    malos = []
    for e, esperado in K_ENTIDAD.items():
        if 1 <= e <= 32:
            st, js, _ = api("/egresos/total", anio=ANIO, entidad=e)
            if st != 200 or n_total(js) != esperado:
                malos.append(e)
    registrar("T12", "Las 32 entidades contra el conteo verificado", "/egresos/total?entidad=1..32",
              "32 de 32 coinciden", f"{32 - len(malos)} de 32 coinciden", not malos,
              nota=("Fallan: " + ", ".join(map(str, malos))) if malos else "")

    # ---------- Por mes ----------
    st, js, seg = api("/egresos/por-mes", anio=ANIO)
    obt = {m["mes"]: m["total"]["n"] for m in js["meses"]} if st == 200 else {}
    registrar("T13", "Por mes, nacional (12 meses)", "/egresos/por-mes", "12 meses = verificados",
              "iguales" if obt == K_MES else "difieren: " + str({k: obt.get(k) for k in K_MES if obt.get(k) != K_MES[k]}),
              obt == K_MES, seg)

    # ---------- Por derechohabiencia ----------
    st, js, seg = api("/egresos/por-derechohabiencia", anio=ANIO, nivel="institucion")
    obt = {c["nombre"]: c["total"]["n"] for c in js["categorias"]} if st == 200 else {}
    registrar("T14", "Derechohabiencia por institución, nacional", "/egresos/por-derechohabiencia?nivel=institucion",
              "13 instituciones = verificadas", "iguales" if obt == K_INST else str(obt), obt == K_INST, seg)
    st, js, seg = api("/egresos/por-derechohabiencia", anio=ANIO, nivel="agrupacion")
    obt = {c["nombre"]: c["total"]["n"] for c in js["categorias"]} if st == 200 else {}
    registrar("T15", "Derechohabiencia por agrupación, nacional", "/egresos/por-derechohabiencia?nivel=agrupacion",
              str(K_AGRUP), "iguales" if obt == K_AGRUP else str(obt), obt == K_AGRUP, seg)

    # ---------- Sexo y edad ----------
    st, js, seg = api("/egresos/por-sexo-edad", anio=ANIO)
    if st == 200:
        s_h = sum(f["Hombre"]["n"] or 0 for f in js["filas"])
        s_m = sum(f["Mujer"]["n"] or 0 for f in js["filas"])
        s_o = sum(f["Otro o sin dato"]["n"] or 0 for f in js["filas"])
        grupos = [f["grupo_edad"] for f in js["filas"]]
        ok = (s_h, s_m, s_o) == (K_SEXO["1"], K_SEXO["2"], K_SEXO_OTRO)
        registrar("T16", "Sexo y edad nacional: sumas por sexo", "/egresos/por-sexo-edad",
                  f"H={K_SEXO['1']:,} M={K_SEXO['2']:,} otro={K_SEXO_OTRO:,}",
                  f"H={s_h:,} M={s_m:,} otro={s_o:,}", ok, seg, "Grupos: " + ", ".join(grupos))
    else:
        registrar("T16", "Sexo y edad nacional", "/egresos/por-sexo-edad", "200", f"HTTP {st}", False, seg)

    # ---------- Diagnósticos ----------
    st, js, seg = api("/egresos/top-diagnosticos", anio=ANIO)
    obt = [(d["codigo"], d["total"]["n"]) for d in js["diagnosticos"]] if st == 200 else []
    nombres = [f"{d['codigo']}={d['nombre']}" for d in js["diagnosticos"]] if st == 200 else []
    registrar("T17", "Top 10 diagnósticos nacional (códigos y conteos)", "/egresos/top-diagnosticos",
              str(K_TOP), str(obt), obt == K_TOP, seg)
    sin_nombre = [d["codigo"] for d in js["diagnosticos"] if d["nombre"] == "Sin descripción"] if st == 200 else []
    registrar("T18", "Todos los diagnósticos del top tienen nombre", "/egresos/top-diagnosticos",
              "ninguno 'Sin descripción'", f"sin nombre: {sin_nombre}" if sin_nombre else "todos con nombre",
              not sin_nombre, nota="; ".join(nombres))

    # ---------- Consultas cruzadas contra Mongo ----------
    caso_total_mongo("T20", "Morelos + mujeres + marzo", {"entidad": 17, "sexo": "2", "mes": 3}, entidad=17, sexo="2", mes=3)
    caso_total_mongo("T21", "Grupo de edad 65 y más", {"edad_anios": {"$gte": 65, "$lt": 121}}, grupo_edad="65 y más")
    caso_total_mongo("T22", "Grupo de edad 0-4", {"edad_anios": {"$gte": 0, "$lt": 5}}, grupo_edad="0-4")
    caso_total_mongo("T23", "Municipio Cuernavaca (17007)", {"mun_clave": 17007}, municipio=17007)
    caso_total_mongo("T24", "Entidad 17 + municipio 17007", {"mun_clave": 17007}, entidad=17, municipio=17007)
    caso_total_mongo("T25", "Hombres 25-44 en Jalisco, derech. agrupación NINGUNA",
                     {"entidad": 14, "sexo": "1", "edad_anios": {"$gte": 25, "$lt": 45}, "derhab": "1"},
                     entidad=14, sexo="1", grupo_edad="25-44", agrupacion="NINGUNA")
    caso_total_mongo("T26", "Diagnóstico E11 + entidad 24 + mes 6", {"cie3": "E11", "entidad": 24, "mes": 6},
                     cie3="E11", entidad=24, mes=6)

    # Invariante: por-mes de una entidad suma el total de esa entidad
    st, js, seg = api("/egresos/por-mes", anio=ANIO, entidad=17)
    if st == 200:
        vals = [m["total"]["n"] for m in js["meses"]]
        ok = None not in vals and sum(vals) == K_ENTIDAD[17]
        registrar("T27", "Por mes en Morelos suma el total de Morelos", "/egresos/por-mes?entidad=17",
                  f"{K_ENTIDAD[17]:,}", f"{sum(v or 0 for v in vals):,}" + (" (hay meses enmascarados)" if None in vals else ""), ok, seg)

    # ---------- Validaciones (deben responder 400 con mensaje) ----------
    for id_, desc, p in [("T30", "mes=13", dict(mes=13)), ("T31", "entidad=40", dict(entidad=40)),
                         ("T32", "municipio de otra entidad", dict(entidad=17, municipio=24028)),
                         ("T33", "derhab inválido", dict(derhab="X")), ("T34", "cie3 mal formado", dict(cie3="E1")),
                         ("T35", "grupo_edad inválido", dict(grupo_edad="99")),
                         ("T36", "derhab y agrupacion juntos", dict(derhab="G", agrupacion="NINGUNA")),
                         ("T37", "sexo inválido", dict(sexo="Z"))]:
        st, js, seg = api("/egresos/total", anio=ANIO, **p)
        registrar(id_, f"Rechaza {desc}", f"/egresos/total {p}", "HTTP 400 con mensaje",
                  f"HTTP {st}: {js.get('detail') if isinstance(js, dict) else ''}", st == 400, seg)

    # ---------- Catálogos de los menús del bot ----------
    st, js, _ = api("/catalogos/entidades");   registrar("T40", "Catálogo de entidades", "/catalogos/entidades", "32", str(len(js)), st == 200 and len(js) == 32)
    st, js, _ = api("/catalogos/municipios", entidad=17)
    nombres = [m["nombre"] for m in js] if st == 200 else []
    registrar("T41", "Municipios de Morelos incluyen Cuernavaca", "/catalogos/municipios?entidad=17", "incluye Cuernavaca",
              f"{len(nombres)} municipios", "Cuernavaca" in nombres)
    st, js, _ = api("/catalogos/derechohabiencia")
    registrar("T42", "Catálogo de derechohabiencia", "/catalogos/derechohabiencia", "4 agrupaciones y 14 códigos",
              f"{len(js['agrupaciones'])} agrupaciones, {len(js['instituciones'])} códigos", st == 200 and len(js["agrupaciones"]) == 4 and len(js["instituciones"]) == 14)
    st, js, _ = api("/catalogos/grupos-edad");  registrar("T43", "Grupos de edad", "/catalogos/grupos-edad", "6", str(len(js)), st == 200 and len(js) == 6)

    # ---------- Regla de "menos de 5" ----------
    enmascaradas = []
    for e in range(1, 33):
        st, js, _ = api("/egresos/por-derechohabiencia", anio=ANIO, entidad=e, nivel="institucion")
        if st == 200:
            for c in js["categorias"]:
                if c["total"]["n"] is None:
                    enmascaradas.append((e, c["nombre"]))
    detalle = "; ".join(f"entidad {e}: {n}" for e, n in enmascaradas[:6])
    verificadas = []
    if col is not None:
        inv = {v: k for k, v in COD_INST.items()}
        for e, nombre in enmascaradas[:6]:
            real = mongo_n({"entidad": e, "derhab": inv.get(nombre)})
            verificadas.append(real is not None and 0 < real < 5)
    registrar("T50", "Hay filas con 'menos de 5' en derechohabiencia por institución y entidad",
              "/egresos/por-derechohabiencia?nivel=institucion&entidad=1..32", "al menos una fila enmascarada",
              f"{len(enmascaradas)} filas enmascaradas", len(enmascaradas) > 0,
              nota=detalle + (" | verificadas en Mongo (1-4): " + str(all(verificadas)) if verificadas else ""))
    if verificadas:
        registrar("T51", "Las filas enmascaradas realmente tenían 1 a 4 egresos", "Mongo", "todas 1-4", str(verificadas), all(verificadas))

    def hay_chico(x):
        if isinstance(x, dict):
            if isinstance(x.get("n"), int) and 1 <= x["n"] <= 4:
                return True
            return any(hay_chico(v) for v in x.values())
        if isinstance(x, list):
            return any(hay_chico(v) for v in x)
        return False
    filtrables = sum(1 for r in respuestas if hay_chico(r))
    registrar("T52", "Ninguna respuesta de la prueba mostró un conteo de 1 a 4", f"{len(respuestas)} respuestas revisadas",
              "0 respuestas con conteo 1-4", str(filtrables), filtrables == 0)


def escribir(inicio):
    ok = sum(1 for r in resultados if r["ok"] == "OK")
    with open(f"{CARPETA_SALIDA}/resultados_pruebas_api.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(resultados[0].keys()))
        w.writeheader()
        w.writerows(resultados)
    lineas = [f"# Resultados de pruebas de la API ({inicio:%Y-%m-%d %H:%M})", "",
              f"**Resumen: {ok} de {len(resultados)} pruebas OK.** API: {API} · Año: {ANIO} · "
              f"Mongo para verificación cruzada: {'sí' if col is not None else 'no'}", "",
              "| ID | Prueba | Esperado | Obtenido | Resultado | s | Nota |", "|---|---|---|---|---|---|---|"]
    for r in resultados:
        lineas.append("| " + " | ".join(str(r[k]).replace("|", "/") for k in
                      ["id", "descripcion", "esperado", "obtenido", "ok", "seg", "nota"]) + " |")
    with open(f"{CARPETA_SALIDA}/resultados_pruebas_api.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")
    print(f"\nRESUMEN: {ok} de {len(resultados)} pruebas OK. Reportes: resultados_pruebas_api.md y .csv")


def main():
    global col
    inicio = datetime.now()
    try:
        from pymongo import MongoClient
        c = MongoClient(MONGO_URI, serverSelectionTimeoutMS=4000)
        c.admin.command("ping")
        col = c[BD][COLECCION]
    except Exception as e:
        print(f"Aviso: sin Mongo ({type(e).__name__}); se omiten las verificaciones cruzadas.")
    correr()
    escribir(inicio)


if __name__ == "__main__":
    main()
