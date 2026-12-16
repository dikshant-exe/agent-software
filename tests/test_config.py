"""Tests for configuration validation (production security)."""

from agentos import config


def test_validate_production_development_returns_empty():
    config.APP_ENV = "development"
    assert config.validate_production() == []


def test_validate_production_default_secret():
    config.APP_ENV = "production"
    config.APP_SECRET = config.DEFAULT_SECRET
    problems = config.validate_production()
    assert any("APP_SECRET" in p for p in problems)


def test_validate_production_debug_true():
    config.APP_ENV = "production"
    config.APP_SECRET = "a-strong-secret-that-is-not-the-default"
    config.APP_DEBUG = True
    problems = config.validate_production()
    assert any("APP_DEBUG" in p for p in problems)


def test_validate_production_insecure_cookie():
    config.APP_ENV = "production"
    config.APP_SECRET = "a-strong-secret-that-is-not-the-default"
    config.APP_DEBUG = False
    config.SESSION_COOKIE_SECURE = False
    problems = config.validate_production()
    assert any("SESSION_COOKIE_SECURE" in p for p in problems)


def test_validate_production_ok():
    config.APP_ENV = "production"
    config.APP_SECRET = "a-strong-secret-that-is-not-the-default"
    config.APP_DEBUG = False
    config.SESSION_COOKIE_SECURE = True
    config.SESSION_COOKIE_HTTPONLY = True
    config.SESSION_COOKIE_SAMESITE = "Lax"
    config.APP_URL = "https://agentos.example.com"
    assert config.validate_production() == []


def test_require_production_config_raises():
    config.APP_ENV = "production"
    config.APP_SECRET = config.DEFAULT_SECRET
    try:
        config.require_production_config()
        assert False, "Expected RuntimeError"
    except RuntimeError as exc:
        assert "APP_SECRET" in str(exc)


def test_require_production_config_ok():
    config.APP_ENV = "production"
    config.APP_SECRET = "a-strong-secret-that-is-not-the-default"
    config.APP_DEBUG = False
    config.SESSION_COOKIE_SECURE = True
    config.SESSION_COOKIE_HTTPONLY = True
    config.SESSION_COOKIE_SAMESITE = "Lax"
    config.APP_URL = "https://agentos.example.com"
    config.require_production_config()  # should not raise
