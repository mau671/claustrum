# UTN Data CLI

Extrae el catálogo (planes de estudio) y la oferta académica (guía de
horarios) de la Universidad Técnica Nacional (UTN) desde sus fuentes
públicas y los publica a través de la API REST. Todo el flujo se ejecuta
con un único comando:

```bash
uv run utn --year 2027
```

No hay subcomandos ni estado persistente en `data/raw`. Cada corrida
descarga todo desde cero en un directorio temporal vacío.

El publisher (cliente, diff, snapshot y normalización) vive en el paquete
compartido `claustrum_publisher` (`data/shared`), parametrizado por el slug
de la universidad. Este pipeline fija `UNIVERSITY = "utn"` y publica solo
bajo `/api/v1/universities/utn`.

## Requisitos

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)

```bash
uv sync
```

## Comando

```bash
uv run utn --year 2027
uv run utn --year 2027 --dry-run
```

| Opción | Descripción |
| --- | --- |
| `--year` | Año académico a publicar (por defecto `2026`). La guía vigente se publica **solo si su cuatrimestre pertenece a este año**; si no coincide, no se publican grupos de otro año y la cobertura queda registrada como período equivocado (`wrong_period`, incompleta). |
| `--dry-run` | Calcula e imprime el diff completo, sin realizar escrituras HTTP. Igualmente exige `API_BASE_URL` y API key (hace los `GET` del diff). |
| `--force` | Publica aunque el snapshot coincida con la última corrida completa. |
| `--force-deletes` / `--allow-deletes` | Escape hatch explícito: omite el guardrail de borrados por scope (50 absolutos / 5%) y la supresión de borrados por diagnósticos de fila. **Nunca** autoriza borrados en scopes con cobertura incompleta o desconocida. |

Sin variables de entorno el comando falla limpio antes de descargar
nada, igual que `data/itcr`.

## Variables de entorno

| Variable | Uso |
| --- | --- |
| `API_BASE_URL` | Origen de la API. Se usa tal cual si termina en `/api/v1`; si no, se agrega. |
| `CLAUSTRUM_API_KEY` | Única API key de servicio (todas las universidades). Se envía en el header `x-api-key`; la API la autoriza solo por sus permisos (`catalog:write`, `offering:write`, `reviews:write`, `evaluations:write`, `read:inactive`). |

`API_BASE_URL` y una de las dos API keys son obligatorias. La API key debe
tener permiso de escritura `catalog` y `offering`, y de lectura de filas
inactivas (`includeInactive`).

## Fuentes (sin login, descubiertas en cada corrida)

1. **Guía de horarios** (`/tramites-estudiantiles`): se busca el enlace
   vigente del ancla "Publicación de la guía de horarios" (nunca se
   hardcodean file IDs), se descarga el PDF índice de Drive
   (`uc?export=download&id=...`, 200 directo) y de sus anotaciones
   `/Annots` se descargan los 6 PDF JasperReports por sede (Central,
   Atenas, Guanacaste, San Carlos, Pacífico, CFPTE). La sede y el período
   (`Periodo I - 2027`) se leen del encabezado de cada PDF. Las
   regeneraciones de la guía se detectan por cambio de `snapshotSha256`
   (skip del publisher) y por el MD5 registrado por archivo en la corrida.
2. **Planes de estudio** (`/carreras` → áreas → fichas): 35 fichas con su
   matriz sede×carrera (tabla Director/Sede de cada ficha) y enlaces a
   ~118 PDF únicos (URLs normalizadas NFC tras unquote). Cada PDF trae
   `Ref.: P_<SIGLA> <COD>-<año>`, `Carrera:`, `Grado Académico:` y cursos
   por `Nivel` con columnas Código·Materia·Créditos·Requisitos.
3. **Calendario Institucional** (vía `/tramites-estudiantiles` y
   `/calendario-institucional-y-de-procesos`, best-effort): se extraen el
   rango del cuatrimestre y las fechas de inicio/fin del período lectivo
   como `events` del término. Si no se encuentra, los eventos quedan
   vacíos (el snapshot lo refleja; el publisher no publica eventos).

## Flujo

1. **Registry**: sedes y unidades desde la matriz medida de las fichas
   (Central 19, San Carlos 14, Pacífico 12, Guanacaste 10, Atenas 5,
   CFPTE 2 = 62 combos) **más la unión de taxonomías**: toda sigla
   votada en los encabezados de los PDF de plan se registra como unidad
   (39 en la corrida medida; ACOEX/CP/DE/LI perdían la votación de su
   ficha y nunca se creaban), con los campus de la matriz de las fichas
   que la votaron y nombre del encabezado más votado (si no, el título
   de la ficha; unidades nombradas solo con el código quedan listadas
   en `catalogCoverage.units_named_by_code`). Modalidad única
   `CUATRIMESTRE` con 3 períodos, términos
   `{year, CUATRIMESTRE, 1|2|3}`. `unitCampuses` suma además las
   asociaciones implicadas por cada plan (`plan.campuses × plan.unit` —
   71 filas/39 unidades medidas); los pares unidad–sede observados solo
   en la oferta **no** se agregan: la API resuelve campus y unidad por
   separado y no exige esa asociación. Antes de publicar, la generación
   valida que toda unidad de plan/oferta exista en el registro y todo
   curso ofertado esté en `catalog.courses` (falla ruidosa si no).
2. **Catálogo**: un `study_plan` por `(carrera, código de plan)` — p. ej.
   `B06-2025` fusiona los PDF de Diplomado (niveles 1-6) y Bachillerato
   (7-11); el grado del plan es el mayor grado entre sus PDF y
   `firstLevel`, el menor nivel. `externalPlanId` es el código de plan en
   texto. Los requisitos que son lista de códigos se publican como
   relaciones `PREREQUISITE` (AND); las frases ("Niveles anteriores
   aprobados") no crean relación y se cuentan en los diagnósticos. Los
   cursos electivos de los bloques `ELECTIVA I/II...` se ubican en el
   nivel de su ranura `EL-<romano>` cuando el PDF la declara.
3. **Oferta**: la guía no trae carrera por fila; la unidad se resuelve
   desde los planes (código exacto primero, luego prefijo), filtrando por
   las sedes de la matriz, con desempate determinista para cursos
   transversales (contado como `ambiguous_unit`). Los cursos de la guía
   ausentes en todo plan se conservan como cursos de guía (`guia_only`,
   créditos 0) para no perder grupos publicados. Horarios decodificados
   `L/M/K/J/V/S/D` (K = miércoles) con formato `K de 18:00 a 21:59` y
   sesiones múltiples separadas por ` // `; sesiones inválidas o
   ausentes se cuentan como diagnósticos por scope. `groupNumber` es el
   entero del grupo (`gr1` → 1), el profesor viaja en mayúsculas tal
   cual y el aula como classroom crudo (normalización compartida).
4. **Publicación**: igual que ITCR — catálogo primero (sedes → unidades →
   modalidad → términos → cursos → sedes por unidad → planes y hijos) y
   oferta después, todo bajo `/api/v1/universities/utn`, con las mismas
   reglas de cobertura, guardrails y aislamiento por scope del publisher
   compartido. La cobertura de oferta se registra por
   `(campus, unit, term)`; una sede sin PDF descargado deja sus scopes
   incompletos y nunca borra.

## Snapshot canónico

`data/utn/data/snapshot.json` (ignorado por git vía `data/utn/.gitignore`),
mismo shape que ITCR: `registry {campuses[], modalities[]}`, `terms[]`
(con `events`), `catalog {courses, plans (levels/levelCourses/
relations/campuses), unitCampuses, coverage}`, `offerings[]` por
`(course, campus, unit, term)` con grupos anidados y `coverage[]`.
`snapshotSha256` es el SHA-256 del JSON canónico sin ese campo ni
`generatedAt` (la `university` sí entra en el hash).

## Pruebas

```bash
uv run python -m unittest discover -s tests -v
uv run ruff check src tests
```

## Integración continua (activación)

Cuando la API nueva (`/api/v1/universities/utn`) esté desplegada, la fila
de matriz del workflow semanal corre este comando por universidad:

```bash
cd data/utn
API_BASE_URL="$API_BASE_URL" CLAUSTRUM_API_KEY="$CLAUSTRUM_API_KEY" \
  uv run utn --year "$YEAR"
```

con `YEAR` = año del cuatrimestre de la guía vigente (p. ej. `2027` para
la guía I-2027) y cacheando `data/utn/data/last-published.json` por
universidad (mismo patrón que `data/itcr`).
