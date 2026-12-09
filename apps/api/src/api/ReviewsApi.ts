import { Schema } from "effect";
import { HttpApi, HttpApiEndpoint, HttpApiGroup } from "effect/http-api";

import {
  CreateReviewPayloadBatch,
  CreateReviewResponse,
  GetReviewQuery,
  ListReviewsQuery,
  ModerateReviewPayload,
  ModerateReviewResponse,
  PublicReviewItem,
  ReviewBadRequest,
  ReviewDetail,
  ReviewForbidden,
  ReviewIdParam,
  ReviewInternalServerError,
  ReviewNotFound,
  ReviewReactionPayload,
  ReviewReactionResponse,
  ReviewReportPayload,
  ReviewReportResponse,
  ReviewUnauthorized,
  SuccessResponse,
} from "../domain/Reviews";
import { ForbiddenError, UnauthorizedError } from "../domain/Users";
import { WriteErrors } from "../domain/Writes";

const oneOrMany = <S extends Schema.Top>(schema: S) => Schema.Union([schema, Schema.Array(schema)]);

export class ReviewsApiGroup extends HttpApiGroup.make("reviews")
  .add(
    HttpApiEndpoint.get("list", "/", {
      query: ListReviewsQuery,
      success: Schema.Array(PublicReviewItem),
      error: ReviewForbidden,
    }),
    HttpApiEndpoint.post("create", "/", {
      payload: CreateReviewPayloadBatch,
      success: oneOrMany(CreateReviewResponse),
      error: [
        ReviewBadRequest,
        ReviewUnauthorized,
        ReviewForbidden,
        ReviewInternalServerError,
        UnauthorizedError,
        ForbiddenError,
        ...WriteErrors,
      ],
    }),
    HttpApiEndpoint.get("getById", "/:id", {
      params: ReviewIdParam,
      query: GetReviewQuery,
      success: ReviewDetail,
      error: ReviewNotFound,
    }),
    HttpApiEndpoint.patch("moderate", "/:id", {
      params: ReviewIdParam,
      payload: ModerateReviewPayload,
      success: ModerateReviewResponse,
      error: [
        ReviewBadRequest,
        ReviewUnauthorized,
        ReviewForbidden,
        ReviewNotFound,
        ...WriteErrors,
      ],
    }),
    HttpApiEndpoint.delete("remove", "/:id", {
      params: ReviewIdParam,
      success: SuccessResponse,
      error: [ReviewUnauthorized, ReviewForbidden, ReviewNotFound, ...WriteErrors],
    }),
    HttpApiEndpoint.post("react", "/:id/reactions", {
      params: ReviewIdParam,
      payload: ReviewReactionPayload,
      success: ReviewReactionResponse,
      error: [ReviewUnauthorized, ReviewForbidden, ReviewNotFound, ...WriteErrors],
    }),
    HttpApiEndpoint.post("report", "/:id/reports", {
      params: ReviewIdParam,
      payload: ReviewReportPayload,
      success: ReviewReportResponse,
      error: [
        ReviewBadRequest,
        ReviewUnauthorized,
        ReviewForbidden,
        ReviewNotFound,
        ReviewInternalServerError,
      ],
    }),
  )
  .prefix("/reviews") {}

export class ReviewsApi extends HttpApi.make("ReviewsApi").add(ReviewsApiGroup) {}
