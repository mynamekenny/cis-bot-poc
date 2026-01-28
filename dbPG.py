# db.py
import psycopg
from psycopg.types.json import Json
from psycopg.rows import tuple_row
from psycopg.rows import dict_row
from os import getenv
import uuid

DATABASE_URL = getenv("DATABASE_URL")  
FILE_ID_NAMESPACE = uuid.UUID("76c91043-b921-4db6-88c8-fde0e627a9f4")

def make_file_id(owner: str, repo: str, path: str, sha: str) -> str:
    canonical = f"{owner}/{repo}:{path}@{sha}"
    return str(uuid.uuid5(FILE_ID_NAMESPACE, canonical))

def get_conn():
    return psycopg.connect(DATABASE_URL, row_factory=tuple_row)

def init_db():
    with get_conn() as conn:
        with conn.cursor() as c:
            c.execute(open("schema.sql").read())

def store_facts(facts: dict, owner: str):
    with get_conn() as conn:
        with conn.cursor() as c:
            file_id = make_file_id(owner, facts["repo"], facts["file_path"], facts["commit_sha"])

            c.execute("""
                INSERT INTO files
                (id, repo, commit_sha, file_path, language, file_type, namespace, loc)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                file_id,
                facts["repo"],
                facts["commit_sha"],
                facts["file_path"],
                facts["language"],
                facts["file_type"],
                facts["namespace"],
                facts["loc"],
            ))


            for t in facts["types"]:
                c.execute("""
                    INSERT INTO types
                    (file_id, type_name, type_kind, base_types, extends, implements)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (
                    file_id,
                    t["type_name"],
                    t["type_kind"],
                    t["base_types"],     # store as TEXT[]
                    t.get("extends"),
                    t.get("implements", []),
                ))

            for m in facts["methods"]:
                c.execute("""
                    INSERT INTO methods
                    (file_id, method_name, declaring_type, parameters, return_type, is_async)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (
                    file_id,
                    m["method_name"],
                    m["declaring_type"],
                    Json(m["parameters"]),  # JSONB auto-handled
                    m["return_type"],
                    m["is_async"],
                ))

            for imp in facts["imports"]:
                c.execute("""
                    INSERT INTO imports (file_id, import_name)
                    VALUES (%s, %s)
                """, (file_id, imp))

            for t in facts.get("type_usage", []):
                c.execute("""
                    INSERT INTO type_usage (file_id, type_name)
                    VALUES (%s, %s)
                """, (file_id, t))

def upsert_file(repo: str, file_path: str, sha: str):
    with get_conn() as conn:
        with conn.cursor() as c:
            c.execute("""
                INSERT INTO repo_files (repo, file_path, sha, status)
                VALUES (%s, %s, %s, 'pending')
                ON CONFLICT (repo, file_path)
                DO UPDATE SET sha = EXCLUDED.sha
            """, (repo, file_path, sha))

def fetch_next_batch(repo: str, limit: int = 10):
    with get_conn() as conn:
        with conn.cursor() as c:
            c.execute("""
                SELECT id, file_path, sha
                FROM repo_files
                WHERE repo = %s
                AND status IN ('pending')
                LIMIT %s
                FOR UPDATE SKIP LOCKED
            """, (repo, limit))

            rows = c.fetchall()

            c.executemany(
                "UPDATE repo_files SET status = 'processing' WHERE id = %s",
                [(r[0],) for r in rows],
            )

            return rows

def mark_done(file_id: int):
    with get_conn() as conn:
        conn.execute("""
            UPDATE repo_files
            SET status = 'done',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = %s
        """, (file_id,))


def mark_failed(file_id: int, error: str):
    with get_conn() as conn:
        conn.execute("""
            UPDATE repo_files
            SET status = 'failed',
                last_error = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = %s
        """, (error, file_id))

        print(type(error), error)
