import * as Effect from "effect/Effect";
import { HttpApiBuilder } from "effect/http-api";
import * as HttpServerRequest from "effect/http/HttpServerRequest";
import * as HttpServerResponse from "effect/http/HttpServerResponse";
import * as Option from "effect/Option";
import * as Schema from "effect/Schema";

import type { TermSummary } from "../domain/Terms";

import { ClaustrumApi } from "../api/index";
import {
  type AuthUser,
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
  MAX_EVALUATION_FILE_KEY_LENGTH,
  MAX_EVALUATION_PDF_SIZE,
  sanitizeDownloadFileName,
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
import {
  resolveCourseCodes,
  resolveProfessor,
  resolveTermId,
  universityIdForCourse,
  universityIdForTerm,
} from "./referenceSupport";
import { mapTransaction, resolveUniversityIdBySlug, runBatch } from "./writeSupport";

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
  readonly term_university_id?: number | string | null;
  readonly term_year: number | string | null;
  readonly term_modality: string | null;
  readonly term_modality_name: string | null;
  readonly term_periods_per_year: number | string | null;
  readonly term_period_number: number | string | null;
  readonly professor_name: string | null;
  readonly note?: string | null;
  readonly is_active?: boolean;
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

const MAX_PDF_SIZE = MAX_EVALUATION_PDF_SIZE;
const SHA256_PATTERN = /^[0-9a-f]{64}$/i;

const hasModeratorRole = (user: AuthUser): boolean => {
  const roles = (user.role ?? "user").split(",").map((role) => role.trim());
  return roles.some((role) => role === "admin" || role === "moderator");
};

/** PDF magic bytes (`%PDF-`); extension/content-type alone are never trusted. */
function hasPdfHeader(buffer: ArrayBuffer): boolean {
  if (buffer.byteLength < 5) return false;
  const bytes = new Uint8Array(buffer, 0, 5);
  return (
    bytes[0] === 0x25 &&
    bytes[1] === 0x50 &&
    bytes[2] === 0x44 &&
    bytes[3] === 0x46 &&
    bytes[4] === 0x2d
  );
}

interface ImportedObjectHead {
  readonly size: number;
  readonly httpMetadata?: { readonly contentType?: string };
  readonly customMetadata?: Record<string, string>;
  readonly checksums?: { readonly sha256?: ArrayBuffer };
}

/**
 * Import integrity for JSON imports, where the claimed SHA-256 arrives out of
 * band and cannot be recomputed without downloading every object (up to
 * 200 x 10 MB). Always verified: R2 existence and exact size. Verified
 * whenever the uploader stored trusted metadata: a stored SHA-256 checksum
 * or `sha256` custom metadata must equal the claimed hash, and an explicit
 * non-PDF content type is rejected. Residual risk: an object uploaded with
 * no checksum metadata relies on the API-key holder's claimed hash for
 * dedupe identity; the bytes served are whatever R2 holds at that key.
 */
function verifyImportedObject(
  ref: EvaluationFileRef,
  head: ImportedObjectHead | null,
  label: string,
): string | null {
  if (!head) {
    return `El archivo no existe en R2: ${ref.key}`;
  }
  if (head.size !== ref.size) {
    return `El tamaño de ${label} no coincide con el objeto de R2`;
  }

  const contentType = head.httpMetadata?.contentType?.split(";")[0]?.trim().toLowerCase();
  if (
    contentType &&
    contentType !== "application/pdf" &&
    contentType !== "application/octet-stream"
  ) {
    return `El tipo de contenido de ${label} en R2 no es PDF: ${contentType}`;
  }

  const claimedSha256 = ref.sha256.toLowerCase();

  if (head.checksums?.sha256) {
    const storedSha256 = Array.from(new Uint8Array(head.checksums.sha256))
      .map((byte) => byte.toString(16).padStart(2, "0"))
      .join("");
    if (storedSha256 !== claimedSha256) {
      return `El SHA-256 almacenado de ${label} no coincide con el declarado`;
    }
  }

  const customMetadata = head.customMetadata ?? {};
  const customEntry = Object.entries(customMetadata).find(([key]) =>
    ["sha256", "sha-256", "x-sha256", "content-sha256"].includes(key.trim().toLowerCase()),
  );
  if (customEntry && customEntry[1].trim().toLowerCase() !== claimedSha256) {
    return `El SHA-256 de metadatos de ${label} no coincide con el declarado`;
  }

  return null;
}

const MAX_IMPORT_TOTAL_BYTES = 50 * 1024 * 1024;

const verifyImportedContent = (
  storage: StorageService,
  ref: EvaluationFileRef,
  label: string,
): Effect.Effect<string | null, InternalServerError> =>
  Effect.gen(function* () {
    const object = yield* storage
      .get(ref.key)
      .pipe(
        Effect.mapError((e) => new InternalServerError({ error: `Storage error: ${e.message}` })),
      );
    if (!object) {
      return `El archivo no existe en R2: ${ref.key}`;
    }
    const buffer = yield* Effect.tryPromise({
      try: () => object.arrayBuffer(),
      catch: () => new InternalServerError({ error: `No se pudo leer ${label}` }),
    });
    if (!hasPdfHeader(buffer)) {
      return `El ${label} no es un PDF valido`;
    }
    const actual = yield* Effect.tryPromise({
      try: () => sha256Hex(buffer),
      catch: () => new InternalServerError({ error: `No se pudo calcular el SHA-256 de ${label}` }),
    });
    if (actual.toLowerCase() !== ref.sha256.toLowerCase()) {
      return `El SHA-256 real de ${label} no coincide con el declarado`;
    }
    return null;
  });

function toEvaluationTerm(r: EvaluationDbRow): TermSummary | null {
  if (
    r.term_id === null ||
    r.term_year === null ||
    r.term_modality === null ||
    r.term_modality_name === null ||
    r.term_periods_per_year === null ||
    r.term_period_number === null
  ) {
    return null;
  }
  return {
    id: Number(r.term_id),
    universityId: Number(r.term_university_id ?? 0),
    year: Number(r.term_year),
    modality: r.term_modality,
    modalityName: r.term_modality_name,
    periodsPerYear: Number(r.term_periods_per_year),
    period: Number(r.term_period_number),
  };
}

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
    term: toEvaluationTerm(r),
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
  if (file.key.trim().length > MAX_EVALUATION_FILE_KEY_LENGTH) {
    return `${field}.key excede el limite de ${MAX_EVALUATION_FILE_KEY_LENGTH} caracteres`;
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

        // Same-tenant cross-validation: course, term and professor must all
        // belong to the same university (400 naming the offending field).
        const courseUniversityId = yield* universityIdForCourse(sql, payload.courseId).pipe(
          Effect.orDie,
        );
        if (courseUniversityId === null) {
          return yield* new BadRequestError({ error: "El curso indicado no existe" });
        }
        if (payload.termId !== null) {
          const termUniversityId = yield* universityIdForTerm(sql, payload.termId).pipe(
            Effect.orDie,
          );
          if (termUniversityId !== courseUniversityId) {
            return yield* new BadRequestError({
              error: "El periodo indicado no pertenece a la universidad del curso",
            });
          }
        }
        if (payload.professorId !== null) {
          const professor = yield* mapTransaction(
            resolveProfessor(sql, {
              professorId: payload.professorId,
            }),
            "professorId",
          );
          if (professor.universityId !== courseUniversityId) {
            return yield* new BadRequestError({
              error: "El profesor indicado no pertenece a la universidad del curso",
            });
          }
        }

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
        if (!hasPdfHeader(evaluationBuffer)) {
          return yield* new BadRequestError({
            error: "El archivo no es un PDF valido",
          });
        }
        const fileSha256 = yield* Effect.tryPromise({
          try: () => sha256Hex(evaluationBuffer),
          catch: () => new InternalServerError({ error: "No se pudo calcular el SHA-256" }),
        });

        const existing = yield* lookupByHash(fileSha256);
        if (existing) {
          return {
            success: true,
            message: uploadMessage({ created: false, restored: false }),
            ...toEvaluationResult(existing, false, false, fileSha256),
          };
        }

        const fileKey = `evaluations/${payload.courseId}/${crypto.randomUUID()}.pdf`;
        let answersKey: string | null = null;
        let answersSha256: string | null = null;
        let answersSize: number | null = null;
        let answersBuffer: ArrayBuffer | null = null;

        // Read and verify the answers file before uploading anything, so a
        // bad answers file never orphans the already-uploaded main file.
        if (payload.answersSeparate && answersFile instanceof File) {
          answersBuffer = yield* Effect.tryPromise({
            try: () => answersFile.arrayBuffer(),
            catch: () => new BadRequestError({ error: "No se pudo leer el archivo de respuestas" }),
          });
          if (!hasPdfHeader(answersBuffer)) {
            return yield* new BadRequestError({
              error: "El archivo de respuestas no es un PDF valido",
            });
          }
          answersSha256 = yield* Effect.tryPromise({
            try: () => sha256Hex(answersBuffer as ArrayBuffer),
            catch: () => new InternalServerError({ error: "No se pudo calcular el SHA-256" }),
          });
          answersSize = answersFile.size;
          answersKey = `evaluations/${payload.courseId}/${crypto.randomUUID()}_answers.pdf`;
        }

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

        if (answersKey && answersBuffer) {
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
              // Do not orphan the main upload when the answers upload fails.
              Effect.tapError(() => storage.delete(fileKey).pipe(Effect.ignore)),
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

        return {
          success: true,
          message: uploadMessage({ created: false, restored: false }),
          ...toEvaluationResult(raced, false, false, fileSha256),
        };
      });

    const importEvaluations = (webReq: Request) =>
      Effect.gen(function* () {
        yield* requireApiKeyWrite("evaluations");
        const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
        const claimUniversityId = apiKey?.university
          ? yield* mapTransaction(resolveUniversityIdBySlug(sql, apiKey.university), "university")
          : null;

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

        const totalBytes = payload.reduce(
          (sum, item) => sum + item.file.size + (item.answerFile?.size ?? 0),
          0,
        );
        if (totalBytes > MAX_IMPORT_TOTAL_BYTES) {
          return yield* new WriteValidationError({
            error: "El lote de evaluaciones excede el tamano maximo permitido",
            path: "/evaluations",
          });
        }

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
          const fileIntegrityError = verifyImportedObject(file, fileHead, "el archivo");
          if (fileIntegrityError) {
            return yield* new WriteValidationError({
              error: fileIntegrityError,
              path: `${basePath}.file`,
            });
          }
          const fileContentError = yield* verifyImportedContent(storage, file, "el archivo");
          if (fileContentError) {
            return yield* new WriteValidationError({
              error: fileContentError,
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
            const answerIntegrityError = verifyImportedObject(
              answerFile,
              answerHead,
              "el archivo de respuestas",
            );
            if (answerIntegrityError) {
              return yield* new WriteValidationError({
                error: answerIntegrityError,
                path: `${basePath}.answerFile`,
              });
            }
            const answerContentError = yield* verifyImportedContent(
              storage,
              answerFile,
              "el archivo de respuestas",
            );
            if (answerContentError) {
              return yield* new WriteValidationError({
                error: answerContentError,
                path: `${basePath}.answerFile`,
              });
            }
          }

          const hasProfessorId = item.professorId !== undefined && item.professorId !== null;
          const hasProfessorName =
            typeof item.professorName === "string" && item.professorName.trim() !== "";
          // An explicit professor id anchors the item's university; otherwise
          // the API-key claim scopes every code/name resolution.
          const resolvedProfessor =
            hasProfessorId || hasProfessorName
              ? yield* mapTransaction(
                  resolveProfessor(
                    sql,
                    {
                      professorId: hasProfessorId ? Number(item.professorId) : undefined,
                      professorName: hasProfessorName
                        ? (item.professorName ?? undefined)
                        : undefined,
                    },
                    claimUniversityId,
                  ),
                  `${basePath}.professor`,
                )
              : null;
          const professorId = resolvedProfessor?.id ?? null;
          const itemUniversityId = resolvedProfessor?.universityId ?? claimUniversityId;

          const courses = yield* mapTransaction(
            resolveCourseCodes(sql, [item.courseCode], itemUniversityId),
            `${basePath}.courseCode`,
          );
          const courseId = courses[0].id;

          const termId = item.term
            ? yield* mapTransaction(
                resolveTermId(sql, item.term, itemUniversityId),
                `${basePath}.term`,
              )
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
                DO NOTHING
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
                false,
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
          const universityId = yield* universityIdForCourse(sql, query.courseId).pipe(Effect.orDie);

          const rows = yield* sql<EvaluationDbRow>`
              WITH target_courses AS (
                SELECT ${query.courseId}::bigint AS course_id
                UNION
                SELECT rel.course_id
                FROM public.get_course_detail_related_courses(${studyPlanId}::bigint, ${query.courseId}::bigint, 100, 0, ${universityId}::bigint) rel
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
                am.university_id AS term_university_id,
                at.year AS term_year,
                am.code AS term_modality,
                am.name AS term_modality_name,
                am.periods_per_year AS term_periods_per_year,
                at.period_number AS term_period_number,
                p.full_name AS professor_name,
                e.extraordinary,
                e.variant
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              LEFT JOIN public.academic_term at ON at.id = e.term_id
              LEFT JOIN public.academic_modality am ON am.id = at.academic_modality_id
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
          const term = (query.q?.trim() ?? "").slice(0, 100);
          const pattern = term.length > 0 ? `%${term}%` : null;
          const type = query.type ?? null;
          const universityId = query.universityId ?? null;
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
                am.university_id AS term_university_id,
                at.year AS term_year,
                am.code AS term_modality,
                am.name AS term_modality_name,
                am.periods_per_year AS term_periods_per_year,
                at.period_number AS term_period_number,
                p.full_name AS professor_name,
                e.extraordinary,
                e.variant,
                COUNT(*) OVER () AS total_count
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              LEFT JOIN public.academic_term at ON at.id = e.term_id
              LEFT JOIN public.academic_modality am ON am.id = at.academic_modality_id
              LEFT JOIN public.professor p ON p.id = e.professor_id
              WHERE e.status = 'approved'
                AND e.is_active = TRUE
                AND (${universityId}::bigint IS NULL OR c.university_id = ${universityId})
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
          const term = (query.q?.trim() ?? "").slice(0, 100);
          const pattern = term.length > 0 ? `%${term}%` : null;
          const types =
            query.types
              ?.split(",")
              .map((value) => value.trim())
              .filter(Boolean)
              .slice(0, 20) ?? [];
          const universityId = query.universityId ?? null;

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
                AND (${universityId}::bigint IS NULL OR c.university_id = ${universityId})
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
          const term = (query.q?.trim() ?? "").slice(0, 100);
          const pattern = term.length > 0 ? `%${term}%` : null;
          const types =
            query.types
              ?.split(",")
              .map((value) => value.trim())
              .filter(Boolean)
              .slice(0, 20) ?? [];
          const universityId = query.universityId ?? null;

          const rows = yield* sql<{
            term_id: number | string | null;
            term_university_id: number | string | null;
            term_year: number | string | null;
            term_modality: string | null;
            term_modality_name: string | null;
            term_periods_per_year: number | string | null;
            term_period_number: number | string | null;
            total_count: number | string;
          }>`
              SELECT
                e.term_id,
                am.university_id AS term_university_id,
                at.year AS term_year,
                am.code AS term_modality,
                am.name AS term_modality_name,
                am.periods_per_year AS term_periods_per_year,
                at.period_number AS term_period_number,
                COUNT(*)::bigint AS total_count
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              LEFT JOIN public.academic_term at ON at.id = e.term_id
              LEFT JOIN public.academic_modality am ON am.id = at.academic_modality_id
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
                AND (${universityId}::bigint IS NULL OR c.university_id = ${universityId})
              GROUP BY e.term_id, at.year, at.period_number, am.code, am.name, am.periods_per_year, am.university_id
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
            term:
              r.term_id !== null &&
              r.term_year !== null &&
              r.term_modality !== null &&
              r.term_modality_name !== null &&
              r.term_periods_per_year !== null &&
              r.term_period_number !== null
                ? {
                    id: Number(r.term_id),
                    universityId: Number(r.term_university_id ?? 0),
                    year: Number(r.term_year),
                    modality: r.term_modality,
                    modalityName: r.term_modality_name,
                    periodsPerYear: Number(r.term_periods_per_year),
                    period: Number(r.term_period_number),
                  }
                : null,
            total_count: Number(r.total_count),
          }));
          return mapped;
        }),
      )
      .handle("browseEvaluations", ({ params, query }) =>
        Effect.gen(function* () {
          const term = (query.q?.trim() ?? "").slice(0, 100);
          const pattern = term.length > 0 ? `%${term}%` : null;
          const types =
            query.types
              ?.split(",")
              .map((value) => value.trim())
              .filter(Boolean)
              .slice(0, 20) ?? [];
          const universityId = query.universityId ?? null;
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
                am.university_id AS term_university_id,
                at.year AS term_year,
                am.code AS term_modality,
                am.name AS term_modality_name,
                am.periods_per_year AS term_periods_per_year,
                at.period_number AS term_period_number,
                p.full_name AS professor_name,
                e.extraordinary,
                e.variant
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              LEFT JOIN public.academic_term at ON at.id = e.term_id
              LEFT JOIN public.academic_modality am ON am.id = at.academic_modality_id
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
                AND (${universityId}::bigint IS NULL OR c.university_id = ${universityId})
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

          let isModerator = false;
          if (includeInactive) {
            yield* requireModeratorSession();
            isModerator = true;
          } else {
            const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
            const currentUser = Option.getOrNull(yield* Effect.serviceOption(CurrentUser));
            if (!apiKey && currentUser && !currentUser.banned) {
              const roles = (currentUser.role ?? "user").split(",").map((role) => role.trim());
              isModerator = roles.some((role) => role === "admin" || role === "moderator");
            }
          }

          const rows = yield* sql<EvaluationDbRow>`
              SELECT
                e.id,
                e.course_id,
                c.code AS course_code,
                c.name AS course_name,
                e.term_id,
                am.university_id AS term_university_id,
                at.year AS term_year,
                am.code AS term_modality,
                am.name AS term_modality_name,
                am.periods_per_year AS term_periods_per_year,
                at.period_number AS term_period_number,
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
                e.is_active,
                e.created_at,
                e.extraordinary,
                e.variant
              FROM public.course_evaluations e
              JOIN public.course c ON c.id = e.course_id
              LEFT JOIN public.academic_term at ON at.id = e.term_id
              LEFT JOIN public.academic_modality am ON am.id = at.academic_modality_id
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

          if (!isModerator && (r.status !== "approved" || r.is_active !== true)) {
            return yield* new NotFoundError({
              error: "Evaluacion no encontrada",
            });
          }

          const detail: EvaluationDetail = {
            id: Number(r.id),
            course_id: Number(r.course_id),
            course_code: r.course_code,
            course_name: r.course_name,
            term_id: r.term_id !== null ? Number(r.term_id) : null,
            term: toEvaluationTerm(r),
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
            note: isModerator ? (r.note ?? null) : null,
            created_at: toIsoString(r.created_at) ?? "",
            extraordinary: Boolean(r.extraordinary),
            variant: r.variant !== null ? Number(r.variant) : null,
          };

          return detail;
        }),
      )
      .handle("getFile", ({ params }) =>
        Effect.gen(function* () {
          // Session-only: API keys must never reach evaluation files, even
          // though the index allowlist already blocks them.
          const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
          if (apiKey) {
            return yield* new ForbiddenError({
              error: "Las llaves de API no pueden acceder a archivos de evaluaciones",
            });
          }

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
            if (user.banned) {
              return yield* new ForbiddenError({
                error: "Cuenta suspendida",
                reason: user.banReason ?? null,
              });
            }
            if (!hasModeratorRole(user)) {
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
              "X-Content-Type-Options": "nosniff",
              "Content-Disposition": `inline; filename="${sanitizeDownloadFileName(fileName)}"`,
              "Cache-Control": "private, max-age=3600",
            },
          });
        }),
      )
      .handle("getAnswers", ({ params }) =>
        Effect.gen(function* () {
          // Session-only: API keys must never reach evaluation answer files,
          // even though the index allowlist already blocks them.
          const apiKey = Option.getOrNull(yield* Effect.serviceOption(CurrentApiKey));
          if (apiKey) {
            return yield* new ForbiddenError({
              error: "Las llaves de API no pueden acceder a archivos de respuestas",
            });
          }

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
            if (user.banned) {
              return yield* new ForbiddenError({
                error: "Cuenta suspendida",
                reason: user.banReason ?? null,
              });
            }
            if (!hasModeratorRole(user)) {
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
          const fileName = sanitizeDownloadFileName(baseName.replace(".pdf", "-respuestas.pdf"));

          return HttpServerResponse.raw(object.body, {
            status: 200,
            headers: {
              "Content-Type": "application/pdf",
              "Content-Length": String(object.size),
              "X-Content-Type-Options": "nosniff",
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
            // Moderating without a note preserves the existing note; only a
            // non-blank note replaces it.
            const note = payload.note?.trim();
            if (note) {
              add("note = ?", note);
            }
            add("moderated_by = ?::uuid", user.id);
            assignments.push("moderated_at = NOW()");
          }

          if (payload.active !== undefined) {
            add("is_active = ?", payload.active);
            assignments.push(payload.active ? "deactivated_at = NULL" : "deactivated_at = NOW()");
            if (payload.status === undefined) {
              add("moderated_by = ?::uuid", user.id);
              assignments.push("moderated_at = NOW()");
            }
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
          const moderator = yield* requireModeratorSession();

          const rows = yield* sql<{ id: number | string }>`
              UPDATE public.course_evaluations
              SET is_active = FALSE,
                  deactivated_at = NOW(),
                  moderated_by = ${moderator.id}::uuid,
                  moderated_at = NOW(),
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
            // DELETE is idempotent, matching review deletion: deactivating
            // an already-inactive evaluation still succeeds; 404 is reserved
            // for ids that never existed. (204 is not used because the API
            // contract declares a SuccessResponse body for this endpoint.)
            const existingRows = yield* sql<{ id: number | string }>`
                SELECT id
                FROM public.course_evaluations
                WHERE id = ${params.id}
                LIMIT 1
              `.pipe(
              Effect.mapError(
                (e) =>
                  new InternalServerError({
                    error: `Database error: ${e.message}`,
                  }),
              ),
            );

            if (existingRows.length === 0) {
              return yield* new NotFoundError({
                error: "Evaluacion no encontrada",
              });
            }

            return { success: true };
          }

          return { success: true };
        }),
      );
  }),
);
