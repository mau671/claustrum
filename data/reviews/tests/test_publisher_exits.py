"""Publisher exit-code and HTTP retry tests (stdlib unittest, no network)."""

from __future__ import annotations

import sys
import unittest
from unittest import mock

import requests

from reviews import daily
from reviews.cli import _raise_if_publish_failed
from reviews.processing import pipeline
from reviews.publisher import client as client_module
from reviews.publisher.client import ReviewsApiClient, ReviewsApiError
from reviews.publisher.publisher import publish_reviews


class FakeResponse:
    def __init__(
        self,
        status_code: int,
        body: object = None,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self._body = body
        self.headers = headers or {}
        self.content = b"{}" if body is not None else b""
        self.text = "" if body is None else str(body)

    def json(self) -> object:
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FakeSession:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = list(outcomes)
        self.calls = 0
        self.headers: dict[str, str] = {}

    def request(self, *_args: object, **_kwargs: object) -> FakeResponse:
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome  # type: ignore[return-value]

    def close(self) -> None:
        pass


def make_client(session: FakeSession) -> ReviewsApiClient:
    client = ReviewsApiClient(
        base_url="https://example.invalid/api/v1",
        api_key="test-key",
        max_attempts=3,
        backoff_seconds=0.0,
        max_backoff_seconds=0.0,
    )
    client.session = session  # type: ignore[assignment]
    return client


class ClientRetryTests(unittest.TestCase):
    def test_transport_error_is_retried_then_succeeds(self) -> None:
        session = FakeSession(
            [requests.ConnectionError("boom"), FakeResponse(200, {"ok": True})]
        )
        client = make_client(session)
        with mock.patch.object(client_module.time, "sleep", lambda _s: None):
            result = client.post_batch([{"a": 1}])
        self.assertEqual(result, {"ok": True})
        self.assertEqual(session.calls, 2)

    def test_transport_error_exhausts_attempts(self) -> None:
        session = FakeSession(
            [requests.ConnectionError("boom")] * 3
        )
        client = make_client(session)
        with mock.patch.object(client_module.time, "sleep", lambda _s: None):
            with self.assertRaises(ReviewsApiError):
                client.post_batch([{"a": 1}])
        self.assertEqual(session.calls, 3)

    def test_retry_after_header_is_honored_on_5xx(self) -> None:
        sleeps: list[float] = []
        session = FakeSession(
            [
                FakeResponse(503, {"error": "busy"}, headers={"Retry-After": "7"}),
                FakeResponse(200, {"ok": True}),
            ]
        )
        client = make_client(session)
        with mock.patch.object(client_module.time, "sleep", sleeps.append):
            result = client.post_batch([{"a": 1}])
        self.assertEqual(result, {"ok": True})
        self.assertEqual(sleeps, [7.0])

    def test_client_error_is_not_retried(self) -> None:
        session = FakeSession([FakeResponse(400, {"error": "bad"})])
        client = make_client(session)
        with mock.patch.object(client_module.time, "sleep", lambda _s: None):
            with self.assertRaises(ReviewsApiError):
                client.post_batch([{"a": 1}])
        self.assertEqual(session.calls, 1)


class FailingClient:
    def post_batch(self, _batch: list[object]) -> object:
        raise ReviewsApiError("POST", "/reviews", 500, "boom")

    def close(self) -> None:
        pass


class PublishFailureTests(unittest.TestCase):
    def test_failed_batches_are_counted(self) -> None:
        result = publish_reviews([{"x": 1}], client=FailingClient())  # type: ignore[arg-type]
        self.assertEqual(result.failed, 1)


class PipelineExitTests(unittest.TestCase):
    def test_cli_main_returns_1_when_failed(self) -> None:
        with mock.patch.object(pipeline, "main", lambda: {"failed": 2}):
            self.assertEqual(pipeline.cli_main(), 1)

    def test_cli_main_returns_0_when_clean(self) -> None:
        with mock.patch.object(pipeline, "main", lambda: {"failed": 0}):
            self.assertEqual(pipeline.cli_main(), 0)


class DailyExitTests(unittest.TestCase):
    def run_daily_main(self, result: dict[str, object]) -> int | None:
        with (
            mock.patch.object(daily, "run_daily_sync", lambda _args: result),
            mock.patch.object(sys, "argv", ["reviews-sync-daily"]),
        ):
            try:
                daily.main()
            except SystemExit as exc:
                return exc.code if isinstance(exc.code, int) else 1
        return None

    def test_daily_exits_1_when_failed(self) -> None:
        self.assertEqual(self.run_daily_main({"failed": 3}), 1)

    def test_daily_exits_clean_when_no_failures(self) -> None:
        self.assertIsNone(self.run_daily_main({"failed": 0}))


class CliHelperTests(unittest.TestCase):
    def test_helper_raises_on_failed(self) -> None:
        with self.assertRaises(SystemExit) as ctx:
            _raise_if_publish_failed({"failed": 1})
        self.assertEqual(ctx.exception.code, 1)

    def test_helper_passes_when_clean(self) -> None:
        _raise_if_publish_failed({"failed": 0})
        _raise_if_publish_failed(None)


if __name__ == "__main__":
    unittest.main()
