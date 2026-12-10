# Claustrum publisher (shared)

Paquete Python compartido por todos los pipelines `data/<university>` que
publican snapshots canónicos en la API de Claustrum. Extraído del publisher
original de `data/itcr`; ITCR lo consume por path (`../shared`).

## Contrato congelado (corte limpio, sin rutas legacy)

- Toda escritura/lectura del publisher ocurre bajo
  `P = /api/v1/universities/<slug>`:
  `campuses`, `academicunits` (con `campuses`, `studyplans`, `levels`,
  cursos por nivel y `relations`), `courses`, `professors`, `terms`,
  `modalities` (POST/PATCH de alta) y `offerings` (con `groups` —campo
  `groupNumber` **numérico**—, profesores por grupo y reuniones).
- `groupNumber` es un entero en JSON (creación y lookups por path). Cada
  universidad canonicaliza a `int` en su processor/snapshot (TEC:
  `int(group_code)`; futuros: UTN `gr1 -> 1`, UCR `001 -> 1`, UNA `01 -> 1`).
  La función base `canonical_group_code` devuelve `int` para `^\d+$` y para
  `^[A-Za-z]+0*\d+$`; los valores con letras intercaladas quedan como string
  y el processor de la universidad decide (guardrail). En diff/snapshot la
  llave de grupo es el entero.
- `externalPlanId` es **string** en payloads y en llaves de diff.
- La modalidad es obligatoria al crear planes de estudio (sin default en el
  servidor): un plan sin modalidad no se crea y queda registrado en
  `failed_writes`.
- API key: header `x-api-key`. Se lee `CLAUSTRUM_API_KEY_<UNI>` (slug en
  mayúsculas) y, si no existe, `CLAUSTRUM_API_KEY`. El claim de universidad
  vive en la metadata de la key y lo valida la API; el publisher solo usa
  su slug configurado.
- Snapshot: campo top-level `"university"` con el slug; entra en
  `snapshotSha256`. Los scopes de cobertura y las llaves de diff van
  scopeados por `(university, ...)` aunque el snapshot sea de una sola
  universidad. El publisher aborta si `snapshot.university` difiere del
  slug del cliente configurado.

## Módulos

| Módulo | Contenido |
| ------ | --------- |
| `claustrum_publisher.client` | `ApiClient` (requests, lotes, reintentos, `ApiError`), prefijo `/universities/<slug>` y resolución de API key por universidad. |
| `claustrum_publisher.diff` | Llaves naturales scopeadas por universidad, diff de colecciones y diff anidado de grupos/profesores/reuniones. |
| `claustrum_publisher.publisher` | `Publisher`: publicación de catálogo y oferta con cobertura incompleta sin borrados, guardrail de borrados por scope (50 absolutos / 5%), cursos/profesores nunca se borran, aislamiento por scope `(university, campus, unit, term)`, lotes y aislamiento de ítems venenosos. |
| `claustrum_publisher.snapshot` | Construcción y hash canónico del snapshot parametrizado por universidad. |
| `claustrum_publisher.text` | Normalización de texto y canonicalización de grupos (compartida por processors). |

## Desarrollo

```bash
uv run python -m unittest discover -s tests -v
uv run ruff check src tests
```
