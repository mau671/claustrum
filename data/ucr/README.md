# UCR Data CLI

Extrae el catálogo y la oferta académica de la Universidad de Costa Rica
(UCR) desde sus fuentes públicas y los publica a través de la API REST.
Todo el flujo se ejecuta con un único comando:

```bash
uv run ucr --year 2026
```

No hay subcomandos, ni pipeline SQL, ni seeds, ni estado persistente en
`data/raw`. Cada corrida descarga todo desde cero en un directorio temporal
vacío y publica el resultado por HTTP.

El publisher (cliente, diff, snapshot y normalización) vive en el paquete
compartido `claustrum_publisher` (`data/shared`), parametrizado por el slug
de la universidad. Este pipeline fija `UNIVERSITY = "ucr"` y publica solo
bajo `/api/v1/universities/ucr` (sin rutas legacy).

## Requisitos

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)
- Opcional, para OCR de planes solo-imagen: binarios `tesseract` y
  `pdftoppm` en el `PATH`. Si no existen, esos planes se publican como
  planes vacíos (sin niveles) registrados como incompletos en
  `catalogCoverage`; nunca se instalan paquetes del sistema.

```bash
uv sync
```

## Comando

```bash
uv run ucr --year 2026
uv run ucr --year 2026 --dry-run
```

| Opción               | Descripción                                                                 |
| -------------------- | --------------------------------------------------------------------------- |
| `--year`             | Año académico a extraer y publicar (por defecto `2026`).                    |
| `--dry-run`          | Calcula e imprime el diff completo, sin realizar escrituras HTTP.           |
| `--force`            | Publica aunque el snapshot coincida con la última corrida completa.         |
| `--force-deletes` / `--allow-deletes` | Escape hatch explícito: omite el guardrail de borrados por scope (50 absolutos / 5%) y la supresión de borrados por diagnósticos de fila. **Nunca** autoriza borrados en scopes con cobertura incompleta o desconocida. |

`--dry-run` sí ejecuta los `GET` necesarios para calcular el diff; solo omite
`POST`, `PATCH` y `DELETE`. Sin variables de entorno el comando falla de
inmediato (antes de descargar nada) con un error claro.

## Variables de entorno

| Variable       | Uso                                                             |
| -------------- | --------------------------------------------------------------- |
| `API_BASE_URL` | Origen de la API. Se usa tal cual si termina en `/api/v1`; si no, se agrega. |
| `CLAUSTRUM_API_KEY` | Única API key de servicio (todas las universidades). Se envía en el header `x-api-key`; la API la autoriza solo por sus permisos (`catalog:write`, `offering:write`, `reviews:write`, `evaluations:write`, `read:inactive`). |

`API_BASE_URL` y una de las dos API keys son obligatorias. La API key debe
tener permiso de escritura `catalog` y `offering`, y de lectura de filas
inactivas (`includeInactive`).

## Fuentes (medidas en el spike de expansión)

| Dominio | Fuente | Mecanismo |
| ------- | ------ | --------- |
| Matriz carrera×recinto | Cortes históricos ORI (`frmCortesHistoricosUniversitario.aspx`) | GET trae el año en recinto 11; postback `cboRecinto` por recinto (valores `selected`). El PDF `lnkDescargar` es solo respaldo si el HTML falla. |
| Planes | Tabla CEA (`cea.ucr.ac.cr/es/estructuras-curriculares`) | Una fila por carrera/plan; cada PDF enlazado es un plan (`/images/planes/<Área>/<Escuela>/<código>-<plan>.pdf`). |
| Oferta | GGH histórico (`guiahorarios.ucr.ac.cr/ggh/`, tipo `1_1` SEMESTRAL-ORDINARIA) | Postbacks `lnkConsultaGuiasHistoricas` → `cboGuiaHistorica=1_1`; un enlace `__doPostBack` por recinto×ciclo descarga el PDF de la guía. |
| Calendario | PDF oficial ORI de calendario estudiantil | Sección 3.1 (matrícula semestral): fechas de guía, prematrícula, matrícula, inicio/fin y exámenes por ciclo I/II/III. |

### Recintos/campus

Los 13 recintos oficiales, con código de dos dígitos:

| Código | Nombre |
| ------ | ------ |
| 11 | Ciudad Universitaria Rodrigo Facio |
| 21 | Recinto de San Ramón |
| 22 | Recinto de Grecia |
| 31 | Recinto de Turrialba |
| 32 | Recinto de Paraíso |
| 33 | Recinto de Guápiles |
| 41 | Recinto de Liberia |
| 42 | Recinto de Santa Cruz |
| 51 | Recinto de Limón |
| 52 | Recinto de Siquirres |
| 61 | Recinto de Puntarenas |
| 71 | Recinto de Golfito |
| 81 | Recinto Alajuela |

### Matriz carrera×recinto y sedes

La asociación plan→recintos (`studyPlanCampuses`) sale de la matriz de
Cortes por código de carrera (autoritativa). Si el código no aparece en
Cortes, se usa la columna SEDES del CEA con este mapa de frases de sede →
recintos (solo se toma el **primer** recinto de cada sede encontrada, con
diagnóstico en `catalogCoverage.diagnostics`):

| Frase SEDES | Recintos (preferencia) |
| ----------- | ---------------------- |
| Rodrigo Facio | 11 |
| Tacares / Grecia | 22 |
| Sede de Occidente | 21, 22 |
| Sede del Atlántico | 31, 32, 33 |
| Paraíso | 32 |
| Guápiles (y "Gupiles") | 33 |
| Sede de Guanacaste | 41, 42 |
| Santa Cruz | 42 |
| Sede del Caribe | 51, 52 |
| Siquirres | 52 |
| Sede del Pacífico | 61 |
| Sede del Sur | 71 |
| Alajuela (interuniversitaria) | 81 |

## Flujo

1. **Registry**: descarga Cortes (matriz por recinto), la página CEA, el
   índice GGH histórico y el calendario ORI. Construye `campuses[]` con los
   13 recintos, las unidades desde la columna Escuela/Facultad del CEA y las
   modalidades/términos del año.
2. **Catálogo**: descarga los PDF de planes del CEA y extrae cursos, planes,
   niveles (por contexto año/ciclo del PDF), cursos por nivel y relaciones
   (requisitos/correquisitos por columnas de layout cuando son separables).
3. **Publicación del catálogo**: upsert por llave natural en orden de
   dependencia (sedes → unidades → modalidades → términos → cursos → sedes
   por unidad → planes → niveles → cursos por nivel → relaciones), todo bajo
   `/api/v1/universities/ucr`. Como en ITCR, la modalidad es obligatoria al
   crear planes. La oferta se publica después del catálogo. Un fallo en un
   padre (unidad, plan, nivel, curso u oferta) omite sus hijos y registra el
   fallo en `failed_writes`, sin abortar los demás scopes.
4. **Oferta**: descarga las guías GGH tipo `1_1` por recinto×ciclo del año
   (ciclos I y II → `SEMESTRE` períodos 1 y 2; ciclo III si el GGH lo lista
   en ese tipo → `VERANO` período 1) y parsea fichas, grupos, horarios,
   profesores y aulas.
5. **Publicación de la oferta**: profesores y ofertas, con diff anidado de
   grupos, profesores por grupo y reuniones.
6. **Resumen**: conteos del registry, inserciones/actualizaciones/borrados/
   restauraciones por recurso, huecos de cobertura y profesores/cursos
   pendientes de retiro.

## Decisiones de esta versión

- **Modalidades**: se crean `SEMESTRE` (2 períodos) siempre y `VERANO`
  (1 período) solo si el índice GGH de la corrida lista un ciclo 3 del año
  en el tipo `1_1`. El tipo cuatrimestral `2_1` de posgrado **no** se
  descarga en esta versión, así que no existe modalidad `CUATRIMESTRE`;
  todos los planes del CEA se publican con modalidad `SEMESTRE`.
- **Unidades académicas**: ninguna fuente UCR trae códigos de escuela. El
  código de unidad es un slug estable derivado del nombre
  (`unit_slug`: sin acentos, mayúsculas, guiones), usado igual para la
  columna Escuela del CEA (catálogo) y el encabezado Escuela de la guía
  GGH (oferta). Las filas CEA sin columna Escuela (tabla Sedes Regionales)
  usan el encabezado del área como unidad.
- **Códigos de curso**: los planes escriben `MA-1101` y las guías `MA1101`;
  se normaliza quitando guiones/espacios en ambos lados.
- **Cursos solo en la guía**: los cursos que solo aparecen en las guías
  (Estudios Generales, repertorios, posgrado…) entran al catálogo desde su
  ficha (nombre y créditos de la ficha; horas semanales 0) en vez de
  descartarse como desconocidos. Los de plan conservan precedencia.
- **Cupo**: no existe en la fuente (probado en el spike: 0 menciones). Los
  grupos se publican **sin clave `capacity`**; el publisher compartido la
  trata como omitida (0 por defecto en diff y payload), sin inventar un
  cupo. El profesor en blanco en origen produce un grupo sin profesores
  (válido).
- **Aula**: texto crudo tras la hora de fin (p. ej.
  `0201 EG - ESTUDIOS GENERALES`) como `classroom`; `-` o vacío → `null`.
- **Planes solo-imagen** (~18 % de los PDF del CEA): si hay `tesseract` +
  `pdftoppm`, las páginas sin texto se OCR-ean (`eng`; no hay datos `spa`
  en el entorno y no se instalan paquetes del sistema) con una escalera
  medida de configuraciones — `(300 dpi, psm 6)` → `(200 dpi, psm 3)` →
  `(300 dpi, psm 4)` — y reintento parse-aware (si el OCR no produce
  cursos, o colapsa todo a un nivel pese a haber varios `SUBTOTAL`, la
  página avanza un escalón). El plan se parsea con ese texto (sin
  relaciones por layout en las páginas OCR; el contexto año/ciclo acepta
  las lecturas típicas del OCR, p. ej. `ANO` sin tilde o `1 CICLO`).
  Páginas que quedan vacías tras la escalera se verifican por tinta
  renderizada (`pdftoppm -gray`): si la página está en blanco o solo trae
  restos de líneas de tabla, cuenta como página en blanco y no bloquea el
  dibujo cuando el documento cierra con su línea `TOTAL`; si trae tinta
  real ilegible, o el documento no cierra, el dibujo queda incompleto.
- **Cadena de fallbacks por plan** (en orden): CEA texto → CEA OCR →
  fuente alternativa externa (texto) → OCR de la alternativa → cáscara
  segura. Las alternativas viven en `src/domains/study_plan/alt_sources.py`
  (URLs verificadas de Vicerrectoría de Docencia, `vd.ucr.ac.cr`, con el
  código/plan exactos) y la fuente ganadora queda registrada por plan en
  `catalogCoverage` (`source`, `source_url`, `attempts[]` con el error de
  cada intento). Además, las descargas CEA que fallan reintentan variantes
  de URL (quitar el sufijo `_rotated`: medido en `600503-2`, 404 → 200 con
  el PDF completo). Si ninguna fuente produce un dibujo completo con
  cursos, el plan se publica como cáscara (plan + asociaciones, sin
  niveles) en `failed_plan_draws`: el publisher nunca reemplaza su
  contenido destructivamente.
- **Rescate de las 6 cáscaras originales** (verificado por plan): 
  `600503-2` por variante de URL sin `_rotated` (57 cursos, con capa de
  texto); `420201-2` completo en la propia CEA (las 84 líneas están en
  pp. 1-5; pp. 6-10 en blanco real; la estructura VD-13859-2026/CEA-29-2026
  de `vd.ucr.ac.cr` es el mismo documento y queda registrada como
  alternativa); `340703-3` completo en CEA (74 cursos, niveles 1-10;
  pp. 5-7 en blanco tras el `TOTAL`; respaldo VD-13534-2025 idéntico);
  `320103-1` y `320256-1` completos vía OCR CEA (12 y 17 cursos, `TOTAL 36`
  en ambos; las páginas restantes son solo reglas de tabla vacías);
  `120307-1` vía OCR CEA psm 6 @300 dpi (13 cursos, niveles IX-X). Los
  fascículos SAE 2020 (`www.ucr.ac.cr/medios/documentos/2020/...`) se
  sondearon sin encontrar el patrón vigente (404) y no hicieron falta:
  ninguna versión vieja se usó como fuente de un plan actual.
- **Relaciones**: requisitos/correquisitos salen del slicing por columnas
  de layout (posiciones del encabezado por página). Cuando el layout no es
  separable (p. ej. Farmacia, texto rotado), los cursos y niveles se
  publican igual y las relaciones quedan vacías, con diagnóstico
  (`courses_without_layout_relations`).
- **Eventos de término**: el calendario ORI alimenta `terms[].events` del
  snapshot (guía, prematrícula, matrícula, inclusión, aprovechamiento,
  inicio/fin de lecciones, exámenes) con la forma de la API
  (`type`/`name`/`startsOn`/`endsOn`). El publisher compartido hoy no los
  envía al crear términos (solo año/modalidad/período); quedan en el
  snapshot para cuando la API los publique.

## Snapshot canónico

El snapshot se escribe en `data/ucr/data/snapshot.json` (ignorado por git) y
tiene llaves de negocio, sin ids ni `external_key`. La forma es la del
publisher compartido (`build_snapshot` en `data/shared`): `registry`
(campuses/modalities), `terms` (con `events`), `catalog.courses/plans/
unitCampuses`, `offerings` (grupos con `code` entero, profesores y
reuniones), `coverage` por `(university, term, campus, unit)` con flag
`complete`, más `catalogCoverage` y `offeringDiagnostics`.
`externalPlanId` de plan es texto `"<codigoCarrera>-<plan>"` (p. ej.
`"420201-2"`).

## Pruebas

```bash
uv run python -m unittest discover -s tests -v
uv run ruff check src tests
```

## Integración continua

Pendiente: agregar la fila `ucr` a la matriz de
`.github/workflows/sync-university.yml` (todos los jobs usan el secreto
único `CLAUSTRUM_API_KEY`) cuando se active este pipeline en CI. No
levantar este pipeline en CI sin esa fila.
