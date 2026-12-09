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
  UnitPlanLevelParams,
  UnitPlanParams,
  WriteErrors,
} from "../domain/Writes";

const errors = [UnauthorizedError, ForbiddenError, ...WriteErrors] as const;

const oneOrMany = <S extends Schema.Top>(schema: S) => Schema.Union([schema, Schema.Array(schema)]);

export class CatalogApiGroup extends HttpApiGroup.make("catalog").add(
  // ------------------------------------------------------------------
  // Campuses
  // ------------------------------------------------------------------
  HttpApiEndpoint.post("createCampus", "/campuses", {
    payload: CampusCreateBatch,
    success: oneOrMany(CampusResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateCampuses", "/campuses", {
    payload: CampusUpdateBatch,
    success: oneOrMany(CampusResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateCampus", "/campuses/:code", {
    params: CodeParams,
    payload: CampusPatchBatch,
    success: oneOrMany(CampusResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteCampus", "/campuses/:code", {
    params: CodeParams,
    error: errors,
  }),

  // ------------------------------------------------------------------
  // Rooms
  // ------------------------------------------------------------------
  HttpApiEndpoint.get("listRooms", "/campuses/:code/rooms", {
    params: CodeParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(RoomResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("createRoom", "/campuses/:code/rooms", {
    params: CodeParams,
    payload: RoomCreateBatch,
    success: oneOrMany(RoomResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateRooms", "/campuses/:code/rooms", {
    params: CodeParams,
    payload: RoomUpdateBatch,
    success: oneOrMany(RoomResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateRoom", "/campuses/:code/rooms/:building/:number", {
    params: RoomParams,
    payload: RoomPatchBatch,
    success: oneOrMany(RoomResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteRoom", "/campuses/:code/rooms/:building/:number", {
    params: RoomParams,
    error: errors,
  }),

  // ------------------------------------------------------------------
  // Academic units
  // ------------------------------------------------------------------
  HttpApiEndpoint.post("createAcademicUnit", "/academicunits", {
    payload: AcademicUnitCreateBatch,
    success: oneOrMany(AcademicUnitResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateAcademicUnits", "/academicunits", {
    payload: AcademicUnitUpdateBatch,
    success: oneOrMany(AcademicUnitResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateAcademicUnit", "/academicunits/:code", {
    params: CodeParams,
    payload: AcademicUnitPatchBatch,
    success: oneOrMany(AcademicUnitResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteAcademicUnit", "/academicunits/:code", {
    params: CodeParams,
    error: errors,
  }),
  HttpApiEndpoint.get("listUnitCampuses", "/academicunits/:code/campuses", {
    params: CodeParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(CampusResponse),
    error: errors,
  }),
  HttpApiEndpoint.put("replaceUnitCampuses", "/academicunits/:code/campuses", {
    params: CodeParams,
    payload: CodesPut,
    success: Schema.Array(CampusResponse),
    error: errors,
  }),

  // ------------------------------------------------------------------
  // Study plans
  // ------------------------------------------------------------------
  HttpApiEndpoint.get("listStudyPlans", "/academicunits/:code/studyplans", {
    params: CodeParams,
    query: StudyPlansListQuery,
    success: Schema.Array(StudyPlanWithChildrenResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("createStudyPlan", "/academicunits/:code/studyplans", {
    params: CodeParams,
    payload: StudyPlanCreateBatch,
    success: oneOrMany(StudyPlanResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateStudyPlans", "/academicunits/:code/studyplans", {
    params: CodeParams,
    payload: StudyPlanUpdateBatch,
    success: oneOrMany(StudyPlanResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateStudyPlan", "/academicunits/:code/studyplans/:externalPlanId", {
    params: UnitPlanParams,
    payload: StudyPlanPatchBatch,
    success: oneOrMany(StudyPlanResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteStudyPlan", "/academicunits/:code/studyplans/:externalPlanId", {
    params: UnitPlanParams,
    error: errors,
  }),
  HttpApiEndpoint.get(
    "listPlanCampuses",
    "/academicunits/:code/studyplans/:externalPlanId/campuses",
    {
      params: UnitPlanParams,
      query: IncludeInactiveQuery,
      success: Schema.Array(CampusResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.put(
    "replacePlanCampuses",
    "/academicunits/:code/studyplans/:externalPlanId/campuses",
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
  HttpApiEndpoint.get("listLevels", "/academicunits/:code/studyplans/:externalPlanId/levels", {
    params: UnitPlanParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(LevelResponse),
    error: errors,
  }),
  HttpApiEndpoint.post("createLevel", "/academicunits/:code/studyplans/:externalPlanId/levels", {
    params: UnitPlanParams,
    payload: LevelCreateBatch,
    success: oneOrMany(LevelResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateLevels", "/academicunits/:code/studyplans/:externalPlanId/levels", {
    params: UnitPlanParams,
    payload: LevelUpdateBatch,
    success: oneOrMany(LevelResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch(
    "updateLevel",
    "/academicunits/:code/studyplans/:externalPlanId/levels/:levelNumber",
    {
      params: UnitPlanLevelParams,
      payload: LevelPatchBatch,
      success: oneOrMany(LevelResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.delete(
    "deleteLevel",
    "/academicunits/:code/studyplans/:externalPlanId/levels/:levelNumber",
    {
      params: UnitPlanLevelParams,
      error: errors,
    },
  ),
  HttpApiEndpoint.get(
    "listLevelCourses",
    "/academicunits/:code/studyplans/:externalPlanId/levels/:levelNumber/courses",
    {
      params: UnitPlanLevelParams,
      query: IncludeInactiveQuery,
      success: Schema.Array(LevelCourseResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.put(
    "replaceLevelCourses",
    "/academicunits/:code/studyplans/:externalPlanId/levels/:levelNumber/courses",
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
    "/academicunits/:code/studyplans/:externalPlanId/relations",
    {
      params: UnitPlanParams,
      query: IncludeInactiveQuery,
      success: Schema.Array(RelationResponse),
      error: errors,
    },
  ),
  HttpApiEndpoint.put(
    "replacePlanRelations",
    "/academicunits/:code/studyplans/:externalPlanId/relations",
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
  HttpApiEndpoint.post("createCourse", "/courses", {
    payload: CourseCreateBatch,
    success: oneOrMany(CourseResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateCourses", "/courses", {
    payload: CourseUpdateBatch,
    success: oneOrMany(CourseResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateCourse", "/courses/:code", {
    params: CodeParams,
    payload: CoursePatchBatch,
    success: oneOrMany(CourseResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteCourse", "/courses/:code", {
    params: CodeParams,
    error: errors,
  }),

  // ------------------------------------------------------------------
  // Professors
  // ------------------------------------------------------------------
  HttpApiEndpoint.post("createProfessor", "/professors", {
    payload: ProfessorCreateBatch,
    success: oneOrMany(ProfessorResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateProfessors", "/professors", {
    payload: ProfessorUpdateBatch,
    success: oneOrMany(ProfessorResponse),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateProfessor", "/professors/:id", {
    params: ProfessorParams,
    payload: ProfessorPatchBatch,
    success: oneOrMany(ProfessorResponse),
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteProfessor", "/professors/:id", {
    params: ProfessorParams,
    error: errors,
  }),

  // ------------------------------------------------------------------
  // Terms and term events
  // ------------------------------------------------------------------
  HttpApiEndpoint.post("createTerm", "/terms", {
    payload: TermPayloadBatch,
    success: oneOrMany(AcademicTerm),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateTerms", "/terms", {
    payload: TermUpdateBatch,
    success: oneOrMany(AcademicTerm),
    error: errors,
  }),
  HttpApiEndpoint.get("getTerm", "/terms/:year/:modality/:period", {
    params: TermPathParams,
    success: AcademicTerm,
    error: errors,
  }),
  HttpApiEndpoint.patch("updateTerm", "/terms/:year/:modality/:period", {
    params: TermPathParams,
    payload: TermPatch,
    success: AcademicTerm,
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteTerm", "/terms/:year/:modality/:period", {
    params: TermPathParams,
    error: errors,
  }),
  HttpApiEndpoint.get("listTermEvents", "/terms/:year/:modality/:period/events", {
    params: TermPathParams,
    query: IncludeInactiveQuery,
    success: Schema.Array(AcademicTermEvent),
    error: errors,
  }),
  HttpApiEndpoint.post("createTermEvent", "/terms/:year/:modality/:period/events", {
    params: TermPathParams,
    payload: TermEventPayloadBatch,
    success: oneOrMany(AcademicTermEvent),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateTermEvents", "/terms/:year/:modality/:period/events", {
    params: TermPathParams,
    payload: TermEventUpdateBatch,
    success: oneOrMany(AcademicTermEvent),
    error: errors,
  }),
  HttpApiEndpoint.patch("updateTermEvent", "/terms/:year/:modality/:period/events/:eventId", {
    params: TermEventPathParams,
    payload: TermEventPatch,
    success: AcademicTermEvent,
    error: errors,
  }),
  HttpApiEndpoint.delete("deleteTermEvent", "/terms/:year/:modality/:period/events/:eventId", {
    params: TermEventPathParams,
    error: errors,
  }),
) {}
