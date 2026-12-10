# UNED Data CLI

Extrae el catálogo y la oferta académica de la Universidad Estatal a Distancia
de Costa Rica (UNED) desde sus fuentes públicas y los publica a través de la
API REST. Todo el flujo se ejecuta con un único comando:

```bash
uv run uned --year 2026
```

No hay subcomandos ni estado persistente en `data/raw`. Cada corrida descarga
todo desde cero en un directorio temporal vacío y publica el resultado por
HTTP bajo `/api/v1/universities/uned`, usando el publisher compartido
`claustrum_publisher` (`data/shared`) parametrizado con `UNIVERSITY = "uned"`.

## Requisitos

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)
- Driver de navegador del spike: Playwright + Firefox headless (requerido para
  Horarios/Blazor y para las páginas HTML tras Radware):

```bash
uv sync
uv run playwright install firefox
```

## Comando

```bash
uv run uned --year 2026
uv run uned --year 2026 --dry-run
```

| Opción               | Descripción                                                                 |
| -------------------- | --------------------------------------------------------------------------- |
| `--year`             | Año académico a extraer y publicar (por defecto `2026`).                    |
| `--dry-run`          | Calcula e imprime el diff completo, sin realizar escrituras HTTP.           |
| `--force`            | Publica aunque el snapshot coincida con la última corrida completa.         |
| `--force-deletes` / `--allow-deletes` | Escape hatch explícito: omite el guardrail de borrados por scope (50 absolutos / 5%) y la supresión de borrados por diagnósticos de fila. **Nunca** autoriza borrados en scopes con cobertura incompleta o desconocida. |

`--dry-run` sí ejecuta los `GET` necesarios para calcular el diff; solo omite
`POST`, `PATCH` y `DELETE`. Sin `API_BASE_URL`/API key el comando falla limpio
antes de descargar nada (error claro, exit 1).

## Variables de entorno

| Variable       | Uso                                                             |
| -------------- | --------------------------------------------------------------- |
| `API_BASE_URL` | Origen de la API. Se usa tal cual si termina en `/api/v1`; si no, se agrega. |
| `CLAUSTRUM_API_KEY_UNED` | API key de la UNED (preferida). Se envía en el header `x-api-key`; su metadata debe declarar el claim de universidad `uned`. |
| `CLAUSTRUM_API_KEY` | Fallback genérico si no existe `CLAUSTRUM_API_KEY_UNED`. |
| `UNED_HORARIOS_MODE` | `targeted` (default) \| `sede` \| `off` — ver Horarios abajo. |
| `UNED_HORARIOS_SEDES` | Sedes (códigos separados por coma) para el modo `targeted`. Default `01`. |

## Fuentes y reglas medidas

Mediciones del spike de expansión UNED (2026-12-10) y de la corrida de
verificación de este pipeline:

- **Sedes (registry de campus)**: tabla del Instructivo de matrícula vigente
  (`https://rg.uned.ac.cr/documentos/instructivo_matricula/instructivo.pdf`,
  descarga directa por `requests`), pp. 26–28: **36 sedes + Estudiantes en el
  Exterior (31) + 4 subsedes = 41 campus**, con código numérico de sede.
  El selector de Horarios trae **62 opciones operativas**; las 41 del
  instructivo están incluidas y las 21 restantes (`99 - ` vacío,
  interuniversitarias 81/83/84/85/90/91/92/93/94/95, carreras conjuntas
  82/86, 19 Arenal, 28 Ciudad Cortés, 30 Bataán, 15 Hatillo, 00 Oficina de
  Registro, 38 Posgrado, 41 Extensión, 46 Privados de Libertad) **no** son
  campus del catálogo y nunca se crean: un evento cuya sede de impartición
  no está en el registry se registra como diagnóstico
  (`impartida_not_in_registry`) y la oferta se mapea a la **sede consultada**.
- **Modalidades**: `C` CUATRIMESTRE (3 periodos/año) y `S` SEMESTRE (2).
  Términos del año: C1/C2/C3 y S1/S2.
- **Escuelas**: `ECEN` (Ciencias Exactas y Naturales), `ECSH` (Ciencias
  Sociales y Humanidades), `ECA` (Ciencias de la Administración) y `ECE`
  (Ciencias de la Educación). Carrera nacional: cada plan se asocia a las
  **41 sedes** (`study_plan_campus` completo) porque ninguna fuente restringe
  el plan por sede.
- **Planes (multi-vía)**: por carrera se intentan en orden, registrando la
  vía que rindió en el manifiesto y en `sourceRoute` de cada plan publicado:
  1. `html-requests` — HTML directo por `requests` (ECEN sirve las pestañas
     por cohorte; ECE vive bajo `www.uned.ac.cr/ece/…`).
  2. `html-browser` — Firefox headless cuando el contenido es un desafío
     Radware (detección por contenido `perfdrive`/`captcha`, no por status),
     con warmup en la raíz del host y un reintento.
  3. `seed-pdf` — registro semilla versionado
     (`src/domains/study_plan/seed_sources.py`): URLs de fichas cosechadas
     por búsqueda web (dic-2026) y verificadas en vivo (200 + código de
     carrera en el texto). **Preceden a la adivinación de patrones**: una URL
     semilla verificada siempre se intenta antes que una plantilla.
  4. `pdf` — fichas profesiográficas directas por `requests` (rutas bajo
     `/sites/<escuela>/files/content/documents/…` y `www.uned.ac.cr/sites/
     default/files/…` sí pasan; medido ECEN 613 KB, ECA `FP_<Carrera>.pdf` y
     ECE `<carrera>_profesiografica<AAAA>.pdf` 200 directos). Las URLs salen
     de (a) URLs conocidas confirmadas por sondeo, (b) plantillas de nombre
     por escuela probadas contra el servidor (primer `%PDF` gana y queda
     registrado), y (c) enlaces PDF cosechados de cualquier página que sí
     cargó (índices/menús/pies de carrera).
  ECSH Bibliotecología NTIC (`00093`): la ficha semilla es la **ed. 2025**
  (plan modificado vigente desde II-2025); reemplaza a la ed. 2021 anterior.
  Las fichas de edición ≤2022 que rindan quedan marcadas en
  `catalogCoverage.warnings` (`stale_ficha_edition`) sin bloquear.
  Las carreras se enumeran desde el instructivo pp. 21–23 («Carreras y
  programas»: 47 líneas de grado — ECA 8, ECE 7, ECEN 15, ECSH 17), así el
  descubrimiento no depende de que un índice escolar pase Radware. Se usa
  el HTML si parsea; la ficha solo como fallback por página/carrera.
  **Reintento entre corridas**: si una escuela queda bloqueada, el pipeline
  la marca incompleta en `catalogCoverage` (`complete=false`, huecos por
  carrera/sitio), no borra nada (los PUT de campus por plan caen a unión
  aditiva y el contenido de planes no se reemplaza sin draw), y la próxima
  corrida reintenta todas las vías; la ventana de Radware es intermitente
  por IP/hora, así que una carrera bloqueada hoy puede rendir mañana.
  Estructura:
  bloques → niveles (`level_number` secuencial por bloque; los bloques sin
  ningún curso con código —p. ej. el Bloque II de solo comodines del plan
  viejo— se omiten y la secuencia se comprime), cursos con código
  de 5 dígitos, nombre y créditos; requisitos por código →
  `PREREQUISITE` (tokens de 4 dígitos se rellenan con cero a la izquierda:
  «Requisito: Asignatura 2223» → `02223`). Requisitos no-curso («Aprobar
  Solicitud de Tema TFG» y similares) y comodines
  `**Asignatura de otra especialidad` no generan relación ni curso: quedan
  como diagnósticos con texto (el publisher no tiene campo libre).
  **Doble versión por cohorte**: p. ej. ECEN Ing. Informática publica ambas
  como planes separados con `external_plan_id` string del rótulo de pestaña:
  `2016-2026` e `IIC-2026`. La modalidad del plan (obligatoria para crear)
  se infiere por mayoría SIGOA de sus cursos (cuatrimestral vs semestral;
  empate/sin evidencia → `C`, contado en diagnósticos).
- **SIGOA (núcleo)**: `GET https://produccion.uned.ac.cr/sigoa/consultaweb3.aspx`
  (~20 s, sesión ASP.NET reutilizable vía `__VIEWSTATE`) y por periodo un
  `POST` con `txtAsignatura` vacío que enumera **todo** el periodo en 1
  request. Campos: `Codigo`, `Asignatura`, `Se ofrece`. Conteos medidos 2026:
  cuatrimestres I/II/III = 727/739/788; semestres I/II = 145/153. Se publica
  una oferta por asignatura×periodo **sin grupos** (`groups=[]`, soportado
  por el publisher compartido; ver test). Los cursos del catálogo salen de
  SIGOA unidos con los de planes (el nombre canónico sale del plan si existe).
- **Horarios tutorías/labs (Blazor + Firefox)**: sesión headless reutilizada
  (carga ~42 s una vez, consultas ~3,2 s, guarda anti-stale con `Limpiar` +
  baseline + conteo de POSTs `_blazor`, ritmo respetuoso y **reinicio único
  del driver ante crash**). **Sonda de enumeración por sede (ejecutada
  2026-12-10)**: periodo `2026|5` + sede `01 - SAN JOSE` + asignatura vacía →
  «Debe seleccionar o indicar una asignatura para la búsqueda.» ⇒ **no** es
  posible enumerar por (periodo, sede); rige el **modo objetivo**: asignaturas
  ofertadas en el PAC vigente cuyo nombre SIGOA contiene
  LABORATORIO/TALLER/PRÁCTICA (2026 medidos: III Cuat. 54, II Sem. 47),
  consultadas en `UNED_HORARIOS_SEDES` (default `01`, hub presencial). Por
  evento se parsea tipo TUTORÍA/LABORATORIO, código, grupo (`G01`→1), sede
  consultada e impartida, profesor/técnico, día y horario `HH:MM`; el
  calendario de semanas no tiene campo en el contrato de reuniones y queda
  en el raw. Los eventos se publican como grupos sintéticos con `type` =
  `TUTORIA`/`LABORATORIO` (ambos existen en el contrato `group_type`); si
  tutoría y laboratorio comparten el número original se reasigna un número
  libre (diagnóstico `synthetic_group_reassigned`). Los eventos sin horario
  (la norma fuera de labs en las asignaturas virtuales) no se inventan.

## Decisiones de contrato (publisher compartido)

- **Ofertas SIGOA sin sede/escuela en la fuente**: se publican una vez por
  (curso, escuela, periodo) bajo el campus `01` (San José como campus
  nacional/virtual) con la escuela de los planes que contienen el curso.
  Expandir a las 41 sedes (~105 000 ofertas/año) superaría el tope de
  lectura del publisher (50 000 ofertas/año: 100 páginas × 500) y rompería
  el diff. Cursos SIGOA sin escuela en ningún plan no generan oferta
  (`skipped_unknown_unit`, diagnóstico) pero sí entran al catálogo.
- **Cobertura**: completitud SIGOA por (campus `01`, escuela, periodo) si la
  enumeración del periodo respondió y parseó sin filas perdidas. En modo
  `targeted` no se emiten entradas extra: los scopes de otras sedes quedan
  «desconocidos» para el publisher (escrituras sin borrado).
- El orden de publicación, el guardrail de borrados por scope, el manifiesto
  `catalogCoverage`, `offeringDiagnostics` por scope y el estado
  `last-published.json` (con skip solo tras corrida completa) espejan a ITCR.

## Cobertura de planes por vía (medida)

Declaradas en el instructivo: **47 líneas de carrera de grado** (ECA 8,
ECE 7, ECEN 15, ECSH 17; 46 nombres distintos). La vía que rindió cada
plan queda en `sourceRoute` del plan y en el manifiesto de descarga.
Corrida viva 2026-12-11 con ruta `seed-pdf` (61 min de descarga; sin
publicar; HTML bloqueado hoy en las 4 escuelas — captcha por contenido
en los 12 seeds y en las candidatas HTML de las 47 carreras):

| Escuela | Declaradas | Carreras con plan hoy | Planes (niveles) | Vías que rindieron |
|---|---|---|---|---|
| ECA | 8 | **8** | 15 | `pdf` (`FP_<Carrera>.pdf`; Banca ed. 2023) + `seed-pdf` (Adm. Empresas ed. 2022) |
| ECE | 7 | **7** | 15 | `pdf` (fichas www 2023–2026) + `seed-pdf` (Docencia 2026, Estudios Sociales 2026) |
| ECEN | 15 | **15** | 26 | `seed-pdf` (11 carreras cosechadas: fichas 2023–2026) + `pdf` (4 con patrón) |
| ECSH | 17 | **17** | 23 | `seed-pdf` (fichas 2023–2026; Bibliotecología NTIC ed. 2025 vigente) + `flexible-plan` (00008) |

Total hoy: **47/47 carreras → 79 planes** (`seed-pdf` 45, `pdf` 33,
`flexible-plan` 1), 1 647 ítems de plan parseados desde fichas (sin
duplicar fichas compartidas entre códigos: Policiales/Criminológicas/
Francés cubren 3 códigos cada una), 1 290 cursos de planes.
ECSH 00008 Estudios Universitarios se publica por fuente declarativa
`flexible-plan` (`src/domains/study_plan/flexible_sources.py`): su plan
oficial es flexible por diseño — 120 créditos de libre elección de la
oferta regular (Diplomado/Bachillerato, sin cupo restringido; ~30 por
escuela, máximo 60 convalidados) con 18 créditos de Humanidades dentro
de los 30 de ECSH. Se modela con los niveles literales de la fuente:
Ciclo I (12 cr, 9 cursos concretos por área), Ciclo II (6 cr, 7 cursos)
y un nivel de libre elección vacío intencional (102 cr) diagnosticado
como `flexible_elective_block` en coverage — no es un hueco: la ausencia
de malla fija ES el plan. Advertencias de vigencia
(`stale_ficha_edition`, ed. ≤2022): ECA 00004 y ECSH 00111.

Regresión ECEN Ing. Informática: por HTML son **2 planes / 21 ítems**
(`2016-2026` + `IIC-2026`, verificado contra la captura real del spike);
hoy la vía viva que rindió es la ficha PDF 2024 (plan 2016, 8 ítems),
porque el HTML está bloqueado en esta ventana.

## Limitaciones explícitas

1. **Radware/perfdrive** en el HTML público `*.uned.ac.cr` (incl. `www` /
   ECE): el veredicto es intermitente por IP/hora (medido: la misma página
   ECEN pasó por `requests` y minutos después devolvió captcha en requests,
   Firefox y Chromium). La mitigación es la cadena multi-vía: HTML requests
   → HTML navegador → fichas PDF directas (que no pasan por el bloqueo). Si
   ninguna vía rinde una carrera hoy, degrada a hueco de cobertura
   (`catalogCoverage` incompleto) sin borrar nada y se reintenta en la
   próxima corrida (ver «Reintento entre corridas» arriba).
2. **Comodines** `**Asignatura de otra especialidad` (sin código): se omiten
   con diagnóstico; no se crea curso fantasma.
3. **Requisitos no-curso** («Aprobar Solicitud de Tema TFG», «Aprobado todo
   el plan de estudio», aprobación del encargado…): sin relación en el
   grafo; diagnósticos con el texto exacto (`requirements_non_course`).
4. **Horarios sin enumeración total**: la UI exige asignatura; el modo
   objetivo solo cubre cursos cuyo nombre delata componente presencial y
   solo en las sedes configuradas (default SJ). Labs impartidos fuera de
   esas sedes no se capturan; el calendario semanal de sesiones no entra
   al snapshot (el contrato de reuniones es día + horario).
5. **SIGOA sin créditos ni escuela**: los créditos salen de los planes; la
   escuela de una oferta SIGOA sale de los planes que contienen el curso.

## Pruebas

```bash
uv run python -m unittest discover -s tests -v
uv run ruff check src tests
```

## Integración continua

No hay fila de matriz en `.github/workflows` para UNED todavía (fuera de
alcance de este pipeline). Activación manual (con `API_BASE_URL` y
`CLAUSTRUM_API_KEY_UNED` o `CLAUSTRUM_API_KEY` exportadas):

```bash
cd data/uned && uv sync && uv run playwright install firefox
uv run uned --year 2026 --dry-run   # primero verificar el diff
uv run uned --year 2026 --force
```
