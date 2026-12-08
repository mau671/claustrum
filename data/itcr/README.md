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

| Opción      | Descripción                                                                 |
| ----------- | --------------------------------------------------------------------------- |
| `--year`    | Año académico a extraer y publicar (por defecto `2026`).                    |
| `--dry-run` | Calcula e imprime el diff completo, sin realizar escrituras HTTP.           |

`--dry-run` sí ejecuta los `GET` necesarios para calcular el diff; solo omite
`POST`, `PATCH` y `DELETE`.

## Variables de entorno

| Variable       | Uso                                                             |
| -------------- | --------------------------------------------------------------- |
| `API_BASE_URL` | Origen de la API. Se usa tal cual si termina en `/api/v1`; si no, se agrega. |
| `CLAUSTRUM_API_KEY` | Valor enviado en el header `x-api-key`.                         |

Ambas son obligatorias. El script falla con un error claro si faltan. La API key
debe tener permiso de escritura `catalog` y `offering`, y de lectura de filas
inactivas (`includeInactive`).

## Flujo

1. **Registry**: descarga sedes (`carga_sedes_json`), carreras por sede
   (`carga_carreras_json`) y modalidades/períodos (`cargaModalidadPeriodos`).
   Construye `campuses[]` con sus unidades y los términos
   `{year, modality, period}`.
2. **Catálogo**: descarga los planes de estudio por combinación sede-escuela y
   extrae cursos, planes, niveles, cursos por nivel y relaciones.
3. **Publicación del catálogo**: upsert por llave natural en orden de
   dependencia (sedes → unidades → cursos → sedes por unidad → planes → niveles
   → cursos por nivel → relaciones → términos).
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
      "term": { "year": 2026, "modality": "S", "period": 2 },
      "campus": "CA",
      "unit": "AE",
      "complete": true
    }
  ]
}
```

`snapshotSha256` es el SHA-256 del JSON canónico del snapshot sin ese mismo
campo, y permite verificar su integridad.

## Reglas de publicación

- El diff se calcula contra `GET ...?includeInactive=true`; para ofertas se usa
  además `include=groups`.
- `POST` inserta o restaura llaves naturales inactivas. `PATCH` actualiza.
  `DELETE` hace soft-delete con cascada. Las colecciones anidadas que la API
  expone como reemplazo (campus por unidad, campus por plan, cursos por nivel,
  relaciones y reuniones) se publican con `PUT`.
- Las colecciones se envían en lotes de máximo 200 y son todo-o-nada.
- **Cursos y profesores nunca se borran automáticamente.** Solo se insertan,
  actualizan o restauran. Los que existen y ya no aparecen se reportan como
  “not seen”.
- Los borrados de oferta (`offering`, grupos, profesores por grupo y reuniones)
  solo se aplican para un `(term, campus, unit)` cuyo `coverage.complete` sea
  `true`.
- **Guardrail de borrados**: si el diff de borrados supera 50 en absoluto o el
  5% del set activo, el proceso aborta sin escribir el scope de oferta. No
  existe ningún override ni variable de entorno para saltarlo. Un retiro masivo
  legítimo se resuelve retirando el término, la sede o la unidad en el catálogo.
- Si cualquier entrada de `coverage` tiene `complete: false`, el proceso aborta
  la publicación de la oferta, reporta los huecos y sale con código distinto de
  cero. Tampoco escribe profesores en ese scope.

### Cobertura de horarios

`coverage` se registra por `(year, modality, period, campus, unit)`. Una
respuesta HTTP correcta con tabla vacía cuenta como cobertura completa (la
fuente dice “no hay cursos”); un error HTTP o de red cuenta como incompleta.
Los archivos o períodos vacíos no se borran.

## Pruebas

```bash
uv run python -m unittest discover -s tests -v
uv run ruff check src
```

## Integración continua

`.github/workflows/sync-itcr.yml` corre semanalmente y por `workflow_dispatch`.
No levanta Postgres. Ejecuta `uv run itcr --year "$YEAR"` con los secretos
`API_BASE_URL` y `CLAUSTRUM_API_KEY`.
