"""Copy already bound Wealth Pilot data to the direct Lumina owner schema."""

import argparse
import re

from sqlalchemy import MetaData, Table, func, inspect, select

from app.config import WEALTH_PILOT_TENANT_ID
from app.models import (
    Base, ChatMessage, Diagnosis, Feedback, InvestorPreferences, Stock, SystemConfig,
    TABLE_PREFIX, Transaction, UsageEvent, engine,
)

MANAGED_ACCOUNT = re.compile(r"lumina-(0|[1-9][0-9]{0,18})-([1-9][0-9]{0,18})@lumina\.invalid")
TABLES = {
    "stocks": Stock.__table__,
    "diagnoses": Diagnosis.__table__,
    "chat_messages": ChatMessage.__table__,
    "feedbacks": Feedback.__table__,
    "transactions": Transaction.__table__,
    "usage_events": UsageEvent.__table__,
}


def migrate(database, tenant_id: int, apply: bool = False):
    if tenant_id < 0:
        raise ValueError("请设置 WEALTH_PILOT_TENANT_ID")
    sources = MetaData()
    with database.begin() as connection:
        if not inspect(connection).has_table(TABLE_PREFIX + "users"):
            return {}, False
        accounts = Table(TABLE_PREFIX + "users", sources, autoload_with=connection)
        owners = {}
        for row in connection.execute(select(accounts).where(accounts.c.password_hash == "lumina-managed")).mappings():
            match = MANAGED_ACCOUNT.fullmatch(row["email"])
            if match and int(match[1]) == tenant_id and int(match[2]) <= 2**63 - 1:
                owners[row["id"]] = (f"{match[1]}:{match[2]}", row)
        if not owners:
            return {}, False

        originals = {
            name: Table(TABLE_PREFIX + name, sources, autoload_with=connection)
            for name in TABLES if inspect(connection).has_table(TABLE_PREFIX + name)
        }
        owner_ids = tuple(owners)
        counts = {"investor_preferences": len(owners)}
        for name, source in originals.items():
            counts[name] = connection.scalar(select(func.count()).select_from(source).where(source.c.user_id.in_(owner_ids)))

        if not apply:
            return counts, False
        Base.metadata.create_all(connection)
        marker = f"lumina_ownership_v1_tenant_{tenant_id}"
        configs = SystemConfig.__table__
        if connection.scalar(select(configs.c.id).where(configs.c.key == marker)):
            return counts, False
        connection.execute(configs.insert().values(key=marker, value="copied"))
        for target in (InvestorPreferences.__table__, *TABLES.values()):
            if connection.scalar(select(target).limit(1)) is not None:
                raise RuntimeError("目标表已有数据。请在新版本处理业务请求前迁移，或先人工核对目标数据。")

        prefs = InvestorPreferences.__table__
        for owner, row in owners.values():
            values = {column.name: row[column.name] for column in prefs.columns if column.name in row}
            connection.execute(prefs.insert().values(**values, owner_key=owner))
        for name, source in originals.items():
            target = TABLES[name]
            for row in connection.execute(select(source).where(source.c.user_id.in_(owner_ids))).mappings():
                values = {column.name: row[column.name] for column in target.columns if column.name in row}
                connection.execute(target.insert().values(**values, owner_key=owners[row["user_id"]][0]))
        return counts, True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="复制数据，执行时需停止 Wealth Pilot 写入")
    args = parser.parse_args()
    counts, copied = migrate(engine, WEALTH_PILOT_TENANT_ID, args.apply)
    print("迁移完成" if copied else "未写入数据", counts)


if __name__ == "__main__":
    main()
