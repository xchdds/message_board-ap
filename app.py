
import os
import sys
import time
import sqlite3
import secrets
import platform
from datetime import datetime
from flask import (
    Flask, g, redirect, render_template_string,
    request, url_for, session, flash, jsonify
)

# ==========================================
# 1. 基础配置
# ==========================================

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(APP_DIR, "data"))
DB_PATH = os.path.join(DATA_DIR, "guestbook.db")

START_TIME = time.time()

app = Flask(__name__)
app.secret_key = (
    os.environ.get("SECRET_KEY") or secrets.token_hex(32)
)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=(
        os.environ.get("COOKIE_SECURE", "0") == "1"
    ),
    MAX_CONTENT_LENGTH=1024 * 1024
)

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")


# ==========================================
# 2. 数据库
# ==========================================

def get_db():
    if "db" not in g:
        os.makedirs(DATA_DIR, exist_ok=True)

        g.db = sqlite3.connect(DB_PATH, timeout=20)
        g.db.row_factory = sqlite3.Row

        g.db.execute("PRAGMA journal_mode=WAL")
        g.db.execute("PRAGMA busy_timeout=20000")

        g.db.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                body TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        g.db.execute("""
            CREATE TABLE IF NOT EXISTS stats (
                key TEXT PRIMARY KEY,
                value INTEGER NOT NULL DEFAULT 0
            )
        """)

        g.db.execute("""
            CREATE TABLE IF NOT EXISTS daily_visits (
                day TEXT PRIMARY KEY,
                value INTEGER NOT NULL DEFAULT 0
            )
        """)

        columns = [
            row["name"]
            for row in g.db.execute(
                "PRAGMA table_info(messages)"
            ).fetchall()
        ]

        if "likes" not in columns:
            g.db.execute("""
                ALTER TABLE messages
                ADD COLUMN likes INTEGER NOT NULL DEFAULT 0
            """)

        g.db.commit()

        count = g.db.execute(
            "SELECT COUNT(*) FROM messages"
        ).fetchone()[0]

        if count == 0:
            g.db.execute("""
                INSERT INTO messages (name, body, created_at)
                VALUES (?, ?, ?)
            """, (
                "Belmo 管理员",
                "欢迎来到 Belmo 演示小站！欢迎留下你的第一条留言。",
                datetime.now().strftime("%Y-%m-%d %H:%M")
            ))
            g.db.commit()

    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# ==========================================
# 3. 安全功能
# ==========================================

def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = csrf_token


def check_csrf():
    token = request.form.get("csrf_token", "")
    saved = session.get("csrf_token", "")

    return bool(
        saved and token and
        secrets.compare_digest(token, saved)
    )


def is_admin():
    return bool(session.get("is_admin"))


def admin_required():
    if not is_admin():
        flash("请先登录管理员账号")
        return False
    return True


# ==========================================
# 4. 服务器信息
# ==========================================

def mem_usage_mb():
    try:
        with open("/proc/self/status", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return round(
                        int(line.split()[1]) / 1024, 1
                    )
    except OSError:
        pass

    return None


def format_uptime():
    seconds = int(time.time() - START_TIME)

    days = seconds // 86400
    hours = (seconds % 86400) // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60

    if days:
        return f"{days}天 {hours}小时"
    if hours:
        return f"{hours}小时 {minutes}分钟"

    return f"{minutes}分钟 {secs}秒"


def server_info():
    return {
        "python": sys.version.split()[0],
        "system": platform.system(),
        "release": platform.release(),
        "architecture": platform.machine(),
        "processor": platform.processor() or "未知",
        "cpu": os.cpu_count() or 1,
        "memory": mem_usage_mb(),
        "uptime": format_uptime(),
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }


# ==========================================
# 5. HTML 页面
# ==========================================

PAGE = r"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#090d1a">

<title>Belmo · 云端演示小站</title>

<style>
:root {
    --bg: #090d1a;
    --panel: rgba(22,30,53,.82);
    --border: rgba(148,163,184,.14);
    --purple: #a78bfa;
    --blue: #60a5fa;
    --text: #edf0ff;
    --muted: #8995b2;
}

* { box-sizing: border-box; }

body {
    margin: 0;
    min-height: 100vh;
    color: var(--text);
    background:
        radial-gradient(ellipse at 10% 0%, #30205a 0, transparent 38%),
        radial-gradient(ellipse at 90% 30%, #102c50 0, transparent 35%),
        var(--bg);
    font-family: -apple-system, BlinkMacSystemFont,
    "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
}

a { color: inherit; text-decoration: none; }

.wrap {
    width: min(960px, 100%);
    margin: auto;
    padding: 25px 18px 50px;
}

.topbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 30px;
}

.logo {
    font-size: 22px;
    font-weight: 900;
    letter-spacing: 1px;
}

.logo span { color: var(--purple); }

.admin-link {
    font-size: 13px;
    color: var(--muted);
    padding: 9px 15px;
    border: 1px solid var(--border);
    border-radius: 20px;
}

.hero {
    text-align: center;
    padding: 35px 10px 38px;
}

.hero-tag {
    display: inline-block;
    color: #c4b5fd;
    background: rgba(139,92,246,.13);
    border: 1px solid rgba(167,139,250,.25);
    border-radius: 30px;
    padding: 7px 14px;
    font-size: 12px;
    margin-bottom: 18px;
}

.hero h1 {
    font-size: clamp(30px, 7vw, 49px);
    margin: 0 0 14px;
    font-weight: 900;
    background: linear-gradient(100deg,#fff,#c4b5fd,#60a5fa);
    -webkit-background-clip: text;
    background-clip: text;
    color: transparent;
}

.hero p {
    color: var(--muted);
    font-size: 14px;
    line-height: 1.9;
    margin: 0;
}

.stats {
    display: grid;
    grid-template-columns: repeat(4,1fr);
    gap: 13px;
    margin-bottom: 25px;
}

.card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 17px;
    padding: 19px 13px;
    backdrop-filter: blur(15px);
    box-shadow: 0 10px 35px rgba(0,0,0,.12);
}

.stat-icon {
    font-size: 21px;
    margin-bottom: 12px;
}

.stat-number {
    font-size: 27px;
    font-weight: 850;
    color: white;
    overflow-wrap: anywhere;
}

.stat-label {
    font-size: 12px;
    color: var(--muted);
    margin-top: 7px;
}

.section { margin-top: 27px; }

.section-title {
    font-size: 19px;
    font-weight: 800;
    margin: 0 0 16px;
}

.panel {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 17px;
    padding: 20px;
    margin-bottom: 20px;
    backdrop-filter: blur(15px);
}

input, textarea {
    width: 100%;
    border: 1px solid #303c59;
    background: rgba(5,10,24,.7);
    color: white;
    border-radius: 10px;
    padding: 13px 14px;
    margin-bottom: 12px;
    font-size: 14px;
    outline: none;
    font-family: inherit;
}

input:focus, textarea:focus {
    border-color: var(--purple);
    box-shadow: 0 0 0 3px rgba(167,139,250,.1);
}

textarea { resize: vertical; }

button {
    border: 0;
    cursor: pointer;
    font-size: 14px;
    font-weight: 700;
    border-radius: 10px;
    padding: 12px 20px;
    color: white;
    background: linear-gradient(110deg,#7c3aed,#6366f1);
}

button:hover { filter: brightness(1.15); }

.search-row {
    display: flex;
    gap: 10px;
    align-items: center;
}

.search-row input {
    margin: 0;
    flex: 1;
    min-width: 0;
}

.search-row button { padding: 12px 17px; }

.message {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 15px;
    padding: 18px;
    margin-bottom: 12px;
    overflow-wrap: anywhere;
}

.message-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 13px;
}

.user {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
}

.avatar {
    width: 38px;
    height: 38px;
    display: grid;
    place-items: center;
    flex-shrink: 0;
    border-radius: 12px;
    color: white;
    background: linear-gradient(135deg,#7c3aed,#2563eb);
    font-weight: 900;
}

.username { font-weight: 750; font-size: 14px; }

.time {
    font-size: 11px;
    color: var(--muted);
    margin-top: 4px;
}

.body-text {
    font-size: 14px;
    line-height: 1.9;
    white-space: pre-wrap;
    color: #dce4f7;
}

.message-actions {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-top: 14px;
}

.small-btn {
    font-size: 12px;
    padding: 7px 12px;
    border-radius: 8px;
    background: rgba(139,92,246,.14);
    color: #c4b5fd;
    border: 1px solid rgba(167,139,250,.2);
}

.delete-btn {
    background: rgba(248,113,113,.12);
    color: #fca5a5;
    border-color: rgba(248,113,113,.2);
}

.admin-badge {
    font-size: 10px;
    color: #86efac;
    border: 1px solid rgba(134,239,172,.25);
    padding: 3px 7px;
    border-radius: 10px;
    margin-left: 5px;
}

.pagination {
    display: flex;
    justify-content: center;
    align-items: center;
    gap: 15px;
    margin: 25px 0;
    color: var(--muted);
    font-size: 13px;
}

.pagination a {
    padding: 9px 14px;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 9px;
}

.info-grid {
    display: grid;
    grid-template-columns: repeat(2,1fr);
    gap: 12px;
}

.info-item {
    background: rgba(5,10,24,.4);
    border-radius: 10px;
    padding: 13px;
    min-width: 0;
}

.info-item small {
    display: block;
    color: var(--muted);
    margin-bottom: 6px;
}

.info-item b {
    font-size: 14px;
    overflow-wrap: anywhere;
}

.notice {
    background: rgba(139,92,246,.12);
    border: 1px solid rgba(167,139,250,.2);
    border-radius: 10px;
    padding: 12px;
    margin-bottom: 16px;
    font-size: 13px;
    color: #ddd6fe;
}

.empty {
    text-align: center;
    padding: 35px 10px;
    color: var(--muted);
}

.flash {
    padding: 12px 15px;
    border-radius: 10px;
    background: rgba(96,165,250,.13);
    border: 1px solid rgba(96,165,250,.2);
    color: #bfdbfe;
    font-size: 13px;
    margin-bottom: 15px;
}

.footer {
    text-align: center;
    color: #66728e;
    font-size: 12px;
    line-height: 2;
    padding-top: 35px;
}

.footer a { color: #a78bfa; }

@media(max-width:650px) {
    .stats { grid-template-columns: repeat(2,1fr); }
    .wrap { padding: 18px 13px 35px; }
    .hero { padding: 20px 5px 27px; }
    .card { padding: 16px 12px; }
    .stat-number { font-size: 24px; }
    .panel { padding: 15px; }
    .message { padding: 15px; }
}

@media(prefers-reduced-motion:no-preference) {
    .card,.message,.panel {
        animation: appear .4s ease both;
    }
    @keyframes appear {
        from { opacity: 0; transform: translateY(8px); }
        to { opacity: 1; transform: translateY(0); }
    }
}
</style>
</head>

<body>
<div class="wrap">

<header class="topbar">
    <div class="logo">🚀 BELMO<span>.</span></div>
    <a class="admin-link" href="{{ url_for('admin_login') }}">
        {% if admin %}管理后台{% else %}管理员入口 ↗{% endif %}
    </a>
</header>

<section class="hero">
    <div class="hero-tag">✦ FLASK POWERED · LIVE DEMO</div>
    <h1>欢迎来到 Belmo</h1>
    <p>
        一个运行在云端的个人演示小站<br>
        留下你的想法，看看服务器如何实时工作。
    </p>
</section>

<div class="stats">
    <div class="card">
        <div class="stat-icon">👁️</div>
        <div class="stat-number">{{ visits }}</div>
        <div class="stat-label">累计访问次数</div>
    </div>

    <div class="card">
        <div class="stat-icon">📅</div>
        <div class="stat-number">{{ today_visits }}</div>
        <div class="stat-label">今日访问次数</div>
    </div>

    <div class="card">
        <div class="stat-icon">💬</div>
        <div class="stat-number">{{ total_messages }}</div>
        <div class="stat-label">留言总数</div>
    </div>

    <div class="card">
        <div class="stat-icon">💜</div>
        <div class="stat-number">{{ total_likes }}</div>
        <div class="stat-label">累计点赞</div>
    </div>
</div>

{% with notices = get_flashed_messages() %}
{% for notice in notices %}
<div class="flash">{{ notice }}</div>
{% endfor %}
{% endwith %}

<section class="section">
    <h2 class="section-title">✍️ 留下你的留言</h2>

    <div class="panel">
        <form method="post" action="{{ url_for('add') }}">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">

            <input
                name="name"
                maxlength="20"
                placeholder="请输入你的名字"
                required
            >

            <textarea
                name="body"
                rows="4"
                maxlength="200"
                placeholder="分享你的想法吧……"
                required
            ></textarea>

            <button type="submit">🚀 发布留言</button>
        </form>
    </div>
</section>

<section class="section">
    <h2 class="section-title">💬 留言广场</h2>

    <div class="panel">
        <form method="get" action="{{ url_for('index') }}">
            <div class="search-row">
                <input
                    name="q"
                    value="{{ q }}"
                    placeholder="搜索名字或留言内容..."
                >
                <button type="submit">搜索</button>
            </div>
        </form>

        <div style="display:flex;gap:10px;margin-top:15px;flex-wrap:wrap">
            <a class="small-btn" href="{{ url_for('index', sort='new', q=q) }}">最新发布</a>
            <a class="small-btn" href="{{ url_for('index', sort='old', q=q) }}">最早发布</a>
            <a class="small-btn" href="{{ url_for('index', sort='likes', q=q) }}">最多点赞</a>
        </div>
    </div>

    {% if messages %}
        {% for m in messages %}
        <div class="message">

            <div class="message-head">
                <div class="user">
                    <div class="avatar">{{ m.name[:1] }}</div>
                    <div>
                        <div class="username">
                            {{ m.name }}
                            {% if m.name == 'Belmo 管理员' %}
                            <span class="admin-badge">站长</span>
                            {% endif %}
                        </div>
                        <div class="time">{{ m.created_at }}</div>
                    </div>
                </div>
            </div>

            <div class="body-text">{{ m.body }}</div>

            <div class="message-actions">

                <form method="post" action="{{ url_for('like', mid=m.id) }}">
                    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                    <button class="small-btn" type="submit">
                        💜 {{ m.likes }}
                        {% if m.id|string in liked_ids %}已点赞{% else %}点赞{% endif %}
                    </button>
                </form>

                {% if admin %}
                <form method="post" action="{{ url_for('delete', mid=m.id) }}"
                      onsubmit="return confirm('确定删除这条留言吗？')">
                    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                    <button class="small-btn delete-btn" type="submit">🗑 删除</button>
                </form>
                {% endif %}

            </div>
        </div>
        {% endfor %}

        <div class="pagination">
            {% if page > 1 %}
            <a href="{{ url_for('index', page=page-1, q=q, sort=sort) }}">← 上一页</a>
            {% endif %}

            <span>第 {{ page }} / {{ pages }} 页</span>

            {% if page < pages %}
            <a href="{{ url_for('index', page=page+1, q=q, sort=sort) }}">下一页 →</a>
            {% endif %}
        </div>

    {% else %}
        <div class="panel empty">
            🔍 暂时没有找到相关留言
        </div>
    {% endif %}
</section>

<section class="section">
    <h2 class="section-title">🖥️ 服务器运行信息</h2>

    <div class="panel">
        <div class="info-grid">

            <div class="info-item">
                <small>运行状态</small>
                <b style="color:#86efac">● 正常运行</b>
            </div>

            <div class="info-item">
                <small>进程内存占用</small>
                <b>{{ info.memory if info.memory is not none else '未知' }} MB</b>
            </div>

            <div class="info-item">
                <small>Python 版本</small>
                <b>{{ info.python }}</b>
            </div>

            <div class="info-item">
                <small>操作系统</small>
                <b>{{ info.system }}</b>
            </div>

            <div class="info-item">
                <small>系统架构</small>
                <b>{{ info.architecture }}</b>
            </div>

            <div class="info-item">
                <small>CPU 逻辑核心数</small>
                <b>{{ info.cpu }}</b>
            </div>

            <div class="info-item">
                <small>程序运行时间</small>
                <b>{{ info.uptime }}</b>
            </div>

            <div class="info-item">
                <small>服务器时间</small>
                <b>{{ info.time }}</b>
            </div>

        </div>
    </div>
</section>

<div class="footer">
    🚀 BELMO CLOUD DEMO<br>
    Powered by Python Flask & SQLite<br>
    <a href="{{ url_for('health') }}">Health Check</a>
    · <a href="{{ url_for('server_api') }}">Server API</a>
</div>

</div>
</body>
</html>
"""


# ==========================================
# 6. 首页与访问统计
# ==========================================

@app.route("/")
def index():
    db = get_db()

    today = datetime.now().strftime("%Y-%m-%d")

    db.execute("""
        INSERT INTO stats (key, value)
        VALUES ('visits', 1)
        ON CONFLICT(key)
        DO UPDATE SET value = value + 1
    """)

    db.execute("""
        INSERT INTO daily_visits (day, value)
        VALUES (?, 1)
        ON CONFLICT(day)
        DO UPDATE SET value = value + 1
    """, (today,))

    db.commit()

    visits = db.execute(
        "SELECT value FROM stats WHERE key='visits'"
    ).fetchone()["value"]

    today_row = db.execute(
        "SELECT value FROM daily_visits WHERE day=?",
        (today,)
    ).fetchone()

    today_visits = today_row["value"] if today_row else 0

    total_messages = db.execute(
        "SELECT COUNT(*) FROM messages"
    ).fetchone()[0]

    total_likes = db.execute(
        "SELECT COALESCE(SUM(likes),0) FROM messages"
    ).fetchone()[0]

    q = request.args.get("q", "").strip()[:100]
    sort = request.args.get("sort", "new")

    order = {
        "new": "id DESC",
        "old": "id ASC",
        "likes": "likes DESC, id DESC"
    }.get(sort, "id DESC")

    page = request.args.get("page", 1, type=int)
    page = max(1, page or 1)

    per_page = 10

    if q:
        where = "WHERE name LIKE ? OR body LIKE ?"
        params = (f"%{q}%", f"%{q}%")

        count = db.execute(
            f"SELECT COUNT(*) FROM messages {where}",
            params
        ).fetchone()[0]

        messages = db.execute(
            f"""
            SELECT * FROM messages {where}
            ORDER BY {order}
            LIMIT ? OFFSET ?
            """,
            (*params, per_page, (page - 1) * per_page)
        ).fetchall()
    else:
        count = total_messages

        messages = db.execute(
            f"""
            SELECT * FROM messages
            ORDER BY {order}
            LIMIT ? OFFSET ?
            """,
            (per_page, (page - 1) * per_page)
        ).fetchall()

    pages = max(1, (count + per_page - 1) // per_page)
    page = min(page, pages)

    if page != max(1, request.args.get("page", 1, type=int) or 1):
        return redirect(url_for(
            "index", page=page, q=q, sort=sort
        ))

    return render_template_string(
        PAGE,
        visits=visits,
        today_visits=today_visits,
        total_messages=total_messages,
        total_likes=total_likes,
        messages=messages,
        page=page,
        pages=pages,
        q=q,
        sort=sort,
        admin=is_admin(),
        liked_ids=session.get("liked_ids", []),
        info=server_info()
    )


# ==========================================
# 7. 发布留言
# ==========================================

@app.route("/add", methods=["POST"])
def add():
    if not check_csrf():
        return "请求验证失败，请刷新页面重试", 400

    name = (request.form.get("name") or "匿名").strip()[:20]
    body = (request.form.get("body") or "").strip()[:200]

    if not body:
        flash("留言内容不能为空")
        return redirect(url_for("index"))

    if not name:
        name = "匿名"

    db = get_db()

    db.execute("""
        INSERT INTO messages (name, body, created_at)
        VALUES (?, ?, ?)
    """, (
        name,
        body,
        datetime.now().strftime("%Y-%m-%d %H:%M")
    ))

    db.commit()

    flash("🎉 留言发布成功！")

    return redirect(url_for("index"))


# ==========================================
# 8. 点赞功能
# ==========================================

@app.route("/like/<int:mid>", methods=["POST"])
def like(mid):
    if not check_csrf():
        return "请求验证失败", 400

    liked_ids = session.get("liked_ids", [])

    if mid in liked_ids:
        flash("你已经给这条留言点过赞了")
        return redirect(url_for("index"))

    db = get_db()

    cursor = db.execute(
        "UPDATE messages SET likes = likes + 1 WHERE id=?",
        (mid,)
    )

    if cursor.rowcount:
        db.commit()
        liked_ids.append(mid)
        session["liked_ids"] = liked_ids[-500:]
        flash("💜 点赞成功！")
    else:
        flash("留言不存在")

    return redirect(url_for("index"))


# ==========================================
# 9. 管理员登录
# ==========================================

@app.route("/admin", methods=["GET", "POST"])
def admin_login():
    if is_admin():
        return redirect(url_for("index"))

    if request.method == "POST":
        if not check_csrf():
            return "请求验证失败", 400

        password = request.form.get("password", "")

        if not ADMIN_PASSWORD:
            flash("请先在平台设置 ADMIN_PASSWORD 环境变量")
        elif secrets.compare_digest(password, ADMIN_PASSWORD):
            session.clear()
            session["is_admin"] = True
            session["csrf_token"] = secrets.token_hex(32)
            return redirect(url_for("index"))
        else:
            flash("管理员密码错误")

    return render_template_string("""
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta name="theme-color" content="#090d1a">
    <title>Belmo 管理员登录</title>
    <style>
    * {box-sizing:border-box}
    body {
        margin:0;min-height:100vh;display:grid;place-items:center;
        padding:20px;background:#090d1a;color:#edf0ff;
        font-family:Arial,"Microsoft YaHei",sans-serif;
    }
    .box {
        width:min(390px,100%);padding:30px;
        border-radius:20px;background:#17213a;
        border:1px solid #334155;
    }
    h2{text-align:center;margin-top:0}
    p{text-align:center;color:#94a3b8;font-size:13px}
    input {
        width:100%;padding:14px;margin:15px 0;
        background:#0f172a;border:1px solid #334155;
        color:white;border-radius:10px;font-size:15px;
    }
    button {
        width:100%;padding:13px;border:0;border-radius:10px;
        background:#8b5cf6;color:white;font-size:15px;
        font-weight:bold;
    }
    .notice {
        color:#fca5a5;font-size:13px;text-align:center;
        margin-bottom:12px;
    }
    a {display:block;text-align:center;margin-top:20px;
       color:#a78bfa;text-decoration:none}
    </style>
    </head>
    <body>
    <div class="box">
        <h2>🔐 管理员登录</h2>
        <p>Belmo 网站管理中心</p>
        {% with notices = get_flashed_messages() %}
        {% for n in notices %}
        <div class="notice">{{ n }}</div>
        {% endfor %}
        {% endwith %}
        <form method="post">
            <input type="hidden" name="csrf_token"
                   value="{{ csrf_token() }}">
            <input type="password" name="password"
                   placeholder="请输入管理员密码" required>
            <button type="submit">登录管理后台</button>
        </form>
        <a href="{{ url_for('index') }}">← 返回首页</a>
    </div>
    </body>
    </html>
    """)


# ==========================================
# 10. 管理员删除留言
# ==========================================

@app.route("/delete/<int:mid>", methods=["POST"])
def delete(mid):
    if not check_csrf():
        return "请求验证失败", 400

    if not admin_required():
        return redirect(url_for("admin_login"))

    db = get_db()

    db.execute(
        "DELETE FROM messages WHERE id=?",
        (mid,)
    )

    db.commit()

    flash("留言已删除")

    return redirect(url_for("index"))


# ==========================================
# 11. 管理员退出
# ==========================================

@app.route("/logout", methods=["POST"])
def logout():
    if not check_csrf():
        return "请求验证失败", 400

    session.clear()
    flash("已退出管理员账号")

    return redirect(url_for("index"))


# ==========================================
# 12. 服务器信息 API
# ==========================================

@app.route("/api/server")
def server_api():
    return jsonify({
        "status": "online",
        "server": server_info()
    })


# ==========================================
# 13. 健康检查
# ==========================================

@app.route("/health")
def health():
    try:
        db = get_db()
        db.execute("SELECT 1").fetchone()
        return jsonify({
            "status": "ok",
            "time": datetime.now().isoformat()
        }), 200
    except Exception:
        app.logger.exception("Health check failed")
        return jsonify({"status": "error"}), 500


# ==========================================
# 14. 404 页面
# ==========================================

@app.errorhandler(404)
def not_found(error):
    return render_template_string("""
    <!DOCTYPE html>
    <html lang="zh-CN">
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>页面不存在</title>
    <body style="background:#090d1a;color:white;text-align:center;
    font-family:Arial;padding:100px 15px">
    <h1 style="font-size:65px;color:#a78bfa">404</h1>
    <h2>页面不存在</h2>
    <p style="color:#94a3b8">你访问的页面可能已经离开了。</p>
    <a href="/" style="color:#a78bfa">返回首页</a>
    </body>
    </html>
    """), 404


# ==========================================
# 15. 启动服务
# ==========================================

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
