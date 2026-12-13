# Limpieza de reseñas sin aporte

Este directorio contiene la lista congelada de reseñas cuyo comentario no
aporta información y el contexto para reproducir la decisión.

## Archivos

- `low-value-review-ids.json`: snapshot aprobado de las 24.747 reseñas de
  producción del 2026-12-13.
  - `hide` (3.785): reseñas públicas cuyo comentario no aporta. Se marcan
    `rejected`; **no se borran**.
  - `allow` (25): casos límite con algún dato de curso, conducta, facilidad,
    logística o resultado afectivo. Se quedan como están.
  - `moderation` (18): insultos o acoso. No se ocultan automáticamente; siguen
    el flujo de moderación.
  - `skip` (14): 7 `Ninguno` ya inactivos, 5 pruebas ya rechazadas y las 3
    pendientes.

## Clasificador

La regla vive en tres implementaciones que deben mantenerse sincronizadas:

- `apps/api/src/domain/reviewQuality.ts`
- `apps/web/src/lib/professor-reviews/comment-quality.ts`
- `data/reviews/src/reviews/processing/comment_value.py`

Es determinista, sin red y sin IA externa. Versión actual:
`COMMENT_QUALITY_VERSION = 2`. Cualquier cambio de léxico, regla o umbral debe
subir la versión y recalcular los scores con `--recalibrate --scores-only`.

El nivel `no-aporte` exige que no haya ningún aspecto académico, pedagógico, de
carga, apoyo, organización, trato ni logística, y que no haya detalle concreto.
Si hay duda, cae en `aporta-poco` (lado seguro). La v2 distingue un tema suelto
(`quices`) de una descripción (`quices difíciles`, `deja 3 quices`): un tema sin
contexto no alcanza `aporta`.

## Comandos

```bash
# Ver la distribución y la lista de rechazo sin escribir nada
pnpm exec tsx scripts/review-quality.ts --dry-run
```

```bash
# Canario en producción: 1.000 scores y 1.000 rechazos
pnpm exec tsx scripts/review-quality.ts --prod --limit 1000

# Corrida completa (backfill + rechazo)
pnpm exec tsx scripts/review-quality.ts --prod

# Recalibrar scores existentes sin tocar estados
pnpm exec tsx scripts/review-quality.ts --prod --recalibrate --scores-only
```

El comando hace dos fases internas: completa `comment_quality_score` y luego
marca `rejected` la lista congelada. Vuelve a clasificar cada comentario antes
de rechazarlo: si una fila de la lista ya no clasifica como `no-aporte`, se omite
y se reporta. La lista nunca puede ocultar una reseña útil por estar
desactualizada.

## Orden de despliegue

1. `pnpm run db:migrate -- --dry-run` y luego `pnpm run db:migrate -- --prod`.
   La migración `0193` es aditiva y tarda menos de un segundo en 25k filas.
2. Desplegar la API. La consulta de moderación y los `INSERT` ya escriben
   `comment_quality_score`; si la API se despliega antes que la migración, esas
   consultas fallan.
3. `pnpm exec tsx scripts/review-quality.ts --prod`.

El backfill escribe un `audit_event` por fila (≈55 MB para las 24.747 filas) y
actualiza `updated_at`; queda etiquetado con `app.actor_source='backfill'`.

## Efecto en producción

Marcar `rejected`:

- conserva la fila y su historial;
- la saca del listado público y de los promedios (igual que ocultarla);
- permite restaurarla con la moderación normal;
- deja `reviewed_at = NOW()`, `reviewed_by = NULL` y
  `moderation_note = 'Sin aporte informativo (clasificador v1)'`.

El promedio global de calidad pasa de 7,808 a 7,756. Hay 499 profesores con al
menos 5 reseñas cuyo promedio cambia; el caso extremo baja 1,84 puntos. Si se
prefiere conservar los promedios, la alternativa es mantener las filas
`approved` y ocultar solo el texto en la lectura pública, lo que requiere un
cambio adicional de lectura/UI.
