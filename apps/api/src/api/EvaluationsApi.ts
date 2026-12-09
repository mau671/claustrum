import { HttpApi, HttpApiEndpoint, HttpApiGroup, HttpApiSchema } from "effect/http-api";
import * as Schema from "effect/Schema";

import {
  BrowseEvaluationsQuery,
  EvaluationCourseItem,
  EvaluationDetail,
  EvaluationImportResult,
  EvaluationItem,
  EvaluationSearchRow,
  EvaluationTermItem,
  GetEvaluationQuery,
  GetEvaluationsQuery,
  ModerateEvaluationPayload,
  ModerateEvaluationResponse,
  SearchEvaluationsQuery,
  UploadEvaluationResponse,
} from "../domain/Evaluations";
import {
  BadRequestError,
  ForbiddenError,
  InternalServerError,
  NotFoundError,
  SuccessResponse,
  UnauthorizedError,
} from "../domain/Users";
import { WriteErrors } from "../domain/Writes";

const uploadSuccess = Schema.Union([
  UploadEvaluationResponse,
  Schema.Array(EvaluationImportResult),
]);

export class EvaluationsApiGroup extends HttpApiGroup.make("evaluations")
  .add(
    HttpApiEndpoint.get("list", "/", {
      query: GetEvaluationsQuery,
      success: Schema.Array(EvaluationItem),
      error: [BadRequestError, InternalServerError],
    }),
    HttpApiEndpoint.get("search", "/search", {
      query: SearchEvaluationsQuery,
      success: Schema.Array(EvaluationSearchRow),
      error: [BadRequestError, InternalServerError],
    }),
    HttpApiEndpoint.get("browseCourses", "/courses", {
      query: BrowseEvaluationsQuery,
      success: Schema.Array(EvaluationCourseItem),
      error: [BadRequestError, InternalServerError],
    }),
    HttpApiEndpoint.get("browseTerms", "/courses/:courseId/terms", {
      params: { courseId: Schema.NumberFromString },
      query: BrowseEvaluationsQuery,
      success: Schema.Array(EvaluationTermItem),
      error: [BadRequestError, InternalServerError],
    }),
    HttpApiEndpoint.get("browseEvaluations", "/courses/:courseId/terms/:termId/evaluations", {
      params: {
        courseId: Schema.NumberFromString,
        termId: Schema.String,
      },
      query: BrowseEvaluationsQuery,
      success: Schema.Array(EvaluationItem),
      error: [BadRequestError, InternalServerError],
    }),
    HttpApiEndpoint.post("upload", "/", {
      success: uploadSuccess,
      error: [
        BadRequestError,
        UnauthorizedError,
        ForbiddenError,
        NotFoundError,
        InternalServerError,
        ...WriteErrors,
      ],
    }),
    HttpApiEndpoint.get("getById", "/:id", {
      params: { id: Schema.NumberFromString },
      query: GetEvaluationQuery,
      success: EvaluationDetail,
      error: [
        UnauthorizedError,
        ForbiddenError,
        NotFoundError,
        InternalServerError,
        ...WriteErrors,
      ],
    }),
    HttpApiEndpoint.get("getFile", "/:id/file", {
      params: { id: Schema.NumberFromString },
      success: HttpApiSchema.StreamUint8Array({ contentType: "application/pdf" }),
      error: [UnauthorizedError, ForbiddenError, NotFoundError, InternalServerError],
    }),
    HttpApiEndpoint.get("getAnswers", "/:id/answers", {
      params: { id: Schema.NumberFromString },
      success: HttpApiSchema.StreamUint8Array({ contentType: "application/pdf" }),
      error: [UnauthorizedError, ForbiddenError, NotFoundError, InternalServerError],
    }),
    HttpApiEndpoint.patch("moderate", "/:id", {
      params: { id: Schema.NumberFromString },
      payload: ModerateEvaluationPayload,
      success: ModerateEvaluationResponse,
      error: [
        BadRequestError,
        UnauthorizedError,
        ForbiddenError,
        NotFoundError,
        InternalServerError,
      ],
    }),
    HttpApiEndpoint.delete("deleteEvaluation", "/:id", {
      params: { id: Schema.NumberFromString },
      success: SuccessResponse,
      error: [UnauthorizedError, ForbiddenError, NotFoundError, InternalServerError],
    }),
  )
  .prefix("/evaluations") {}

export class EvaluationsApi extends HttpApi.make("claustrum").add(EvaluationsApiGroup) {}
