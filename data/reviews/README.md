# Reviews Import

Proyecto Python con `uv` para importar reseñas de MisProfesores y asociarlas a profesores/cursos de la base local.

## Estructura

- `main.py`: entrypoint único del repo.
- `src/reviews/`: lógica de descarga, matching, procesamiento y auditoría.
- `data/state/`: estado e índices idempotentes.
  - `downloads/index.json`
  - `matching/professors.json`
  - `matching/unmatched.json`
  - `matching/decisions.json`
  - `matching/manual/*.json`
  - `courses/decisions.json`
  - `courses/variations.json`
- `data/raw/professors/{professor_id}/source-{source_id}/pages/page-XXX.json`: snapshots crudos.
- `data/raw/candidates/{source_id}/pages/page-XXX.json`: evidencia temporal de perfiles no confirmados.
- `data/processed/professors/{professor_id}/source-{source_id}/pages/page-XXX.json`: salida normalizada por página.
- `data/processed/reports/`: reportes del procesamiento.
- `data/reports/professors/`: auditorías de matching.
- `src/reviews/publisher/`: cliente HTTP que publica reseñas normalizadas en `POST /api/v1/reviews`.

## Configuración de base de datos

El pipeline lee el catálogo (`professor`, `course`, `course_offering*`) con `psql`
directo contra `DATABASE_URL`. Ya no usa Supabase CLI ni necesita `supabase start`.

Orden de resolución de la URL:

1. `DATABASE_URL` (o `LOCAL_DB_URL`) del entorno.
2. `.env.dev`, luego `.env` y `.env.prod` en la raíz del workspace.
3. `postgresql://postgres:postgres@127.0.0.1:54322/postgres` como último recurso.

Para local: `pnpm run db:start && pnpm run db:migrate && pnpm run db:seed`.

## Comandos

```bash
uv run reviews-match
```

Genera `data/state/matching/professors.json`, `unmatched.json` y `decisions.json`.

```bash
uv run reviews-download
```

Descarga reseñas confirmadas de forma idempotente. Siempre revisa la página 1 y sigue hacia atrás hasta encontrar solapamiento conocido.

```bash
uv run reviews-download --include-unmatched --candidate-pages 2
```

Descarga evidencia limitada para perfiles unmatched en `data/raw/candidates/`.

```bash
uv run reviews-process --publish
```

Procesa `data/raw/professors/` hacia `data/processed/professors/` y publica las reseñas listas en `POST /api/v1/reviews`. Usa `--dry-run` para construir los payloads sin enviar nada.

Cada reseña procesada incluye `comment_quality_tier`, `comment_quality_score`,
`comment_quality_version` y `comment_quality_reasons`. El clasificador
determinista vive en `src/reviews/processing/comment_value.py` (sin red ni
servicios externos) y marca `no-aporte` cuando el comentario no describe
método, evaluación, carga, apoyo, organización, trato ni logística. Esas filas
quedan como `incomplete` con la nota `comment_no_aporte` y no se publican; el
publisher vuelve a comprobarlo como defensa en profundidad. El contador
`comment_no_aporte` aparece en `data/processed/reports/summary.json`.

Puedes validar los fixtures del clasificador sin publicar nada:

```bash
cd data/reviews
PYTHONPATH=src .venv/bin/python -m reviews.processing.comment_value
```

```bash
uv run reviews-import --professor-id 278 --complete-history --publish --no-openrouter
```

Descarga y procesa uno o varios profesores confirmados. `--complete-history` y `--publish` son opcionales y se activan manualmente. Con `--publish`, las reseñas se envían a la API.

```bash
uv run reviews-refresh-matches
```

Scrapea profesores, aplica matches automáticos y manuales, descarga evidencia limitada para unmatched, rematchea usando evidencia de cursos y ejecuta auditoría sin procesar reseñas.

```bash
uv run reviews-refresh-matches --update-reviews
```

Hace lo anterior y además actualiza reseñas crudas confirmadas de forma idempotente.

```bash
uv run reviews-audit
```

Audita matches existentes contra la evidencia.

```bash
uv run reviews-sync --include-unmatched --publish
```

Ejecuta el flujo completo: matching, evidencia unmatched, rematch, descarga, procesamiento y publicación por API.

```bash
uv run reviews-sync-daily               # Python directo
pnpm run sync:reviews                   # Tarea diaria unificada (detecta, descarga, procesa y publica)
pnpm run sync:reviews -- --dry-run      # Vista previa sin descargar ni publicar
pnpm run sync:reviews -- --prod         # Publica contra la API de producción
pnpm run sync:reviews -- --skip-summaries  # Omite la fase de AI summaries
pnpm run sync:reviews -- --push-branch mi-rama  # Rama destino del push (default: development)
pnpm exec tsx scripts/check-llm-models.ts   # Verifica los modelos LLM configurados
```

### Modelos LLM

El matching de cursos usa OpenRouter y los resúmenes usan el CLI de `opencode` con un modelo free del provider `opencode`. Todo se puede sobreescribir por entorno:

| Variable | Default | Uso |
| --- | --- | --- |
| `OPENROUTER_API_KEY` | — | Requerida para el matching con LLM |
| `OPENROUTER_API_URL` | `https://openrouter.ai/api/v1/chat/completions` | Endpoint alternativo/proxy |
| `COURSE_MATCH_MODELS` | `nvidia/nemotron-3-ultra-550b-a55b:free, baidu/ernie-5.5-flash-preview:free, particle-ai/particle-1:free, nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` | Lista de modelos en orden de fallback |
| `OPENROUTER_TIMEOUT_SECONDS` | `20` | Timeout por llamada |
| `OPENROUTER_ATTEMPTS` | número de modelos | Intentos totales entre la lista |
| `REVIEW_SUMMARY_MODEL` | `opencode/deepseek-v4.1-flash-free` | Modelo de los resúmenes |
| `REVIEW_SUMMARY_AGENT` | `professor-reviews-summarizer` | Agente de OpenCode |
| `REVIEW_SUMMARY_TIMEOUT_MS` | `45000` | Timeout por profesor |
| `REVIEW_SUMMARY_CONCURRENCY` | `16` | Profesores en paralelo |
| `REVIEW_SUMMARY_MIN_REVIEWS` | `10` | Mínimo de reseñas aprobadas |
| `REVIEW_SUMMARY_MIN_NEW` | `5` | Mínimo de reseñas nuevas desde el último resumen |
| `OPENCODE_BIN` | `opencode` | Binario del CLI |
| `SYNC_PUSH_BRANCH` | `development` | Rama del push automático |
| `SYNC_SKIP_SUMMARIES` / `SYNC_NO_OPENROUTER` | `0` | Equivalentes a los flags |

Los mismos valores se pueden pasar por flag (`--model`, `--llm-timeout`, `--llm-attempts`, `--timeout-ms`, `--concurrency`, `--min-reviews`, `--min-new`, `--push-branch`). El modelo usado se guarda en `professor_review_summary.model_used` en cada ejecución (la columna es nullable y no tiene default).

Para usar los modelos free de `opencode` el provider debe estar habilitado en la configuración de OpenCode. Una política `provider.use` que solo permita `opencode-go` los oculta del catálogo y el script `scripts/check-llm-models.ts` lo reporta como `MISS`.

Sincronización diaria rápida basada en snapshot del directorio de ITCR. En una única llamada HTTP (~1.5s) calcula si hubo incremento en el contador de reseñas de algún profesor (`m`), descarga y procesa únicamente los perfiles con cambios, y publica las reseñas resultantes por API.

## Publicación por API

El publisher envía `POST /api/v1/reviews` en lotes de 200 con el header `x-api-key`. Requiere:

| Variable | Uso |
| --- | --- |
| `API_BASE_URL` | Origen de la API. Se usa tal cual si termina en `/api/v1`; si no, se agrega. |
| `CLAUSTRUM_API_KEY` | API key de servicio con permiso `reviews:write`. |

Cada payload incluye `professorId`, `professorName` opcional, `courseCodes`, `term`, comentario, scores, asistencia, nota, engagement, tags y `createdAt`. No se envían `source`, `sourceKey` ni `importKey`: el servidor calcula el `content_hash` y deduplica por él. Los reintentos con backoff exponencial solo aplican a `429` y `5xx`; un `409 ProfessorAmbiguousError` imprime los candidatos y aborta la corrida para que se resuelva con un `professorId` explícito. `--dry-run` construye los lotes sin hacer `POST`.

## Idempotencia

Cada reseña cruda incluye `source_review_id`, derivado de `Reportar-Comentario_*` cuando existe. Si no existe, se usa un hash estable de fecha, curso, comentario y scores. El índice global está en `data/state/downloads/index.json`, mientras que cada perfil tiene su propio `data/raw/.../index.json`.

La idempotencia de la importación vive en el servidor: `professor_review.content_hash` se calcula a partir del contenido de la reseña y el `POST` reactiva una fila inactiva con el mismo hash. El publisher no lee ni escribe `import_key` ni archivos SQL.
