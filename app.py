from flask import (
    Flask, render_template, request, redirect, url_for, flash, jsonify,
    send_from_directory, g
)
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user,
    login_required, current_user
)
from werkzeug.security import generate_password_hash, check_password_hash
from config import Config
from database import get_db, init_db
from storage import save_file, get_presigned_upload_url, delete_file
import os
from datetime import datetime

app = Flask(__name__)
app.config.from_object(Config)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.login_message = "로그인이 필요합니다."


# ── User 모델 ──
class User(UserMixin):
    def __init__(self, row):
        self.id = row["id"]
        self.username = row["username"]
        self.name = row["name"]
        self.email = row["email"]
        self.role = row["role"]
        self.approved = row["approved"]
        self.created_at = row["created_at"]

    @property
    def is_admin(self):
        return self.role == "admin"


@login_manager.user_loader
def load_user(user_id):
    db = get_db()
    row = db.execute("SELECT * FROM users WHERE id = %s", (user_id,)).fetchone()
    db.close()
    return User(row) if row else None


# ── 헬퍼 ──
def allowed_file(filename):
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    all_ext = set()
    for exts in Config.ALLOWED_EXTENSIONS.values():
        all_ext.update(exts)
    return ext in all_ext


def get_file_type(filename):
    ext = filename.rsplit(".", 1)[1].lower() if "." in filename else ""
    for ftype, exts in Config.ALLOWED_EXTENSIONS.items():
        if ext in exts:
            return ftype
    return "document"


def format_size(size):
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"


def fmt_datetime(val, fmt="%Y-%m-%d %H:%M"):
    if val is None:
        return ""
    if isinstance(val, str):
        return val[:16]
    return val.strftime(fmt)


def fmt_date(val):
    return fmt_datetime(val, "%Y-%m-%d")


app.jinja_env.filters["format_size"] = format_size
app.jinja_env.filters["dt"] = fmt_datetime
app.jinja_env.filters["d"] = fmt_date


# ── 인증 ──
@app.route("/")
def index():
    if current_user.is_authenticated:
        if current_user.is_admin:
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("my_posts"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        row = db.execute("SELECT * FROM users WHERE username = %s", (username,)).fetchone()
        db.close()
        if row and check_password_hash(row["password_hash"], password):
            if not row["approved"]:
                flash("관리자 승인 대기 중입니다. 승인 후 로그인 가능합니다.", "warning")
                return render_template("auth/login.html")
            login_user(User(row), remember=True)
            return redirect(url_for("index"))
        flash("아이디 또는 비밀번호가 올바르지 않습니다.", "error")
    return render_template("auth/login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")
        if not username or not name or not password:
            flash("모든 필수 항목을 입력해주세요.", "error")
            return render_template("auth/register.html")
        if password != password2:
            flash("비밀번호가 일치하지 않습니다.", "error")
            return render_template("auth/register.html")
        if len(password) < 4:
            flash("비밀번호는 4자 이상이어야 합니다.", "error")
            return render_template("auth/register.html")
        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE username = %s", (username,)).fetchone()
        if existing:
            db.close()
            flash("이미 사용 중인 아이디입니다.", "error")
            return render_template("auth/register.html")
        db.execute(
            "INSERT INTO users (username, name, email, password_hash) VALUES (%s, %s, %s, %s)",
            (username, name, email, generate_password_hash(password)),
        )
        db.commit()
        db.close()
        flash("회원가입이 완료되었습니다. 관리자 승인 후 로그인 가능합니다.", "success")
        return redirect(url_for("login"))
    return render_template("auth/register.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


# ── 수강생: 게시글 ──
@app.route("/posts")
@login_required
def my_posts():
    db = get_db()
    if current_user.is_admin:
        posts = db.execute("""
            SELECT p.*, u.name as author_name,
                   (SELECT COUNT(*) FROM comments WHERE post_id = p.id) as comment_count,
                   (SELECT COUNT(*) FROM post_files WHERE post_id = p.id) as file_count,
                   (SELECT string_agg(DISTINCT file_type, ',') FROM post_files WHERE post_id = p.id) as file_types,
                   (SELECT COUNT(*) FROM comments c2 JOIN users u2 ON c2.user_id = u2.id
                    WHERE c2.post_id = p.id AND u2.role = 'admin') as admin_reply_count
            FROM posts p JOIN users u ON p.user_id = u.id
            ORDER BY p.created_at DESC
        """).fetchall()
    else:
        posts = db.execute("""
            SELECT p.*, u.name as author_name,
                   (SELECT COUNT(*) FROM comments WHERE post_id = p.id) as comment_count,
                   (SELECT COUNT(*) FROM post_files WHERE post_id = p.id) as file_count,
                   (SELECT string_agg(DISTINCT file_type, ',') FROM post_files WHERE post_id = p.id) as file_types,
                   (SELECT COUNT(*) FROM comments c2 JOIN users u2 ON c2.user_id = u2.id
                    WHERE c2.post_id = p.id AND u2.role = 'admin') as admin_reply_count
            FROM posts p JOIN users u ON p.user_id = u.id
            WHERE p.user_id = %s
            ORDER BY p.created_at DESC
        """, (current_user.id,)).fetchall()
    db.close()
    return render_template("posts/list.html", posts=posts)


@app.route("/posts/all")
@login_required
def all_posts():
    db = get_db()
    page = request.args.get("page", 1, type=int)
    per_page = 20
    offset = (page - 1) * per_page
    total = db.execute("SELECT COUNT(*) as cnt FROM posts").fetchone()["cnt"]
    posts = db.execute("""
        SELECT p.*, u.name as author_name,
               (SELECT COUNT(*) FROM comments WHERE post_id = p.id) as comment_count,
               (SELECT COUNT(*) FROM post_files WHERE post_id = p.id) as file_count,
               (SELECT string_agg(DISTINCT file_type, ',') FROM post_files WHERE post_id = p.id) as file_types,
               (SELECT COUNT(*) FROM comments c2 JOIN users u2 ON c2.user_id = u2.id
                WHERE c2.post_id = p.id AND u2.role = 'admin') as admin_reply_count
        FROM posts p JOIN users u ON p.user_id = u.id
        ORDER BY p.created_at DESC
        LIMIT %s OFFSET %s
    """, (per_page, offset)).fetchall()
    db.close()
    total_pages = (total + per_page - 1) // per_page
    return render_template("posts/list_all.html", posts=posts, page=page, total_pages=total_pages)


@app.route("/posts/new", methods=["GET", "POST"])
@login_required
def create_post():
    if not current_user.approved:
        flash("승인된 사용자만 게시글을 작성할 수 있습니다.", "warning")
        return redirect(url_for("my_posts"))
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()
        if not title:
            flash("제목을 입력해주세요.", "error")
            return render_template("posts/create.html")

        db = get_db()
        row = db.execute(
            "INSERT INTO posts (user_id, title, content) VALUES (%s, %s, %s) RETURNING id",
            (current_user.id, title, content),
        ).fetchone()
        post_id = row["id"]

        # presigned URL로 업로드된 파일들
        uploaded_urls = request.form.getlist("uploaded_urls[]")
        uploaded_names = request.form.getlist("uploaded_names[]")
        uploaded_sizes = request.form.getlist("uploaded_sizes[]")
        for i in range(len(uploaded_urls)):
            if uploaded_urls[i]:
                db.execute(
                    "INSERT INTO post_files (post_id, file_type, file_name, file_url, file_size) VALUES (%s, %s, %s, %s, %s)",
                    (post_id, get_file_type(uploaded_names[i]), uploaded_names[i], uploaded_urls[i], int(uploaded_sizes[i] or 0)),
                )

        # 일반 파일 업로드 (다중)
        files = request.files.getlist("files")
        for file in files:
            if file and file.filename and allowed_file(file.filename):
                file_url, file_size = save_file(file, file.filename)
                db.execute(
                    "INSERT INTO post_files (post_id, file_type, file_name, file_url, file_size) VALUES (%s, %s, %s, %s, %s)",
                    (post_id, get_file_type(file.filename), file.filename, file_url, file_size),
                )

        db.commit()
        db.close()
        flash("게시글이 등록되었습니다.", "success")
        return redirect(url_for("my_posts"))
    return render_template("posts/create.html")


@app.route("/posts/<int:post_id>")
@login_required
def view_post(post_id):
    db = get_db()
    post = db.execute("""
        SELECT p.*, u.name as author_name, u.username as author_username
        FROM posts p JOIN users u ON p.user_id = u.id
        WHERE p.id = %s
    """, (post_id,)).fetchone()
    if not post:
        db.close()
        flash("게시글을 찾을 수 없습니다.", "error")
        return redirect(url_for("my_posts"))
    if not current_user.is_admin and post["user_id"] != current_user.id:
        db.close()
        flash("접근 권한이 없습니다.", "error")
        return redirect(url_for("my_posts"))
    files = db.execute(
        "SELECT * FROM post_files WHERE post_id = %s ORDER BY id", (post_id,)
    ).fetchall()
    comments = db.execute("""
        SELECT c.*, u.name as author_name, u.role as author_role
        FROM comments c JOIN users u ON c.user_id = u.id
        WHERE c.post_id = %s
        ORDER BY c.created_at ASC
    """, (post_id,)).fetchall()
    db.close()
    return render_template("posts/detail.html", post=post, files=files, comments=comments)


@app.route("/posts/<int:post_id>/comment", methods=["POST"])
@login_required
def add_comment(post_id):
    content = request.form.get("content", "").strip()
    if not content:
        flash("댓글 내용을 입력해주세요.", "error")
        return redirect(url_for("view_post", post_id=post_id))
    db = get_db()
    post = db.execute("SELECT user_id FROM posts WHERE id = %s", (post_id,)).fetchone()
    if not post:
        db.close()
        flash("게시글을 찾을 수 없습니다.", "error")
        return redirect(url_for("my_posts"))
    if not current_user.is_admin and post["user_id"] != current_user.id:
        db.close()
        flash("접근 권한이 없습니다.", "error")
        return redirect(url_for("my_posts"))
    db.execute(
        "INSERT INTO comments (post_id, user_id, content) VALUES (%s, %s, %s)",
        (post_id, current_user.id, content),
    )
    db.commit()
    db.close()
    return redirect(url_for("view_post", post_id=post_id))


@app.route("/posts/<int:post_id>/delete", methods=["POST"])
@login_required
def delete_post(post_id):
    db = get_db()
    post = db.execute("SELECT * FROM posts WHERE id = %s", (post_id,)).fetchone()
    if not post:
        db.close()
        flash("게시글을 찾을 수 없습니다.", "error")
        return redirect(url_for("my_posts"))
    if not current_user.is_admin and post["user_id"] != current_user.id:
        db.close()
        flash("삭제 권한이 없습니다.", "error")
        return redirect(url_for("my_posts"))
    pf_rows = db.execute("SELECT file_url FROM post_files WHERE post_id = %s", (post_id,)).fetchall()
    for pf in pf_rows:
        delete_file(pf["file_url"])
    db.execute("DELETE FROM post_files WHERE post_id = %s", (post_id,))
    db.execute("DELETE FROM comments WHERE post_id = %s", (post_id,))
    db.execute("DELETE FROM posts WHERE id = %s", (post_id,))
    db.commit()
    db.close()
    flash("게시글이 삭제되었습니다.", "success")
    return redirect(url_for("my_posts"))


# ── Presigned URL (대용량 파일 직접 업로드) ──
@app.route("/api/presign", methods=["POST"])
@login_required
def presign_upload():
    if Config.STORAGE_TYPE != "s3":
        return jsonify({"error": "S3 스토리지가 설정되지 않았습니다."}), 400
    data = request.get_json()
    filename = data.get("filename", "")
    content_type = data.get("content_type", "application/octet-stream")
    if not filename or not allowed_file(filename):
        return jsonify({"error": "허용되지 않는 파일 형식입니다."}), 400
    result = get_presigned_upload_url(filename, content_type)
    return jsonify(result)


# ── 관리자: 대시보드 ──
@app.route("/admin")
@login_required
def admin_dashboard():
    if not current_user.is_admin:
        return redirect(url_for("my_posts"))
    db = get_db()
    unanswered = db.execute("""
        SELECT COUNT(*) as cnt FROM posts p
        WHERE NOT EXISTS (
            SELECT 1 FROM comments c JOIN users u ON c.user_id = u.id
            WHERE c.post_id = p.id AND u.role = 'admin'
        )
    """).fetchone()["cnt"]
    stats = {
        "total_users": db.execute("SELECT COUNT(*) as cnt FROM users WHERE role = 'student'").fetchone()["cnt"],
        "pending_users": db.execute("SELECT COUNT(*) as cnt FROM users WHERE approved = 0 AND role = 'student'").fetchone()["cnt"],
        "total_posts": db.execute("SELECT COUNT(*) as cnt FROM posts").fetchone()["cnt"],
        "total_comments": db.execute("SELECT COUNT(*) as cnt FROM comments").fetchone()["cnt"],
        "unanswered_posts": unanswered,
    }
    recent_posts = db.execute("""
        SELECT p.*, u.name as author_name,
               (SELECT COUNT(*) FROM comments c2 JOIN users u2 ON c2.user_id = u2.id
                WHERE c2.post_id = p.id AND u2.role = 'admin') as admin_reply_count
        FROM posts p JOIN users u ON p.user_id = u.id
        ORDER BY p.created_at DESC LIMIT 10
    """).fetchall()
    pending_users = db.execute(
        "SELECT * FROM users WHERE approved = 0 AND role = 'student' ORDER BY created_at DESC"
    ).fetchall()
    db.close()
    return render_template("admin/dashboard.html", stats=stats, recent_posts=recent_posts, pending_users=pending_users)


@app.route("/admin/users")
@login_required
def admin_users():
    if not current_user.is_admin:
        return redirect(url_for("my_posts"))
    db = get_db()
    users = db.execute("""
        SELECT u.*,
               (SELECT COUNT(*) FROM posts WHERE user_id = u.id) as post_count,
               (SELECT COUNT(*) FROM comments WHERE user_id = u.id) as feedback_count,
               (SELECT COUNT(*) FROM posts p WHERE p.user_id = u.id
                AND EXISTS (SELECT 1 FROM comments c JOIN users u2 ON c.user_id = u2.id
                            WHERE c.post_id = p.id AND u2.role = 'admin')) as replied_post_count
        FROM users u
        ORDER BY u.created_at DESC
    """).fetchall()
    db.close()
    return render_template("admin/users.html", users=users)


@app.route("/admin/users/<int:user_id>/approve", methods=["POST"])
@login_required
def approve_user(user_id):
    if not current_user.is_admin:
        return redirect(url_for("my_posts"))
    db = get_db()
    db.execute("UPDATE users SET approved = 1 WHERE id = %s", (user_id,))
    db.commit()
    db.close()
    flash("회원이 승인되었습니다.", "success")
    return redirect(url_for("admin_users"))


@app.route("/admin/users/<int:user_id>/reject", methods=["POST"])
@login_required
def reject_user(user_id):
    if not current_user.is_admin:
        return redirect(url_for("my_posts"))
    db = get_db()
    db.execute("DELETE FROM users WHERE id = %s AND approved = 0", (user_id,))
    db.commit()
    db.close()
    flash("회원 가입이 거절되었습니다.", "info")
    return redirect(url_for("admin_users"))


@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@login_required
def delete_user(user_id):
    if not current_user.is_admin:
        return redirect(url_for("my_posts"))
    if user_id == current_user.id:
        flash("자신의 계정은 삭제할 수 없습니다.", "error")
        return redirect(url_for("admin_users"))
    db = get_db()
    pf_rows = db.execute("""
        SELECT pf.file_url FROM post_files pf
        JOIN posts p ON pf.post_id = p.id
        WHERE p.user_id = %s
    """, (user_id,)).fetchall()
    for pf in pf_rows:
        delete_file(pf["file_url"])
    db.execute("DELETE FROM post_files WHERE post_id IN (SELECT id FROM posts WHERE user_id = %s)", (user_id,))
    db.execute("DELETE FROM comments WHERE user_id = %s", (user_id,))
    db.execute("DELETE FROM comments WHERE post_id IN (SELECT id FROM posts WHERE user_id = %s)", (user_id,))
    db.execute("DELETE FROM posts WHERE user_id = %s", (user_id,))
    db.execute("DELETE FROM users WHERE id = %s", (user_id,))
    db.commit()
    db.close()
    flash("회원이 삭제되었습니다.", "success")
    return redirect(url_for("admin_users"))


# ── 관리자: 통계 ──
@app.route("/admin/statistics")
@login_required
def admin_statistics():
    if not current_user.is_admin:
        return redirect(url_for("my_posts"))
    db = get_db()
    year = request.args.get("year", datetime.now().year, type=int)
    month = request.args.get("month", datetime.now().month, type=int)
    month_str = f"{year}-{month:02d}"

    monthly_stats = db.execute("""
        SELECT u.id, u.name, u.username,
               COUNT(DISTINCT p.id) as post_count,
               (SELECT COUNT(*) FROM post_files pf JOIN posts p2 ON pf.post_id = p2.id
                WHERE p2.user_id = u.id AND pf.file_type = 'recording'
                AND to_char(p2.created_at, 'YYYY-MM') = %s) as recording_count,
               (SELECT COUNT(*) FROM post_files pf JOIN posts p2 ON pf.post_id = p2.id
                WHERE p2.user_id = u.id AND pf.file_type = 'document'
                AND to_char(p2.created_at, 'YYYY-MM') = %s) as document_count,
               (SELECT COUNT(*) FROM comments c WHERE c.user_id = u.id
                AND to_char(c.created_at, 'YYYY-MM') = %s) as feedback_count,
               (SELECT COUNT(*) FROM posts p3 WHERE p3.user_id = u.id
                AND to_char(p3.created_at, 'YYYY-MM') = %s
                AND EXISTS (SELECT 1 FROM comments c2 JOIN users u2 ON c2.user_id = u2.id
                            WHERE c2.post_id = p3.id AND u2.role = 'admin')) as replied_count
        FROM users u
        LEFT JOIN posts p ON u.id = p.user_id
            AND to_char(p.created_at, 'YYYY-MM') = %s
        WHERE u.role = 'student' AND u.approved = 1
        GROUP BY u.id, u.name, u.username
        ORDER BY post_count DESC
    """, (month_str, month_str, month_str, month_str, month_str)).fetchall()

    monthly_trend = db.execute("""
        SELECT to_char(created_at, 'YYYY-MM') as month, COUNT(*) as count
        FROM posts
        GROUP BY month
        ORDER BY month DESC
        LIMIT 12
    """).fetchall()

    db.close()
    return render_template(
        "admin/statistics.html",
        monthly_stats=monthly_stats,
        monthly_trend=monthly_trend,
        year=year,
        month=month,
    )


# ── 로컬 파일 서빙 ──
@app.route("/uploads/<path:filename>")
@login_required
def uploaded_file(filename):
    return send_from_directory(Config.UPLOAD_FOLDER, filename)


# ── 초기화 ──
with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
