import os


def _get_database_url():
    url = os.environ.get("DATABASE_URL") or "sqlite:///db.sqlite3"
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")

    SQLALCHEMY_DATABASE_URI = _get_database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    WTF_CSRF_ENABLED = True
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    MAX_RECEIPT_SIZE = 5 * 1024 * 1024

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    RATELIMIT_STORAGE_URI = "memory://"

    BANK_NAME = os.environ.get("BANK_NAME", "VITALYX Global Bank")
    BANK_ACCOUNT_HOLDER = os.environ.get("BANK_ACCOUNT_HOLDER", "Vitalyx E-Commerce LLC")
    BANK_CARD_NUMBER = os.environ.get("BANK_CARD_NUMBER", "6037 9975 1234 5678")

    @classmethod
    def init_app(cls, app):
        pass


class DevConfig(Config):
    DEBUG = True


class ProdConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True

    @classmethod
    def init_app(cls, app):
        secret = os.environ.get("SECRET_KEY")
        if not secret or secret == "dev-secret-key-change-me":
            raise RuntimeError("SECRET_KEY environment variable must be set in production.")


config_options = {
    "development": DevConfig,
    "production": ProdConfig,
}