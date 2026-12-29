import pytest

from askbase.config import Settings


def test_app_role_url_comes_from_the_admin_url():
    settings = Settings(
        database_url="",
        database_admin_url="postgresql://admin:secret@db.example:5433/main?sslmode=require",
        app_db_password="p@ss/word",
    )
    assert settings.database_url == (
        "postgresql://askbase_app:p%40ss%2Fword@db.example:5433/main?sslmode=require"
    )


@pytest.mark.parametrize("weak", ["jwt_secret", "demo_owner_password", "app_db_password"])
def test_production_refuses_published_defaults(weak):
    good = {
        "jwt_secret": "x" * 40,
        "demo_owner_password": "private",
        "app_db_password": "private",
    }
    Settings(environment="production", **good).check_production()
    default = Settings.model_fields[weak].default
    with pytest.raises(RuntimeError, match=weak.upper()):
        Settings(environment="production", **{**good, weak: default}).check_production()
