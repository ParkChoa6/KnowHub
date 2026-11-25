"""Verify the community web proxy and the real Java backend on an isolated local instance."""

import argparse
import base64
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import secrets
from urllib.error import HTTPError
from urllib.parse import urlencode, urlparse
from urllib.request import build_opener, ProxyHandler, Request

from check_core import KnowHub


def verify(base, log_file):
    opener = build_opener(ProxyHandler({}))
    credentials = KnowHub(base, lambda: log_file.read_text(encoding="utf-8", errors="replace"))

    def call(path, *, method="GET", token=None, body=None, content_type="application/json", expect=200):
        headers = {"Origin": base}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if body is not None:
            headers["Content-Type"] = content_type
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = Request(base + path, data=body, headers=headers, method=method)
        try:
            response = opener.open(request, timeout=12)
        except HTTPError as exception:
            response = exception
        with response:
            allowed = expect if isinstance(expect, tuple) else (expect,)
            assert response.status in allowed, f"{method} {path.split('?')[0]} returned {response.status}, expected {expect}"
            data = response.read()
            if response.headers.get_content_type() == "application/json" and data:
                data = json.loads(data)
            return data, response.headers

    def data(path, **options):
        return call(path, **options)[0]

    page = data("/")
    assert b"KnowHub" in page and b"/assets/" in page, "Run the production-built web frontend first"

    # Use the code-sender flow for both registrations, and password login for a known local-only account.
    author = credentials.register("KnowHub-" + secrets.token_hex(12) + "!")
    author_token = author["token"]["accessToken"]
    author_id = str(author["user"]["id"])
    viewer_password = os.environ.get("KNOWHUB_TEST_VIEWER_PASSWORD") or "KnowHub-" + secrets.token_hex(12) + "!"
    viewer_identity = f"community-{secrets.token_hex(6)}@example.invalid"
    account = {"identifierType": "EMAIL", "identifier": viewer_identity}
    credentials.register(viewer_password, viewer_identity)
    viewer = data("/api/v1/auth/login", method="POST", body={**account, "password": viewer_password})
    viewer_id = str(viewer["user"]["id"])
    viewer_token = viewer["token"]["accessToken"]
    assert str(data("/api/v1/auth/me", token=viewer_token)["id"]) == viewer_id
    data("/api/v1/profile", method="PATCH", token=author_token, body={"nickname": "知汇联调作者"})
    data("/api/v1/profile", method="PATCH", token=viewer_token, body={"nickname": "本地体验用户"})
    picture = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a/t0AAAAASUVORK5CYII=")
    boundary = secrets.token_hex(16)
    multipart = (
        (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="test.png"\r\n'
         'Content-Type: image/png\r\n\r\n').encode("ascii")
        + picture + f"\r\n--{boundary}--\r\n".encode("ascii")
    )
    profile = data("/api/v1/profile/avatar", method="POST", token=author_token, body=multipart,
                   content_type=f"multipart/form-data; boundary={boundary}")
    assert data(profile["avatar"]) == picture

    feed = "/api/v1/knowposts/feed?page=1&size=6"
    data(feed)  # Warm the pre-publish page to exercise invalidation.
    posts = "/api/v1/knowposts"
    post_id = str(data(f"{posts}/drafts", method="POST", token=author_token)["id"])
    data(f"{posts}/{post_id}/publish", method="POST", token=author_token, expect=400)
    title = "知汇社区联调 " + secrets.token_hex(3)
    markdown = "## 社区验收\n\n这篇知文通过本地 Java 后端的发布流程写入。\n".encode("utf-8")

    def upload(scene, file_type, suffix, content):
        ticket = data("/api/v1/storage/presign", method="POST", token=author_token, body={
            "postId": post_id, "scene": scene, "contentType": file_type, "ext": suffix,
        })
        _, headers = call(ticket["putUrl"], method="PUT", token=author_token,
                          body=content, content_type=file_type, expect=204)
        assert headers["ETag"]
        assert data(ticket["putUrl"], token=author_token) == content
        data(ticket["putUrl"], expect=404)
        return ticket, headers["ETag"]

    content, etag = upload("knowpost_content", "text/markdown", ".md", markdown)
    image, _ = upload("knowpost_image", "image/png", ".png", picture)
    data(f"{posts}/{post_id}/content/confirm", method="POST", token=author_token, expect=204, body={
        "objectKey": content["objectKey"], "etag": etag, "size": len(markdown),
        "sha256": hashlib.sha256(markdown).hexdigest(),
    })
    data(f"{posts}/{post_id}", method="PATCH", token=author_token, expect=204, body={
        "title": title, "description": "通过真实前后端代理完成发帖", "tags": ["Java", "验收"],
        "imgUrls": [image["putUrl"]], "visible": "public",
    })
    for _ in range(2):
        data(f"{posts}/{post_id}/publish", method="POST", token=author_token, expect=204)
    detail = data(f"{posts}/detail/{post_id}")
    assert detail["title"] == title and detail["images"] == [image["putUrl"]]
    published = datetime.fromisoformat(detail["publishTime"].replace("Z", "+00:00"))
    assert abs((datetime.now(timezone.utc) - published).total_seconds()) < 180, "Publication time does not match the current instant"
    assert data(detail["contentUrl"]) == markdown and data(image["putUrl"]) == picture
    assert str(data(feed)["items"][0]["id"]) == post_id, "Previously warmed Feed did not update after publication"
    assert any(str(item["id"]) == post_id for item in data(f"{posts}/mine", token=author_token)["items"])
    query = "/api/v1/search?" + urlencode({"q": title, "tags": "Java"})
    assert [str(item["id"]) for item in data(query)["items"]] == [post_id]
    assert title in data("/api/v1/search/suggest?" + urlencode({"prefix": title}))["items"]

    entity = {"entityType": "knowpost", "entityId": post_id}
    for action, field in (("like", "liked"), ("fav", "faved")):
        path = f"/api/v1/action/{action}"
        assert data(path, method="POST", token=viewer_token, body=entity) == {"changed": True, field: True}
        assert data(path, method="POST", token=viewer_token, body=entity) == {"changed": False, field: True}
    reader_detail = data(f"{posts}/detail/{post_id}", token=viewer_token)
    assert reader_detail["liked"] and reader_detail["faved"]

    relation = "/api/v1/relation"
    assert data(f"{relation}/follow?toUserId={author_id}", method="POST", token=viewer_token) is True
    assert data(f"{relation}/status?toUserId={author_id}", token=viewer_token)["following"]
    assert any(str(item["id"]) == author_id for item in data(f"{relation}/following?userId={viewer_id}", token=viewer_token))
    assert any(str(item["id"]) == viewer_id for item in data(f"{relation}/followers?userId={author_id}", token=author_token))
    assert data(f"{relation}/counter?userId={author_id}", token=author_token)["followers"] == 1
    assert data(f"{relation}/unfollow?toUserId={author_id}", method="POST", token=viewer_token) is True
    assert data(f"{relation}/counter?userId={author_id}", token=author_token)["followers"] == 0

    data(f"{posts}/{post_id}/visibility", method="PATCH", token=author_token, expect=204, body={"visible": "private"})
    assert not data(query)["items"]
    assert all(str(item["id"]) != post_id for item in data(feed)["items"])
    data(detail["contentUrl"], expect=404)
    data(image["putUrl"], token=viewer_token, expect=404)
    data(f"{posts}/detail/{post_id}", token=author_token)
    assert data(detail["contentUrl"], token=author_token) == markdown
    data(f"{posts}/detail/{post_id}", token=viewer_token, expect=400)

    report = {
        "web": "production assets and same-origin API proxy",
        "auth": "register with local verification, password login, authenticated /me, profile edit and avatar upload",
        "publishing": "draft, early publish rejected, Markdown and PNG upload, publication time and repeat submission",
        "read": "public detail, object round-trip, pre-warmed Feed refresh, personal publications, search and suggestions",
        "interaction": "like/favorite state and duplicate suppression, follow/unfollow, relation lists and counters",
        "visibility": "private post removed from Feed and search, other readers denied, author retains access",
    }
    return report, {"email": viewer_identity, "password": viewer_password}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:18082")
    parser.add_argument("--api-log", default=".local/api.log", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--credentials-output", type=Path)
    args = parser.parse_args()
    base = args.base.rstrip("/")
    url = urlparse(base)
    if url.scheme != "http" or url.hostname != "127.0.0.1" or url.username or url.path:
        parser.error("--base must be a loopback HTTP web origin")
    results, local_account = verify(base, args.api_log)
    for target, payload in ((args.output, results), (args.credentials_output, local_account)):
        if target:
            with target.open("x", encoding="utf-8") as file:
                file.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(results, indent=2, ensure_ascii=False))
