import { Schema } from "effect";
import { HttpApiEndpoint, HttpApiGroup } from "effect/http-api";

import { AcademicTerm, ActiveTermsQuery, SuggestedTermQuery, TermsQuery } from "../domain/Terms";
import { ForbiddenError, UnauthorizedError } from "../domain/Users";

export class TermsApiGroup extends HttpApiGroup.make("terms")
  .add(
    HttpApiEndpoint.get("active", "/active", {
      query: ActiveTermsQuery,
      success: Schema.Array(AcademicTerm),
    }),
  )
  .add(
    HttpApiEndpoint.get("suggested", "/suggested", {
      query: SuggestedTermQuery,
      success: Schema.NullOr(Schema.Number),
    }),
  )
  .add(
    HttpApiEndpoint.get("list", "/", {
      query: TermsQuery,
      success: Schema.Array(AcademicTerm),
      error: [UnauthorizedError, ForbiddenError],
    }),
  )
  .prefix("/terms") {}
