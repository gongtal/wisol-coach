import psycopg2
import psycopg2.extras
from config import Config


class Database:
    """psycopg2 래퍼 – sqlite3과 비슷한 인터페이스 제공"""

    def __init__(self):
        self.conn = psycopg2.connect(Config.DATABASE_URL)

    def execute(self, query, params=None):
        cur = self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(query, params or ())
        return cur

    def commit(self):
        self.conn.commit()

    def close(self):
        self.conn.close()


def get_db():
    return Database()


def init_db():
    db = get_db()
    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            email TEXT,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'student',
            approved INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id),
            title TEXT NOT NULL,
            content TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS post_files (
            id SERIAL PRIMARY KEY,
            post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            file_type TEXT,
            file_name TEXT NOT NULL,
            file_url TEXT NOT NULL,
            file_size INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS comments (
            id SERIAL PRIMARY KEY,
            post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id),
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 인덱스
    for idx_sql in [
        "CREATE INDEX IF NOT EXISTS idx_posts_user_id ON posts(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_posts_created_at ON posts(created_at)",
        "CREATE INDEX IF NOT EXISTS idx_post_files_post_id ON post_files(post_id)",
        "CREATE INDEX IF NOT EXISTS idx_comments_post_id ON comments(post_id)",
    ]:
        db.execute(idx_sql)

    # 기본 관리자 계정
    from werkzeug.security import generate_password_hash
    admin = db.execute("SELECT id FROM users WHERE username = %s", ("admin",)).fetchone()
    if not admin:
        db.execute(
            "INSERT INTO users (username, name, password_hash, role, approved) VALUES (%s, %s, %s, %s, %s)",
            ("admin", "관리자", generate_password_hash("admin1234"), "admin", 1),
        )
        print("기본 관리자 계정 생성: admin / admin1234")

    db.commit()
    db.close()
