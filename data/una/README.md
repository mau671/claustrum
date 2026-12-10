# UNA Data CLI

Extrae el catálogo y la oferta académica de la Universidad Nacional de Costa
Rica (UNA) desde sus fuentes públicas y los publica a través de la API REST.
Todo el flujo se ejecuta con un único comando:

```bash
uv run una --year 2026
```

No hay subcomandos ni estado persistente entre corridas: cada corrida
descarga todo desde cero en un directorio temporal vacío y publica el
resultado por HTTP. El publisher (cliente, diff, snapshot y normalización)
vive en el paquete compartido `claustrum_publisher` (`data/shared`),
parametrizado por el slug de la universidad. Este pipeline fija
`UNIVERSITY = "una"` y publica solo bajo `/api/v1/universities/una`.

Los protocolos de cada fuente fueron medidos contra los servicios reales
(spikes de expansión UNA, diciembre 2026) y se reproducen tal cual en los
clientes de `src/infra/una_api/endpoints/`.

## Requisitos

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)

```bash
uv sync
```

## Comando

```bash
uv run una --year 2026
uv run una --year 2026 --dry-run
```

| Opción | Descripción |
| ------ | ----------- |
| `--year` | Año académico a extraer y publicar (por defecto `2026`). |
| `--dry-run` | Calcula e imprime el diff completo, sin realizar escrituras HTTP. |
| `--force` | Publica aunque el snapshot coincida con la última corrida completa. |
| `--force-deletes` / `--allow-deletes` | Escape hatch: omite el guardrail de borrados por scope (50 absolutos / 5%) y la supresión de borrados por diagnósticos de fila. **Nunca** autoriza borrados en scopes con cobertura incompleta o desconocida. |
| `--with-banner8-details` / `--no-with-banner8-details` | Enriquece cada sección con la capacidad real de Banner 8 (`p_disp_detail_sched`). Activo por defecto (ver «Capacidad» abajo); `--no-with-banner8-details` omite ese pase y publica capacidad 0. |
| `--terms` | Códigos Banner de término separados por coma (p. ej. `202610,202620`) para acotar la enumeración de oferta a esos términos. Vacío = todos los términos del año que devuelva Banner 9. |
| `--snapshot-only` (oculta) | Solo genera `data/snapshot.json`, sin exigir env de API ni publicar. Para verificación local acotada. |

`--dry-run` sí ejecuta los `GET` necesarios para calcular el diff; solo
omite `POST`, `PATCH` y `DELETE`. Sin `API_BASE_URL` o sin API key, la
corrida (también en `--dry-run`) falla limpio con un error claro antes de
descargar nada, igual que en ITCR.

## Variables de entorno

| Variable | Uso |
| -------- | --- |
| `API_BASE_URL` | Origen de la API. Se usa tal cual si termina en `/api/v1`; si no, se agrega. |
| `CLAUSTRUM_API_KEY_UNA` | API key de la UNA (preferida). Se envía en el header `x-api-key`; su metadata debe declarar el claim de universidad `una`. |
| `CLAUSTRUM_API_KEY` | Fallback genérico si no existe `CLAUSTRUM_API_KEY_UNA` (migración). |

La API key debe tener permiso de escritura `catalog` y `offering`, y de
lectura de filas inactivas (`includeInactive`).

## Fuentes y protocolos exactos

### 1. Catálogo WP — `carreras.una.ac.cr`

`GET /wp-json/wp/v2/posts?per_page=100` paginado (medido: **140 posts**,
100% con campus, grado académico y enlace DSpace en `content.rendered`),
más las taxonomías `campus` (8 términos), `grado_academico` (5) y
`categories` (61, con jerarquía `parent` facultad → escuela).

- **Campus (8)** por mapa de nombre a código Banner: Omar Dengo=`HO`,
  Benjamín Núñez=`HB`, Pérez Zeledón=`BP`, Liberia=`CL`, Nicoya=`CN`,
  Coto=`BC`, Sarapiquí=`HS`, Sede Interuniversitaria=`SA`.
- **Unidades académicas**: por post se toma la categoría más profunda
  (la escuela, nunca la facultad ancestro) y se guarda como
  `academic_unit` con código = slug estable del término WP. Como los
  slugs WP son únicos en la taxonomía, el prefijo de facultad solo se
  antepone si hubiera colisión de slug entre términos distintos (regla
  determinista en `src/domains/registry.py`). La jerarquía facultad →
  escuela queda así aplanada en la unidad; el snapshot compartido no
  tiene nivel facultad.
- Por post se extraen los handles DSpace enlazados en
  `content.rendered` (enlaces a `/handle/unadocs/<id>` o directos a
  `/bitstream/handle/unadocs/<id>/<archivo>.pdf`).

### 2. Planes DSpace — `documentos.una.ac.cr`

Solo se siguen los ítems enlazados desde los posts WP (colección de grado
`unadocs/13575`, 82 ítems medidos, más ítems de posgrado — p. ej. de la
colección `13646` — **únicamente cuando el enlace del post WP apunta
ahí**; el catálogo WP trae maestrías y doctorados y se incluyen). Nunca
se rastrean las colecciones completas.

Por ítem (`GET /handle/unadocs/{id}`) se listan sus bitstreams y se
descarga cada PDF (`/bitstream/handle/unadocs/{id}/<archivo>.pdf`),
reintentando **1 vez** cuando la descarga aborta (reto TSPD medido). Un
`study_plan` por PDF del ítem (bachillerato y licenciaturas van en PDFs
separados). `externalPlanId = "<handle>-<slug-del-archivo>"`, texto
estable derivado del nombre del bitstream.

Desviación medida respecto del User-Agent de navegador: en este host un
UA Chrome dispara el reto TSPD y el UA simple `Mozilla/5.0` no (spike 10
del INFORME UNA); se usa el UA simple con el reintento único.

Parseo del PDF (header uniforme
`NIVEL | CICLO | CÓDIGO | NOMBRE DEL CURSO | No. CRÉDITOS | HORAS T P L EI HT HD`,
algunos planes agregan columnas G/I de gira/investigación):

- Niveles = columna `NIVEL` (romanos), orden por `CICLO`; las filas de
  laboratorio sin prefijo heredan el nivel/ciclo anterior.
- Créditos = primer token numérico final; horas semanales = `HT`
  (segundo token desde el final), tolerando tokens `no`/`sí`/`3A`.
- Filas sin código (Estudios Generales genéricos `GEN`/`EST GEN`,
  «Por asignar», optativos sin código) se omiten y se **cuentan** en
  `catalogCoverage.una_diagnostics.dspace_parse.skipped_no_code`. En el
  plan medido «Por asignar» (Biotec 2026) eso fue el 82,5% de las filas
  candidatas; el resto de planes medidos estuvo entre 79% y 100% con
  código.
- **Ningún PDF trae requisitos** (0% medido): las relaciones salen del
  enriquecimiento Banner 8 (siguiente punto), nunca del PDF.
- Modalidad del plan: el publisher compartido exige modalidad para crear
  planes y la malla UNA es semestral por `CICLO`, así que todo plan se
  publica con `modality = "CICLO"` (limitación documentada: planes de
  programas trimestrales/cuatrimestrales no se distinguen en la fuente).
- Grado académico por PDF: se infiere del nombre del archivo
  (`BACH`/`LIC`/`MA`/`DOCT`/`DIPL`) y, si no, del `grado_academico` del
  post WP, normalizado al catálogo cerrado del publisher.

### 3. Requisitos y créditos — Banner 8

Por código de curso (materia + número; el sufijo de letra tipo
`QUY515L` se conserva en el código publicable y se recorta solo para la
consulta, como en el spike 11):

```
GET https://ssb.una.ac.cr/PROD/bwckctlg.p_disp_course_detail
    ?cat_term_in=<término CICLO I del año>&subj_code_in=<MAT>&crse_numb_in=<NUM>
```

con caché por código dentro de la corrida (dos pases: cursos de plan y
luego los códigos prerrequisito descubiertos, para que los stubs también
tengan créditos/nombre reales). Ritmo de 0,2 s entre requests, reintentos
con backoff acotado (3 intentos) y errores **contados, nunca fatales**:
un curso que falla conserva créditos del PDF y queda sin relaciones.

- Créditos desde `"<n>.000 Horas crédito"` (el valor Banner 8 reemplaza
  al del PDF en `defaultCredits`).
- Prerrequisitos: la expresión (`y`/`o`/paréntesis) se parsea a códigos y
  cada uno se registra como relación `PREREQUISITE`.
  **Limitación de semántica**: una disyunción pura tipo `(A o B)` se
  registra igual con ambos códigos como prerrequisitos normales — se
  pierde el «o» — y esos cursos se cuentan en
  `una_diagnostics.banner8_course_detail.disjunction_courses`.

### 4. Oferta — Banner 9 SSB (protocolo crítico)

`https://studentssb.una.ac.cr/StudentRegistrationSsb`. Por término y por
materia se **reestablece la sesión de búsqueda**
(`termSelection` → `synchronizerToken` →
`X-Synchronizer-Token` → `saveTerm` → `POST term/search` →
`classSearch`), porque la búsqueda se pega a la primera materia de la
sesión HTTP. Luego `searchResults/searchResults` pagina con
`pageMaxSize=50` dentro de esa sesión. Si los `subject` devueltos no
coinciden con el pedido, la materia se descarta y cuenta como error de
cobertura (ver «Cobertura»).

- Términos del año: `getTerms` con `offset` de página 1-indexed y
  `max=100`, filtrando por prefijo del año. Sufijo → modalidad/período:
  `10` CICLO 1, `20` CICLO 2, `95` VERANO 1, `05` TRIMESTRE 1,
  `15` TRIMESTRE 2, `25` TRIMESTRE 3, `03` CUATRIMESTRE 1,
  `13` CUATRIMESTRE 2, `23` CUATRIMESTRE 3, `00` ANUAL 1.
  Modalidades: CICLO(2), TRIMESTRE(3), CUATRIMESTRE(3), ANUAL(1),
  VERANO(1).
- Materias por término: `get_subject` paginado (`max=10`, como el spike;
  medido 202620=154 y 202610=150 materias).
- Por sección (un grupo por CRN): curso = `subject + courseNumber`
  conservando sufijos tipo `100O`; título HTML-desescapeado; profesores
  desde `faculty[]` del **nivel sección** (`"APELLIDOS, NOMBRES"` →
  `"NOMBRES APELLIDOS"`, sin usar el email como identidad); reuniones
  desde `meetingsFaculty[].meetingTime` (flags `monday`..`sunday`,
  `beginTime`/`endTime` `HHMM`→`HH:MM`, classroom `BUILDING-ROOM` si hay
  room, si no solo el edificio, si no vacío); campus por el código del
  `meetingTime` con respaldo al `campusDescription` (las secciones de
  Alajuela/Sarapiquí nunca traen código de sede en la reunión: se mapean
  por texto a `SA`/`HS`; códigos ajenos al registro — p. ej. `XL` Limón,
  que solo existe en `get_campus` y sin secciones en CICLO — quedan sin
  campus y se cuentan en `skipped_unmapped_campus`).
- **Unidad de la oferta** (Banner 9 no trae la escuela; precedencia
  plan → facultad → descripción, con telemetría por grupo en
  `offeringDiagnostics.unit_resolution`):
  1. **Membresía en planes** (fuente más fuerte): si el curso es de nivel
     en planes de exactamente una unidad WP, esa es la unidad. Para
     cursos de servicio en planes de varias unidades: (a) **afinidad de
     materia-madre** — gana la unidad cuyos planes contienen más cursos
     con el prefijo de la materia del curso ofertado (p. ej. `MAT` →
     la escuela cuyos planes incluyen más `MAT*`); si persiste el
     empate, (b) **desempate por facultad Banner 8**: se conservan solo
     las candidatas hijas de la facultad del curso.
  2. **Facultad Banner 8**: `p_disp_course_detail` trae la línea
     `<organización> División` (p. ej. `Facult. de Exactas y Naturales
     División`, `Centro de Estudios Generales División`,
     `Sede Región Chorotega División`). Se resuelve contra las unidades
     raíz WP (facultades/centros/sedes de la taxonomía) por contención
     de tokens normalizados (expande abreviaturas `Facult.`, `Inv. Doc.
     Ex. Art. CIDEA`, `Región→Regional`); exige mejor puntaje único
     ≥ 0,6. Este detalle se pide para cursos de plan **y** para los
     cursos solo-oferta (un request por par materia+dígitos).
  3. **Descripción de la materia** contra nombres de unidad WP
     normalizados por tokens (sin acentos ni stopwords): solo como
     desempate, nunca como única evidencia fuerte.
  4. **Organización Banner 8 consistente** (`banner_org`): si el crudo
     de facultad/organización de Banner 8 es un único valor en ≥ 2
     cursos con detalle exitoso de la materia (p. ej. `PROM` →
     «Órganos superiores», sin equivalente WP), se crea la unidad
     administradora del pipeline con código = materia y nombre =
     descripción Banner 9 en capitalización normal («Promoción
     Estudiantil»), con `unitCampuses` de los campus ofertados; el
     crudo queda en diagnósticos.
  5. Solo si nada resuelve: unidad derivada por código de materia, con
     la causa contada por materia en `unit_resolution.ambiguous`
     (`multi_plan_tie`, `faculty_unmapped`, `no_sources`).
- Cursos ofertados que no están en ningún plan (servicio, generales,
  optativos) **no se descartan**: se publican como cursos extra del
  catálogo con nombre del título Banner 9 y créditos de `creditHourLow`.

### 5. Capacidad — Banner 8 por CRN (opcional, activo por defecto)

`seatsAvailable` viene 100% en Banner 9, pero el total (`capacity`) no es
confiable ahí, así que **nunca** se usa `seatsAvailable` como capacidad.
Con `--with-banner8-details` (default) cada sección se enriquece con

```
GET https://ssb.una.ac.cr/PROD/bwckschd.p_disp_detail_sched?crn_in=<CRN>&term_in=<t>
```

de donde salen Capacidad/Real/Restante reales. Costo medido del pase
(antes de la corrida de verificación): latencia media 0,23 s/sección en
el spike (secuencial, n=25); con este pipeline (pool de 4 workers y
ritmo 0,2 s por worker) el costo amortizado medido en una muestra de
24 CRN reales fue **0,136 s/sección, 24/24 con capacidad y 0 errores**.
La verificación real 2026 lo confirmó: **4.838/4.838 secciones con
capacidad y 0 errores** dentro de los 34m13s totales de dos términos
(incluye el pase de facultad por curso de oferta).
Para un año completo (≈9–11 mil secciones estimadas) el pase suma
≈20–25 min. Ese costo se considera aceptable para una corrida semanal y
por eso el default es **activado**; con `--no-with-banner8-details` las
secciones quedan con capacidad 0 (el publisher compartido convierte la
ausencia en `0` en el payload, ver la prueba de contrato en
`tests/test_publisher_una.py`). Los errores de este pase se cuentan
(`crnCapacityErrors`) y no ensucian scopes: la capacidad faltante no
invalida reuniones ni profesores.

### 6. Calendario — Registro UNA

`https://www.registro.una.ac.cr/index.php/fechas-importantes`. Se
parsean los bloques por período (`I Ciclo`, `II Ciclo`, `Anual`,
`III Ciclo (Verano)` y los combinados trimestre/cuatrimestre) y se adjuntan
como `events` del término (padrón de citas, matrícula web, periodo
lectivo —segmentado en bloques combinados— y exámenes finales). Si el año
de la página no coincide con `--year`, no se adjunta ningún evento (se
reintenta la descarga una vez y se advierte por log). El publisher
compartido no publica eventos (solo viajan en el snapshot).

## Flujo

1. **Registry**: WP (posts + taxonomías), términos Banner 9 del año y
   calendario. Construye `campuses[]` (8) con sus unidades, `units[]`
   (escuelas WP) y los términos `{year, modality, period}` con eventos.
2. **Catálogo**: ítems DSpace enlazados desde WP → PDFs por plan → cursos,
   planes, niveles y cursos por nivel; enriquecimiento Banner 8 de
   créditos y relaciones `PREREQUISITE`; manifiesto `catalogCoverage`.
3. **Publicación del catálogo**: upsert por llave natural en orden de
   dependencia (sedes → unidades → modalidades → términos → cursos →
   sedes por unidad → planes → niveles → cursos por nivel → relaciones),
   todo bajo `/api/v1/universities/una`, con las mismas reglas del
   publisher compartido que ITCR (ver abajo).
4. **Oferta**: enumeración Banner 9 por término/materia, más el pase
   opcional de capacidad Banner 8 por CRN.
5. **Publicación de la oferta**: profesores y ofertas, con diff anidado de
   grupos, profesores por grupo y reuniones.
6. **Resumen**: conteos del registry, secciones por término, inserciones/
   actualizaciones/borrados/restauraciones por recurso, huecos de
   cobertura y profesores/cursos pendientes de retiro.

## Snapshot canónico

El snapshot se escribe en `data/una/data/snapshot.json` (ignorado por git,
igual que `data/itcr/data/`) y tiene llaves de negocio, sin ids:

```json
{
  "generatedAt": "2026-12-10T12:00:00Z",
  "snapshotSha256": "...",
  "university": "una",
  "registry": {
    "campuses": [{ "code": "HO", "name": "CAMPUS OMAR DENGO", "units": ["escuela-de-informatica"] }],
    "modalities": [{ "code": "CICLO", "periods": 2 }]
  },
  "terms": [{ "year": 2026, "modality": "CICLO", "period": 1, "events": [] }],
  "catalog": {
    "courses": [{ "code": "EIF401", "name": "INGENIERIA DE SISTEMAS II", "defaultCredits": 4, "defaultWeeklyHours": 8 }],
    "plans": [{ "unit": "escuela-de-informatica", "externalPlanId": "13581-bach-informatica", "name": "...", "modality": "CICLO", "academicDegree": "BACHILLERATO UNIVERSITARIO", "firstLevel": 1, "campuses": ["HO"], "levels": [], "relations": [] }],
    "unitCampuses": [{ "unit": "escuela-de-informatica", "unitName": "ESCUELA DE INFORMATICA", "campus": "HO" }]
  },
  "offerings": [
    {
      "course": "EIF401",
      "campus": "HO",
      "unit": "escuela-de-informatica",
      "term": { "year": 2026, "modality": "CICLO", "period": 2 },
      "credits": 4,
      "weeklyHours": 8,
      "courseType": "TEORIA Y LABORATORIO",
      "groups": [
        {
          "code": 1,
          "type": "TEORIA Y LABORATORIO",
          "capacity": 35,
          "professors": [{ "fullName": "PRISCILLA CARRANZA MARCHENA" }],
          "meetings": [
            { "weekday": 1, "startsAt": "13:00", "endsAt": "17:10", "classroom": "N201CL-12" }
          ]
        }
      ]
    }
  ],
  "coverage": [
    {
      "university": "una",
      "term": { "year": 2026, "modality": "CICLO", "period": 2 },
      "campus": "HO",
      "unit": "escuela-de-informatica",
      "complete": true
    }
  ]
}
```

`snapshotSha256` es el SHA-256 del JSON canónico sin ese campo ni
`generatedAt` (el `university` sí entra en el hash). Los grupos usan
`groupNumber` numérico y las llaves del snapshot/diff van scopeadas por
universidad. El snapshot también incluye `catalogCoverage` (manifiesto
del catálogo, con `una_diagnostics`) y `offeringDiagnostics` (diagnósticos
por scope de oferta y materias fallidas).

## Reglas de publicación

Son las del publisher compartido (idénticas a ITCR; el detalle vive en
`data/shared` y en el README de ITCR):

- Toda lectura/escritura va bajo `/api/v1/universities/una/...`. El diff
  se calcula contra `GET ...?includeInactive=true`; para ofertas se usa
  además `include=groups`.
- **Cursos y profesores nunca se borran automáticamente.**
- Los borrados de oferta solo se aplican para un
  `(university, term, campus, unit)` con `coverage.complete == true`.
- Guardrail de borrados por scope (50 absolutos / 5%), escape
  `--force-deletes`, independencia por scope y supresión de borrados por
  diagnósticos de fila (`skipped_invalid_group`,
  `skipped_invalid_meeting`) igual que en ITCR.
- **Cobertura UNA**: `coverage` se registra por
  `(university, campus, unit, term)` sobre los scopes observados en las
  secciones. Una respuesta exitosa sin secciones cuenta como completa;
  **si cualquier materia de un término falla** (red, WAF o mismatch de
  `subject`), todos los scopes observados de ese término quedan
  `complete: false` (las materias descartadas no se pueden atribuir a un
  scope concreto, y así el publisher nunca borra en ese término hasta la
  próxima corrida). Las materias fallidas quedan listadas en
  `offeringDiagnostics.failed_subjects`.
- Estado `last-published.json`: solo completo cuando no hay huecos,
  scopes bloqueados ni escrituras fallidas y el catálogo está completo;
  en parcial la CLI sale con código 1 y la próxima corrida reintenta.

## Verificación medida 2026 (CICLO I + II)

Corrida real de generación de snapshot acotada a los dos términos CICLO,
sin publicar:

```bash
uv run una --year 2026 --terms 202610,202620 --snapshot-only
```

Resultados medidos contra el censo de los spikes (202620: 2.412
secciones/154 materias; 202610: 2.426/150; profesor ≈99,7%;
`seatsAvailable` 100%; room ≈58%; building ≈70%):

- **Tiempo total (2 términos, con Banner 8 CRN activo): 34m13s** —
  incluye WP, 142 ítems DSpace (164 PDFs), 3.995 detalles de curso
  Banner 8 del catálogo más 625 grupos de cursos solo-oferta, el censo
  Banner 9 completo y 4.837 detalles CRN.
- **Secciones contra el censo**: 202620 = **2.412** (154 materias,
  exacto) y 202610 = **2.425** en esta corrida (2.426 en las corridas
  previas de la misma semana: una sección cambió en Banner entre
  corridas), **0 materias fallidas**. En el snapshot quedan 2.418 y
  2.411 grupos (8 secciones descartadas por grupo/duplicado inválido,
  contadas en `skipped_invalid_group`; 42 reuniones inválidas contadas
  aparte).
- **Profesor por grupo**: CICLO I 99,9% y CICLO II 99,7% (idéntico al
  censo 99,9/99,7). **Aula**: con classroom 74,0%/69,7% y con sala
  (edificio–sala) 61,8%/57,9% — el censo midió edificio 73,9/69,7 y
  sala 61,7/57,8.
- **Capacidad real Banner 8: 4.829/4.829 grupos con capacidad > 0 y
  0 errores** en el pase por CRN (con el default activado).
- Catálogo: **140 posts WP → 8 campus, 43 unidades WP, 162 planes**
  (desde 164 PDFs; 66 maestrías, 60 bachilleratos, 28 licenciaturas,
  2 doctorados, 1 diplomado, 5 sin grado inferible), **3.640 filas de
  plan con código** (1.048 sin código omitidas y contadas, 176
  duplicadas), **4.664 cursos** en el snapshot (3.995 tras el
  enriquecimiento Banner 8: 3.108 pedidos + stubs, **0 errores**, 1.149
  cursos con disyunción en prerrequisitos) y **6.684 relaciones**
  `PREREQUISITE`. 9 planes quedaron sin niveles (brochures y formatos
  de posgrado sin filas parseables), también contados.
- Oferta: **3.539 ofertas**, **268 scopes de cobertura, todos
  completos**, 669 cursos solo-oferta incorporados al catálogo,
  0 secciones sin campus mapeable.
- **Resolución de unidad por grupo (telemetría `unit_resolution`)**:
  `plan` **3.361 (69,6%)**, `facultad` **1.407 (29,1%)**,
  `descripcion` **0**, `banner_org` **61 (1,3%)**, `materia` **0**.
  Antes del resolver plan→facultad, 1.155 grupos (23,9%) caían en
  unidad derivada por materia. El residual `PROM` se modela con la
  cuarta fuente `banner_org`: Banner 8 lo clasifica consistentemente
  bajo «Órganos superiores» (sin equivalente WP) en ≥ 2 cursos, así
  que la unidad del pipeline es `PROM` / «Promoción Estudiantil» con
  relaciones en los campus ofertados (HO, HB). Las 8
  facultades/centros WP usados incluyen Estudios Generales, CIDE,
  CIDEA y las 5 facultades.
- Snapshot de verificación: `data/una/data/snapshot.json` (ignorado por
  git, sha256 `51482e3b…`). En esta corrida el calendario de Registro
  sirvió su variante sin año (warning en log, términos sin eventos);
  la adjunción de eventos está verificada aparte (4 por término CICLO
  cuando la página trae el año). El publisher no se ejercitó contra la
  API real (sin env a propósito); su contrato está cubierto por
  `tests/test_publisher_una.py`.

## Pruebas

```bash
uv run python -m unittest discover -s tests -v
uv run ruff check src tests
# Paquete compartido (data/shared):
cd ../shared && uv run python -m unittest discover -s tests -v && uv run ruff check src tests
```

Los tests de `tests/test_parsers.py` usan fixtures con salidas reales de
los spikes (líneas de planes DSpace, detalle Banner 8, `meetingTime`,
mapeo sufijo→modalidad, reorden de nombres) y `tests/test_publisher_una.py`
verifica el contrato del publisher compartido para los shapes UNA (prefijo
`/universities/una`, `externalPlanId` string, modalidad obligatoria,
`groupNumber` numérico, capacidad por defecto 0 del publisher).
