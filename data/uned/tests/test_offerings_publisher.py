"""Offering extraction + publisher contract tests for UNED.

Key contract facts under test:

- SIGOA offerings are published with ``groups=[]`` and the shared
  publisher creates them without group children (no KeyError, one POST).
- Horarios tutoría+lab cards sharing group number 01 become two groups
  (types ``TUTORIA``/``LABORATORIO``) with a synthetic reassignment.
- Events map to the consulted sede campus.
"""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from claustrum_publisher.publisher import Publisher

from src.domains.offering.models import OfferingDownloadReport
from src.domains.offering.processors import process_offerings
from src.domains.registry import CampusRecord, Registry, TermKey, TermRecord, UnitRecord

FIXTURES = Path(__file__).parent / "fixtures"
PREFIX = "/universities/uned"


class FakeClient:
    def __init__(self, collections: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.collections = collections or {}
        self.writes: list[tuple[str, str, Any]] = []
        self._next_id = 100

    def _next(self) -> int:
        self._next_id += 1
        return self._next_id

    def get_list(self, path: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return copy.deepcopy(self.collections.get(path, []))

    def post_batches(self, path: str, items: list[dict[str, Any]], batch_size: int = 200) -> list[Any]:
        self.writes.append(("POST_BATCH", path, copy.deepcopy(items)))
        if path == f"{PREFIX}/offerings":
            rows = [
                {**item, "id": self._next(), "active": True, "groups": item.get("groups", [])}
                for item in items
            ]
            return [rows]
        return [items]

    def post(self, path: str, payload: Any) -> Any:
        self.writes.append(("POST", path, copy.deepcopy(payload)))
        if path == f"{PREFIX}/offerings" and isinstance(payload, dict):
            return {**payload, "id": self._next(), "active": True, "groups": payload.get("groups", [])}
        return payload

    def patch(self, path: str, payload: Any) -> Any:
        self.writes.append(("PATCH", path, copy.deepcopy(payload)))
        return payload

    def patch_batches(self, path: str, items: list[dict[str, Any]]) -> list[Any]:
        self.writes.append(("PATCH_BATCH", path, copy.deepcopy(items)))
        return [items]

    def put(self, path: str, payload: Any) -> Any:
        self.writes.append(("PUT", path, copy.deepcopy(payload)))
        return payload

    def delete(self, path: str, payload: Any = None) -> Any:
        self.writes.append(("DELETE", path, copy.deepcopy(payload)))
        return payload

    def delete_batches(self, path: str, items: list[dict[str, Any]]) -> None:
        self.writes.append(("DELETE_BATCH", path, copy.deepcopy(items)))

    def close(self) -> None:
        return None

    def writes_for(self, kind: str, path: str) -> list[Any]:
        return [payload for k, p, payload in self.writes if k == kind and p == path]


def _registry() -> Registry:
    campuses = [
        CampusRecord(code="01", name="SAN JOSÉ", units=["ECEN"]),
        CampusRecord(code="34", name="HEREDIA", units=["ECEN"]),
    ]
    return Registry(
        year=2026,
        campuses=campuses,
        units=[UnitRecord(code="ECEN", name="ECEN", campuses=["01", "34"])],
        modalities=[],
        terms=[TermRecord(key=TermKey(year=2026, modality="C", period=3))],
    )


def _plan() -> dict[str, Any]:
    return {
        "unit": "ECEN",
        "externalPlanId": "2016-2026",
        "name": "LICENCIATURA 2016-2026",
        "modality": "C",
        "academicDegree": "LICENCIATURA",
        "firstLevel": 1,
        "campuses": ["01", "34"],
        "levels": [
            {
                "number": 1,
                "label": "BLOQUE I",
                "courses": [
                    {"code": "03064", "credits": 4, "weeklyHours": 0, "sortOrder": 0},
                    {"code": "03303", "credits": 4, "weeklyHours": 0, "sortOrder": 10},
                ],
            }
        ],
        "relations": [],
    }


def _write_raw(raw_dir: Path) -> None:
    sigoa_dir = raw_dir / "sigoa"
    sigoa_dir.mkdir(parents=True)
    html = (FIXTURES / "sigoa_sample.html").read_text(encoding="utf-8")
    (sigoa_dir / "sigoa_2026_C_3.html").write_text(html, encoding="utf-8")
    (sigoa_dir / "sigoa_manifest.json").write_text(
        json.dumps(
            [
                {
                    "year": 2026,
                    "ddl_periodo": "5",
                    "modality": "C",
                    "period": 3,
                    "status": "ok",
                    "rows": 2,
                    "unparsed": 1,
                    "file": "sigoa_2026_C_3.html",
                    "error": "",
                }
            ]
        ),
        encoding="utf-8",
    )
    horarios_dir = raw_dir / "horarios"
    horarios_dir.mkdir(parents=True)
    section = (FIXTURES / "horarios_section.html").read_text(encoding="utf-8")
    # process_offerings re-wraps the saved section innerHTML.
    (horarios_dir / "horarios_2026_C3_34_03064.html").write_text(section, encoding="utf-8")
    (horarios_dir / "horarios_manifest.json").write_text(
        json.dumps(
            {
                "mode": "targeted",
                "year": 2026,
                "outcomes": [
                    {
                        "pac": "2026|5",
                        "year": 2026,
                        "modality": "C",
                        "period": 3,
                        "sede_consultada": "34",
                        "curso": "03064",
                        "status": "events",
                        "events_n": 2,
                        "file": "horarios_2026_C3_34_03064.html",
                        "error": "",
                        "elapsed_s": 3.2,
                    }
                ],
                "diagnostics": {},
            }
        ),
        encoding="utf-8",
    )


class OfferingProcessingTests(unittest.TestCase):
    def test_sigoa_without_groups_and_synthetic_groups(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp)
            _write_raw(raw_dir)
            courses = [
                {"code": "03064", "name": "LABORATORIO DE QUIMICA I", "defaultCredits": 4, "defaultWeeklyHours": 0},
                {"code": "03303", "name": "INGENIERIA DE REQUERIMIENTOS AVANZADA", "defaultCredits": 4, "defaultWeeklyHours": 0},
                {"code": "03501", "name": "FISICA II (LABORATORIO)", "defaultCredits": 0, "defaultWeeklyHours": 0},
            ]
            report = OfferingDownloadReport.from_raw_dir(raw_dir, 2026)
            offerings, coverage, diagnostics = process_offerings(
                raw_dir, _registry(), report, courses, plans=[_plan()]
            )
            by_key = {
                (o["course"], o["campus"], o["unit"], o["term"]["period"]): o
                for o in offerings
            }
            # SIGOA 03303 under the national campus 01 with no groups.
            sigoa_offering = by_key[("03303", "01", "ECEN", 3)]
            self.assertEqual(sigoa_offering["groups"], [])
            # 03501 is in SIGOA but in no plan -> no offering, diagnostic.
            self.assertNotIn(("03501", "01", "ECEN", 3), by_key)
            self.assertGreaterEqual(diagnostics["skipped_unknown_unit"], 1)
            # Horarios events map to consulted campus 34; G01 tut + G01 lab
            # become two groups (one synthetic reassignment).
            event_offering = by_key[("03064", "34", "ECEN", 3)]
            self.assertEqual(len(event_offering["groups"]), 2)
            types = sorted(g["type"] for g in event_offering["groups"])
            self.assertEqual(types, ["LABORATORIO", "TUTORIA"])
            self.assertEqual(diagnostics["synthetic_group_reassigned"], 1)
            tutoria = next(g for g in event_offering["groups"] if g["type"] == "TUTORIA")
            self.assertEqual(tutoria["code"], 1)
            self.assertEqual(tutoria["meetings"][0]["weekday"], 7)
            self.assertEqual(tutoria["meetings"][0]["startsAt"], "08:00")
            self.assertEqual(
                tutoria["professors"][0]["fullName"], "KARLA RAMIREZ AMADOR"
            )
            # Coverage: SIGOA-complete entry for (01, ECEN, C3).
            self.assertTrue(
                any(
                    c["campus"] == "01"
                    and c["unit"] == "ECEN"
                    and c["complete"]
                    for c in coverage
                )
            )


class PublisherContractTests(unittest.TestCase):
    def _snapshot(self, offerings: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "generatedAt": "2026-01-01T00:00:00Z",
            "snapshotSha256": "",
            "university": "uned",
            "registry": {
                "campuses": [{"code": "01", "name": "SAN JOSÉ", "units": ["ECEN"]}],
                "modalities": [{"code": "C", "periods": 3}],
            },
            "terms": [{"year": 2026, "modality": "C", "period": 3, "events": []}],
            "catalog": {"courses": [], "plans": [], "unitCampuses": []},
            "offerings": offerings,
            "coverage": [
                {
                    "university": "uned",
                    "term": {"year": 2026, "modality": "C", "period": 3},
                    "campus": "01",
                    "unit": "ECEN",
                    "complete": True,
                }
            ],
        }

    def test_offering_without_groups_publishes(self) -> None:
        client = FakeClient()
        publisher = Publisher(client, university="uned")
        offering = {
            "course": "03303",
            "campus": "01",
            "unit": "ECEN",
            "term": {"year": 2026, "modality": "C", "period": 3},
            "credits": 4,
            "weeklyHours": 0,
            "courseType": "",
            "groups": [],
        }
        report = publisher.publish_offering(self._snapshot([offering]))
        posted = client.writes_for("POST_BATCH", f"{PREFIX}/offerings")
        self.assertEqual(len(posted), 1)
        self.assertEqual(posted[0][0]["groups"], [])
        self.assertEqual(report.failed_writes, [])
        self.assertEqual(len(client.writes_for("POST_BATCH", f"{PREFIX}/offerings/102/groups")), 0)
        self.assertTrue(report.is_fully_complete())


if __name__ == "__main__":
    unittest.main()
