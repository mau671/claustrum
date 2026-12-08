import * as Effect from "effect/Effect";
import { HttpApiBuilder } from "effect/http-api";
import * as HttpServerRequest from "effect/http/HttpServerRequest";
import * as HttpServerResponse from "effect/http/HttpServerResponse";
import * as Option from "effect/Option";
import * as Schema from "effect/Schema";

import { ClaustrumApi } from "../api/index";
import {
  CurrentApiKey,
  CurrentUser,
  requireApiKeyWrite,
  requireModeratorSession,
} from "../domain/Auth";
import {
  type EvaluationCourseItem,
  type EvaluationDetail,
  type EvaluationFields,
  type EvaluationFileRef,
  type EvaluationImportResult,
  type EvaluationItem,
  type EvaluationSearchRow,
  type EvaluationTermItem,
  EvaluationImportBatch,
  formatFileName,
  validateEvaluationFields,
  validateUploadFields,
} from "../domain/Evaluations";
import { ApiEnv } from "../domain/Reviews";
import {
  BadRequestError,
  ForbiddenError,
  InternalServerError,
  NotFoundError,
  UnauthorizedError,
} from "../domain/Users";
import { WriteServerError, WriteValidationError } from "../domain/Writes";
import { toIsoString } from "../lib/date";
import { verifyTurnstileToken } from "../lib/security";
import { Database, type SqlClient } from "../services/Database";
import { Storage, type StorageService } from "../services/Storage";
import { resolveCourseCodes, resolveProfessor, resolveTermId } from "./referenceSupport";
import { mapTransaction, runBatch } from "./writeSupport";

interface EvaluationDbRow {
  readonly id: number | string;
  readonly course_id: number | string;
  readonly course_code: string;
  readonly course_name: string;
  readonly term_id: number | string | null;
  readonly professor_id: number | string | null;
  readonly type: string;
  readonly number: number | string | null;
  readonly name: string | null;
  readonly coordinated: boolean;
  readonly answers_included: boolean;
  readonly answers_separate: boolean;
  readonly file_key: string;
  readonly file_size: number | string;
  readonly answer_file_key: string | null;
  readonly status: string;
  readonly created_at: unknown;
  readonly term_display_name: string | null;
  readonly professor_name: string | null;
  readonly note?: string | null;
  readonly extraordinary: boolean;
  readonly variant: number | string | null;
}

interface EvaluationSearchDbRow extends EvaluationDbRow {
  readonly total_count: number | string;
}

interface ExistingEvaluationRow {
  readonly id: number | string;
  readonly status: string;
  readonly is_active: boolean;
}

interface EvaluationFileRow {
  readonly id: number | string;
  readonly status: string;
  readonly file_key: string;
  readonly answer_file_key?: string | null;
  readonly type: string;
  readonly number: number | string | null;
  readonly name: string | null;
  readonly course_code: string;
  readonly extraordinary: boolean;
  readonly variant: number | string | null;
}

interface PreparedImportItem {
  readonly courseId: number;
  readonly termId: number | null;
  readonly professorId: number | null;
  readonly fields: EvaluationFields;
  readonly file: EvaluationFileRef;
  readonly answerFile: EvaluationFileRef | null;
  readonly fileSha256: string;
}

const MAX_PDF_SIZE = 10 * 1024 * 1024;
const SHA256_PATTERN = /^[0-9a-f]{64}$/i;

function mapEvaluationRow(r: EvaluationDbRow): EvaluationItem {
  return {
    id: Number(r.id),
    course_id: Number(r.course_id),
    course_code: r.course_code,
    course_name: r.course_name,
    term_id: r.term_id !== null ? Number(r.term_id) : null,
    professor_id: r.professor_id !== null ? Number(r.professor_id) : null,
    type: r.type,
    number: r.number !== null ? Number(r.number) : null,
    name: r.name ?? null,
    coordinated: Boolean(r.coordinated),
    answers_included: Boolean(r.answers_included),
    answers_separate: Boolean(r.answers_separate),
    file_key: r.file_key,
    file_size: Number(r.file_size),
    answer_file_key: r.answer_file_key ?? null,
    status: r.status,
    created_at: toIsoString(r.created_at) ?? "",
    term_display_name: r.term_display_name ?? null,
    professor_name: r.professor_name ?? null,
    extraordinary: Boolean(r.extraordinary),
    variant: r.variant !== null ? Number(r.variant) : null,
  };
}

function parseNullableNumber(value: unknown): number | null {
  if (typeof value !== "string" || value.trim() === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : Number.NaN;
}

function isPdfFile(file: File): boolean {
  return file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
}

async function sha256Hex(data: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(digest))
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("");
}

function toEvaluationResult(
  row: ExistingEvaluationRow,
  created: boolean,
  restored: boolean,
  fileSha256: string,
): EvaluationImportResult {
  return {
    id: Number(row.id),
    created,
    restored,
    status: row.status,
    fileSha256,
  };
}

function validateFileRef(file: EvaluationFileRef, field: string): string | null {
  if (file.key.trim() === "") {
    return `${field}.key es requerido`;
  }
  if (!SHA256_PATTERN.test(file.sha256)) {
    return `${field}.sha256 debe ser un SHA-256 hexadecimal de 64 caracteres`;
  }
  if (!Number.isInteger(file.size) || file.size <= 0) {
    return `${field}.size debe ser un entero positivo`;
  }
  if (file.size > MAX_PDF_SIZE) {
    return `${field}.size excede el limite de 10 MB`;
  }
  return null;
}

function normalizeFileRef(file: EvaluationFileRef): EvaluationFileRef {
  return {
    key: file.key.trim(),
    sha256: file.sha256.toLowerCase(),
    size: file.size,
  };
}

function uploadMessage(existing: { created: boolean; restored: boolean }): string {
  if (existing.created) return "Evaluacion subida correctamente";
  if (existing.restored) return "Evaluacion restaurada correctamente";
  return "La evaluacion ya existe";
}

export const EvaluationsHandlers = HttpApiBuilder.group(ClaustrumApi, "evaluations", (handlers) =>
  Effect.gen(function* () {
    const sql = (yield* Database) as SqlClient;
    const storage = (yield* Storage) as StorageService;

    const lookupByHash = (
      fileSha256: string,
    ): Effect.Effect<ExistingEvaluationRow | null, InternalServerError> =>
      Effect.gen(function* () {
        const rows = yield* sql<ExistingEvaluationRow>`
            SELECT id, status::TEXT AS status, is_active
            FROM public.course_evaluations
            WHERE file_sha256 = ${fileSha256}
            LIMIT 1
          `.pipe(
          Effect.mapError(
            (e) =>
              new InternalServerError({
                error: `Database error: ${e.message}`,
              }),
          ),
        );
        return rows[0] ?? null;
      });

    const reactivate = (
      id: number | string,
    ): Effect.Effect<ExistingEvaluationRow, InternalServerError> =>
      Effect.gen(function* () {
        const rows = yield* sql<ExistingEvaluationRow>`
            UPDATE public.course_evaluations
            SET is_active = TRUE,
                deactivated_at = NULL,
                updated_at = NOW()
            WHERE id = ${id}
            RETURNING id, status::TEXT AS status, is_active
          `.pipe(
          Effect.mapError(
            (e) =>
              new InternalServerError({
                error: `Database error: ${e.message}`,
              }),
          ),
        );
        if (!rows[0]) {
          return yield* new InternalServerError({
            error: "No se pudo restaurar la evaluacion",
          });
        }
        return rows[0];
      });

    const verifyTurnstile = (
      token: string,
      webReq: Request,
    ): Effect.Effect<void, BadRequestError | InternalServerError> =>
      Effect.gen(function* () {
        const envOpt = yield* Effect.serviceOption(ApiEnv);
        if (envOpt._tag === "None" || !envOpt.value.TURNSTILE_SECRET_KEY) {
          return yield* new InternalServerError({
            error: "Turnstile no esta configurado en el servidor",
          });
        }

        const remoteIp =
          webReq.headers.get("CF-Connecting-IP") || webReq.headers.get("cf-connecting-ip") || null;

        const isHuman = yield* Effect.tryPromise({
          try: () => verifyTurnstileToken(token, envOpt.value, remoteIp),
          catch: (e) =>
            new BadRequestError({
              error: `Turnstile verification failed: ${e instanceof Error ? e.message : String(e)}`,
            }),
        });

        if (!isHuman) {
          return yield* new BadRequestError({
            error: "No se pudo verificar el captcha",
          });
        }
      });

    const uploadEvaluation = (webReq: Request) =>
      Effect.gen(function* () {
        const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
        const user = Option.getOrNull(yield* Effect.serviceOption(CurrentUser));

        if (apiKey) {
          yield* requireApiKeyWrite("evaluations");
        } else if (user?.banned) {
          return yield* new ForbiddenError({
            error: "Cuenta suspendida",
            reason: user.banReason ?? null,
          });
        }

        const formData = yield* Effect.tryPromise({
          try: () => webReq.formData(),
          catch: () => new BadRequestError({ error: "Invalid form data" }),
        });

        const evaluationFile = formData.get("evaluationFile");
        const answersFile = formData.get("answersFile");

        if (!(evaluationFile instanceof File) || !isPdfFile(evaluationFile)) {
          return yield* new BadRequestError({
            error: "Se requiere un archivo PDF valido",
          });
        }

        if (evaluationFile.size > MAX_PDF_SIZE) {
          return yield* new BadRequestError({
            error: "El archivo excede el limite de 10 MB",
          });
        }

        const rawName = formData.get("name");
        const validation = validateUploadFields({
          courseId: parseNullableNumber(formData.get("courseId")),
          termId: parseNullableNumber(formData.get("termId")),
          professorId: parseNullableNumber(formData.get("professorId")),
          type: formData.get("type"),
          number: parseNullableNumber(formData.get("number")),
          name: typeof rawName === "string" ? rawName : null,
          coordinated: formData.get("coordinated") === "true",
          answersIncluded: formData.get("answersIncluded") === "true",
          answersSeparate: formData.get("answersSeparate") === "true",
          extraordinary: formData.get("extraordinary") === "true",
          variant: parseNullableNumber(formData.get("variant")),
        });

        if (!validation.valid) {
          return yield* new BadRequestError({ error: validation.error });
        }

        const payload = validation.data;

        if (!apiKey) {
          const rawToken = formData.get("turnstileToken");
          const turnstileToken = typeof rawToken === "string" ? rawToken.trim() : "";
          if (!turnstileToken) {
            return yield* new BadRequestError({
              error: "turnstileToken es requerido",
            });
          }
          yield* verifyTurnstile(turnstileToken, webReq);
        }

        if (payload.answersSeparate && !(answersFile instanceof File)) {
          return yield* new BadRequestError({
            error: "Debes adjuntar el archivo de respuestas",
          });
        }

        if (answersFile instanceof File) {
          if (!isPdfFile(answersFile)) {
            return yield* new BadRequestError({
              error: "El archivo de respuestas debe ser PDF",
            });
          }
          if (answersFile.size > MAX_PDF_SIZE) {
            return yield* new BadRequestError({
              error: "El archivo de respuestas excede el limite de 10 MB",
            });
          }
        }

        const evaluationBuffer = yield* Effect.tryPromise({
          try: () => evaluationFile.arrayBuffer(),
          catch: () => new BadRequestError({ error: "No se pudo leer el archivo PDF" }),
        });
        const fileSha256 = yield* Effect.tryPromise({
          try: () => sha256Hex(evaluationBuffer),
          catch: () => new InternalServerError({ error: "No se pudo calcular el SHA-256" }),
        });

        const existing = yield* lookupByHash(fileSha256);
        if (existing) {
          if (existing.is_active) {
            return {
              success: true,
              message: uploadMessage({ created: false, restored: false }),
              ...toEvaluationResult(existing, false, false, fileSha256),
            };
          }

          const restored = yield* reactivate(existing.id);
          return {
            success: true,
            message: uploadMessage({ created: false, restored: true }),
            ...toEvaluationResult(restored, false, true, fileSha256),
          };
        }

        const fileKey = `evaluations/${payload.courseId}/${crypto.randomUUID()}.pdf`;
        let answersKey: string | null = null;
        let answersSha256: string | null = null;
        let answersSize: number | null = null;

        yield* storage
          .put(fileKey, evaluationBuffer, {
            contentType: "application/pdf",
          })
          .pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Storage upload error: ${e.message}`,
                }),
            ),
          );

        if (payload.answersSeparate && answersFile instanceof File) {
          const answersBuffer = yield* Effect.tryPromise({
            try: () => answersFile.arrayBuffer(),
            catch: () => new BadRequestError({ error: "No se pudo leer el archivo de respuestas" }),
          });
          answersSha256 = yield* Effect.tryPromise({
            try: () => sha256Hex(answersBuffer),
            catch: () => new InternalServerError({ error: "No se pudo calcular el SHA-256" }),
          });
          answersSize = answersFile.size;
          answersKey = `evaluations/${payload.courseId}/${crypto.randomUUID()}_answers.pdf`;
          yield* storage
            .put(answersKey, answersBuffer, {
              contentType: "application/pdf",
            })
            .pipe(
              Effect.mapError(
                (e) =>
                  new InternalServerError({
                    error: `Storage upload error: ${e.message}`,
                  }),
              ),
            );
        }

        const status = apiKey ? "approved" : "pending";

        const insertedRows = yield* sql<ExistingEvaluationRow>`
            INSERT INTO public.course_evaluations (
              course_id, term_id, professor_id, type, number,
              name, coordinated, answers_included, answers_separate,
              file_key, file_size, file_sha256, answer_file_key, answer_file_size, answer_file_sha256,
              extraordinary, variant, status
            ) VALUES (
              ${payload.courseId},
              ${payload.termId},
              ${payload.professorId},
              ${payload.type},
              ${payload.number},
              ${payload.name},
              ${payload.coordinated},
              ${payload.answersIncluded},
              ${payload.answersSeparate},
              ${fileKey},
              ${evaluationFile.size},
              ${fileSha256},
              ${answersKey},
              ${answersSize},
              ${answersSha256},
              ${payload.extraordinary},
              ${payload.variant},
              ${status}
            )
            ON CONFLICT (file_sha256) WHERE file_sha256 IS NOT NULL DO NOTHING
            RETURNING id, status::TEXT AS status, is_active
          `.pipe(
          Effect.mapError(
            (e) =>
              new InternalServerError({
                error: `Database insertion error: ${e.message}`,
              }),
          ),
          Effect.tapError(() =>
            Effect.gen(function* () {
              yield* storage.delete(fileKey).pipe(Effect.ignore);
              if (answersKey) {
                yield* storage.delete(answersKey).pipe(Effect.ignore);
              }
            }),
          ),
        );

        if (insertedRows[0]) {
          return {
            success: true,
            message: uploadMessage({ created: true, restored: false }),
            ...toEvaluationResult(insertedRows[0], true, false, fileSha256),
          };
        }

        yield* storage.delete(fileKey).pipe(Effect.ignore);
        if (answersKey) {
          yield* storage.delete(answersKey).pipe(Effect.ignore);
        }

        const raced = yield* lookupByHash(fileSha256);
        if (!raced) {
          return yield* new InternalServerError({
            error: "No se pudo registrar la evaluacion",
          });
        }

        if (raced.is_active) {
          return {
            success: true,
            message: uploadMessage({ created: false, restored: false }),
            ...toEvaluationResult(raced, false, false, fileSha256),
          };
        }

        const restored = yield* reactivate(raced.id);
        return {
          success: true,
          message: uploadMessage({ created: false, restored: true }),
          ...toEvaluationResult(restored, false, true, fileSha256),
        };
      });

    const importEvaluations = (webReq: Request) =>
      Effect.gen(function* () {
        yield* requireApiKeyWrite("evaluations");

        const body = yield* Effect.tryPromise({
          try: () => webReq.json(),
          catch: () => new BadRequestError({ error: "JSON invalido" }),
        });

        const payload = yield* Schema.decodeUnknownEffect(EvaluationImportBatch)(body).pipe(
          Effect.mapError(
            (e) =>
              new BadRequestError({
                error: "Payload de evaluaciones invalido",
                details: String(e),
              }),
          ),
        );

        const prepared: PreparedImportItem[] = [];

        for (let index = 0; index < payload.length; index++) {
          const item = payload[index];
          const basePath = `/evaluations[${index}]`;

          const fieldsValidation = validateEvaluationFields({
            type: item.type,
            number: item.number ?? null,
            name: item.name ?? null,
            coordinated: item.coordinated ?? false,
            answersIncluded: item.answersIncluded ?? false,
            answersSeparate: item.answersSeparate ?? false,
            extraordinary: item.extraordinary ?? false,
            variant: item.variant ?? null,
          });
          if (!fieldsValidation.valid) {
            return yield* new WriteValidationError({
              error: fieldsValidation.error,
              path: basePath,
            });
          }
          const fields = fieldsValidation.data;

          const file = normalizeFileRef(item.file);
          const fileError = validateFileRef(file, `${basePath}.file`);
          if (fileError) {
            return yield* new WriteValidationError({ error: fileError, path: basePath });
          }

          const answerFile = item.answerFile ? normalizeFileRef(item.answerFile) : null;
          if (answerFile) {
            const answerError = validateFileRef(answerFile, `${basePath}.answerFile`);
            if (answerError) {
              return yield* new WriteValidationError({ error: answerError, path: basePath });
            }
          }

          if (fields.answersSeparate && !answerFile) {
            return yield* new WriteValidationError({
              error: "answerFile es requerido cuando answersSeparate es true",
              path: basePath,
            });
          }

          const fileHead = yield* storage.head(file.key).pipe(
            Effect.mapError(
              (e) =>
                new WriteServerError({
                  error: `Storage error: ${e.message}`,
                }),
            ),
          );
          if (!fileHead) {
            return yield* new WriteValidationError({
              error: `El archivo no existe en R2: ${file.key}`,
              path: `${basePath}.file`,
            });
          }
          if (fileHead.size !== file.size) {
            return yield* new WriteValidationError({
              error: "El tamaño del archivo no coincide con el objeto de R2",
              path: `${basePath}.file`,
            });
          }

          if (answerFile) {
            const answerHead = yield* storage.head(answerFile.key).pipe(
              Effect.mapError(
                (e) =>
                  new WriteServerError({
                    error: `Storage error: ${e.message}`,
                  }),
              ),
            );
            if (!answerHead) {
              return yield* new WriteValidationError({
                error: `El archivo de respuestas no existe en R2: ${answerFile.key}`,
                path: `${basePath}.answerFile`,
              });
            }
            if (answerHead.size !== answerFile.size) {
              return yield* new WriteValidationError({
                error: "El tamaño del archivo de respuestas no coincide con el objeto de R2",
                path: `${basePath}.answerFile`,
              });
            }
          }

          const courses = yield* mapTransaction(
            resolveCourseCodes(sql, [item.courseCode]),
            `${basePath}.courseCode`,
          );
          const courseId = courses[0].id;

          const termId = item.term
            ? yield* mapTransaction(resolveTermId(sql, item.term), `${basePath}.term`)
            : null;

          const hasProfessorId = item.professorId !== undefined && item.professorId !== null;
          const hasProfessorName =
            typeof item.professorName === "string" && item.professorName.trim() !== "";
          const professorId =
            hasProfessorId || hasProfessorName
              ? (yield* mapTransaction(
                  resolveProfessor(sql, {
                    professorId: hasProfessorId ? Number(item.professorId) : undefined,
                    professorName: hasProfessorName ? (item.professorName ?? undefined) : undefined,
                  }),
                  `${basePath}.professor`,
                )).id
              : null;

          prepared.push({
            courseId,
            termId,
            professorId,
            fields,
            file,
            answerFile,
            fileSha256: file.sha256,
          });
        }

        const results = yield* runBatch(sql, prepared, "/evaluations", (item) =>
          Effect.gen(function* () {
            const rows = yield* sql<ExistingEvaluationRow>`
                INSERT INTO public.course_evaluations (
                  course_id, term_id, professor_id, type, number,
                  name, coordinated, answers_included, answers_separate,
                  file_key, file_size, file_sha256, answer_file_key, answer_file_size, answer_file_sha256,
                  extraordinary, variant, status
                ) VALUES (
                  ${item.courseId},
                  ${item.termId},
                  ${item.professorId},
                  ${item.fields.type},
                  ${item.fields.number},
                  ${item.fields.name},
                  ${item.fields.coordinated},
                  ${item.fields.answersIncluded},
                  ${item.fields.answersSeparate},
                  ${item.file.key},
                  ${item.file.size},
                  ${item.fileSha256},
                  ${item.answerFile?.key ?? null},
                  ${item.answerFile?.size ?? null},
                  ${item.answerFile?.sha256 ?? null},
                  ${item.fields.extraordinary},
                  ${item.fields.variant},
                  'approved'
                )
                ON CONFLICT (file_sha256) WHERE file_sha256 IS NOT NULL
                DO UPDATE SET
                  is_active = TRUE,
                  deactivated_at = NULL,
                  updated_at = NOW()
                WHERE course_evaluations.is_active = FALSE
                RETURNING id, status::TEXT AS status, is_active, (xmax = '0'::xid) AS created
              `.pipe(
              Effect.mapError(
                (e) =>
                  new WriteServerError({
                    error: `Database error: ${e.message}`,
                  }),
              ),
            );

            const row = rows[0];
            if (row) {
              const created = Boolean(
                (row as ExistingEvaluationRow & { created: boolean }).created,
              );
              return toEvaluationResult(
                row,
                created,
                !created,
                item.fileSha256,
              ) satisfies EvaluationImportResult;
            }

            const existingRows = yield* sql<ExistingEvaluationRow>`
                SELECT id, status::TEXT AS status, is_active
                FROM public.course_evaluations
                WHERE file_sha256 = ${item.fileSha256}
                LIMIT 1
              `.pipe(
              Effect.mapError(
                (e) =>
                  new WriteServerError({
                    error: `Database error: ${e.message}`,
                  }),
              ),
            );

            if (!existingRows[0]) {
              return yield* new WriteServerError({
                error: "No se pudo registrar la evaluacion",
              });
            }

            return toEvaluationResult(existingRows[0], false, false, item.fileSha256);
          }),
        );

        return Array.isArray(results) ? results : [results];
      });

    return handlers
      .handle("list", ({ query }) =>
        Effect.gen(function* () {
          const studyPlanId = query.studyPlanId ?? null;

          const rows = yield* sql<EvaluationDbRow>`
              WITH target_courses AS (
                SELECT ${query.courseId}::bigint AS course_id
                UNION
                SELECT rel.course_id
                FROM public.get_course_detail_related_courses(${studyPlanId}::bigint, ${query.courseId}::bigint) rel
                WHERE ${studyPlanId}::bigint IS NOT NULL
              )
              SELECT
                e.id,
                e.course_id,
                c.code AS course_code,
                c.name AS course_name,
                e.term_id,
                e.professor_id,
                e.type::TEXT,
                e.number,
                e.name,
                e.coordinated,
                e.answers_included,
                e.answers_separate,
                e.file_key,
                e.file_size,
                e.answer_file_key,
                e.status::TEXT,
                e.created_at,
                at.display_name AS term_display_name,
                p.full_name AS professor_name,
                e.extraordinary,
                e.variant
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              LEFT JOIN public.academic_term at ON at.id = e.term_id
              LEFT JOIN public.professor p ON p.id = e.professor_id
              WHERE e.course_id IN (SELECT course_id FROM target_courses)
                AND e.status = 'approved'
                AND e.is_active = TRUE
              ORDER BY
                e.type,
                e.number NULLS LAST,
                at.year DESC NULLS LAST,
                at.period_number DESC NULLS LAST,
                e.created_at DESC
            `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          return rows.map(mapEvaluationRow);
        }),
      )
      .handle("search", ({ query }) =>
        Effect.gen(function* () {
          const term = query.q?.trim() ?? "";
          const pattern = term.length > 0 ? `%${term}%` : null;
          const type = query.type ?? null;
          const limit = Math.min(Math.max(query.limit ?? 25, 1), 50);
          const offset = Math.max(query.offset ?? 0, 0);

          const rows = yield* sql<EvaluationSearchDbRow>`
              SELECT
                e.id,
                e.course_id,
                c.code AS course_code,
                c.name AS course_name,
                e.term_id,
                e.professor_id,
                e.type::TEXT,
                e.number,
                e.name,
                e.coordinated,
                e.answers_included,
                e.answers_separate,
                e.file_key,
                e.file_size,
                e.answer_file_key,
                e.status::TEXT,
                e.created_at,
                at.display_name AS term_display_name,
                p.full_name AS professor_name,
                e.extraordinary,
                e.variant,
                COUNT(*) OVER () AS total_count
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              LEFT JOIN public.academic_term at ON at.id = e.term_id
              LEFT JOIN public.professor p ON p.id = e.professor_id
              WHERE e.status = 'approved'
                AND e.is_active = TRUE
                AND (${pattern}::text IS NULL OR
                     c.code ILIKE ${pattern} OR
                     c.name ILIKE ${pattern} OR
                     p.full_name ILIKE ${pattern} OR
                     e.name ILIKE ${pattern})
                AND (${type}::text IS NULL OR e.type::TEXT = ${type}::text)
              ORDER BY e.created_at DESC, e.id DESC
              LIMIT ${limit} OFFSET ${offset}
            `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          const mapped: EvaluationSearchRow[] = rows.map((r) => ({
            ...mapEvaluationRow(r),
            total_count: Number(r.total_count),
          }));

          return mapped;
        }),
      )
      .handle("browseCourses", ({ query }) =>
        Effect.gen(function* () {
          const term = query.q?.trim() ?? "";
          const pattern = term.length > 0 ? `%${term}%` : null;
          const types =
            query.types
              ?.split(",")
              .map((value) => value.trim())
              .filter(Boolean) ?? [];

          const rows = yield* sql<{
            course_id: number | string;
            code: string;
            name: string;
            total_count: number | string;
          }>`
              SELECT e.course_id, c.code, c.name, COUNT(*)::bigint AS total_count
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              LEFT JOIN public.professor p ON p.id = e.professor_id
              WHERE e.status = 'approved'
                AND e.is_active = TRUE
                AND (${pattern}::text IS NULL OR
                     c.code ILIKE ${pattern} OR
                     c.name ILIKE ${pattern} OR
                     p.full_name ILIKE ${pattern} OR
                     e.name ILIKE ${pattern})
                AND (${types.length}::int = 0 OR e.type::TEXT = ANY(${types}::text[]))
              GROUP BY e.course_id, c.code, c.name
              ORDER BY c.code
            `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          const mapped: EvaluationCourseItem[] = rows.map((r) => ({
            course_id: Number(r.course_id),
            code: r.code,
            name: r.name,
            total_count: Number(r.total_count),
          }));
          return mapped;
        }),
      )
      .handle("browseTerms", ({ params, query }) =>
        Effect.gen(function* () {
          const term = query.q?.trim() ?? "";
          const pattern = term.length > 0 ? `%${term}%` : null;
          const types =
            query.types
              ?.split(",")
              .map((value) => value.trim())
              .filter(Boolean) ?? [];

          const rows = yield* sql<{
            term_id: number | string | null;
            year: number | string | null;
            label: string;
            total_count: number | string;
          }>`
              SELECT
                e.term_id,
                at.year,
                COALESCE(
                  NULLIF(regexp_replace(at.display_name, '^\\s*\\d{4}\\s*[-:]\\s*', ''), ''),
                  'Sin período'
                ) AS label,
                COUNT(*)::bigint AS total_count
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              LEFT JOIN public.academic_term at ON at.id = e.term_id
              LEFT JOIN public.professor p ON p.id = e.professor_id
              WHERE e.status = 'approved'
                AND e.is_active = TRUE
                AND e.course_id = ${params.courseId}
                AND (${pattern}::text IS NULL OR
                     c.code ILIKE ${pattern} OR
                     c.name ILIKE ${pattern} OR
                     p.full_name ILIKE ${pattern} OR
                     e.name ILIKE ${pattern})
                AND (${types.length}::int = 0 OR e.type::TEXT = ANY(${types}::text[]))
              GROUP BY e.term_id, at.year, at.period_number, label
              ORDER BY at.year DESC NULLS LAST, at.period_number DESC NULLS LAST, e.term_id DESC NULLS LAST
            `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          const mapped: EvaluationTermItem[] = rows.map((r) => ({
            term_id: r.term_id !== null ? Number(r.term_id) : null,
            year: r.year !== null ? Number(r.year) : null,
            label: r.label,
            total_count: Number(r.total_count),
          }));
          return mapped;
        }),
      )
      .handle("browseEvaluations", ({ params, query }) =>
        Effect.gen(function* () {
          const term = query.q?.trim() ?? "";
          const pattern = term.length > 0 ? `%${term}%` : null;
          const types =
            query.types
              ?.split(",")
              .map((value) => value.trim())
              .filter(Boolean) ?? [];
          const noTerm = params.termId === "none";
          const termId = noTerm ? null : Number(params.termId);

          const rows = yield* sql<EvaluationDbRow>`
              SELECT
                e.id,
                e.course_id,
                c.code AS course_code,
                c.name AS course_name,
                e.term_id,
                e.professor_id,
                e.type::TEXT,
                e.number,
                e.name,
                e.coordinated,
                e.answers_included,
                e.answers_separate,
                e.file_key,
                e.file_size,
                e.answer_file_key,
                e.status::TEXT,
                e.created_at,
                at.display_name AS term_display_name,
                p.full_name AS professor_name,
                e.extraordinary,
                e.variant
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              LEFT JOIN public.academic_term at ON at.id = e.term_id
              LEFT JOIN public.professor p ON p.id = e.professor_id
              WHERE e.status = 'approved'
                AND e.is_active = TRUE
                AND e.course_id = ${params.courseId}
                AND (${noTerm} OR e.term_id = ${termId})
                AND (${pattern}::text IS NULL OR
                     c.code ILIKE ${pattern} OR
                     c.name ILIKE ${pattern} OR
                     p.full_name ILIKE ${pattern} OR
                     e.name ILIKE ${pattern})
                AND (${types.length}::int = 0 OR e.type::TEXT = ANY(${types}::text[]))
              ORDER BY e.type, e.number NULLS LAST, at.year DESC NULLS LAST, e.created_at DESC
            `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          return rows.map(mapEvaluationRow);
        }),
      )
      .handle("upload", ({ request }) =>
        Effect.gen(function* () {
          const webReq = yield* HttpServerRequest.toWeb(request).pipe(
            Effect.mapError(
              (e) =>
                new BadRequestError({
                  error: `Invalid request: ${e.message}`,
                }),
            ),
          );

          const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
          const user = Option.getOrNull(yield* Effect.serviceOption(CurrentUser));

          if (!apiKey && user?.banned) {
            return yield* new ForbiddenError({
              error: "Cuenta suspendida",
              reason: user.banReason ?? null,
            });
          }

          const contentType = webReq.headers.get("content-type") ?? "";
          if (contentType.toLowerCase().includes("application/json")) {
            return yield* importEvaluations(webReq);
          }

          return yield* uploadEvaluation(webReq);
        }),
      )
      .handle("getById", ({ params, query }) =>
        Effect.gen(function* () {
          const includeInactive = query.includeInactive === "true";

          if (includeInactive) {
            yield* requireModeratorSession();
          }

          const rows = yield* sql<EvaluationDbRow>`
              SELECT
                e.id,
                e.course_id,
                c.code AS course_code,
                c.name AS course_name,
                e.term_id,
                at.display_name AS term_display_name,
                e.professor_id,
                p.full_name AS professor_name,
                e.type::TEXT,
                e.number,
                e.name,
                e.coordinated,
                e.answers_included,
                e.answers_separate,
                e.file_key,
                e.file_size,
                e.answer_file_key,
                e.status::TEXT,
                e.note,
                e.created_at,
                e.extraordinary,
                e.variant
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              LEFT JOIN public.academic_term at ON at.id = e.term_id
              LEFT JOIN public.professor p ON p.id = e.professor_id
              WHERE e.id = ${params.id}
                AND (${includeInactive} OR e.is_active = TRUE)
            `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          if (rows.length === 0) {
            return yield* new NotFoundError({
              error: "Evaluacion no encontrada",
            });
          }

          const r = rows[0];
          const detail: EvaluationDetail = {
            id: Number(r.id),
            course_id: Number(r.course_id),
            course_code: r.course_code,
            course_name: r.course_name,
            term_id: r.term_id !== null ? Number(r.term_id) : null,
            term_display_name: r.term_display_name ?? null,
            professor_id: r.professor_id !== null ? Number(r.professor_id) : null,
            professor_name: r.professor_name ?? null,
            type: r.type,
            number: r.number !== null ? Number(r.number) : null,
            name: r.name ?? null,
            coordinated: Boolean(r.coordinated),
            answers_included: Boolean(r.answers_included),
            answers_separate: Boolean(r.answers_separate),
            file_key: r.file_key,
            file_size: Number(r.file_size),
            answer_file_key: r.answer_file_key ?? null,
            status: r.status,
            note: r.note ?? null,
            created_at: toIsoString(r.created_at) ?? "",
            extraordinary: Boolean(r.extraordinary),
            variant: r.variant !== null ? Number(r.variant) : null,
          };

          return detail;
        }),
      )
      .handle("getFile", ({ params }) =>
        Effect.gen(function* () {
          const userOption = yield* Effect.serviceOption(CurrentUser);
          const user = Option.getOrNull(userOption);

          const rows = yield* sql<EvaluationFileRow>`
              SELECT e.id, e.status, e.file_key, e.type, e.number, e.name, c.code AS course_code,
                     e.extraordinary, e.variant
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              WHERE e.id = ${params.id}
                AND e.is_active = TRUE
            `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          if (rows.length === 0) {
            return yield* new NotFoundError({
              error: "Evaluacion no encontrada",
            });
          }

          const evaluation = rows[0];

          if (evaluation.status !== "approved") {
            if (!user) {
              return yield* new UnauthorizedError({ error: "No autorizado" });
            }
            const userRole = user.role ?? "user";
            if (!["admin", "moderator"].includes(userRole)) {
              return yield* new ForbiddenError({ error: "Acceso denegado" });
            }
          }

          const object = yield* storage.get(evaluation.file_key).pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Storage error: ${e.message}`,
                }),
            ),
          );

          if (!object) {
            return yield* new NotFoundError({
              error: "Archivo no encontrado",
            });
          }

          const fileName = formatFileName(
            evaluation.course_code,
            evaluation.type,
            evaluation.number !== null ? Number(evaluation.number) : null,
            evaluation.name,
            Boolean(evaluation.extraordinary),
            evaluation.variant !== null ? Number(evaluation.variant) : null,
          );

          return HttpServerResponse.raw(object.body, {
            status: 200,
            headers: {
              "Content-Type": "application/pdf",
              "Content-Length": String(object.size),
              "Content-Disposition": `inline; filename="${fileName}"`,
              "Cache-Control": "private, max-age=3600",
            },
          });
        }),
      )
      .handle("getAnswers", ({ params }) =>
        Effect.gen(function* () {
          const userOption = yield* Effect.serviceOption(CurrentUser);
          const user = Option.getOrNull(userOption);

          const rows = yield* sql<EvaluationFileRow>`
              SELECT e.id, e.status, e.answer_file_key, e.type, e.number, e.name, c.code AS course_code,
                     e.extraordinary, e.variant
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              WHERE e.id = ${params.id}
                AND e.is_active = TRUE
            `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          if (rows.length === 0) {
            return yield* new NotFoundError({
              error: "Evaluacion no encontrada",
            });
          }

          const evaluation = rows[0];

          if (!evaluation.answer_file_key) {
            return yield* new NotFoundError({
              error: "Esta evaluación no tiene archivo de respuestas",
            });
          }

          if (evaluation.status !== "approved") {
            if (!user) {
              return yield* new UnauthorizedError({ error: "No autorizado" });
            }
            const userRole = user.role ?? "user";
            if (!["admin", "moderator"].includes(userRole)) {
              return yield* new ForbiddenError({ error: "Acceso denegado" });
            }
          }

          const object = yield* storage.get(evaluation.answer_file_key).pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Storage error: ${e.message}`,
                }),
            ),
          );

          if (!object) {
            return yield* new NotFoundError({
              error: "Archivo de respuestas no encontrado",
            });
          }

          const baseName = formatFileName(
            evaluation.course_code,
            evaluation.type,
            evaluation.number !== null ? Number(evaluation.number) : null,
            evaluation.name,
            Boolean(evaluation.extraordinary),
            evaluation.variant !== null ? Number(evaluation.variant) : null,
          );
          const fileName = baseName.replace(".pdf", "-respuestas.pdf");

          return HttpServerResponse.raw(object.body, {
            status: 200,
            headers: {
              "Content-Type": "application/pdf",
              "Content-Length": String(object.size),
              "Content-Disposition": `inline; filename="${fileName}"`,
              "Cache-Control": "private, max-age=3600",
            },
          });
        }),
      )
      .handle("moderate", ({ params, payload }) =>
        Effect.gen(function* () {
          const user = yield* requireModeratorSession();

          if (payload.status === undefined && payload.active === undefined) {
            return yield* new BadRequestError({
              error: "Debes indicar status, active o ambos",
            });
          }

          const assignments: string[] = ["updated_at = NOW()"];
          const values: unknown[] = [];

          const add = (fragment: string, value: unknown): void => {
            values.push(value);
            assignments.push(fragment.replace("?", `$${values.length}`));
          };

          if (payload.status !== undefined) {
            add("status = ?::evaluation_status", payload.status);
            add("note = ?", payload.note ?? null);
            add("moderated_by = ?::uuid", user.id);
            assignments.push("moderated_at = NOW()");
          }

          if (payload.active !== undefined) {
            add("is_active = ?", payload.active);
            assignments.push(payload.active ? "deactivated_at = NULL" : "deactivated_at = NOW()");
          }

          values.push(params.id);

          const rows = yield* sql
            .unsafe<{
              id: number | string;
              status: string;
              is_active: boolean;
            }>(
              `UPDATE public.course_evaluations
             SET ${assignments.join(", ")}
             WHERE id = $${values.length}
             RETURNING id, status::TEXT AS status, is_active`,
              values,
            )
            .pipe(
              Effect.mapError(
                (e) =>
                  new InternalServerError({
                    error: `Database error: ${e.message}`,
                  }),
              ),
            );

          if (rows.length === 0) {
            return yield* new NotFoundError({
              error: "Evaluacion no encontrada",
            });
          }

          return {
            success: true,
            evaluation: {
              id: Number(rows[0].id),
              status: String(rows[0].status),
              active: Boolean(rows[0].is_active),
            },
          };
        }),
      )
      .handle("deleteEvaluation", ({ params }) =>
        Effect.gen(function* () {
          yield* requireModeratorSession();

          const rows = yield* sql<{ id: number | string }>`
              UPDATE public.course_evaluations
              SET is_active = FALSE,
                  deactivated_at = NOW(),
                  updated_at = NOW()
              WHERE id = ${params.id}
                AND is_active = TRUE
              RETURNING id
            `.pipe(
            Effect.mapError(
              (e) =>
                new InternalServerError({
                  error: `Database error: ${e.message}`,
                }),
            ),
          );

          if (rows.length === 0) {
            return yield* new NotFoundError({
              error: "Evaluacion no encontrada",
            });
          }

          return { success: true };
        }),
      );
  }),
);
