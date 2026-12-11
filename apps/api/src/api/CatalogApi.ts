import { Schema } from "effect";
import { HttpApiEndpoint, HttpApiGroup } from "effect/http-api";

import {
  AcademicTerm,
  AcademicTermEvent,
  TermEventPayloadBatch,
  TermEventPatch,
  TermEventPathParams,
  TermEventUpdateBatch,
  TermPathParams,
  TermPatch,
  TermPayloadBatch,
  TermUpdateBatch,
} from "../domain/Terms";
import { ForbiddenError, UnauthorizedError } from "../domain/Users";
import {
  AcademicUnitCreateBatch,
  AcademicUnitPatchBatch,
  AcademicUnitResponse,
  AcademicUnitUpdateBatch,
  CampusCreateBatch,
  CampusPatchBatch,
  CampusResponse,
  CampusUpdateBatch,
  CodeParams,
  CodesPut,
  CourseCreateBatch,
  CoursePatchBatch,
  CourseResponse,
  CourseUpdateBatch,
  IncludeInactiveQuery,
  LevelCourseResponse,
  LevelCoursesPut,
  LevelCreateBatch,
  LevelPatchBatch,
  LevelResponse,
  LevelUpdateBatch,
  ModalityCodeParams,
  ModalityCreateBatch,
  ModalityPatchBatch,
  ModalityResponse,
  ModalityUpdateBatch,
  ProfessorCreateBatch,
  ProfessorParams,
  ProfessorPatchBatch,
  ProfessorResponse,
  ProfessorUpdateBatch,
  RelationResponse,
  RelationsPut,
  RoomCreateBatch,
  RoomParams,
  RoomPatchBatch,
  RoomResponse,
  RoomUpdateBatch,
  StudyPlanCreateBatch,
  StudyPlanPatchBatch,
  StudyPlanResponse,
  StudyPlanUpdateBatch,
  StudyPlansListQuery,
  StudyPlanWithChildrenResponse,
  AcademicUnitWithCampusesResponse,
  SlugAcademicUnitsQuery,
  SlugCampusesQuery,
  SlugProfessorsQuery,
  UnitPlanLevelParams,
  UnitPlanParams,
  UniversitySlugParams,
  WriteErrors,
} from "../domain/Writes";

const errors = [UnauthorizedError, ForbiddenError, ...WriteErrors] as const;

const oneOrMany = <S extends Schema.Top>(schema: S) => Schema.Union([schema, Schema.Array(schema)]);

export class CatalogApiGroup extends HttpApiGroup.make("catalog").add(
  // ------------------------------------------------------------------
  // Campuses
  // ------------------------------------------------------------------
  HttpApiEndpoint.get("listCampuses", "/universities/:shortName/campuses", {
    params: UniversitySlugParams,
    query: SlugCampusesQuery,
    success: Schema.Array(CampusResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("createCampus", "/universities/:shortName/campuses", {
    params: UniversitySlugParams,
    payload: CampusCreateBatch,
    success: oneOrMany(CampusResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateCampuses", "/universities/:shortName/campuses", {
    params: UniversitySlugParams,
    payload: CampusUpdateBatch,
    success: oneOrMany(CampusResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateCampus", "/universities/:shortName/campuses/:code", {
    params: CodeParams,
    payload: CampusPatchBatch,
    success: oneOrMany(CampusResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteCampus", "/universities/:shortName/campuses/:code", {
    params: CodeParams,
    error: errors,
  }),

  // ------------------------------------------------------------------
  // Rooms
  // ------------------------------------------------------------------
  HttpApiEndpoint.get("listRooms", "/universities/:shortName/campuses/:code/rooms", {
    params: CodeParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(RoomResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("createRoom", "/universities/:shortName/campuses/:code/rooms", {
    params: CodeParams,
    payload: RoomCreateBatch,
    success: oneOrMany(RoomResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateRooms", "/universities/:shortName/campuses/:code/rooms", {
    params: CodeParams,
    payload: RoomUpdateBatch,
    success: oneOrMany(RoomResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch(
    "updateRoom",
    "/universities/:shortName/campuses/:code/rooms/:building/:number",
    {
      params: RoomParams,
      payload: RoomPatchBatch,
      success: oneOrMany(RoomResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.delete(
    "deleteRoom",
    "/universities/:shortName/campuses/:code/rooms/:building/:number",
    {
      params: RoomParams,
      error: errors,
    },
  ),

  // ------------------------------------------------------------------
  // Academic units
  // ------------------------------------------------------------------
  HttpApiEndpoint.get("listAcademicUnits", "/universities/:shortName/academicunits", {
    params: UniversitySlugParams,
    query: SlugAcademicUnitsQuery,
    success: Schema.Array(AcademicUnitWithCampusesResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("createAcademicUnit", "/universities/:shortName/academicunits", {
    params: UniversitySlugParams,
    payload: AcademicUnitCreateBatch,
    success: oneOrMany(AcademicUnitResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateAcademicUnits", "/universities/:shortName/academicunits", {
    params: UniversitySlugParams,
    payload: AcademicUnitUpdateBatch,
    success: oneOrMany(AcademicUnitResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateAcademicUnit", "/universities/:shortName/academicunits/:code", {
    params: CodeParams,
    payload: AcademicUnitPatchBatch,
    success: oneOrMany(AcademicUnitResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteAcademicUnit", "/universities/:shortName/academicunits/:code", {
    params: CodeParams,
    error: errors,
  }),
  HttpApiEndpoint.get("listUnitCampuses", "/universities/:shortName/academicunits/:code/campuses", {
    params: CodeParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(CampusResponse),
    error: errors,
  }),
  HttpApiEndpoint.put(
    "replaceUnitCampuses",
    "/universities/:shortName/academicunits/:code/campuses",
    {
      params: CodeParams,
      payload: CodesPut,
      success: Schema.Array(CampusResponse),
      error: errors,
    },
  ),

  // ------------------------------------------------------------------
  // Study plans
  // ------------------------------------------------------------------
  HttpApiEndpoint.get("listStudyPlans", "/universities/:shortName/academicunits/:code/studyplans", {
    params: CodeParams,
    query: StudyPlansListQuery,
    success: Schema.Array(StudyPlanWithChildrenResponse),
    error: errors,
  }),
  HttpApiEndpoint.post(
    "createStudyPlan",
    "/universities/:shortName/academicunits/:code/studyplans",
    {
      params: CodeParams,
      payload: StudyPlanCreateBatch,
      success: oneOrMany(StudyPlanResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.patch(
    "updateStudyPlans",
    "/universities/:shortName/academicunits/:code/studyplans",
    {
      params: CodeParams,
      payload: StudyPlanUpdateBatch,
      success: oneOrMany(StudyPlanResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.patch(
    "updateStudyPlan",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId",
    {
      params: UnitPlanParams,
      payload: StudyPlanPatchBatch,
      success: oneOrMany(StudyPlanResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.delete(
    "deleteStudyPlan",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId",
    {
      params: UnitPlanParams,
      error: errors,
    },
  ),
  HttpApiEndpoint.get(
    "listPlanCampuses",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId/campuses",
    {
      params: UnitPlanParams,
      query: IncludeInactiveQuery,
      success: Schema.Array(CampusResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.put(
    "replacePlanCampuses",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId/campuses",
    {
      params: UnitPlanParams,
      payload: CodesPut,
      success: Schema.Array(CampusResponse),
      error: errors,
    },
  ),

  // ------------------------------------------------------------------
  // Levels
  // ------------------------------------------------------------------
  HttpApiEndpoint.get(
    "listLevels",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId/levels",
    {
      params: UnitPlanParams,
      query: IncludeInactiveQuery,
      success: Schema.Array(LevelResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.post(
    "createLevel",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId/levels",
    {
      params: UnitPlanParams,
      payload: LevelCreateBatch,
      success: oneOrMany(LevelResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.patch(
    "updateLevels",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId/levels",
    {
      params: UnitPlanParams,
      payload: LevelUpdateBatch,
      success: oneOrMany(LevelResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.patch(
    "updateLevel",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId/levels/:levelNumber",
    {
      params: UnitPlanLevelParams,
      payload: LevelPatchBatch,
      success: oneOrMany(LevelResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.delete(
    "deleteLevel",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId/levels/:levelNumber",
    {
      params: UnitPlanLevelParams,
      error: errors,
    },
  ),
  HttpApiEndpoint.get(
    "listLevelCourses",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId/levels/:levelNumber/courses",
    {
      params: UnitPlanLevelParams,
      query: IncludeInactiveQuery,
      success: Schema.Array(LevelCourseResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.put(
    "replaceLevelCourses",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId/levels/:levelNumber/courses",
    {
      params: UnitPlanLevelParams,
      payload: LevelCoursesPut,
      success: Schema.Array(LevelCourseResponse),
      error: errors,
    },
  ),

  // ------------------------------------------------------------------
  // Plan relations
  // ------------------------------------------------------------------
  HttpApiEndpoint.get(
    "listPlanRelations",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId/relations",
    {
      params: UnitPlanParams,
      query: IncludeInactiveQuery,
      success: Schema.Array(RelationResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.put(
    "replacePlanRelations",
    "/universities/:shortName/academicunits/:code/studyplans/:externalPlanId/relations",
    {
      params: UnitPlanParams,
      payload: RelationsPut,
      success: Schema.Array(RelationResponse),
      error: errors,
    },
  ),

  // ------------------------------------------------------------------
  // Courses
  // ------------------------------------------------------------------
  HttpApiEndpoint.get("listCourses", "/universities/:shortName/courses", {
    params: UniversitySlugParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(CourseResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("createCourse", "/universities/:shortName/courses", {
    params: UniversitySlugParams,
    payload: CourseCreateBatch,
    success: oneOrMany(CourseResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateCourses", "/universities/:shortName/courses", {
    params: UniversitySlugParams,
    payload: CourseUpdateBatch,
    success: oneOrMany(CourseResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateCourse", "/universities/:shortName/courses/:code", {
    params: CodeParams,
    payload: CoursePatchBatch,
    success: oneOrMany(CourseResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteCourse", "/universities/:shortName/courses/:code", {
    params: CodeParams,
    error: errors,
  }),

  // ------------------------------------------------------------------
  // Professors
  // ------------------------------------------------------------------
  HttpApiEndpoint.get("listProfessors", "/universities/:shortName/professors", {
    params: UniversitySlugParams,
    query: SlugProfessorsQuery,
    success: Schema.Array(ProfessorResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("createProfessor", "/universities/:shortName/professors", {
    params: UniversitySlugParams,
    payload: ProfessorCreateBatch,
    success: oneOrMany(ProfessorResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateProfessors", "/universities/:shortName/professors", {
    params: UniversitySlugParams,
    payload: ProfessorUpdateBatch,
    success: oneOrMany(ProfessorResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateProfessor", "/universities/:shortName/professors/:id", {
    params: ProfessorParams,
    payload: ProfessorPatchBatch,
    success: oneOrMany(ProfessorResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteProfessor", "/universities/:shortName/professors/:id", {
    params: ProfessorParams,
    error: errors,
  }),

  // ------------------------------------------------------------------
  // Academic modalities (per-university catalog)
  // ------------------------------------------------------------------
  HttpApiEndpoint.get("listModalities", "/universities/:shortName/modalities", {
    params: UniversitySlugParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(ModalityResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("createModality", "/universities/:shortName/modalities", {
    params: UniversitySlugParams,
    payload: ModalityCreateBatch,
    success: oneOrMany(ModalityResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateModalities", "/universities/:shortName/modalities", {
    params: UniversitySlugParams,
    payload: ModalityUpdateBatch,
    success: oneOrMany(ModalityResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateModality", "/universities/:shortName/modalities/:code", {
    params: ModalityCodeParams,
    payload: ModalityPatchBatch,
    success: oneOrMany(ModalityResponse),
    error: errors,
  }),

  // ------------------------------------------------------------------
  // Terms and term events
  // ------------------------------------------------------------------
  HttpApiEndpoint.post("createTerm", "/universities/:shortName/terms", {
    params: UniversitySlugParams,
    payload: TermPayloadBatch,
    success: oneOrMany(AcademicTerm),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateTerms", "/universities/:shortName/terms", {
    params: UniversitySlugParams,
    payload: TermUpdateBatch,
    success: oneOrMany(AcademicTerm),
    error: errors,
  }),
  HttpApiEndpoint.get("listTerms", "/universities/:shortName/terms", {
    params: UniversitySlugParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(AcademicTerm),
    error: errors,
  }),
  HttpApiEndpoint.get("getTerm", "/universities/:shortName/terms/:year/:modality/:period", {
    params: TermPathParams,
    success: AcademicTerm,
    error: errors,
  }),
  HttpApiEndpoint.patch("updateTerm", "/universities/:shortName/terms/:year/:modality/:period", {
    params: TermPathParams,
    payload: TermPatch,
    success: AcademicTerm,
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteTerm", "/universities/:shortName/terms/:year/:modality/:period", {
    params: TermPathParams,
    error: errors,
  }),
  HttpApiEndpoint.get(
    "listTermEvents",
    "/universities/:shortName/terms/:year/:modality/:period/events",
    {
      params: TermPathParams,
      query: IncludeInactiveQuery,
      success: Schema.Array(AcademicTermEvent),
      error: errors,
    },
  ),
  HttpApiEndpoint.post(
    "createTermEvent",
    "/universities/:shortName/terms/:year/:modality/:period/events",
    {
      params: TermPathParams,
      payload: TermEventPayloadBatch,
      success: oneOrMany(AcademicTermEvent),
      error: errors,
    },
  ),
  HttpApiEndpoint.patch(
    "updateTermEvents",
    "/universities/:shortName/terms/:year/:modality/:period/events",
    {
      params: TermPathParams,
      payload: TermEventUpdateBatch,
      success: oneOrMany(AcademicTermEvent),
      error: errors,
    },
  ),
  HttpApiEndpoint.patch(
    "updateTermEvent",
    "/universities/:shortName/terms/:year/:modality/:period/events/:eventId",
    {
      params: TermEventPathParams,
      payload: TermEventPatch,
      success: AcademicTermEvent,
      error: errors,
    },
  ),
  HttpApiEndpoint.delete(
    "deleteTermEvent",
    "/universities/:shortName/terms/:year/:modality/:period/events/:eventId",
    {
      params: TermEventPathParams,
      error: errors,
    },
  ),
) {}
