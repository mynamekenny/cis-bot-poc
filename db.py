# db.py
import sqlite3
from pathlib import Path
from typing import List, Dict

DB_PATH = Path(__file__).parent / "repo_state.db"


def get_conn():
	return sqlite3.connect(DB_PATH)


def init_db():
	with get_conn() as conn:
		c = conn.cursor()

		# Batch State
		c.execute("""
		CREATE TABLE IF NOT EXISTS repo_files (
			id INTEGER PRIMARY KEY AUTOINCREMENT,
			repo TEXT,
			file_path TEXT,
			sha TEXT,
			status TEXT DEFAULT 'pending',
			last_error TEXT,
			updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
			UNIQUE(repo, file_path)
		)
		""")

		# Files
		c.execute("""
		CREATE TABLE IF NOT EXISTS files (
			id INTEGER PRIMARY KEY AUTOINCREMENT,
			repo TEXT,
			commit_sha TEXT,
			file_path TEXT,
			language TEXT,
			file_type TEXT,
			namespace TEXT,
			loc INTEGER
		)
		""")

		# Types
		c.execute("""
		CREATE TABLE IF NOT EXISTS types (
			id INTEGER PRIMARY KEY AUTOINCREMENT,
			file_id INTEGER,
			type_name TEXT,
			type_kind TEXT,
			base_types TEXT,
			FOREIGN KEY(file_id) REFERENCES files(id)
		)
		""")

		# Methods
		c.execute("""
		CREATE TABLE IF NOT EXISTS methods (
			id INTEGER PRIMARY KEY AUTOINCREMENT,
			file_id INTEGER,
			method_name TEXT,
			declaring_type TEXT,
			parameters TEXT,
			return_type TEXT,
			is_async BOOLEAN,
			FOREIGN KEY(file_id) REFERENCES files(id)
		)
		""")

		# Imports
		c.execute("""
		CREATE TABLE IF NOT EXISTS imports (
			id INTEGER PRIMARY KEY AUTOINCREMENT,
			file_id INTEGER,
			import_name TEXT,
			FOREIGN KEY(file_id) REFERENCES files(id)
		)
		""")

		# Type usage
		c.execute("""
		CREATE TABLE IF NOT EXISTS type_usage (
			id INTEGER PRIMARY KEY AUTOINCREMENT,
			file_id INTEGER,
			type_name TEXT,
			FOREIGN KEY(file_id) REFERENCES files(id)
		)
		""")

def store_facts(facts: dict):
	import json

	with get_conn() as conn:
		c = conn.cursor()

		# 1️⃣ Insert file
		c.execute("""
		INSERT INTO files (repo, commit_sha, file_path, language, file_type, namespace, loc)
		VALUES (?, ?, ?, ?, ?, ?, ?)
		""", (
			facts["repo"], facts["commit_sha"], facts["file_path"], facts["language"],
			facts["file_type"], facts["namespace"], facts["loc"]
		))
		file_id = c.lastrowid

		# 2️⃣ Insert types
		for t in facts["types"]:
			base_types_str = ",".join(t["base_types"]) if t["base_types"] else ""
			c.execute("""
			INSERT INTO types (file_id, type_name, type_kind, base_types)
			VALUES (?, ?, ?, ?)
			""", (file_id, t["type_name"], t["type_kind"], base_types_str))

		# 3️⃣ Insert methods
		import json
		for m in facts["methods"]:
			c.execute("""
			INSERT INTO methods (file_id, method_name, declaring_type, parameters, return_type, is_async)
			VALUES (?, ?, ?, ?, ?, ?)
			""", (file_id, m["method_name"], m["declaring_type"],
				json.dumps(m["parameters"]), m["return_type"], m["is_async"]))

		# 4️⃣ Insert imports
		for imp in facts["imports"]:
			c.execute("INSERT INTO imports (file_id, import_name) VALUES (?, ?)", (file_id, imp))

		# 5️⃣ Insert type usage
		for t in facts.get("type_usage", []):
			c.execute("INSERT INTO type_usage (file_id, type_name) VALUES (?, ?)", (file_id, t))

def upsert_file(repo: str, file_path: str, sha: str):
	with get_conn() as conn:

		conn.execute(
			"""
			INSERT INTO repo_files (repo, file_path, sha, status)
			VALUES (?, ?, ?, 'pending')
			ON CONFLICT(repo, file_path)
			DO UPDATE SET sha = excluded.sha
			""",
			(repo, file_path, sha),
		)

		rows = conn.execute("SELECT * FROM repo_files").fetchall()

def fetch_next_batch(repo: str, limit: int = 10):
	with get_conn() as conn:
		rows = conn.execute(
			"""
			SELECT id, file_path, sha
			FROM repo_files
			WHERE repo = ?
			AND status = 'pending'
			LIMIT ?
			""",
			(repo, limit),
		).fetchall()

		conn.executemany(
			"UPDATE repo_files SET status = 'processing' WHERE id = ?",
			[(r[0],) for r in rows],
		)

		return rows

def mark_done(file_id: int):
	with get_conn() as conn:
		conn.execute(
			"UPDATE repo_files SET status = 'done', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
			(file_id,),
		)


def mark_failed(file_id: int, error: str):
	with get_conn() as conn:
		conn.execute(
			"""
			UPDATE repo_files
			SET status = 'failed',
					last_error = ?,
					updated_at = CURRENT_TIMESTAMP
			WHERE id = ?
			""",
			(error, file_id),
		)
