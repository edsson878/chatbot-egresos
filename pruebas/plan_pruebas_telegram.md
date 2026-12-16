# Guía de pruebas del chatbot de egresos hospitalarios (Telegram)

Esta guía recorre el bot paso a paso y dice qué debe verse en cada caso. Sirve para comprobar que el chatbot funciona con la base de Secretaría 2024 (2,649,236 egresos).

## Antes de empezar
1. Docker Desktop abierto y el contenedor `mongo` encendido, con la base ya cargada (ver `README.md`).
2. API corriendo. Comprobación: abrir `http://localhost:8000/salud`, que debe mostrar el estado y el número de documentos (2,649,236).
3. Bot corriendo, con su propio token y con `API_URL` apuntando a la API (`http://localhost:8000` si se corre a mano; `http://api:8000` si se usa `docker compose`).
4. Abrir el bot en Telegram y escribir `/start`.

## Cómo leer las tablas
- **Pasos:** lo que se hace en el chat, con los botones o escribiendo el texto indicado.
- **Debe verse:** el resultado correcto. Las cifras son las de la base completa 2024 y se verificaron directamente en MongoDB.
- Las cifras entre 1 y 4 nunca se muestran: el bot las reemplaza por «menos de 5».
- El bot usa botones sin emojis y trato de usted.
- Los casos B6, B7 y B8 no traen una cifra fija. Se comprueban contra la API con los comandos de la sección B (se corren en una terminal con la API encendida).

---

## A. Arranque y navegación
| ID | Pasos | Debe verse |
|---|---|---|
| A1 | Escribir `/start` | Saludo («Hola, está consultando los egresos hospitalarios de la Secretaría de Salud (año 2024).») y después el menú con 5 botones |
| A2 | Escribir `/menu` | Solo el menú de 5 preguntas |
| A3 | Escribir `/ayuda` | Texto de ayuda que explica los filtros, indica que son egresos de personas residentes y que los conteos de 1 a 4 se muestran como «menos de 5», con la fuente |
| A4 | Escribir `hola` | «Use /menu para consultar.» |
| A5 | Elegir «Total de egresos» | Panel con Entidad, Mes, Sexo, Edad, Consultar, Limpiar filtros y Otra pregunta. **No** aparece Municipio; aparece solo después de elegir una entidad |
| A6 | Elegir «Egresos por mes» | El panel **no** tiene el botón Mes (los 12 meses ya vienen en la respuesta) |
| A7 | Elegir «Egresos por sexo y edad» | El panel **no** tiene los botones Sexo ni Edad (ya vienen en la tabla) |

## B. Total de egresos
| ID | Pasos | Debe verse |
|---|---|---|
| B1 | Total → Consultar, sin filtros | 2,649,236, con «todo el país» |
| B2 | Entidad → Morelos → Consultar | 42,863 |
| B3 | Entidad → pulsar «Siguiente» hasta la última página → Zacatecas → Consultar | 39,429 |
| B4 | Sexo → Mujeres → Consultar | 1,734,178 |
| B5 | Sexo → Hombres → Consultar | 913,909 |
| B6 | Morelos + Mujeres + Mes marzo → Consultar | Un total que coincide con el comando B6 de abajo |
| B7 | Edad → 65 y más → Consultar | Un total que coincide con el comando B7 de abajo |
| B8 | Morelos → Municipio → escribir `cuerna` → elegir Cuernavaca → Consultar | Un total que coincide con el comando B8 de abajo; el encabezado dice «Cuernavaca, Morelos» |
| B9 | Morelos → Municipio → escribir `zzzz` | «No encontré ese municipio. Pruebe con otra parte del nombre.» |
| B10 | Con un municipio elegido, cambiar la entidad | El municipio se borra de los filtros |
| B11 | Pulsar «Limpiar filtros» | Filtros: «todo el país» |
| B12 | San Luis Potosí → Municipio → escribir `aquismon` | Encuentra Aquismón (la búsqueda ignora los acentos) |

Comandos de comparación (el número que devuelve la API debe ser el mismo que muestra el bot):
```
# B6
curl -s "http://localhost:8000/egresos/total?anio=2024&entidad=17&sexo=2&mes=3"
# B7
curl -s "http://localhost:8000/egresos/total?anio=2024&grupo_edad=65%20y%20m%C3%A1s"
# B8
curl -s "http://localhost:8000/egresos/total?anio=2024&entidad=17&municipio=17007"
```

## C. Egresos por mes
| ID | Pasos | Debe verse |
|---|---|---|
| C1 | Por mes → Consultar (nacional) | 12 filas, entre ellas: enero 214,802 · marzo 208,605 · octubre 241,796 · diciembre 205,181 |
| C2 | Por mes → Entidad → Morelos → Consultar | Los 12 valores suman 42,863 (sumar a mano) |

## D. Derechohabiencia
| ID | Pasos | Debe verse |
|---|---|---|
| D1 | Derechohabiencia → Consultar (nacional) | NINGUNA 1,063,592 (40.1 %) · IMSS BIENESTAR (OPORT) 747,556 (28.2 %) · NO ESPECIFICADO 717,008 (27.1 %) · DERECHOHABIENTE 121,080 (4.6 %) · TOTAL 2,649,236 |
| D2 | Pulsar «Ver por institución» | 13 filas, entre ellas: GRATUIDAD 26,890 · PEMEX 179 · OTRO 42,604 |
| D3 | Pulsar «Ver por agrupación» | Regresa a las 4 agrupaciones del caso D1 |
| D4 | Por institución, elegir una entidad con pocos egresos (por ejemplo, Colima o Baja California Sur) | Las instituciones muy pequeñas aparecen como «menos de 5», sin porcentaje; el total de la entidad sí se muestra completo |

## E. Sexo y edad
| ID | Pasos | Debe verse |
|---|---|---|
| E1 | Sexo y edad → Consultar (nacional) | Tabla con los grupos 0-4, 5-14, 15-24, 25-44, 45-64 y 65 y más, y una fila «Sin edad» (3,648 egresos); columnas Hombres, Mujeres y Otro/s.d. |
| E2 | Sexo y edad → Morelos → Consultar | Tabla alineada; las celdas pequeñas dicen «menos de 5» |

## F. Principales diagnósticos
| ID | Pasos | Debe verse |
|---|---|---|
| F1 | Diagnósticos → Consultar (nacional) | Lista de 10. En el lugar 1, Parto único espontáneo (O80) con 301,868; en el 4, Cuidados relativos al procedimiento de diálisis (Z49) con 60,919; en el 10, Dengue (A97) con 34,818 |
| F2 | Diagnósticos → Morelos + Mujeres → Consultar | Lista de 10 con el nombre de cada diagnóstico, sin ninguno que diga «Sin descripción» |

## G. Robustez
| ID | Pasos | Debe verse |
|---|---|---|
| G1 | Detener la API (Ctrl+C en la terminal de `uvicorn`) → Consultar → volver a encender la API → Consultar | Con la API apagada: «Aviso: No pude conectarme con la API…». Al reiniciarla, la consulta funciona sin reiniciar el bot |
| G2 | Dos personas usan el bot a la vez con filtros distintos | Cada una ve solo sus propios filtros |
| G3 | Reiniciar el bot y pulsar un botón de un mensaje viejo | El bot no se cae; responde con un mensaje o con el menú |
| G4 | Consultar «Diagnósticos» a nivel nacional, y repetir la misma consulta | La primera responde en pocos segundos; la repetida responde casi al instante (caché de la API) |
| G5 | Ver las tablas en el celular y en el escritorio | Columnas alineadas, sin cortes |

## Pruebas automáticas de la API
Para comprobar la API sin pasar por Telegram: `python pruebas/probar_api.py`, con la API encendida. Compara 41 casos contra MongoDB y genera `resultados_pruebas_api.md` y `.csv`.
