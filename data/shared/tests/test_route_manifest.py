"""Route-manifest contract test (anti-masking).

The fake clients used elsewhere return ``[]`` for any GET path, which can
hide a publisher route the API does not serve yet. This test instead
records every call the real publisher makes while executing catalog and
offering scenarios, templates the paths, and asserts exact set equality
with the manifest below: an undeclared route fails, and a manifest route
that stops being exercised also fails.

Terms *events* are intentionally absent: the publisher never publishes
term events, so no such route may appear.
"""

from __future__ import annotations

import copy
import re
import unittest
from typing import Any

from claustrum_publisher.publisher import Publisher

SLUG = "itcr"
P = f"/universities/{SLUG}"

# (method, path template) for every route the publisher may construct.
MANIFEST: set[tuple[str, str]] = {
    # GET
    ("GET", "/universities/{slug}/campuses"),
    ("GET", "/universities/{slug}/modalities"),
    ("GET", "/universities/{slug}/academicunits"),
    ("GET", "/universities/{slug}/courses"),
    ("GET", "/universities/{slug}/terms"),
    ("GET", "/universities/{slug}/academicunits/{unit}/campuses"),
    ("GET", "/universities/{slug}/academicunits/{unit}/studyplans"),
    (
        "GET",
        "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}/campuses",
    ),
    (
        "GET",
        "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}/levels",
    ),
    (
        "GET",
        "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}"
        "/levels/{levelNumber}/courses",
    ),
    (
        "GET",
        "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}/relations",
    ),
    ("GET", "/universities/{slug}/offerings"),
    ("GET", "/universities/{slug}/professors"),
    # POST
    ("POST", "/universities/{slug}/campuses"),
    ("POST", "/universities/{slug}/modalities"),
    ("POST", "/universities/{slug}/academicunits"),
    ("POST", "/universities/{slug}/courses"),
    ("POST", "/universities/{slug}/terms"),
    ("POST", "/universities/{slug}/professors"),
    ("POST", "/universities/{slug}/academicunits/{unit}/studyplans"),
    (
        "POST",
        "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}/levels",
    ),
    ("POST", "/universities/{slug}/offerings"),
    ("POST", "/universities/{slug}/offerings/{offeringId}/groups"),
    (
        "POST",
        "/universities/{slug}/offerings/{offeringId}/groups/{groupNumber}/professors",
    ),
    (
        "POST",
        "/universities/{slug}/offerings/{offeringId}/groups/{groupNumber}/meetings",
    ),
    # PATCH
    ("PATCH", "/universities/{slug}/campuses/{code}"),
    ("PATCH", "/universities/{slug}/modalities/{code}"),
    ("PATCH", "/universities/{slug}/academicunits/{unit}"),
    ("PATCH", "/universities/{slug}/courses"),
    (
        "PATCH",
        "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}",
    ),
    (
        "PATCH",
        "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}"
        "/levels/{levelNumber}",
    ),
    ("PATCH", "/universities/{slug}/offerings/{offeringId}"),
    ("PATCH", "/universities/{slug}/offerings/{offeringId}/groups/{groupNumber}"),
    # PUT (replace collections)
    ("PUT", "/universities/{slug}/academicunits/{unit}/campuses"),
    (
        "PUT",
        "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}/campuses",
    ),
    (
        "PUT",
        "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}"
        "/levels/{levelNumber}/courses",
    ),
    (
        "PUT",
        "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}/relations",
    ),
    (
        "PUT",
        "/universities/{slug}/offerings/{offeringId}/groups/{groupNumber}/meetings",
    ),
    # DELETE
    ("DELETE", "/universities/{slug}/offerings/{offeringId}"),
    ("DELETE", "/universities/{slug}/offerings/{offeringId}/groups/{groupNumber}"),
    (
        "DELETE",
        "/universities/{slug}/offerings/{offeringId}/groups/{groupNumber}/professors",
    ),
}

_TEMPLATES: list[tuple[str, str]] = [
    (r"^/universities/[^/]+/offerings/[^/]+/groups/[^/]+/professors$", "/universities/{slug}/offerings/{offeringId}/groups/{groupNumber}/professors"),
    (r"^/universities/[^/]+/offerings/[^/]+/groups/[^/]+/meetings$", "/universities/{slug}/offerings/{offeringId}/groups/{groupNumber}/meetings"),
    (r"^/universities/[^/]+/offerings/[^/]+/groups/[^/]+$", "/universities/{slug}/offerings/{offeringId}/groups/{groupNumber}"),
    (r"^/universities/[^/]+/offerings/[^/]+/groups$", "/universities/{slug}/offerings/{offeringId}/groups"),
    (r"^/universities/[^/]+/offerings/[^/]+$", "/universities/{slug}/offerings/{offeringId}"),
    (r"^/universities/[^/]+/offerings$", "/universities/{slug}/offerings"),
    (r"^/universities/[^/]+/academicunits/[^/]+/studyplans/[^/]+/levels/[^/]+/courses$", "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}/levels/{levelNumber}/courses"),
    (r"^/universities/[^/]+/academicunits/[^/]+/studyplans/[^/]+/levels/[^/]+$", "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}/levels/{levelNumber}"),
    (r"^/universities/[^/]+/academicunits/[^/]+/studyplans/[^/]+/levels$", "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}/levels"),
    (r"^/universities/[^/]+/academicunits/[^/]+/studyplans/[^/]+/campuses$", "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}/campuses"),
    (r"^/universities/[^/]+/academicunits/[^/]+/studyplans/[^/]+/relations$", "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}/relations"),
    (r"^/universities/[^/]+/academicunits/[^/]+/studyplans/[^/]+$", "/universities/{slug}/academicunits/{unit}/studyplans/{externalPlanId}"),
    (r"^/universities/[^/]+/academicunits/[^/]+/studyplans$", "/universities/{slug}/academicunits/{unit}/studyplans"),
    (r"^/universities/[^/]+/academicunits/[^/]+/campuses$", "/universities/{slug}/academicunits/{unit}/campuses"),
    (r"^/universities/[^/]+/academicunits/[^/]+$", "/universities/{slug}/academicunits/{unit}"),
    (r"^/universities/[^/]+/academicunits$", "/universities/{slug}/academicunits"),
    (r"^/universities/[^/]+/campuses/[^/]+$", "/universities/{slug}/campuses/{code}"),
    (r"^/universities/[^/]+/campuses$", "/universities/{slug}/campuses"),
    (r"^/universities/[^/]+/modalities/[^/]+$", "/universities/{slug}/modalities/{code}"),
    (r"^/universities/[^/]+/modalities$", "/universities/{slug}/modalities"),
    (r"^/universities/[^/]+/courses$", "/universities/{slug}/courses"),
    (r"^/universities/[^/]+/professors$", "/universities/{slug}/professors"),
    (r"^/universities/[^/]+/terms$", "/universities/{slug}/terms"),
]


def to_template(path: str) -> tuple[str, str]:
    clean = "/" + path.strip("/")
    for pattern, template in _TEMPLATES:
        if re.match(pattern, clean):
            return template, clean
    return re.sub(r"^/universities/[^/]+", "/universities/{slug}", clean), clean


class RecordingFakeClient:
    """Records every call; unknown routes are caught by the manifest diff."""

    def __init__(self, collections: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.collections = collections or {}
        self.calls: list[tuple[str, str, Any]] = []
        self._next_id = 500

    def _record(self, method: str, path: str, payload: Any = None) -> None:
        self.calls.append((method, path, copy.deepcopy(payload)))

    def get_list(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        self._record("GET", path)
        rows = self.collections.get(path, [])
        if params and "limit" in params:
            offset = int(params.get("offset", 0))
            rows = rows[offset : offset + int(params["limit"])]
        return copy.deepcopy(rows)

    def post_batches(self, path: str, items: list[dict[str, Any]], batch_size: int = 200) -> list[Any]:
        self._record("POST", path, items)
        if path == f"{P}/offerings":
            rows = []
            for item in items:
                self._next_id += 1
                rows.append({**item, "id": self._next_id, "active": True, "groups": item.get("groups", [])})
            return [rows]
        return [items]

    def post(self, path: str, payload: Any) -> Any:
        self._record("POST", path, payload)
        if path == f"{P}/offerings" and isinstance(payload, dict):
            self._next_id += 1
            return {**payload, "id": self._next_id, "active": True, "groups": payload.get("groups", [])}
        return payload

    def patch(self, path: str, payload: Any) -> Any:
        self._record("PATCH", path, payload)
        return payload

    def patch_batches(self, path: str, items: list[dict[str, Any]]) -> list[Any]:
        self._record("PATCH", path, items)
        return [items]

    def put(self, path: str, payload: Any) -> Any:
        self._record("PUT", path, payload)
        return payload

    def delete(self, path: str, payload: Any = None) -> Any:
        self._record("DELETE", path, payload)
        return payload

    def delete_batches(self, path: str, items: list[dict[str, Any]]) -> None:
        self._record("DELETE", path, items)

    def close(self) -> None:
        return None

    def recorded_templates(self) -> set[tuple[str, str]]:
        seen: set[tuple[str, str]] = set()
        for method, path, _payload in self.calls:
            template, _clean = to_template(path)
            seen.add((method, template))
        return seen


def _term(period: int = 2) -> dict[str, Any]:
    return {"year": 2026, "modality": "S", "period": period}


def _group(code: int, capacity: int = 35, professors=None, meetings=None) -> dict[str, Any]:
    return {
        "code": code,
        "type": "REGULAR",
        "capacity": capacity,
        "professors": professors or [],
        "meetings": meetings or [],
    }


def _offering(course: str, groups=None, credits: int = 4) -> dict[str, Any]:
    return {
        "course": course,
        "campus": "CA",
        "unit": "AE",
        "term": _term(2),
        "credits": credits,
        "weeklyHours": 11,
        "courseType": "CURSO UNICO",
        "groups": groups if groups is not None else [],
    }


def _catalog_snapshot() -> dict[str, Any]:
    return {
        "university": SLUG,
        "registry": {
            "campuses": [
                {"code": "CA", "name": "CENTRAL", "units": ["AE", "ZZ"]},
                {"code": "CB", "name": "CARTAGO", "units": ["AE", "OT"]},
                {"code": "CC", "name": "NUEVO", "units": []},
            ],
            "modalities": [
                {"code": "S", "name": "SEMESTRAL", "periods": 2},
                {"code": "V", "name": "VERANO", "periods": 1},
            ],
        },
        "terms": [{"year": 2026, "modality": "S", "period": 1, "events": []}],
        "catalog": {
            "courses": [
                {"code": "AE1219", "name": "ADMINISTRACION", "defaultCredits": 4, "defaultWeeklyHours": 11},
                {"code": "MA1001", "name": "CALCULO", "defaultCredits": 4, "defaultWeeklyHours": 8},
            ],
            "plans": [
                {
                    "unit": "AE",
                    "externalPlanId": "412",
                    "name": "INGENIERIA",
                    "modality": "S",
                    "academicDegree": "BACHILLERATO UNIVERSITARIO",
                    "firstLevel": 1,
                    "campuses": ["CA", "CB"],
                    "levels": [
                        {
                            "number": 1,
                            "label": "NIVEL 1",
                            "courses": [{"code": "AE1219", "credits": 4, "weeklyHours": 11, "sortOrder": 0}],
                        },
                        {"number": 2, "label": "NIVEL 2", "courses": []},
                        {"number": 3, "label": "NIVEL 3", "courses": []},
                    ],
                    "relations": [{"from": "AE1219", "to": "MA1001", "type": "PREREQUISITE"}],
                },
                {
                    "unit": "AE",
                    "externalPlanId": "413",
                    "name": "OTRO PLAN",
                    "modality": "S",
                    "academicDegree": "BACHILLERATO UNIVERSITARIO",
                    "firstLevel": 1,
                    "campuses": ["CA"],
                    "levels": [{"number": 1, "label": "NIVEL 1", "courses": []}],
                    "relations": [],
                },
            ],
            "unitCampuses": [
                {"unit": "AE", "unitName": "ESCUELA", "campus": "CA"},
                {"unit": "AE", "unitName": "ESCUELA", "campus": "CB"},
                {"unit": "OT", "unitName": "OTRA", "campus": "CB"},
                {"unit": "ZZ", "unitName": "NUEVA", "campus": "CA"},
            ],
        },
        "offerings": [],
        "coverage": [],
    }


def _catalog_client() -> RecordingFakeClient:
    return RecordingFakeClient(
        {
            f"{P}/campuses": [
                {"code": "CA", "name": "OLD CENTRAL", "isActive": True},
                {"code": "CB", "name": "CARTAGO", "isActive": True},
            ],
            f"{P}/modalities": [
                {"code": "S", "name": "OLD", "periodsPerYear": 9, "isActive": True}
            ],
            f"{P}/academicunits": [
                {"code": "AE", "name": "OLD ESCUELA", "isActive": True, "campuses": [{"code": "CA"}]},
                {"code": "OT", "name": "OTRA", "isActive": True, "campuses": [{"code": "CB"}]},
            ],
            f"{P}/terms": [],
            f"{P}/courses": [
                {"code": "AE1219", "name": "OLD", "defaultCredits": 0, "defaultWeeklyHours": 0, "isActive": True}
            ],
            f"{P}/academicunits/AE/studyplans": [
                {
                    "externalPlanId": "412",
                    "name": "OLD PLAN",
                    "modality": "S",
                    "academicDegree": "BACHILLERATO UNIVERSITARIO",
                    "isActive": True,
                }
            ],
            f"{P}/academicunits/AE/studyplans/412/campuses": [{"code": "CA", "isActive": True}],
            f"{P}/academicunits/AE/studyplans/412/levels": [
                {"levelNumber": 1, "levelLabel": "OLD LEVEL", "isActive": True},
                {"levelNumber": 2, "levelLabel": "NIVEL 2", "isActive": True},
            ],
            f"{P}/academicunits/AE/studyplans/412/relations": [],
        }
    )


def _offering_snapshot(
    offerings: list[dict[str, Any]], coverage: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "university": SLUG,
        "registry": {"campuses": [], "modalities": [{"code": "S", "periods": 2}]},
        "terms": [{"year": 2026, "modality": "S", "period": 2, "events": []}],
        "catalog": {"courses": [], "plans": [], "unitCampuses": []},
        "offerings": offerings,
        "coverage": coverage,
    }


def _existing_offering() -> dict[str, Any]:
    return {
        **_offering(
            "AE1219",
            groups=[
                {
                    "groupNumber": 1,
                    "type": "REGULAR",
                    "capacity": 30,
                    "active": True,
                    "professors": [{"fullName": "ANA"}, {"fullName": "LUIS"}],
                    "meetings": [{"weekday": 1, "startsAt": "08:00", "endsAt": "10:00", "classroom": "A-001"}],
                },
                {
                    "groupNumber": 2,
                    "type": "REGULAR",
                    "capacity": 10,
                    "active": True,
                    "professors": [],
                    "meetings": [],
                },
            ],
        ),
        "id": 10,
        "active": True,
    }


class RouteManifestTests(unittest.TestCase):
    def test_publisher_routes_match_manifest_exactly(self) -> None:
        recorded: set[tuple[str, str]] = set()

        # Scenario A: catalog publish (inserts, patches, replace PUTs, GET fallbacks).
        catalog_client = _catalog_client()
        catalog_report = Publisher(catalog_client, university=SLUG).publish_catalog(
            _catalog_snapshot()
        )
        recorded |= catalog_client.recorded_templates()
        self.assertEqual(catalog_report.failed_writes, [], "catalog scenario must be clean")

        # Campus create payloads must not carry the snapshot's embedded units.
        campus_posts = [
            payload
            for method, path, payload in catalog_client.calls
            if method == "POST" and path == f"{P}/campuses"
        ]
        self.assertTrue(campus_posts)
        for batch in campus_posts:
            for row in batch:
                self.assertNotIn("units", row)

        # Scenario B: offering publish with complete coverage (deletes authorized).
        complete = [
            {"university": SLUG, "term": _term(2), "campus": "CA", "unit": "AE", "complete": True}
        ]
        # Scenario adjustment (professor catalog hardening): existing
        # professors are now resolved from GET /professors, so the fake
        # serves ANA/LUIS there; only CARMEN remains to be POSTed.
        offering_client = RecordingFakeClient(
            {
                f"{P}/offerings": [
                    _existing_offering(),
                    {**_offering("ZZ9999"), "id": 99, "active": True},
                ],
                f"{P}/professors": [
                    {"fullName": "ANA", "active": True},
                    {"fullName": "LUIS", "active": True},
                ],
            }
        )
        offering_report = Publisher(offering_client, university=SLUG).publish_offering(
            _offering_snapshot(
                offerings=[
                    _offering(
                        "AE1219",
                        credits=5,
                        groups=[
                            _group(
                                1,
                                capacity=35,
                                professors=[{"fullName": "ANA"}, {"fullName": "CARMEN"}],
                                meetings=[{"weekday": 3, "startsAt": "13:00", "endsAt": "15:50", "classroom": "A4-05"}],
                            ),
                            _group(3, capacity=12, professors=[{"fullName": "LUIS"}]),
                        ],
                    ),
                    _offering("NEW1001", groups=[_group(1, professors=[{"fullName": "ANA"}])]),
                ],
                coverage=complete,
            )
        )
        recorded |= offering_client.recorded_templates()
        self.assertEqual(offering_report.failed_writes, [], "offering scenario must be clean")

        # Scenario C: unknown coverage -> additive meetings POST (never replace PUT).
        additive_client = RecordingFakeClient(
            {
                f"{P}/offerings": [_existing_offering()],
                f"{P}/professors": [
                    {"fullName": "ANA", "active": True},
                    {"fullName": "LUIS", "active": True},
                ],
            }
        )
        additive_report = Publisher(additive_client, university=SLUG).publish_offering(
            _offering_snapshot(
                offerings=[
                    _offering(
                        "AE1219",
                        groups=[
                            _group(
                                1,
                                capacity=35,
                                professors=[{"fullName": "ANA"}, {"fullName": "LUIS"}],
                                meetings=[{"weekday": 3, "startsAt": "13:00", "endsAt": "15:50", "classroom": "A4-05"}],
                            ),
                            _group(2, capacity=10),
                        ],
                    )
                ],
                coverage=[],
            )
        )
        recorded |= additive_client.recorded_templates()
        self.assertEqual(additive_report.failed_writes, [], "additive scenario must be clean")

        undeclared = recorded - MANIFEST
        missing = MANIFEST - recorded
        self.assertEqual(
            undeclared,
            set(),
            f"publisher built routes outside the contract manifest: {sorted(undeclared)}",
        )
        self.assertEqual(
            missing,
            set(),
            f"manifest routes no longer exercised by the publisher: {sorted(missing)}",
        )
        self.assertEqual(recorded, MANIFEST)


if __name__ == "__main__":
    unittest.main()
