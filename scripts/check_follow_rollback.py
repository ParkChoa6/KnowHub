"""Check an Outbox insert failure in a dedicated, loopback-only KnowHub database."""

import argparse
from pathlib import Path
import subprocess

from check_core import KnowHub


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mysql", required=True)
    parser.add_argument("--mysql-port", type=int, default=13306)
    parser.add_argument("--api-port", type=int, default=18080)
    parser.add_argument("--log-file", type=Path, required=True)
    args = parser.parse_args()

    def sql(statement):
        # Read the password from inherited MYSQL_PWD, never a command-line argument.
        return subprocess.check_output([
            args.mysql, "--no-defaults", "-h", "127.0.0.1", "-P", str(args.mysql_port),
            "-u", "knowhub", "knowhub", "-N", "-B",
        ], input=statement, text=True, encoding="utf-8", timeout=15).strip()

    app = KnowHub(f"http://127.0.0.1:{args.api_port}", lambda: args.log_file.read_text(encoding="utf-8"))
    author, target = app.register(), app.register()
    from_id, to_id = int(author["user"]["id"]), int(target["user"]["id"])
    token = author["token"]["accessToken"]
    follow = f"/api/v1/relation/follow?toUserId={to_id}"
    trigger = f"knowhub_test_outbox_{from_id}"
    sql(f"""
        DELIMITER //
        CREATE TRIGGER {trigger} BEFORE INSERT ON outbox FOR EACH ROW
        BEGIN
            IF CAST(JSON_UNQUOTE(JSON_EXTRACT(NEW.payload, '$.fromUserId')) AS UNSIGNED) = {from_id} THEN
                SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'KnowHub isolated Outbox failure test';
            END IF;
        END//
    """)
    try:
        app.call(follow, {}, token, allowed=(500,))
        assert sql(f"SELECT COUNT(*) FROM following WHERE from_user_id={from_id} AND to_user_id={to_id};") == "0"
    finally:
        sql(f"DROP TRIGGER {trigger};")

    assert app.call(follow, {}, token) is True
    assert app.call(follow, {}, token) is False
    assert sql(f"""
        SELECT COUNT(*) FROM outbox
        WHERE type='FollowCreated'
          AND CAST(JSON_UNQUOTE(JSON_EXTRACT(payload, '$.fromUserId')) AS UNSIGNED) = {from_id}
          AND CAST(JSON_UNQUOTE(JSON_EXTRACT(payload, '$.toUserId')) AS UNSIGNED) = {to_id};
    """) == "1"
    print("Outbox insert returned HTTP 500; following was rolled back; retry created exactly one Outbox row.")


if __name__ == "__main__":
    main()
