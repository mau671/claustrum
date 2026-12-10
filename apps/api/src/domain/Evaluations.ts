import * as Schema from "effect/Schema";

import { TermSummary } from "./Terms";

export const EvaluationType = Schema.Literals([
  "parcial",
  "quiz",
  "final",
  "reposicion",
  "tarea",
  "proyecto",
  "otro",
]);
export type EvaluationType = typeof EvaluationType.Type;

export const EvaluationStatus = Schema.Literals(["pending", "approved", "rejected"]);
export type EvaluationStatus = typeof EvaluationStatus.Type;

export const GetEvaluationsQuery = Schema.Struct({
  courseId: Schema.NumberFromString,
  studyPlanId: Schema.optional(Schema.NumberFromString),
});
export type GetEvaluationsQuery = typeof GetEvaluationsQuery.Type;

export const GetEvaluationQuery = Schema.Struct({
  includeInactive: Schema.optional(Schema.Literals(["true", "false"])),
});
export type GetEvaluationQuery = typeof GetEvaluationQuery.Type;

export const MAX_EVALUATION_PDF_SIZE = 10 * 1024 * 1024;
export const MAX_EVALUATION_FILE_KEY_LENGTH = 1024;

export const SearchEvaluationsQuery = Schema.Struct({
  universityId: Schema.optional(Schema.NumberFromString),
  q: Schema.optional(Schema.String.pipe(Schema.check(Schema.isMaxLength(100)))),
  type: Schema.optional(EvaluationType),
  limit: Schema.optional(Schema.NumberFromString),
  offset: Schema.optional(Schema.NumberFromString),
});
export type SearchEvaluationsQuery = typeof SearchEvaluationsQuery.Type;

export const BrowseEvaluationsQuery = Schema.Struct({
  universityId: Schema.optional(Schema.NumberFromString),
  q: Schema.optional(Schema.String.pipe(Schema.check(Schema.isMaxLength(100)))),
  /** Comma-separated evaluation types. */
  types: Schema.optional(Schema.String.pipe(Schema.check(Schema.isMaxLength(256)))),
});
export type BrowseEvaluationsQuery = typeof BrowseEvaluationsQuery.Type;

export const EvaluationCourseItem = Schema.Struct({
  course_id: Schema.Number,
  code: Schema.String,
  name: Schema.String,
  total_count: Schema.Number,
});
export type EvaluationCourseItem = typeof EvaluationCourseItem.Type;

export const EvaluationTermItem = Schema.Struct({
  term_id: Schema.NullOr(Schema.Number),
  term: Schema.NullOr(TermSummary),
  total_count: Schema.Number,
});
export type EvaluationTermItem = typeof EvaluationTermItem.Type;

export const EvaluationItem = Schema.Struct({
  id: Schema.Number,
  course_id: Schema.Number,
  course_code: Schema.String,
  course_name: Schema.String,
  term_id: Schema.NullOr(Schema.Number),
  professor_id: Schema.NullOr(Schema.Number),
  type: Schema.String,
  number: Schema.NullOr(Schema.Number),
  name: Schema.NullOr(Schema.String),
  coordinated: Schema.Boolean,
  answers_included: Schema.Boolean,
  answers_separate: Schema.Boolean,
  file_key: Schema.String,
  file_size: Schema.Number,
  answer_file_key: Schema.NullOr(Schema.String),
  status: Schema.String,
  created_at: Schema.String,
  term: Schema.NullOr(TermSummary),
  professor_name: Schema.NullOr(Schema.String),
  extraordinary: Schema.Boolean,
  variant: Schema.NullOr(Schema.Number),
});
export type EvaluationItem = typeof EvaluationItem.Type;

export const EvaluationSearchRow = Schema.Struct({
  ...EvaluationItem.fields,
  total_count: Schema.Number,
});
export type EvaluationSearchRow = typeof EvaluationSearchRow.Type;

export const EvaluationDetail = Schema.Struct({
  id: Schema.Number,
  course_id: Schema.Number,
  course_code: Schema.String,
  course_name: Schema.String,
  term_id: Schema.NullOr(Schema.Number),
  term: Schema.NullOr(TermSummary),
  professor_id: Schema.NullOr(Schema.Number),
  professor_name: Schema.NullOr(Schema.String),
  type: Schema.String,
  number: Schema.NullOr(Schema.Number),
  name: Schema.NullOr(Schema.String),
  coordinated: Schema.Boolean,
  answers_included: Schema.Boolean,
  answers_separate: Schema.Boolean,
  file_key: Schema.String,
  file_size: Schema.Number,
  answer_file_key: Schema.NullOr(Schema.String),
  status: Schema.String,
  note: Schema.NullOr(Schema.String),
  created_at: Schema.String,
  extraordinary: Schema.Boolean,
  variant: Schema.NullOr(Schema.Number),
});
export type EvaluationDetail = typeof EvaluationDetail.Type;

export const ModerateEvaluationPayload = Schema.Struct({
  status: Schema.optional(Schema.Literals(["approved", "rejected"])),
  note: Schema.optional(Schema.NullOr(Schema.String.pipe(Schema.check(Schema.isMaxLength(1000))))),
  active: Schema.optional(Schema.Boolean),
});
export type ModerateEvaluationPayload = typeof ModerateEvaluationPayload.Type;

export const ModerateEvaluationResponse = Schema.Struct({
  success: Schema.Boolean,
  evaluation: Schema.Struct({
    id: Schema.Number,
    status: Schema.String,
    active: Schema.Boolean,
  }),
});
export type ModerateEvaluationResponse = typeof ModerateEvaluationResponse.Type;

export const UploadEvaluationResponse = Schema.Struct({
  success: Schema.Boolean,
  message: Schema.String,
  id: Schema.optional(Schema.Number),
  created: Schema.optional(Schema.Boolean),
  restored: Schema.optional(Schema.Boolean),
  status: Schema.optional(Schema.String),
  fileSha256: Schema.optional(Schema.String),
});
export type UploadEvaluationResponse = typeof UploadEvaluationResponse.Type;

export const EvaluationFileRef = Schema.Struct({
  key: Schema.NonEmptyString.pipe(Schema.check(Schema.isMaxLength(MAX_EVALUATION_FILE_KEY_LENGTH))),
  sha256: Schema.String.pipe(Schema.check(Schema.isPattern(/^[0-9a-f]{64}$/i))),
  size: Schema.Number.pipe(
    Schema.check(Schema.isInt()),
    Schema.check(Schema.isBetween({ minimum: 1, maximum: MAX_EVALUATION_PDF_SIZE })),
  ),
});
export type EvaluationFileRef = typeof EvaluationFileRef.Type;

export const EvaluationImportTerm = Schema.Struct({
  year: Schema.Number.pipe(
    Schema.check(Schema.isInt()),
    Schema.check(Schema.isBetween({ minimum: 1950, maximum: 2100 })),
  ),
  modality: Schema.NonEmptyString.pipe(Schema.check(Schema.isMaxLength(64))),
  period: Schema.Number.pipe(Schema.check(Schema.isInt())),
});
export type EvaluationImportTerm = typeof EvaluationImportTerm.Type;

export const EvaluationImportItem = Schema.Struct({
  courseCode: Schema.NonEmptyString.pipe(Schema.check(Schema.isMaxLength(32))),
  term: Schema.optional(Schema.NullOr(EvaluationImportTerm)),
  professorId: Schema.optional(Schema.NullOr(Schema.Number)),
  professorName: Schema.optional(
    Schema.NullOr(Schema.String.pipe(Schema.check(Schema.isMaxLength(200)))),
  ),
  type: EvaluationType,
  number: Schema.optional(Schema.NullOr(Schema.Number)),
  name: Schema.optional(Schema.NullOr(Schema.String.pipe(Schema.check(Schema.isMaxLength(128))))),
  coordinated: Schema.optional(Schema.Boolean),
  answersIncluded: Schema.optional(Schema.Boolean),
  answersSeparate: Schema.optional(Schema.Boolean),
  extraordinary: Schema.optional(Schema.Boolean),
  variant: Schema.optional(Schema.NullOr(Schema.Number)),
  file: EvaluationFileRef,
  answerFile: Schema.optional(Schema.NullOr(EvaluationFileRef)),
});
export type EvaluationImportItem = typeof EvaluationImportItem.Type;

export const EvaluationImportBatch = Schema.Array(EvaluationImportItem).check(
  Schema.isMaxLength(200),
);
export type EvaluationImportBatch = typeof EvaluationImportBatch.Type;

export const EvaluationImportResult = Schema.Struct({
  id: Schema.Number,
  created: Schema.Boolean,
  restored: Schema.Boolean,
  status: Schema.String,
  fileSha256: Schema.String,
});
export type EvaluationImportResult = typeof EvaluationImportResult.Type;

export const UploadEvaluationBatchResponse = Schema.Array(EvaluationImportResult);
export type UploadEvaluationBatchResponse = typeof UploadEvaluationBatchResponse.Type;

/**
 * Strips characters that could break out of a quoted `Content-Disposition`
 * filename (quotes, backslashes, CR/LF, path separators, control chars).
 * The evaluation `name` for type `otro` is user-controlled, so the finished
 * filename is always passed through this before reaching a response header.
 */
export function sanitizeDownloadFileName(fileName: string): string {
  const sanitized = fileName
    .split("")
    .map((char) => {
      const code = char.codePointAt(0) ?? 0;
      return char === '"' ||
        char === "\\" ||
        char === "/" ||
        code < 0x20 ||
        code === 0x7f ||
        code > 0xff
        ? "_"
        : char;
    })
    .join("")
    .replace(/_+/g, "_")
    .trim();
  const fallback = "evaluacion.pdf";
  if (sanitized === "" || sanitized === ".pdf") return fallback;
  return sanitized.length > 255 ? `${sanitized.slice(0, 251)}.pdf` : sanitized;
}

export function formatFileName(
  courseCode: string | null,
  type: string | null,
  number: number | null,
  name: string | null,
  extraordinary: boolean,
  variant: number | null,
): string {
  if (type === "otro" && name && name.trim() !== "") {
    return sanitizeDownloadFileName(`${courseCode ?? "evaluacion"}-${name.trim()}.pdf`);
  }

  if (!type) return sanitizeDownloadFileName(`${courseCode ?? "evaluacion"}.pdf`);

  const base = `${courseCode ?? "evaluacion"}-${type.toUpperCase()}`;
  const withNumber = number && number > 0 ? `${base}-${number}` : base;
  const withExtraordinary = extraordinary ? `${withNumber}-EXTRAORDINARIO` : withNumber;
  const withVariant = variant !== null ? `${withExtraordinary}-V${variant}` : withExtraordinary;
  return sanitizeDownloadFileName(`${withVariant}.pdf`);
}

export interface EvaluationFields {
  readonly type: EvaluationType;
  readonly number: number | null;
  readonly name: string | null;
  readonly coordinated: boolean;
  readonly answersIncluded: boolean;
  readonly answersSeparate: boolean;
  readonly extraordinary: boolean;
  readonly variant: number | null;
}

export interface EvaluationUploadFields extends EvaluationFields {
  readonly courseId: number;
  readonly termId: number | null;
  readonly professorId: number | null;
}

export interface EvaluationUploadPayload extends EvaluationUploadFields {
  readonly turnstileToken: string;
}

export function validateEvaluationFields(
  payload: Record<string, unknown>,
):
  | { readonly valid: true; readonly data: EvaluationFields }
  | { readonly valid: false; readonly error: string } {
  const validTypes = [
    "parcial",
    "quiz",
    "final",
    "reposicion",
    "tarea",
    "proyecto",
    "otro",
  ] as const;
  const type = payload.type as EvaluationType;
  if (!validTypes.includes(type)) {
    return { valid: false, error: "type invalido" };
  }

  const number =
    payload.number === null || payload.number === undefined || payload.number === ""
      ? null
      : Number(payload.number);
  if (number !== null && (!Number.isInteger(number) || number <= 0)) {
    return { valid: false, error: "number invalido" };
  }

  const name =
    typeof payload.name === "string" && payload.name.trim() !== ""
      ? payload.name.trim().slice(0, 128)
      : null;

  const requiresNumber = ["parcial", "quiz", "reposicion", "tarea", "proyecto"];
  if (type === "otro") {
    if (!name) {
      return { valid: false, error: "name es requerido cuando type es 'otro'" };
    }
  } else if (name !== null) {
    return { valid: false, error: "name solo se permite cuando type es 'otro'" };
  }

  if (requiresNumber.includes(type) && number === null) {
    return { valid: false, error: "number es requerido para este tipo de evaluacion" };
  }

  if (!requiresNumber.includes(type) && number !== null) {
    return { valid: false, error: "number no aplica para este tipo de evaluacion" };
  }

  const extraordinary = payload.extraordinary === true || payload.extraordinary === "true";
  const variant =
    payload.variant === null || payload.variant === undefined || payload.variant === ""
      ? null
      : Number(payload.variant);
  if (variant !== null && (!Number.isInteger(variant) || variant < 1 || variant > 99)) {
    return { valid: false, error: "variant debe estar entre 1 y 99" };
  }
  if (variant !== null && number === null) {
    return { valid: false, error: "variant requiere un number" };
  }

  const coordinated = payload.coordinated === true || payload.coordinated === "true";
  const answersIncluded = payload.answersIncluded === true || payload.answersIncluded === "true";
  const answersSeparate = payload.answersSeparate === true || payload.answersSeparate === "true";

  return {
    valid: true,
    data: {
      type,
      number,
      name,
      coordinated,
      answersIncluded,
      answersSeparate,
      extraordinary,
      variant,
    },
  };
}

export function validateUploadFields(
  payload: Record<string, unknown>,
):
  | { readonly valid: true; readonly data: EvaluationUploadFields }
  | { readonly valid: false; readonly error: string } {
  const courseId = Number(payload.courseId);
  if (!Number.isInteger(courseId) || courseId <= 0) {
    return { valid: false, error: "courseId debe ser un entero positivo" };
  }

  const termId =
    payload.termId === null || payload.termId === undefined || payload.termId === ""
      ? null
      : Number(payload.termId);
  if (termId !== null && (!Number.isInteger(termId) || termId <= 0)) {
    return { valid: false, error: "termId invalido" };
  }

  const professorId =
    payload.professorId === null || payload.professorId === undefined || payload.professorId === ""
      ? null
      : Number(payload.professorId);
  if (professorId !== null && (!Number.isInteger(professorId) || professorId <= 0)) {
    return { valid: false, error: "professorId invalido" };
  }

  const fields = validateEvaluationFields(payload);
  if (!fields.valid) return fields;

  return {
    valid: true,
    data: {
      courseId,
      termId,
      professorId,
      ...fields.data,
    },
  };
}

export function validateUploadPayload(
  payload: Record<string, unknown>,
):
  | { readonly valid: true; readonly data: EvaluationUploadPayload }
  | { readonly valid: false; readonly error: string } {
  const fields = validateUploadFields(payload);
  if (!fields.valid) return fields;

  const turnstileToken =
    typeof payload.turnstileToken === "string" ? payload.turnstileToken.trim() : "";
  if (!turnstileToken) {
    return { valid: false, error: "turnstileToken es requerido" };
  }

  return {
    valid: true,
    data: {
      ...fields.data,
      turnstileToken,
    },
  };
}
