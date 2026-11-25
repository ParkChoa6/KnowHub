"""Publish reusable community articles to the local KnowHub installation."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.parse import urlencode, urlparse
from urllib.request import Request

from check_core import KnowHub


AUTHOR = "KnowHub 示例"
POSTS = "/api/v1/knowposts"
LEGACY_IDENTITY = "feed-fixture@example.invalid"
SEED_FILE = Path(__file__).resolve().parents[1] / "deploy" / "community-examples.json"


def read_asset(app, path):
    with app.opener.open(app.base + path, timeout=12) as response:
        return response.read()


def publish(app, article, token):
    post_id = app.call(f"{POSTS}/drafts", {}, token)["id"]
    markdown = article["markdown"].encode("utf-8")
    upload = app.call("/api/v1/storage/presign", {
        "postId": post_id, "scene": "knowpost_content", "contentType": "text/markdown", "ext": ".md",
    }, token)
    put_path = upload["putUrl"]
    if not put_path.startswith("/api/v1/storage/local/posts/"):
        raise RuntimeError("Seed publishing requires the KnowHub local storage profile")
    headers = {**upload["headers"], "Authorization": f"Bearer {token}"}
    request = Request(app.base + put_path, data=markdown, headers=headers, method="PUT")
    with app.opener.open(request, timeout=12) as response:
        etag = response.headers["ETag"]
    app.call(f"{POSTS}/{post_id}/content/confirm", {
        "objectKey": upload["objectKey"], "etag": etag, "size": len(markdown),
        "sha256": hashlib.sha256(markdown).hexdigest(),
    }, token, (204,))
    metadata = {key: article[key] for key in ("title", "description", "tags")}
    app.call(f"{POSTS}/{post_id}", {**metadata, "visible": "public"}, token, (204,), method="PATCH")
    app.call(f"{POSTS}/{post_id}/publish", {}, token, (204,))
    detail = app.call(f"{POSTS}/detail/{post_id}")
    assert detail["title"] == article["title"] and read_asset(app, detail["contentUrl"]) == markdown
    return post_id


def seed(app):
    articles = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    existing, new = {}, []
    for article in articles:
        title = article["title"]
        found = app.call("/api/v1/search?" + urlencode({"q": title}))["items"]
        match = next((item for item in found if item["title"] == title and item["authorNickname"] == AUTHOR), None)
        if match:
            existing[title] = match["id"]
        else:
            new.append(article)
    if not new:
        return existing, 0
    author = app.register()
    token = author["token"]["accessToken"]
    app.call("/api/v1/profile", {"nickname": AUTHOR}, token, method="PATCH")
    for article in new:
        existing[article["title"]] = publish(app, article, token)
    return existing, len(new)


def retire_fixtures(app):
    candidates = []
    for number in range(1, 13):
        post_id = str(870000000 + number)
        item = app.call(f"{POSTS}/detail/{post_id}", allowed=(200, 400, 404))
        if (item.get("id") == post_id and item.get("title") == f"KnowHub fixture {number}"
                and item.get("description") == "Local integration test" and item.get("authorNickname") == "KnowHub fixture"
                and not item.get("contentUrl") and not item.get("images") and not item.get("tags")):
            candidates.append(item)
    if not candidates:
        return 0
    session = app.call("/api/v1/auth/login", {
        "identifierType": "EMAIL", "identifier": LEGACY_IDENTITY, "code": app.email_code(LEGACY_IDENTITY, "LOGIN"),
    })
    source_id = str(session["user"]["id"])
    token = session["token"]["accessToken"]
    if any(str(item["authorId"]) != source_id for item in candidates):
        raise RuntimeError("A candidate does not belong to the original fixture author")
    for item in candidates:
        app.call(f"{POSTS}/{item['id']}", token=token, allowed=(204,), method="DELETE")
    return len(candidates)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:18082")
    parser.add_argument("--api-log", type=Path, help="Use this native API log instead of Docker Compose logs")
    parser.add_argument("--retire-legacy", action="store_true", help="Soft-delete original empty fixture posts")
    args = parser.parse_args()
    origin = urlparse(args.base)
    if origin.scheme != "http" or origin.hostname != "127.0.0.1" or origin.path not in ("", "/") or origin.username:
        parser.error("--base must be a loopback HTTP origin")
    if args.api_log:
        read_log = lambda: args.api_log.read_text(encoding="utf-8", errors="replace")
    else:
        read_log = lambda: subprocess.check_output(["docker", "compose", "logs", "--no-color", "api"],
                                                   encoding="utf-8", errors="replace", timeout=15)
    app = KnowHub(args.base, read_log)
    items, added = seed(app)
    retired = retire_fixtures(app) if args.retire_legacy else 0
    print(json.dumps({"published": added, "retired": retired, "examples": items}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
