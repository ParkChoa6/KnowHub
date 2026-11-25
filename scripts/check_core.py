"""Smoke tests for the isolated KnowHub sandbox (the OTP sender logs local test codes)."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import secrets
from statistics import median
import subprocess
import time
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, build_opener, ProxyHandler


class KnowHub:
    def __init__(self, base, read_log):
        self.base = base.rstrip("/")
        self.read_log = read_log
        self.opener = build_opener(ProxyHandler({}))

    def call(self, path, data=None, token=None, allowed=(200,), *, method=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        body = json.dumps(data).encode() if data is not None else None
        request = Request(self.base + path, data=body, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=12)
        except HTTPError as error:
            response = error
        with response:
            if response.status not in allowed:
                raise AssertionError(f"{path.split('?')[0]} returned HTTP {response.status}; expected {allowed}")
            raw = response.read()
            return json.loads(raw) if raw else None

    def register(self, password=None, identity=None):
        identity = identity or f"knowhub-{secrets.token_hex(8)}@example.invalid"
        registration = {
            "identifierType": "EMAIL", "identifier": identity,
            "code": self.email_code(identity, "REGISTER"), "agreeTerms": True,
        }
        if password is not None:
            registration["password"] = password
        return self.call("/api/v1/auth/register", registration)

    def email_code(self, identity, scene):
        pattern = re.compile(rf"scene={re.escape(scene)} identifier={re.escape(identity)} code=(\d+)\b")
        previous = pattern.findall(self.read_log())
        self.call("/api/v1/auth/send-code", {"identifierType": "EMAIL", "identifier": identity, "scene": scene})
        deadline = time.monotonic() + 7
        while time.monotonic() < deadline:
            matches = pattern.findall(self.read_log())
            if matches and matches != previous:
                return matches[-1]
            time.sleep(0.2)
        raise AssertionError("Local verification sender did not log the generated test code")


def check(app):
    report = {}
    assert app.call("/actuator/health")["status"] == "UP", "Health did not report UP"
    app.call("/api/v1/auth/me", allowed=(401,))
    author, target = app.register(), app.register()
    token = author["token"]["accessToken"]
    target_id = target["user"]["id"]
    assert app.call("/api/v1/auth/me", token=token)["id"] == author["user"]["id"]
    refresh = {"refreshToken": author["token"]["refreshToken"]}
    replacement = app.call("/api/v1/auth/token/refresh", refresh)
    assert replacement["refreshToken"] != refresh["refreshToken"]
    app.call("/api/v1/auth/token/refresh", refresh, allowed=(400, 401, 403))
    token = replacement["accessToken"]
    report["auth"] = "registration, bearer access, refresh rotation, sequential replay rejected"

    relation = "/api/v1/relation"
    follow = f"{relation}/follow?toUserId={target_id}"
    status = f"{relation}/status?toUserId={target_id}"
    assert app.call(follow, {}, token) is True
    assert app.call(follow, {}, token) is False
    assert app.call(status, token=token)["following"] is True
    assert app.call(f"{relation}/unfollow?toUserId={target_id}", {}, token) is True
    assert app.call(status, token=token)["following"] is False
    assert app.call(f"{relation}/unfollow?toUserId={target_id}", {}, token) is False
    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(lambda _: app.call(follow, {}, token), range(8)))
    assert sum(outcomes) == 1, "Concurrent re-follows changed state more than once"
    assert app.call(status, token=token)["following"] is True
    report["follow"] = {"concurrent_requests": 8, "state_changes": 1, "duplicate_unfollow": "unchanged"}

    feed = app.call("/api/v1/knowposts/feed?page=1&size=2")
    assert len(feed["items"]) == 2 and feed["hasMore"] is True, "Load the local Feed fixture first"
    assert len({str(item["id"]) for item in feed["items"]}) == 2
    assert all(not item["liked"] for item in feed["items"])
    report["feed"] = "anonymous public pagination returned the expected fixtures"

    draft = app.call("/api/v1/knowposts/drafts", {}, token)
    entity = {"entityType": "knowpost", "entityId": str(draft["id"])}
    like = "/api/v1/action/like"
    unlike = "/api/v1/action/unlike"
    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(lambda _: app.call(like, entity, token), range(8)))
    assert sum(result["changed"] for result in outcomes) == 1, "Same-user concurrent likes changed state more than once"
    assert all(result["liked"] for result in outcomes)
    assert app.call(unlike, entity, token) == {"changed": True, "liked": False}
    assert app.call(unlike, entity, token) == {"changed": False, "liked": False}
    report["like"] = {"concurrent_requests": 8, "state_changes": 1, "duplicate_unlike": "unchanged"}
    return report


def measure_feed(app):
    samples = []
    for size in (3, 4, 5, 6, 7, 8):
        path = f"/api/v1/knowposts/feed?page=1&size={size}"
        before = len(app.read_log())
        started = time.perf_counter()
        first = app.call(path)
        cold_candidate_ms = (time.perf_counter() - started) * 1000
        assert len(first["items"]) == size
        warm = []
        for _ in range(10):
            started = time.perf_counter()
            current = app.call(path)
            warm.append((time.perf_counter() - started) * 1000)
            assert current == first, "Feed response changed between matched requests"
        request_log = app.read_log()[before:]
        sources = re.findall(rf"feed\.public source=([^ ]+) localPageKey=feed:public:{size}:1:v\d+(?::g\d+)?\b", request_log)
        assert sources == ["db"] + ["local"] * 10, f"Unexpected cache-path sequence for size {size}: {sources}"
        samples.append({"size": size, "db_ms": round(cold_candidate_ms, 3),
                        "local_ms": [round(duration, 3) for duration in warm]})
    return {"samples": samples, "db_median_ms": round(median(s["db_ms"] for s in samples), 3),
            "local_median_ms": round(median(x for s in samples for x in s["local_ms"]), 3)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:18080")
    parser.add_argument("--log-file", type=Path, help="Local API log; omit to read docker compose logs")
    parser.add_argument("--feed-baseline", action="store_true", help="Run on fresh local cache keys")
    parser.add_argument("--output", type=Path, help="Write redacted JSON evidence to a new file")
    args = parser.parse_args()
    base = urlparse(args.base)
    if base.scheme != "http" or base.hostname != "127.0.0.1" or base.path not in ("", "/") or base.username:
        parser.error("--base must be an HTTP endpoint on 127.0.0.1")
    read_log = (lambda: args.log_file.read_text(encoding="utf-8", errors="replace")) if args.log_file else (
        lambda: subprocess.check_output(["docker", "compose", "logs", "--no-color", "api"], encoding="utf-8",
                                        errors="replace", timeout=15)
    )
    app = KnowHub(args.base, read_log)
    result = {"core": check(app)}
    if args.feed_baseline:
        result["feed_baseline"] = measure_feed(app)
    rendered = json.dumps(result, indent=2)
    if args.output:
        with args.output.open("x", encoding="utf-8") as output:
            output.write(rendered + "\n")
    print(rendered)


if __name__ == "__main__":
    main()
