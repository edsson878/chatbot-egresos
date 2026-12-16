"""Bot de Telegram para consultar egresos hospitalarios (Secretaría de Salud).
Habla solo con la API; no toca MongoDB. Usa long polling (no necesita servidor público)."""
import logging
import os

import httpx
from telegram import InlineKeyboardButton, InlineKeyboardMarkup as Markup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

import formato as fmt

TOKEN = os.environ["TELEGRAM_TOKEN"]
API_URL = os.getenv("API_URL", "http://api:8000").rstrip("/")
ANIO = int(os.getenv("ANIO_DEFAULT", "2024"))
POR_PAGINA = 8

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)   # sus mensajes INFO imprimen el token del bot
log = logging.getLogger("bot")


def Btn(texto, data):
    """Botón con callback_data (el 2.º parámetro posicional de InlineKeyboardButton es url, no callback_data)."""
    return InlineKeyboardButton(texto, callback_data=data)


class ErrorConsulta(Exception):
    pass


# ---------------- API ----------------
async def api_get(ruta, params=None):
    try:
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.get(API_URL + ruta, params=params)
    except httpx.HTTPError:
        raise ErrorConsulta("No pude conectarme con la API. Intente de nuevo en un momento.")
    if r.status_code == 400:
        raise ErrorConsulta("Filtro no válido: " + str(r.json().get("detail")))
    if r.status_code != 200:
        raise ErrorConsulta("La consulta falló. Intente de nuevo.")
    return r.json()


_cache = {}


async def catalogo(clave, ruta, params=None):
    k = (clave, str(params))
    if k not in _cache:
        _cache[k] = await api_get(ruta, params)
    return _cache[k]


# ---------------- Estado del usuario ----------------
def estado(ctx):
    ud = ctx.user_data
    ud.setdefault("q", "total")
    ud.setdefault("f", {})
    ud.setdefault("nivel", "agrupacion")
    return ud


def descripcion(ud):
    return fmt.descripcion_filtros(ud["f"], ud.get("nombre_ent"), ud.get("nombre_mun"))


# ---------------- Mostrar mensajes ----------------
async def mostrar(update, texto, filas):
    markup = Markup(filas)
    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(texto, reply_markup=markup, parse_mode=ParseMode.HTML)
        except BadRequest as e:
            if "not modified" not in str(e).lower():
                raise
    else:
        await update.effective_message.reply_text(texto, reply_markup=markup, parse_mode=ParseMode.HTML)


async def menu_principal(update, ctx):
    filas = [[Btn(t, f"q:{k}")] for k, (t, _) in fmt.PREGUNTAS.items()]
    await mostrar(update, "<b>¿Qué desea consultar?</b>\nEgresos hospitalarios de la Secretaría de Salud, "
                          f"año {ANIO}.", filas)


async def panel(update, ctx):
    ud = estado(ctx)
    q = ud["q"]
    filas = []
    fila1 = [Btn("Entidad", "m:ent")]
    if ud["f"].get("entidad"):
        fila1.append(Btn("Municipio", "m:mun"))
    filas.append(fila1)
    fila2 = []
    if q != "mes":
        fila2.append(Btn("Mes", "m:mes"))
    if q != "sexoedad":
        fila2 += [Btn("Sexo", "m:sexo"), Btn("Edad", "m:edad")]
    if fila2:
        filas.append(fila2)
    filas.append([Btn("Consultar", "go")])
    filas.append([Btn("Limpiar filtros", "clr"), Btn("Otra pregunta", "menu")])
    texto = (f"<b>{fmt.esc(fmt.PREGUNTAS[q][0])}</b> · {ANIO}\n"
             f"Filtros: {descripcion(ud)}\n\nElija los filtros (opcional) y pulse <b>Consultar</b>.")
    await mostrar(update, texto, filas)


async def submenu_entidad(update, ctx, pagina):
    ents = await catalogo("ent", "/catalogos/entidades")
    ini = pagina * POR_PAGINA
    trozo = ents[ini:ini + POR_PAGINA]
    filas = [[Btn(e["nombre"], f"s:ent:{e['codigo']}") for e in trozo[i:i + 2]] for i in range(0, len(trozo), 2)]
    nav = []
    if pagina > 0:
        nav.append(Btn("Anterior", f"e:{pagina - 1}"))
    if ini + POR_PAGINA < len(ents):
        nav.append(Btn("Siguiente", f"e:{pagina + 1}"))
    if nav:
        filas.append(nav)
    filas.append([Btn("Todo el país", "s:ent:-"), Btn("Volver", "panel")])
    await mostrar(update, "<b>Elija la entidad de residencia</b>", filas)


async def submenu_simple(update, ctx, campo):
    if campo == "mes":
        filas = [[Btn(fmt.MESES_CORTO[i], f"s:mes:{i + 1}") for i in range(r, r + 4)] for r in range(0, 12, 4)]
        titulo = "Elija el mes"
    elif campo == "sexo":
        filas = [[Btn("Hombres", "s:sexo:1"), Btn("Mujeres", "s:sexo:2")]]
        titulo = "Elija el sexo"
    else:
        grupos = await catalogo("edad", "/catalogos/grupos-edad")
        filas = [[Btn(g, f"s:edad:{i}") for i, g in enumerate(grupos[r:r + 3], r)] for r in range(0, len(grupos), 3)]
        titulo = "Elija el grupo de edad (años)"
    filas.append([Btn("Todos", f"s:{campo}:-"), Btn("Volver", "panel")])
    await mostrar(update, f"<b>{titulo}</b>", filas)


# ---------------- Consulta ----------------
async def consultar(update, ctx):
    ud = estado(ctx)
    q = ud["q"]
    if update.callback_query:
        await update.callback_query.edit_message_text("Consultando...")
    params = {"anio": ANIO, **ud["f"]}
    if q == "derhab":
        params["nivel"] = ud["nivel"]
    try:
        data = await api_get(fmt.PREGUNTAS[q][1], params)
        texto = fmt.formatear(q, data, descripcion(ud), ANIO)
    except ErrorConsulta as e:
        texto = f"Aviso: {fmt.esc(e)}"
    filas = []
    if q == "derhab":
        otro = "institucion" if ud["nivel"] == "agrupacion" else "agrupacion"
        filas.append([Btn("Ver por institución" if otro == "institucion" else "Ver por agrupación", f"nivel:{otro}")])
    filas.append([Btn("Cambiar filtros", "panel"), Btn("Otra pregunta", "menu")])
    await mostrar(update, texto, filas)


# ---------------- Handlers ----------------
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    estado(ctx)
    await update.message.reply_text(
        f"Hola, está consultando los egresos hospitalarios de la Secretaría de Salud (año {ANIO}).")
    await menu_principal(update, ctx)


async def cmd_menu(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    estado(ctx)
    await menu_principal(update, ctx)


async def cmd_ayuda(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Use /menu para elegir una pregunta, ajustar los filtros (entidad, municipio, mes, sexo, edad) y consultar.\n"
        "Los datos corresponden a egresos de personas residentes en cada entidad o municipio. "
        "Los conteos de 1 a 4 se muestran como «menos de 5».\n"
        "Fuente: DGIS, Secretaría de Salud.")


async def on_boton(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    ud = estado(ctx)
    d = q.data
    try:
        if d == "menu":
            ud["esperando"] = None
            await menu_principal(update, ctx)
        elif d.startswith("q:"):
            ud["q"] = d[2:]
            await panel(update, ctx)
        elif d == "panel":
            ud["esperando"] = None
            await panel(update, ctx)
        elif d == "clr":
            ud["f"] = {}
            ud.pop("nombre_ent", None)
            ud.pop("nombre_mun", None)
            await panel(update, ctx)
        elif d == "go":
            await consultar(update, ctx)
        elif d.startswith("nivel:"):
            ud["nivel"] = d[6:]
            await consultar(update, ctx)
        elif d == "m:ent":
            await submenu_entidad(update, ctx, 0)
        elif d.startswith("e:"):
            await submenu_entidad(update, ctx, int(d[2:]))
        elif d == "m:mun":
            ud["esperando"] = "mun"
            await mostrar(update, "Escriba parte del nombre del municipio (por ejemplo: <i>cuerna</i>).",
                          [[Btn("Volver", "panel")]])
        elif d.startswith("m:"):
            await submenu_simple(update, ctx, d[2:])
        elif d.startswith("s:"):
            _, campo, valor = d.split(":", 2)
            await aplicar(ud, campo, valor)
            await panel(update, ctx)
        elif d.startswith("mun:"):
            clave = int(d[4:])
            ud["f"]["municipio"] = clave
            ud["nombre_mun"] = ud.get("mun_opciones", {}).get(clave, f"municipio {clave}")
            ud["esperando"] = None
            await panel(update, ctx)
    except ErrorConsulta as e:
        await mostrar(update, f"Aviso: {fmt.esc(e)}", [[Btn("Menú", "menu")]])


async def aplicar(ud, campo, valor):
    f = ud["f"]
    if campo == "ent":
        f.pop("municipio", None)
        ud.pop("nombre_mun", None)
        if valor == "-":
            f.pop("entidad", None)
            ud.pop("nombre_ent", None)
        else:
            f["entidad"] = int(valor)
            ents = await catalogo("ent", "/catalogos/entidades")
            ud["nombre_ent"] = next((e["nombre"] for e in ents if e["codigo"] == int(valor)), valor)
    elif campo == "mes":
        f.pop("mes", None) if valor == "-" else f.__setitem__("mes", int(valor))
    elif campo == "sexo":
        f.pop("sexo", None) if valor == "-" else f.__setitem__("sexo", valor)
    elif campo == "edad":
        if valor == "-":
            f.pop("grupo_edad", None)
        else:
            grupos = await catalogo("edad", "/catalogos/grupos-edad")
            f["grupo_edad"] = grupos[int(valor)]


async def on_texto(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ud = estado(ctx)
    if ud.get("esperando") == "mun" and ud["f"].get("entidad"):
        try:
            lista = await catalogo("mun", "/catalogos/municipios", {"entidad": ud["f"]["entidad"]})
        except ErrorConsulta as e:
            await update.message.reply_text(f"Aviso: {e}")
            return
        buscado = fmt.normalizar(update.message.text.strip())
        hallados = [m for m in lista if buscado in fmt.normalizar(m["nombre"])][:8]
        if not hallados:
            await update.message.reply_text("No encontré ese municipio. Pruebe con otra parte del nombre.")
            return
        ud["mun_opciones"] = {m["clave"]: m["nombre"] for m in hallados}
        filas = [[Btn(m["nombre"], f"mun:{m['clave']}")] for m in hallados] + [[Btn("Volver", "panel")]]
        await update.message.reply_text("¿Cuál de estos municipios?", reply_markup=Markup(filas))
    else:
        await update.message.reply_text("Use /menu para consultar.")


async def on_error(update, ctx: ContextTypes.DEFAULT_TYPE):
    log.exception("Error no controlado", exc_info=ctx.error)


def main():
    app = (Application.builder().token(TOKEN)
           .connect_timeout(30).read_timeout(30).write_timeout(30).pool_timeout(30)
           .get_updates_connect_timeout(30).get_updates_read_timeout(30)
           .get_updates_write_timeout(30).get_updates_pool_timeout(30)
           .build())
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CommandHandler("ayuda", cmd_ayuda))
    app.add_handler(CallbackQueryHandler(on_boton))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_texto))
    app.add_error_handler(on_error)
    log.info("Bot iniciado. API: %s", API_URL)
    app.run_polling()


if __name__ == "__main__":
    main()
