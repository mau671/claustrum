import { Schema } from "effect";
import { HttpApiEndpoint, HttpApiGroup } from "effect/http-api";

import { Campus, CampusesQuery } from "../domain/Campuses";
import { ForbiddenError, UnauthorizedError } from "../domain/Users";

export class CampusesApiGroup extends HttpApiGroup.make("campuses")
  .add(
    HttpApiEndpoint.get("list", "/", {
      query: CampusesQuery,
      success: Schema.Array(Campus),
      error: [UnauthorizedError, ForbiddenError],
    }),
  )
  .prefix("/campuses") {}
