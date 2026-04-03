import sqlite3
import os
from config import Config


def get_db():
    db = sqlite3.connect(Config.DATABASE)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA foreign_keys=ON")
    return db


def init_db():
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            email TEXT,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'student' CHECK(role IN ('student', 'admin')),
            approved INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            content TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS post_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            file_type TEXT CHECK(file_type IN ('recording', 'document', 'image')),
            file_name TEXT NOT NULL,
            file_url TEXT NOT NULL,
            file_size INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_post_files_post_id ON post_files(post_id);

        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE INDEX IF NOT EXISTS idx_posts_user_id ON posts(user_id);
        CREATE INDEX IF NOT EXISTS idx_posts_created_at ON posts(created_at);
        CREATE INDEX IF NOT EXISTS idx_comments_post_id ON comments(post_id);
    """)

    # 기존 posts 테이블에 file_url이 있으면 post_files로 마이그레이션
    try:
        old_posts = db.execute("SELECT id, file_type, file_name, file_url, file_size FROM posts WHERE file_url IS NOT NULL").fetchall()
        if old_posts:
            for p in old_posts:
                existing = db.execute("SELECT id FROM post_files WHERE post_id = ? AND file_url = ?", (p["id"], p["file_url"])).fetchone()
                if not existing:
                    db.execute(
                        "INSERT INTO post_files (post_id, file_type, file_name, file_url, file_size) VALUES (?, ?, ?, ?, ?)",
                        (p["id"], p["file_type"], p["file_name"], p["file_url"], p["file_size"]),
                    )
            db.commit()
    except Exception:
        pass

    # 기본 관리자 계정 생성
    from werkzeug.security import generate_password_hash
    admin = db.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
    if not admin:
        db.execute(
            "INSERT INTO users (username, name, password_hash, role, approved) VALUES (?, ?, ?, ?, ?)",
            ("admin", "관리자", generate_password_hash("admin1234"), "admin", 1),
        )
        db.commit()
        print("기본 관리자 계정 생성: admin / admin1234")

    db.close()
