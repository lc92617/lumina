import pytest
from sqlalchemy import create_engine, text

from app.models import Base

from tools.migrate_lumina_ownership import migrate


@pytest.fixture
def legacy_database():
    database = create_engine("sqlite://")
    with database.begin() as connection:
        connection.execute(text("CREATE TABLE wealth_users (id INTEGER PRIMARY KEY, email VARCHAR, password_hash VARCHAR)"))
        connection.execute(text("CREATE TABLE wealth_stocks (id INTEGER PRIMARY KEY, user_id INTEGER, symbol VARCHAR)"))
        connection.execute(text("""INSERT INTO wealth_users VALUES
            (1, 'lumina-5-5147483649@lumina.invalid', 'lumina-managed'),
            (2, 'legacy@example.test', 'legacy-hash'),
            (3, 'lumina-6-5147483649@lumina.invalid', 'lumina-managed')"""))
        connection.execute(text("INSERT INTO wealth_stocks VALUES (11, 1, '600519.SH'), (12, 2, '000001.SZ'), (13, 3, '300308.SZ')"))
    return database


def test_dry_run_then_copy_only_rows_bound_to_the_configured_tenant(legacy_database):
    database = legacy_database
    assert migrate(database, 5) == ({"investor_preferences": 1, "stocks": 1}, False)
    assert migrate(database, 5, apply=True) == ({"investor_preferences": 1, "stocks": 1}, True)
    assert migrate(database, 5, apply=True)[1] is False
    with database.connect() as connection:
        assert connection.execute(text("SELECT id, owner_key, symbol FROM wealth_lumina_stocks")).all() == [
            (11, "5:5147483649", "600519.SH"),
        ]
        assert connection.execute(text("SELECT count(*) FROM wealth_stocks")).scalar_one() == 3

def test_migration_preserves_new_records_if_target_already_contains_data(legacy_database):
    Base.metadata.create_all(legacy_database)
    with legacy_database.begin() as connection:
        connection.execute(text("""INSERT INTO wealth_lumina_stocks (id, owner_key, symbol)
            VALUES (11, '5:99', '600000.SH')"""))
    with pytest.raises(RuntimeError, match="目标表已有数据"):
        migrate(legacy_database, 5, apply=True)
    with legacy_database.connect() as connection:
        assert connection.execute(text("SELECT owner_key, symbol FROM wealth_lumina_stocks")).all() == [
            ("5:99", "600000.SH"),
        ]
        assert connection.execute(text("SELECT count(*) FROM wealth_system_configs")).scalar_one() == 0
