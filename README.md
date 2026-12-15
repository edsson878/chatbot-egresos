# Tarea 13 – Chatbot conversacional para consulta de egresos hospitalarios

Bot de Telegram → API (FastAPI) → MongoDB, con los egresos hospitalarios de la Secretaría de Salud (DGIS), año 2024.
Los conteos de 1 a 4 se muestran como «menos de 5». El bot informa egresos de personas **residentes**.

## Estructura
| Ruta | Para qué sirve |
|---|---|
| `cargar_mongo.py` | Limpia el CSV de egresos y lo carga a MongoDB (crea índices). |
| `api/` | API FastAPI: 5 preguntas, catálogos y tablas de traducción (`api/lookups/`). |
| `bot/` | Bot de Telegram (menú, filtros, formato de respuestas). |
| `docker-compose.yml` | Levanta mongo, api y bot (y la carga de datos bajo demanda). |
| `.env.example` | Modelo del `.env` con el token del bot. |
| `pruebas/` | 41 pruebas automáticas de la API y plan de 34 casos manuales en Telegram. |

## Requisitos
Docker Desktop. No hace falta instalar Python ni MongoDB.

## Puesta en marcha
1. **Crear tu propio bot:** en Telegram habla con `@BotFather`, `/newbot`, y copia el token. (Un mismo token no puede correr en dos computadoras a la vez.)
2. **Token:** copia `.env.example` como `.env` y pega el token. El `.env` no se sube al repositorio.
3. **Red y volumen de Docker (una sola vez):**
   ```
   docker network create cinvestav-net
   docker volume create mongo_data
   ```
4. **Datos:** descarga el archivo de egresos de la Secretaría 2024 (DGIS) y guárdalo como `datos/Egresos_SECRETARIA_original_2024.csv`.
5. **Cargar a MongoDB** (unos minutos; deja 2,649,236 documentos):
   ```
   docker compose up -d mongo
   docker compose --profile carga run --rm cargar
   ```
6. **Levantar API y bot:**
   ```
   docker compose up -d --build
   ```
7. Abre tu bot en Telegram y escribe `/start`. Para probar la API: `http://localhost:8000/salud` y `http://localhost:8000/docs`.

Prueba rápida: *Total de egresos → Morelos* debe dar **42,863**.

## Pruebas
Con la API corriendo: `python pruebas/probar_api.py` (genera un reporte `resultados_pruebas_api.md/.csv`). Los casos manuales están en `pruebas/plan_pruebas_telegram.md`.

## Estado
Bot funcionando con Secretaría 2024. Pendientes: homologar y cargar los demás años, resolver la lentitud de las consultas, y generar mapas con matplotlib.
