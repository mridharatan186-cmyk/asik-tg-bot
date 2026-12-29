import re
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional
import aiosqlite
import asyncpg

import config

_PG_POOL: Optional[asyncpg.Pool] = None


def is_postgres() -> bool:
    return bool(config.DATABASE_URL)


def _to_pg_sql(sql: str) -> str:
    idx = 0

    def _repl(_match):
        nonlocal idx
        idx += 1
        return f"${idx}"

    return re.sub(r"\?", _repl, sql)


async def init_pool():
    global _PG_POOL
    if is_postgres() and _PG_POOL is None:
        _PG_POOL = await asyncpg.create_pool(config.DATABASE_URL, min_size=1, max_size=10)


async def _get_pool() -> asyncpg.Pool:
    if _PG_POOL is None:
        await init_pool()
    assert _PG_POOL is not None
    return _PG_POOL


class TxConn:
    """Unified transaction connection for SQLite and PostgreSQL."""

    def __init__(self, conn: Any, pg: bool):
        self._conn = conn
        self.pg = pg

    async def execute(self, sql: str, params: tuple = ()) -> Any:
        if self.pg:
            return await self._conn.execute(_to_pg_sql(sql), *params)
        return await self._conn.execute(sql, params)

    async def insert_returning_id(self, sql: str, params: tuple = ()) -> int:
        if self.pg:
            pg_sql = _to_pg_sql(sql).rstrip().rstrip(";") + " RETURNING id"
            return int(await self._conn.fetchval(pg_sql, *params))
        cur = await self._conn.execute(sql, params)
        return int(cur.lastrowid)

    async def fetchone(self, sql: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
        if self.pg:
            row = await self._conn.fetchrow(_to_pg_sql(sql), *params)
            return dict(row) if row else None
        async with self._conn.execute(sql, params) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


@asynccontextmanager
async def transaction():
    if is_postgres():
        pool = await _get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                yield TxConn(conn, pg=True)
    else:
        async with aiosqlite.connect(config.DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            await db.execute("BEGIN IMMEDIATE")
            try:
                yield TxConn(db, pg=False)
                await db.commit()
            except Exception:
                await db.rollback()
                raise


async def execute(sql: str, params: tuple = ()):
    if is_postgres():
        pool = await _get_pool()
        async with pool.acquire() as conn:
            await conn.execute(_to_pg_sql(sql), *params)
    else:
        async with aiosqlite.connect(config.DB_PATH) as db:
            await db.execute(sql, params)
            await db.commit()


async def executemany(sql: str, params_list: List[tuple]):
    if not params_list:
        return
    if is_postgres():
        pool = await _get_pool()
        async with pool.acquire() as conn:
            await conn.executemany(_to_pg_sql(sql), params_list)
    else:
        async with aiosqlite.connect(config.DB_PATH) as db:
            await db.executemany(sql, params_list)
            await db.commit()


async def insert_returning_id(sql: str, params: tuple = ()) -> int:
    if is_postgres():
        pool = await _get_pool()
        pg_sql = _to_pg_sql(sql).rstrip().rstrip(";") + " RETURNING id"
        async with pool.acquire() as conn:
            return int(await conn.fetchval(pg_sql, *params))
    else:
        async with aiosqlite.connect(config.DB_PATH) as db:
            cur = await db.execute(sql, params)
            await db.commit()
            return int(cur.lastrowid)


async def fetchone(sql: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
    if is_postgres():
        pool = await _get_pool()
        async with pool.acquire() as conn:
            row = await conn.fetchrow(_to_pg_sql(sql), *params)
            return dict(row) if row else None
    else:
        async with aiosqlite.connect(config.DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(sql, params) as cur:
                row = await cur.fetchone()
                return dict(row) if row else None


async def fetchall(sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
    if is_postgres():
        pool = await _get_pool()
        async with pool.acquire() as conn:
            rows = await conn.fetch(_to_pg_sql(sql), *params)
            return [dict(r) for r in rows]
    else:
        async with aiosqlite.connect(config.DB_PATH) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(sql, params) as cur:
                return [dict(r) for r in await cur.fetchall()]


async def fetchval(sql: str, params: tuple = ()) -> Any:
    if is_postgres():
        pool = await _get_pool()
        async with pool.acquire() as conn:
            return await conn.fetchval(_to_pg_sql(sql), *params)
    else:
        async with aiosqlite.connect(config.DB_PATH) as db:
            async with db.execute(sql, params) as cur:
                row = await cur.fetchone()
                return row[0] if row else None
