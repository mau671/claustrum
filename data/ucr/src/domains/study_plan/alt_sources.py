"""External alternative sources for study plans the CEA PDF cannot supply.

Fallback chain per plan (enforced in the catalog processor): CEA text ->
CEA OCR -> external alternative text -> OCR of the alternative. An
alternative is tried only when every CEA attempt left the draw incomplete,
and the source used is recorded in the draw outcome / coverage manifest.

Entries were verified live against vd.ucr.ac.cr (Vicerrectoria de
Docencia): each URL is the estructura/informe PDF attached to the cited
resolution, and each was checked to carry the exact ``codigo``/``plan`` of
its key (e.g. the 420201 structure PDF states "Codigo 420201, plan 02" and
parses to the same 84 courses as the truncated CEA file, but complete).
Plans whose CEA PDF is merely image-only are NOT listed here when the OCR
ladder recovers them; this registry only holds sources for plans that
needed a genuinely different document.
"""

from __future__ import annotations

from typing import Any

# externalPlanId -> ordered candidates [{label, url}]
ALT_SOURCES: dict[str, list[dict[str, Any]]] = {
    # CEA 420201-2.pdf is truncated: pp. 6-10 are blank (dark ink 0.0%).
    # VD-13859-2026 (redisenio 420201 plan 01) attaches the complete
    # CEA-29-2026 estructura document, whose cover states plan 02 and
    # whose 84 parsed courses match the CEA text pages exactly.
    "420201-2": [
        {
            "label": "VD-13859-2026 estructura CEA-29-2026",
            "url": (
                "https://vd.ucr.ac.cr/sites/default/files/2026-10/"
                "Estructura%20curricular%20Ingenier%C3%ADa%20El%C3%A9ctrica"
                "-Informe%20curricular%20CEA-29-2026.pdf"
            ),
        }
    ],
    # Backup only: CEA 340703-3.pdf text is complete (74 courses, niveles
    # 1-10, closing TOTAL) with blank trailing pages; the VD-13534-2025
    # estructura is the identical document. Registered so any future CEA
    # regression still has a verified alternative.
    "340703-3": [
        {
            "label": "VD-13534-2025 estructura B-L Archivistica plan 03",
            "url": (
                "https://vd.ucr.ac.cr/sites/default/files/2025-11/"
                "Estructura%20B-L%20en%20Archivistica%20codigo%20340703"
                "%20plan%2003.pdf"
            ),
        }
    ],
}
