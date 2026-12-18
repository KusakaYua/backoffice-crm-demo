"""問い合わせ管理（CRM）デモの設定。

秘密の値は環境変数で渡す。ローカルではリポジトリ直下の .env を読む（.gitignore 済み）。
"""
import os
import re
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BASE_DIR.parent


def _load_dotenv(path):
    """KEY=VALUE の行だけを読む小さな読み込み。すでに環境変数にあるものは上書きしない。"""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(REPO_DIR / ".env")


def env_bool(name, default):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY を環境変数（または .env）に入れてください")

ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

# 管理画面（django.contrib.admin）は入れない（仕様 7章）。
# 相談CRMデモにはログインが無い。ログインは法人タスク（tasks、Issue #3）だけで使う
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "consult",
    "tasks",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            # autoescape は既定（オン）のまま。切らない
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "consult.context.demo_links",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"



def database_from_url(url):
    """DATABASE_URL（postgres://ユーザー:パスワード@ホスト:ポート/DB名?sslmode=require）を Django の設定にする（Issue #10）。

    Render・Google Cloud・Azure のどれでも同じ形で渡せるよう、特定の事業者向けの部品は使わない。
    ホストを省いて ?host=/cloudsql/... のように書くと、Unix ソケットで接続する。
    """
    u = urlsplit(url)
    if u.scheme not in ("postgres", "postgresql"):
        raise ImproperlyConfigured("DATABASE_URL は postgres:// か postgresql:// で始めてください")
    query = dict(parse_qsl(u.query))
    host = unquote(u.hostname or "") or query.pop("host", "")
    name = unquote(u.path.lstrip("/"))
    if not name:
        raise ImproperlyConfigured("DATABASE_URL にデータベース名がありません")
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": name,
        "USER": unquote(u.username or ""),
        "PASSWORD": unquote(u.password or ""),
        "HOST": host,
        "PORT": str(u.port or ""),
        "OPTIONS": query,  # sslmode など、残りはそのまま接続の設定に渡す
        "CONN_MAX_AGE": int(os.environ.get("DJANGO_DB_CONN_MAX_AGE", "60") or 0),
        "CONN_HEALTH_CHECKS": True,
    }


# DATABASE_URL があれば Postgres、無ければ SQLite（ファイル1つ。ローカルと、無料枠の見本だけのデモ用）
if os.environ.get("DATABASE_URL", "").strip():
    DATABASES = {"default": database_from_url(os.environ["DATABASE_URL"].strip())}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.environ.get("DJANGO_DB_PATH", str(BASE_DIR / "db.sqlite3")),
        }
    }

# 連打対策の回数はこのキャッシュに数える（プロセスごと。複数プロセスでは共有されない）
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

LANGUAGE_CODE = "ja"
TIME_ZONE = "Asia/Tokyo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
# 画像やCSSのファイルは今は無い（CSSはテンプレートの中）。collectstatic を動かす事業者でも失敗しないよう置き場所だけ決める
STATIC_ROOT = Path(os.environ.get("DJANGO_STATIC_ROOT", str(BASE_DIR / "staticfiles")))
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# 自分の入力は、このブラウザのセッションに結びつける。24時間で消える
SESSION_COOKIE_AGE = 60 * 60 * 24
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

# https で公開するときはオン（既定）。ローカルの http で試すときだけ .env で False にする
SECURE_COOKIES = env_bool("DJANGO_SECURE_COOKIES", not DEBUG)
SESSION_COOKIE_SECURE = SECURE_COOKIES
CSRF_COOKIE_SECURE = SECURE_COOKIES
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if env_bool("DJANGO_BEHIND_HTTPS_PROXY", False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
# HSTS は https で問題なく動くことを確かめてから、短い値で始める（docs/deploy.md）。既定は 0（使わない）
SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "0") or 0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_HSTS_INCLUDE_SUBDOMAINS", False)
SECURE_HSTS_PRELOAD = False
# サブドメインへの適用と preload は、独自ドメインを持つまで使わない（取り消しにくいため）。その警告だけ止める
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]

# デモ用データ（カレンダーと共通）
DEMO_ITEMS_PATH = Path(os.environ.get("DEMO_ITEMS_PATH", str(REPO_DIR / "data" / "items.json")))

# 入力の上限と連打対策（仕様 7章。方法は実装時に決める → README に記録）
CONSULT_NICKNAME_MAX = 30
CONSULT_BODY_MAX = 1000
CONSULT_RATE_PER_SESSION = (5, 10 * 60)   # 1つのブラウザから 10分に5件まで
CONSULT_RATE_GLOBAL = (300, 60 * 60)      # 全体で 1時間に300件まで
CONSULT_KEEP_SECONDS = SESSION_COOKIE_AGE  # 自分の入力を残す時間

# 法人タスク（Issue #3）
LOGIN_URL = "/accounts/login/"
LOGIN_REDIRECT_URL = "/tasks/"
LOGOUT_REDIRECT_URL = "/accounts/login/"
TASKS_LOGIN_FAIL_LIMIT = (5, 10 * 60)  # 同じ名前と接続元から 10分に5回失敗したら止める
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]
# 公開デモ（Issue #7）。オンのとき、ログイン画面に「デモを始める」を出し、各画面にデモの案内を出す
TASKS_DEMO_MODE = env_bool("TASKS_DEMO_MODE", True)
TASKS_DEMO_KEEP_HOURS = 24                  # 見本の会社を残す時間
TASKS_DEMO_RATE_PER_SESSION = (3, 10 * 60)  # 1つのブラウザから 10分に3回まで
TASKS_DEMO_RATE_GLOBAL = (60, 60 * 60)      # 全体で 1時間に60回まで
# 案内に出すリンク（公開先が決まってから入れる。空なら出さない）
PUBLIC_CALENDAR_URL = os.environ.get("PUBLIC_CALENDAR_URL", "")
PUBLIC_CONTACT_URL = os.environ.get("PUBLIC_CONTACT_URL", "")

# 計測（Issue #10）。Google アナリティクス 4 の測定ID（G- で始まる）が入っているときだけ計測タグを出す。
# 形が違う値は使わない（タグに入れる値なので、決まった形以外は捨てる）。測定IDはリポジトリに入れない
def clean_ga_id(value):
    value = (value or "").strip()
    return value if re.fullmatch(r"G-[A-Z0-9]{4,20}", value) else ""


GA_MEASUREMENT_ID = clean_ga_id(os.environ.get("GA_MEASUREMENT_ID"))

# 毎週月曜の通知。本番送信はしない。既定では送らず、送る場合もメールは画面（標準出力）に出すだけ
TASKS_DIGEST_SEND = env_bool("TASKS_DIGEST_SEND", False)
TASKS_DIGEST_FROM = os.environ.get("TASKS_DIGEST_FROM", "noreply@backoffice-crm-demo.invalid")
EMAIL_BACKEND = os.environ.get("DJANGO_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.environ.get("DJANGO_LOG_LEVEL", "WARNING")},
}
