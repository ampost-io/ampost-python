from __future__ import annotations

import inspect
import json
import re
import warnings
from pathlib import Path
from typing import Any, Dict

import asyncio

import pytest

from ampost import DEPRECATED_METHODS, OPERATIONS, Ampost, AsyncAmpost, __version__

from .conftest import Recorder, async_client, json_response, sync_client

ROOT = Path(__file__).resolve().parent.parent
SPEC: Dict[str, Any] = json.loads((ROOT / "openapi.json").read_text(encoding="utf-8"))
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


def spec_operations() -> Dict[str, Any]:
    return {
        op["operationId"]: op
        for path in SPEC["paths"].values()
        for method, op in path.items()
        if method in HTTP_METHODS
    }


def test_every_operation_has_a_sync_and_an_async_method() -> None:
    assert sorted(o["operation_id"] for o in OPERATIONS) == sorted(spec_operations())
    sync, async_ = Ampost(api_key="k"), AsyncAmpost(api_key="k")
    for op in OPERATIONS:
        assert callable(getattr(getattr(sync, op["resource"]), op["method"])), op
        assert inspect.iscoroutinefunction(getattr(getattr(async_, op["resource"]), op["method"])) or op["paginated"], op


def test_marks_exactly_the_operations_that_take_an_idempotency_key() -> None:
    expected = {
        op_id
        for op_id, op in spec_operations().items()
        if any(p.get("name") == "Idempotency-Key" for p in op.get("parameters", []))
    }
    assert {o["operation_id"] for o in OPERATIONS if o["idempotent"]} == expected


def test_keeps_a_deprecated_method_for_every_former_operation_id() -> None:
    formers = sorted(
        (former, op_id)
        for op_id, op in spec_operations().items()
        for former in op.get("x-former-operation-ids", [])
    )
    assert sorted((m["former_operation_id"], m["operation_id"]) for m in DEPRECATED_METHODS) == formers
    sync, async_ = Ampost(api_key="k"), AsyncAmpost(api_key="k")
    for m in DEPRECATED_METHODS:
        assert callable(getattr(getattr(sync, m["resource"]), m["method"])), m
        assert callable(getattr(getattr(async_, m["resource"]), m["method"])), m


def test_posts_delete_is_a_deprecated_alias_of_discard() -> None:
    discarded = {"id": "p1", "status": "discarded"}
    recorder = Recorder(json_response(discarded), json_response(discarded))
    client = sync_client(recorder)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert client.posts.discard("p1") == discarded
    with pytest.warns(DeprecationWarning, match=r"posts\.delete\(\) is deprecated: use posts\.discard\(\)"):
        assert client.posts.delete("p1") == discarded
    assert [(r.method, r.url.path) for r in recorder.requests] == [("DELETE", "/api/posts/p1")] * 2


def test_async_posts_delete_is_a_deprecated_alias_of_discard() -> None:
    discarded = {"id": "p1", "status": "discarded"}
    recorder = Recorder(json_response(discarded))
    client = async_client(recorder)
    with pytest.warns(DeprecationWarning, match="posts.discard"):
        assert asyncio.run(client.posts.delete("p1")) == discarded
    assert (recorder.last.method, recorder.last.url.path) == ("DELETE", "/api/posts/p1")


def test_version_matches_pyproject() -> None:
    match = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    assert match and match.group(1) == __version__
