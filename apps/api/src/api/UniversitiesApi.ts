import { Schema } from "effect";
import { HttpApiEndpoint, HttpApiGroup } from "effect/http-api";

import { University, UniversityIdentityConfig } from "../domain/Universities";
import { UniversitySlugParams, WriteErrors } from "../domain/Writes";

export class UniversitiesApiGroup extends HttpApiGroup.make("universities")
  .add(
    HttpApiEndpoint.get("list", "/", {
      success: Schema.Array(University),
    }),
    HttpApiEndpoint.get("identityConfig", "/:shortName/identity-config", {
      params: UniversitySlugParams,
      success: UniversityIdentityConfig,
      error: [...WriteErrors],
    }),
  )
  .prefix("/universities") {}
