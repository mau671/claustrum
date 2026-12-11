"""Taxonomy-union and snapshot-validation tests (ACOEX/CP/DE/LI fixtures).

Reproduces the first real UTN publish failure: plans keyed by their own
PDF-header sigla (39 units) while unitCampuses only carried the ficha
majority winners (35 units), leaving ACOEX/CP/DE/LI uncreated.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from src.domains.catalog.processors import merge_plan_unit_campuses
from src.domains.catalog.processors import validate_snapshot_taxonomy
from src.domains import registry as registry_module
from src.domains.registry import build_registry


def _plan(unit: str, campuses: list[str], name: str) -> dict:
    return {
        "unit": unit,
        "externalPlanId": "L01-2026",
        "name": name,
        "campuses": campuses,
        "levels": [],
        "relations": [],
    }


class MergePlanUnitCampusesTests(unittest.TestCase):
    def test_plan_implied_pairs_and_names_are_added(self) -> None:
        relations = [
            {"unit": "ISW", "unitName": "INGENIERÍA DEL SOFTWARE", "campus": "CENTRAL"}
        ]
        plans = [
            _plan(
                "ACOEX",
                ["CENTRAL", "SANCARLOS"],
                "ADMINISTRACIÓN DEL COMERCIO EXTERIOR",
            ),
            _plan(
                "CP",
                ["ATENAS", "CENTRAL", "PACIFICO", "SANCARLOS"],
                "CONTADURÍA PÚBLICA",
            ),
            _plan("DE", ["GUANACASTE", "PACIFICO"], "DIRECCIÓN EMPRESARIAL"),
            _plan("LI", ["CENTRAL"], "LOGÍSTICA INTERNACIONAL"),
        ]
        merged = merge_plan_unit_campuses(relations, plans, {"ISW": "INGENIERÍA"})
        by_pair = {(row["unit"], row["campus"]): row for row in merged}
        self.assertEqual(len(merged), 10)
        self.assertEqual(
            by_pair[("ACOEX", "CENTRAL")]["unitName"],
            "ADMINISTRACIÓN DEL COMERCIO EXTERIOR",
        )
        self.assertEqual(by_pair[("CP", "ATENAS")]["unitName"], "CONTADURÍA PÚBLICA")
        self.assertIn(("DE", "GUANACASTE"), by_pair)
        self.assertIn(("LI", "CENTRAL"), by_pair)
        self.assertEqual(by_pair[("ISW", "CENTRAL")]["unitName"], "INGENIERÍA DEL SOFTWARE")


def _snapshot(*, unified: bool) -> dict:
    relations = [
        {"unit": "ISW", "unitName": "INGENIERÍA DEL SOFTWARE", "campus": "CENTRAL"}
    ]
    courses = [{"code": "XX-1"}]
    if unified:
        relations += [
            {"unit": unit, "unitName": unit, "campus": "CENTRAL"}
            for unit in ("ACOEX", "CP", "DE", "LI")
        ]
        courses.append({"code": "MISSING-1"})
    return {
        "registry": {
            "campuses": [
                {"code": "CENTRAL", "name": "SEDE CENTRAL", "units": ["ISW"]}
            ],
            "modalities": [{"code": "CUATRIMESTRE", "periods": 3}],
        },
        "catalog": {
            "courses": courses,
            "plans": [
                {"unit": "ACOEX"},
                {"unit": "CP"},
                {"unit": "DE"},
                {"unit": "LI"},
                {"unit": "ISW"},
            ],
            "unitCampuses": relations,
        },
        "offerings": [
            {"course": "XX-1", "unit": "CP"},
            {"course": "MISSING-1", "unit": "ISW"},
        ],
    }


class ValidateSnapshotTaxonomyTests(unittest.TestCase):
    def test_missing_units_and_courses_fail_loudly(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            validate_snapshot_taxonomy(_snapshot(unified=False))
        message = str(ctx.exception)
        for code in ("ACOEX", "CP", "DE", "LI", "MISSING-1"):
            self.assertIn(code, message)

    def test_unified_snapshot_passes(self) -> None:
        summary = validate_snapshot_taxonomy(_snapshot(unified=True))
        self.assertEqual(summary["registered_units"], 5)
        self.assertEqual(summary["plan_units"], 5)
        self.assertEqual(summary["offering_units"], 2)
        self.assertEqual(summary["courses"], 2)


class RegistryUnionTests(unittest.TestCase):
    def test_non_winner_siglas_become_units_with_implied_campuses(self) -> None:
        ficha_url = "https://www.utn.ac.cr/carreras/ficha-x"
        raw_dir = Path(tempfile.mkdtemp(prefix="utn-registry-"))
        carreras_dir = raw_dir / "carreras"
        carreras_dir.mkdir(parents=True)
        (carreras_dir / "fichas.json").write_text(
            json.dumps(
                [
                    {
                        "url": ficha_url,
                        "title": "Ingeniería en Software",
                        "campus_codes": ["CENTRAL", "SANCARLOS"],
                        "plan_urls": [],
                    }
                ]
            ),
            encoding="utf-8",
        )
        votes = {ficha_url: Counter({"ISW": 3, "ACOEX": 1})}
        names = {
            ficha_url: Counter(
                {
                    ("ISW", "INGENIERÍA DEL SOFTWARE"): 3,
                    ("ACOEX", "ADMINISTRACIÓN DEL COMERCIO EXTERIOR"): 1,
                }
            )
        }
        with mock.patch.object(
            registry_module,
            "_plan_headers_by_ficha",
            return_value=(votes, names),
        ):
            registry = build_registry(raw_dir, 2027)
        units = {unit.code: unit for unit in registry.units}
        self.assertIn("ISW", units)
        self.assertIn("ACOEX", units)
        self.assertEqual(units["ACOEX"].name, "ADMINISTRACIÓN DEL COMERCIO EXTERIOR")
        self.assertEqual(sorted(units["ACOEX"].campuses), ["CENTRAL", "SANCARLOS"])
        central = next(c for c in registry.campuses if c.code == "CENTRAL")
        self.assertIn("ACOEX", central.units)


if __name__ == "__main__":
    unittest.main()
