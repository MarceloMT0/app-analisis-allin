"""One-time, loopback database creation with a non-superuser application role."""

import argparse
import json
from pathlib import Path
from urllib.parse import quote

import psycopg
from psycopg import sql


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text("utf-8-sig"))
    with psycopg.connect(
        host="127.0.0.1",
        port=config["port"],
        dbname="postgres",
        user="allin_owner",
        password=config["owner_password"],
        autocommit=True,
    ) as connection:
        connection.execute(
            sql.SQL(
                "CREATE ROLE allin LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE"
            ).format(sql.Literal(config["app_password"]))
        )
        connection.execute("CREATE DATABASE appallin OWNER allin ENCODING 'UTF8'")
    url = (
        f"postgresql+psycopg://allin:{quote(config['app_password'], safe='')}"
        f"@127.0.0.1:{config['port']}/appallin"
    )
    # Private output file only; never print connection strings.
    args.config.with_name("database-url.private").write_text(url, "utf-8")


if __name__ == "__main__":
    main()
