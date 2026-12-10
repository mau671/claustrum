# ITCR Data CLI

Extrae el catálogo y la oferta académica del Instituto Tecnológico de Costa Rica
(ITCR) desde sus fuentes públicas y los publica a través de la API REST. Todo el
flujo se ejecuta con un único comando:

```bash
uv run itcr --year 2026
```

No hay subcomandos, ni pipeline SQL, ni seeds, ni estado persistente en
`data/raw`. Cada corrida descarga todo desde cero en un directorio temporal
vacío y publica el resultado por HTTP.

El publisher (cliente, diff, snapshot y normalización) vive en el paquete
compartido `claustrum_publisher` (`data/shared`), parametrizado por el slug
de la universidad. Este pipeline fija `UNIVERSITY = "itcr"` y publica solo
bajo `/api/v1/universities/itcr` (sin rutas legacy).

## Requisitos

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)

```bash
uv sync
```

## Comando

```bash
uv run itcr --year 2026
uv run itcr --year 2026 --dry-run
```

| Opción               | Descripción                                                                 |
| -------------------- | --------------------------------------------------------------------------- |
| `--year`             | Año académico a extraer y publicar (por defecto `2026`).                    |
| `--dry-run`          | Calcula e imprime el diff completo, sin realizar escrituras HTTP.           |
| `--force`            | Publica aunque el snapshot coincida con la última corrida completa.         |
| `--force-deletes` / `--allow-deletes` | Escape hatch explícito: omite el guardrail de borrados por scope (50 absolutos / 5%) y la supresión de borrados por diagnósticos de fila. **Nunca** autoriza borrados en scopes con cobertura incompleta o desconocida. |

`--dry-run` sí ejecuta los `GET` necesarios para calcular el diff; solo omite
`POST`, `PATCH` y `DELETE`.

## Variables de entorno

| Variable       | Uso                                                             |
| -------------- | --------------------------------------------------------------- |
| `API_BASE_URL` | Origen de la API. Se usa tal cual si termina en `/api/v1`; si no, se agrega. |
| `CLAUSTRUM_API_KEY_ITCR` | API key del TEC (preferida). Se envía en el header `x-api-key`; su metadata debe declarar el claim de universidad `itcr`. |
| `CLAUSTRUM_API_KEY` | Fallback genérico si no existe `CLAUSTRUM_API_KEY_ITCR` (migración). |

`API_BASE_URL` y una de las dos API keys son obligatorias. El script falla
con un error claro si faltan. La API key debe tener permiso de escritura
`catalog` y `offering`, y de lectura de filas inactivas (`includeInactive`).

## Flujo

1. **Registry**: descarga sedes (`carga_sedes_json`), carreras por sede
   (`carga_carreras_json`) y modalidades/períodos (`cargaModalidadPeriodos`).
   Construye `campuses[]` con sus unidades y los términos
   `{year, modality, period}`.
2. **Catálogo**: descarga los planes de estudio por combinación sede-escuela y
   extrae cursos, planes, niveles, cursos por nivel y relaciones.
3. **Publicación del catálogo**: upsert por llave natural en orden de
   dependencia (sedes → unidades → modalidades → términos → cursos → sedes
   por unidad → planes → niveles → cursos por nivel → relaciones), todo bajo
   `/api/v1/universities/itcr`. La modalidad es obligatoria al crear planes
   (un plan sin modalidad no se crea y queda en `failed_writes`). La oferta
   se publica después del catálogo. Un fallo en un padre (unidad, plan,
   nivel, curso u oferta) omite sus hijos y registra el fallo en
   `failed_writes`, sin abortar los demás scopes.
4. **Oferta**: descarga `course_offer` por escuela y año y `schedule_guia` por
   combinación sede-escuela-período. La guía se consulta usando el registry de
   la corrida, no un `academic_unit/data.json` exportado de la base.
5. **Publicación de la oferta**: profesores y ofertas, con diff anidado de
   grupos, profesores por grupo y reuniones.
6. **Resumen**: conteos del registry, inserciones/actualizaciones/borrados/
   restauraciones por recurso, huecos de cobertura y profesores/cursos
   pendientes de retiro.

## Snapshot canónico

El snapshot se escribe en `data/itcr/data/snapshot.json` (ignorado por git) y
tiene llaves de negocio, sin ids ni `external_key`:

```json
{
  "generatedAt": "2026-12-08T12:00:00Z",
  "snapshotSha256": "...",
  "university": "itcr",
  "registry": {
    "campuses": [{ "code": "CA", "name": "...", "units": ["AE"] }],
    "modalities": [{ "code": "S", "periods": 2 }]
  },
  "terms": [{ "year": 2026, "modality": "S", "period": 1, "events": [] }],
  "catalog": {
    "courses": [],
    "plans": [],
    "unitCampuses": [{ "unit": "AE", "unitName": "...", "campus": "CA" }]
  },
  "offerings": [
    {
      "course": "AE1219",
      "campus": "CA",
      "unit": "AE",
      "term": { "year": 2026, "modality": "S", "period": 2 },
      "credits": 4,
      "weeklyHours": 11,
      "courseType": "CURSO UNICO",
      "groups": [
        {
          "code": 1,
          "type": "REGULAR",
          "capacity": 35,
          "professors": [{ "fullName": "..." }],
          "meetings": [
            {
              "weekday": 3,
              "startsAt": "13:00",
              "endsAt": "15:50",
              "classroom": "A4-04"
            }
          ]
        }
      ]
    }
  ],
  "coverage": [
    {
      "university": "itcr",
      "term": { "year": 2026, "modality": "S", "period": 2 },
      "campus": "CA",
      "unit": "AE",
      "complete": true
    }
  ]
}
```

`snapshotSha256` es el SHA-256 del JSON canónico del snapshot sin ese mismo
campo ni `generatedAt` (el campo `university` sí entra en el hash), y permite
verificar su integridad. El publisher aborta si `university` difiere del slug
configurado. Los grupos usan `groupNumber` **numérico** (`code` entero en el
snapshot) y las llaves del snapshot/diff van scopeadas por universidad. El
snapshot también incluye `catalogCoverage` (manifiesto de cobertura del
catálogo) y `offeringDiagnostics` (diagnósticos por scope de oferta).

## Reglas de publicación

- Toda lectura/escritura va bajo `/api/v1/universities/itcr/...`. El diff se
  calcula contra `GET ...?includeInactive=true`; para ofertas se usa además
  `include=groups`. Los grupos se crean/lookupean con `groupNumber` entero
  y `externalPlanId` viaja (y se compara en el diff) como **string**.
- `POST` inserta o restaura llaves naturales inactivas. `PATCH` actualiza.
  `DELETE` hace soft-delete con cascada. Las colecciones anidadas que la API
  expone como reemplazo (campus por unidad, campus por plan, cursos por nivel,
  relaciones y reuniones) se publican con `PUT`.
- Las colecciones planas se envían en lotes de máximo 200; las creaciones
  anidadas de ofertas y grupos usan lotes de 20. Los lotes de la API son
  todo-o-nada: ante un `ApiError` en un lote de ofertas/grupos se reintentan
  los ítems de ese chunk uno a uno (aislamiento de ítems venenosos) y los
  fallos quedan en `failed_writes`. Las respuestas de creación de ofertas se
  validan (dict con `id`); una respuesta inválida omite los hijos de esa oferta
  sin afectar a las demás.
- **Cursos y profesores nunca se borran automáticamente.** Solo se insertan,
  actualizan o restauran. Los que existen y ya no aparecen se reportan como
  “not seen”.
- Los borrados de oferta (`offering`, grupos, profesores por grupo y reuniones)
  solo se aplican para un `(university, term, campus, unit)` cuyo `coverage.complete` sea
  `true`.
- **Guardrail de borrados por scope**: si el diff de borrados de un scope
  `(university, campus, unit, term)` supera 50 en absoluto o el 5% del set activo de ese
  scope, se aplican sus escrituras sin borrado y todos sus borrados quedan
  diferidos (`blocked_scopes` con `reason: "delete_guardrail"`), sin abortar
  los demás scopes. Se reintentan en la próxima corrida. El escape hatch es
  `--force-deletes`/`--allow-deletes` (ver tabla de opciones).
- **Independencia por scope**: las ofertas se particionan por
  `(university, campus, unit, term)`. Un scope con `coverage.complete: false` se omite por
  completo y se registra (`reason: "incomplete_coverage"`); los scopes
  completos se publican igual. En un scope desconocido (sin entrada de
  cobertura) se aplican solo escrituras sin borrado
  (`reason: "unknown_coverage"`). Nunca se borran ofertas, grupos, profesores
  ni reuniones en scopes incompletos o desconocidos.
- **Diagnósticos de fila**: curso desconocido, grupo inválido o reunión
  inválida en un scope completo (`offeringDiagnostics` por scope) no abortan:
  se aplican las escrituras sin borrado de ese scope, se suprimen sus borrados
  (`reason: "row_diagnostics"`) y las reuniones se publican con POST aditivo
  en vez de PUT de reemplazo. Para no perder ofertas de cursos que solo están
  en la base (p. ej. porque el draw de su plan falló hoy), el pipeline mezcla
  los cursos existentes en la API bajo los del catálogo solo para procesar la
  oferta; si esa lectura falla se advierte y esos cursos quedan como riesgo
  residual (sus scopes quedan sucios y sin borrados).
- **Cobertura del catálogo**: `catalogCoverage` registra fallos de listado de
  unidades por sede, de listado de planes por `(campus, unit)` y de draw por
  plan. Si un listado falla, los PUT destructivos de `unitCampuses` y
  `studyPlanCampuses` usan unión aditiva (deseado ∪ actual activo) o se omiten,
  nunca borran asociaciones válidas desconocidas. El contenido de un plan
  (niveles, cursos por nivel, relaciones) solo se reemplaza si su draw fue
  obtenido.
- **Estado de publicación**: `last-published.json` solo queda completo
  (`complete: true`) cuando la corrida no tiene huecos de cobertura, scopes
  bloqueados ni escrituras fallidas y el catálogo está completo. En caso
  contrario se escribe estado parcial (`complete: false` con resúmenes) y el
  skip por snapshot sin cambios nunca se dispara, para reintentar lo diferido
  en la próxima corrida. La CLI sale con código 1 ante un éxito parcial (las
  escrituras ya aplicadas quedan en pie) y reporta scopes bloqueados con su
  `reason` y las `failed_writes`.

### Cobertura de horarios

`coverage` se registra por `(university, year, modality, period, campus, unit)`. Una
respuesta HTTP correcta con tabla vacía cuenta como cobertura completa (la
fuente dice “no hay cursos”); un error HTTP o de red cuenta como incompleta.
Los archivos o períodos vacíos no se borran.

## Pruebas

```bash
uv run python -m unittest discover -s tests -v
uv run ruff check src tests
# Paquete compartido (data/shared):
cd ../shared && uv run python -m unittest discover -s tests -v && uv run ruff check src tests
```

## Integración continua

`.github/workflows/sync-university.yml` corre semanalmente y por
`workflow_dispatch`, con una fila de matriz por universidad (hoy solo
`itcr`; las demás se agregan cuando exista su `data/<university>`). No
levanta Postgres. Ejecuta `uv run itcr --year "$YEAR"` en `data/itcr` con
`API_BASE_URL` (variable) y el secreto `CLAUSTRUM_API_KEY_ITCR`, cacheando
`data/itcr/data/last-published.json` por universidad.
