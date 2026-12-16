# Guía para encender y usar el chatbot en la computadora

Esta guía asume Windows con Docker Desktop. No se necesita Python ni MongoDB instalados: todo corre en contenedores.

## 1. Qué debe estar encendido
| Qué | Cómo comprobarlo |
|---|---|
| Docker Desktop | Abajo a la izquierda dice «Engine running» |
| Contenedor `mongo` (con la base cargada) | Docker Desktop → Containers → `mongo` en verde |
| Contenedor `api` | `http://localhost:8000/salud` muestra `"ok": true` y 2,649,236 documentos |
| Contenedor `bot` | Responde a `/start` en Telegram |

## 2. Primera vez en esta computadora
Abrir la carpeta del proyecto en VS Code y una terminal (Terminal → New Terminal) en la raíz del repositorio (donde está `docker-compose.yml`).

1. **Red y volumen de Docker** (si no existen; en este equipo ya existen):
   ```
   docker network create cinvestav-net
   docker volume create mongo_data
   ```
2. **Quitar el contenedor `mongo` antiguo**, creado antes con `docker run`, si aún existe (los datos no se pierden, viven en el volumen `mongo_data`):
   ```
   docker rm -f mongo
   ```
3. **Detener procesos antiguos**: si había una API o un bot corriendo a mano en otra terminal (o en el contenedor de desarrollo), cerrarlos con Ctrl+C. De lo contrario, el puerto 8000 está ocupado y Telegram marca conflicto por usar el mismo token dos veces.
4. **Token del bot:**
   ```
   copy .env.example .env
   ```
   Abrir `.env` y reemplazar `pega_aqui_el_token` por el token de @BotFather. El archivo `.env` no se sube a GitHub y el token no se comparte.

## 3. Encender el sistema
```
docker compose up -d --build
```
Comprobar:
```
docker compose ps
docker compose logs -f bot
```
En el registro del bot debe aparecer «Bot iniciado. API: http://api:8000». Salir del registro con Ctrl+C (el bot sigue encendido).

Luego, en Telegram, abrir el bot y escribir `/start`. Prueba rápida: Total de egresos → Entidad → Morelos → Consultar debe dar **42,863**.

## 4. Uso diario
| Acción | Comando |
|---|---|
| Apagar todo | `docker compose stop` |
| Volver a encender | `docker compose start` |
| Ver el registro del bot o de la API | `docker compose logs -f bot` / `docker compose logs -f api` |
| Tras cambiar código de `bot/` o `api/` | `docker compose up -d --build api bot` |
| Reiniciar solo la API (vacía el caché) | `docker compose restart api` |

Los servicios se encienden solos al abrir Docker Desktop (`restart: unless-stopped`).

## 5. Cargar o recargar los datos en MongoDB
Solo hace falta si la base está vacía (`/salud` muestra 0 documentos).
1. Guardar el CSV de la Secretaría 2024 como `datos/Egresos_SECRETARIA_original_2024.csv`.
2. Ejecutar:
   ```
   docker compose up -d mongo
   docker compose --profile carga run --rm cargar
   ```
   Tarda unos minutos y deja 2,649,236 documentos. Después, reiniciar la API: `docker compose restart api`.

## 6. Correr las pruebas automáticas de la API
Con los servicios encendidos (no requiere Python en Windows):
```
docker compose cp pruebas/probar_api.py api:/tmp/probar_api.py
docker compose exec -w /tmp api python probar_api.py
docker compose cp api:/tmp/resultados_pruebas_api.md pruebas/resultados_pruebas_api.md
docker compose cp api:/tmp/resultados_pruebas_api.csv pruebas/resultados_pruebas_api.csv
```
Las pruebas manuales en Telegram están en `pruebas/plan_pruebas_telegram.md`.

## 7. Problemas frecuentes
| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| El bot responde «No pude conectarme con la API» | La API no está encendida o `API_URL` es incorrecta | `docker compose ps` y `docker compose logs api` |
| `port is already allocated` al encender | El puerto 8000 está ocupado por una API antigua | Cerrar el proceso antiguo (paso 3 de la sección 2) |
| `Conflict: terminated by other getUpdates request` en el bot | El mismo token está corriendo en otro lugar | Detener la otra copia del bot |
| `/salud` muestra 0 documentos | La base no está cargada | Sección 5 |
| Las consultas tardan o el bot muestra tiempos de espera | Red lenta de Docker hacia Telegram | Esperar unos segundos y repetir; reiniciar Docker Desktop si persiste |
| `network cinvestav-net declared as external, but could not be found` | Falta la red | `docker network create cinvestav-net` |

## 8. Modo manual (opcional, para desarrollo en el contenedor de VS Code)
En el contenedor de desarrollo, en dos terminales:
```
# Terminal 1: API
cd api
uvicorn main:app --host 0.0.0.0 --port 8000

# Terminal 2: bot (el token se pega en la terminal, no en un archivo)
cd bot
export TELEGRAM_TOKEN=pega_aqui_el_token
export API_URL=http://localhost:8000
python bot.py
```
Con este modo el archivo `.env` no se usa: solo lo lee `docker compose`.
