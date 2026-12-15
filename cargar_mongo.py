"""
Carga Egresos Secretaría (un año) a MongoDB.
- Lee el CSV por partes (no cabe todo en memoria cómodamente).
- Quita filas basura (encabezados repetidos dentro del archivo).
- Guarda solo los campos que usa el bot, con los códigos originales.
  Los nombres (institución, entidad, municipio...) se traducen después, en la API.
Se puede volver a correr: borra primero lo que ya hay de ese año.
"""
import os

import numpy as np
import pandas as pd

# --- Rutas y parámetros (copia y pega aquí) ---
RUTA_CSV = os.getenv("RUTA_CSV", "/workspaces/Cinvestav/01 Bases de datos/04 Egresos secretaria original/Egresos_SECRETARIA_original_2024.csv")
ANIO = int(os.getenv("ANIO", "2024"))
ENCODING = "latin-1"          # prueba "utf-8" si falla
MONGO_URI = os.getenv("MONGO_URI", "mongodb://mongo:27017")   # el nombre "mongo" funciona si este contenedor está en la red cinvestav-net
BD = "egresos"
COLECCION = "egresos"
TAM_PARTE = 200_000
# ----------------------------------------------

COLUMNAS = ["CLUES", "DIAS_ESTA", "CVEEDAD", "EDAD", "SEXO", "DERHAB", "ENTIDAD",
            "MUNIC", "MOTEGRE", "DIAG_INI", "AFECPRIN", "CAUSAEXT", "MES_ESTADISTICO"]


def limpiar(parte: pd.DataFrame, anio: int) -> pd.DataFrame:
    """Recibe una parte del CSV (todo como texto) y devuelve los documentos limpios."""
    # 1) fuera encabezados repetidos dentro del archivo
    parte = parte[parte["MES_ESTADISTICO"] != "MES_ESTADISTICO"].copy()

    num = lambda c: pd.to_numeric(parte[c], errors="coerce")
    out = pd.DataFrame(index=parte.index)
    out["anio"] = anio
    out["mes"] = num("MES_ESTADISTICO")
    out["entidad"] = num("ENTIDAD")          # 1-32 reales; 0/88/99 = códigos especiales
    out["munic"] = num("MUNIC")
    out["mun_clave"] = out["entidad"] * 1000 + out["munic"]
    # códigos de texto: DERHAB tiene letras (p. ej. G = GRATUIDAD), no se convierten a número
    txt = lambda c: parte[c].str.strip().str.upper()
    out["sexo"] = txt("SEXO")
    out["derhab"] = txt("DERHAB")
    out["motegre"] = txt("MOTEGRE")
    out["dias_esta"] = num("DIAS_ESTA")

    # 2) edad en años: CVEEDAD 5 = años; 2,3,4 = horas/días/meses (menor de 1 año); 9 o EDAD 999 = se ignora
    cve, edad = num("CVEEDAD"), num("EDAD")
    anios = np.where(cve == 5, edad, np.where(cve.isin([2, 3, 4]) & (edad < 999), 0, np.nan))
    anios = pd.Series(anios, index=parte.index)
    out["edad_anios"] = anios.where(anios.between(0, 120))

    # 3) diagnósticos en texto limpio
    out["afecprin"] = parte["AFECPRIN"].str.strip().str.upper()
    out["cie3"] = out["afecprin"].str[:3]
    out["diag_ini"] = parte["DIAG_INI"].str.strip().str.upper()
    out["causaext"] = parte["CAUSAEXT"].str.strip().str.upper()
    out["clues"] = parte["CLUES"].str.strip().str.upper()

    # NaN -> None para que Mongo guarde nulos
    return out.astype(object).where(out.notna(), None)


def main():
    from pymongo import MongoClient, ASCENDING   # se importa aquí para poder probar limpiar() sin Mongo

    cliente = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    try:
        cliente.admin.command("ping")
    except Exception as e:
        raise SystemExit(f"No se pudo conectar a Mongo en {MONGO_URI}.\n"
                         "Revisa que el contenedor mongo esté corriendo y que este contenedor "
                         f"esté en su misma red de docker.\nDetalle: {type(e).__name__}")
    col = cliente[BD][COLECCION]
    borrados = col.delete_many({"anio": ANIO}).deleted_count
    print(f"Borrados previos del año {ANIO}: {borrados}")

    total = 0
    for parte in pd.read_csv(RUTA_CSV, encoding=ENCODING, dtype=str,
                             usecols=COLUMNAS, chunksize=TAM_PARTE):
        docs = limpiar(parte, ANIO).to_dict("records")
        if docs:
            col.insert_many(docs, ordered=False)
            total += len(docs)
        print(f"  cargados: {total:,}")

    print("Creando índices...")
    col.create_index([("anio", ASCENDING), ("entidad", ASCENDING), ("mes", ASCENDING)])
    col.create_index([("anio", ASCENDING), ("mun_clave", ASCENDING)])
    col.create_index([("anio", ASCENDING), ("derhab", ASCENDING)])
    col.create_index([("anio", ASCENDING), ("cie3", ASCENDING)])
    col.create_index([("anio", ASCENDING), ("motegre", ASCENDING)])
    col.create_index([("anio", ASCENDING), ("sexo", ASCENDING), ("edad_anios", ASCENDING)])
    print(f"Listo. Documentos del año {ANIO}: {col.count_documents({'anio': ANIO}):,}")


if __name__ == "__main__":
    main()
