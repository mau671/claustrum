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
| `CLAUSTRUM_API_KEY_UCR` | API key de la UCR (preferida). Se envía en el header `x-api-key`; su metadata debe declarar el claim de universidad `ucr`. |
| `CLAUSTRUM_API_KEY` | Fallback genérico si no existe `CLAUSTRUM_API_KEY_UCR` (migración). |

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
  `pdftoppm`, las páginas sin texto se OCR-ean (`eng`) y el plan se parsea
  con ese texto (sin relaciones por layout en las páginas OCR; el contexto
  año/ciclo acepta las lecturas típicas del OCR, p. ej. `ANO` sin tilde o
  `1 CICLO`). Si el OCR no está disponible, deja páginas ilegibles o el
  parseo no encuentra cursos, el plan se publica como cáscara
  (plan + asociaciones de sedes, sin niveles/cursos/relaciones) y queda en
  `failed_plan_draws` de `catalogCoverage`: el publisher no reemplaza su
  contenido destructivamente. Lo mismo aplica a PDF parcialmente legibles
  cuyas páginas sin texto no se pudieron OCR-ear.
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
`.github/workflows/sync-university.yml` (con el secreto
`CLAUSTRUM_API_KEY_UCR`) cuando exista la API key. No levantar este pipeline
en CI sin esa fila.
