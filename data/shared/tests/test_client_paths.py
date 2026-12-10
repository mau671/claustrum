"""ApiClient university prefixing and per-university API key resolution."""

from __future__ import annotations

import os
import unittest
from typing import Any
from unittest import mock

from claustrum_publisher.client import ApiClient


class FakeResponse:
    status_code = 200
    headers: dict[str, str] = {}
    content = b"[]"
    text = "[]"

    def json(self) -> list[Any]:
        return []


class ApiClientPathTests(unittest.TestCase):
    def _client(self, university: str = "itcr") -> ApiClient:
        return ApiClient(
            base_url="http://api.test/api/v1",
            api_key="test-key",
            university=university,
            max_attempts=1,
        )

    def test_relative_paths_are_prefixed_with_university_slug(self) -> None:
        client = self._client()
        seen: list[str] = []

        def fake_request(method: str, url: str, **kwargs: Any) -> FakeResponse:
            seen.append(url)
            return FakeResponse()

        client.session.request = fake_request  # type: ignore[method-assign]
        client.post("/campuses", [{"code": "CA"}])
        client.get_list("courses", {"includeInactive": "true"})
        client.post("/universities/itcr/terms", [{"year": 2026}])
        self.assertEqual(
            seen,
            [
                "http://api.test/api/v1/universities/itcr/campuses",
                "http://api.test/api/v1/universities/itcr/courses",
                "http://api.test/api/v1/universities/itcr/terms",
            ],
        )
        client.close()

    def test_path_for_another_university_is_rejected(self) -> None:
        client = self._client("itcr")
        with self.assertRaises(ValueError):
            client.get_list("/universities/ucr/campuses")
        client.close()


class ApiKeyResolutionTests(unittest.TestCase):
    def test_per_university_key_wins_over_generic(self) -> None:
        env = {
            "CLAUSTRUM_API_KEY_ITCR": "itcr-specific",
            "CLAUSTRUM_API_KEY": "generic",
            "API_BASE_URL": "http://api.test",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            client = ApiClient(university="itcr")
            self.assertEqual(client.session.headers["x-api-key"], "itcr-specific")
            client.close()

    def test_generic_key_is_the_fallback(self) -> None:
        env = {
            "CLAUSTRUM_API_KEY_ITCR": "itcr-specific",
            "CLAUSTRUM_API_KEY": "generic",
            "API_BASE_URL": "http://api.test",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            client = ApiClient(university="ucr")
            self.assertEqual(client.session.headers["x-api-key"], "generic")
            client.close()


if __name__ == "__main__":
    unittest.main()
