from contextlib import contextmanager
from os import getenv

import pymysql
from fastapi import HTTPException
from pymysql.cursors import DictCursor


@contextmanager
def transaction():
    database = getenv("BANDKEY_DB_NAME", "bandkey")
    user = getenv("BANDKEY_DB_USER")
    if not database or not user:
        raise HTTPException(503, "数据库未配置")
    try:
        connection = pymysql.connect(
            host=getenv("BANDKEY_DB_HOST", "127.0.0.1"),
            port=int(getenv("BANDKEY_DB_PORT", "3306")),
            unix_socket=getenv("BANDKEY_DB_SOCKET") or None,
            user=user,
            password=getenv("BANDKEY_DB_PASSWORD", ""),
            database=database,
            charset="utf8mb4",
            cursorclass=DictCursor,
            init_command="SET time_zone = '+00:00'",
            connect_timeout=5,
            read_timeout=10,
            write_timeout=10,
        )
        try:
            with connection.cursor() as cursor:
                yield cursor
            connection.commit()
        finally:
            connection.close()
    except pymysql.err.OperationalError as error:
        raise HTTPException(503, "数据库暂不可用") from error
