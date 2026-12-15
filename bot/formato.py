"""Texto de las respuestas del bot (HTML de Telegram). No depende de Telegram, así se puede probar sola."""
import html
import unicodedata

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
MESES_CORTO = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]

# clave: (título, ruta de la API)
PREGUNTAS = {
    "total": ("Total de egresos", "/egresos/total"),
    "mes": ("Egresos por mes", "/egresos/por-mes"),
    "derhab": ("Egresos por derechohabiencia", "/egresos/por-derechohabiencia"),
    "sexoedad": ("Egresos por sexo y edad", "/egresos/por-sexo-edad"),
    "diag": ("Principales diagnósticos", "/egresos/top-diagnosticos"),
}


def esc(t):
    return html.escape(str(t), quote=False)


def normalizar(t):
    """Minúsculas y sin acentos, para buscar municipios."""
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def descripcion_filtros(f, nombre_ent=None, nombre_mun=None):
    partes = []
    if f.get("municipio"):
        partes.append(f"{nombre_mun or 'municipio'}, {nombre_ent or ''}".strip(", "))
    elif f.get("entidad"):
        partes.append(nombre_ent or f"entidad {f['entidad']}")
    else:
        partes.append("todo el país")
    if f.get("mes"):
        partes.append(MESES[int(f["mes"]) - 1])
    if f.get("sexo"):
        partes.append({"1": "hombres", "2": "mujeres"}.get(f["sexo"], "sexo " + f["sexo"]))
    if f.get("grupo_edad"):
        partes.append(f"edad {f['grupo_edad']}")
    return esc(", ".join(partes))


def _pie(data):
    return f"\n\n<i>{esc(data.get('nota', ''))}</i>"


def _tabla(filas):
    """Tabla en texto monoespaciado: filas = lista de listas; primera columna a la izquierda, el resto a la derecha."""
    anchos = [max(len(str(f[i])) for f in filas) for i in range(len(filas[0]))]
    out = []
    for f in filas:
        celdas = [str(f[0]).ljust(anchos[0])] + [str(f[i]).rjust(anchos[i]) for i in range(1, len(f))]
        out.append("  ".join(celdas))
    return "<pre>" + esc("\n".join(out)) + "</pre>"


def formatear(clave, data, desc, anio):
    titulo = PREGUNTAS[clave][0]
    cab = f"<b>{esc(titulo)}</b>\n{desc} · {anio}\n\n"

    if clave == "total":
        return cab + f"Egresos: <b>{esc(data['total']['texto'])}</b>" + _pie(data)

    if clave == "mes":
        filas = [[MESES_CORTO[m["mes"] - 1], m["total"]["texto"]] for m in data["meses"]]
        return cab + _tabla(filas) + _pie(data)

    if clave == "derhab":
        total_n = data["total"]["n"]
        filas = []
        for c in data["categorias"]:
            n = c["total"]["n"]
            pct = f"{n / total_n * 100:.1f} %" if (n is not None and total_n) else ""
            filas.append([c["nombre"], c["total"]["texto"], pct])
        filas.append(["TOTAL", data["total"]["texto"], ""])
        nivel = "por institución" if data["nivel"] == "institucion" else "por agrupación"
        return cab + f"<i>{nivel}</i>\n" + _tabla(filas) + _pie(data)

    if clave == "sexoedad":
        if not data["filas"]:
            return cab + "No hay egresos con esos filtros." + _pie(data)
        filas = [["Edad", "Hombres", "Mujeres", "Otro/s.d."]]
        for f in data["filas"]:
            filas.append([f["grupo_edad"], f["Hombre"]["texto"], f["Mujer"]["texto"], f["Otro o sin dato"]["texto"]])
        return cab + _tabla(filas) + _pie(data)

    if clave == "diag":
        if not data["diagnosticos"]:
            return cab + "No hay egresos con esos filtros." + _pie(data)
        lineas = [f"{i}. {esc(d['nombre'].capitalize())} ({esc(d['codigo'])}): <b>{esc(d['total']['texto'])}</b>"
                  for i, d in enumerate(data["diagnosticos"], 1)]
        return cab + "\n".join(lineas) + _pie(data)

    return cab + "Sin formato para esta consulta."
