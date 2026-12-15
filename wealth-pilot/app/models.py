"""数据库模型"""
import logging
from datetime import datetime
from sqlalchemy import create_engine, Column, String, Float, Integer, DateTime, Text, Boolean, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import DATABASE_URL

logger = logging.getLogger("stockpit.models")

# 同步引擎（MySQL；异步驱动前缀已在 config.py 归一化）
engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine)

# 本项目表名统一前缀，避免与其他项目共用数据库时表名冲突。
# 历史表（无前缀）保留不动，新表由 create_all 自动创建。
TABLE_PREFIX = "wealth_"
LUMINA_TABLE_PREFIX = TABLE_PREFIX + "lumina_"


class Base(DeclarativeBase):
    pass


class InvestorPreferences(Base):
    """持仓业务所需的投资设置，使用 Lumina 身份作为主键。"""

    __tablename__ = LUMINA_TABLE_PREFIX + "investor_preferences"

    owner_key = Column(String(40), primary_key=True)
    risk_preference = Column(String(20), default="稳健")
    invest_style = Column(String(20), default="波段")
    cash_balance = Column(Float, default=100000.0)
    profile_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


def get_or_create_preferences(db, owner_key: str) -> InvestorPreferences:
    preferences = db.get(InvestorPreferences, owner_key)
    if preferences is not None:
        return preferences
    try:
        with db.begin_nested():
            preferences = InvestorPreferences(owner_key=owner_key)
            db.add(preferences)
            db.flush()
    except IntegrityError:
        # INSERT 竞争时用锁定读获取已创建的记录，兼容 MySQL 可重复读。
        preferences = db.get(InvestorPreferences, owner_key, with_for_update=True)
        if preferences is None:
            raise
    return preferences


class UsageEvent(Base):
    __tablename__ = LUMINA_TABLE_PREFIX + "usage_events"

    id = Column(Integer, primary_key=True)
    occurred_at = Column(DateTime, nullable=False, index=True)
    owner_key = Column(String(40), index=True)
    account = Column(String(120), index=True)
    session_id = Column(String(32), index=True)
    action = Column(String(40), nullable=False)
    symbol = Column(String(20))
    stock_name = Column(String(70))
    section = Column(String(40))
    visit_id = Column(String(36))
    result = Column(String(16))
    duration_ms = Column(Integer)
    ip = Column(String(45))
    device = Column(String(60))


class Stock(Base):
    __tablename__ = LUMINA_TABLE_PREFIX + "stocks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_key = Column(String(40), nullable=False, index=True)
    symbol = Column(String(20), nullable=False)           # 股票代码，如 600519.SS
    name = Column(String(60), default="")                  # 股票名称
    cost_price = Column(Float, default=0.0)
    quantity = Column(Integer, default=0)
    tags = Column(String(200), default="")                 # 逗号分隔标签
    industry = Column(String(60), default="")              # 申万行业
    buy_date = Column(DateTime, nullable=True)             # 买入日期
    
    # 影子账户 (Shadow Account) 扩展
    shadow_symbol = Column(String(20), nullable=True)      # 建议换入的影子标的 (若为空则代表持仓不变)
    shadow_cost_price = Column(Float, nullable=True)       # 影子账户模拟成本价
    shadow_plan_type = Column(String(20), nullable=True)   # 计划类型: rebalance (调仓) / grid (降本)
    shadow_detail = Column(Text, nullable=True)            # 具体的策略执行参数 (JSON字符串)
    shadow_active = Column(Boolean, default=False)         # 是否已开启影子计划
    
    created_at = Column(DateTime, default=datetime.utcnow)



class Diagnosis(Base):
    __tablename__ = LUMINA_TABLE_PREFIX + "diagnoses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_key = Column(String(40), nullable=False, index=True)
    symbol = Column(String(20), nullable=False)
    # 技术面
    tech_score = Column(Float, default=0.0)
    trend_score = Column(Float, default=0.0)
    position_score = Column(Float, default=0.0)
    momentum_score = Column(Float, default=0.0)
    tech_label = Column(String(30), default="")
    # 基本面
    fund_score = Column(Float, default=0.0)
    industry_score = Column(Float, default=0.0)
    valuation_score = Column(Float, default=0.0)
    growth_score = Column(Float, default=0.0)
    fund_label = Column(String(30), default="")
    # 消息面
    risk_score = Column(Float, default=0.0)
    finance_risk_score = Column(Float, default=0.0)
    sentiment_score = Column(Float, default=0.0)
    risk_label = Column(String(30), default="")
    # 综合
    total_score = Column(Float, default=0.0)
    suggestion = Column(String(200), default="")
    detail_json = Column(Text, default="{}")  # 详细诊断 JSON
    created_at = Column(DateTime, default=datetime.utcnow)



class ChatMessage(Base):
    __tablename__ = LUMINA_TABLE_PREFIX + "chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_key = Column(String(40), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # user / assistant / system
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)



class Feedback(Base):
    __tablename__ = LUMINA_TABLE_PREFIX + "feedbacks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_key = Column(String(40), nullable=False, index=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)



class Transaction(Base):
    __tablename__ = LUMINA_TABLE_PREFIX + "transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_key = Column(String(40), nullable=False, index=True)
    tx_type = Column(String(20), nullable=False) # '入金', '出金', '买入', '卖出'
    amount = Column(Float, nullable=False) # 正负金额均可，代表流水
    symbol = Column(String(20), nullable=True) # 股票代码
    price = Column(Float, nullable=True)
    quantity = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)



class SystemConfig(Base):
    __tablename__ = TABLE_PREFIX + "system_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(50), unique=True, nullable=False, index=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ── 类型映射：SQLAlchemy Column type → MySQL 列类型 ──
_TYPE_MAP = {
    "INTEGER": "INTEGER",
    "VARCHAR": "VARCHAR",
    "FLOAT": "FLOAT",
    "REAL": "DOUBLE",
    "TEXT": "TEXT",
    "BOOLEAN": "BOOLEAN",
    "DATETIME": "DATETIME",
    "TIMESTAMP": "TIMESTAMP",
    "BIGINT": "BIGINT",
}


def _normalize_column_type(col_type: str) -> str:
    """将 Column type 归一化为 MySQL 可识别的类型名。"""
    raw = str(col_type).upper().split("(")[0].strip()
    return _TYPE_MAP.get(raw, raw)


def _auto_migrate() -> list[str]:
    """
    自动检测 models.py 定义与数据库实际 schema 的差异，生成并执行 ALTER TABLE。
    返回已执行的 SQL 语句列表（空列表表示无需迁移）。
    """
    executed: list[str] = []
    inspector = inspect(engine)

    for table_name in inspector.get_table_names():
        existing_cols = {c["name"]: c for c in inspector.get_columns(table_name)}

        # 找到对应的 ORM 模型
        mapper = None
        for m in Base.registry.mappers:
            if m.class_.__tablename__ == table_name:
                mapper = m
                break

        if mapper is None:
            continue

        for col in mapper.columns:
            if col.name not in existing_cols:
                # 构建 ALTER TABLE
                col_type_str = _normalize_column_type(str(col.type))
                nullable = "" if col.nullable else " NOT NULL"
                default_clause = ""
                if col.default and col.default.arg is not None:
                    default_val = col.default.arg
                    if isinstance(default_val, str):
                        default_clause = f" DEFAULT '{default_val}'"
                    elif isinstance(default_val, bool):
                        default_clause = f" DEFAULT {1 if default_val else 0}"
                    else:
                        default_clause = f" DEFAULT {default_val}"

                sql = f"ALTER TABLE {table_name} ADD COLUMN {col.name} {col_type_str}{default_clause}{nullable}"
                try:
                    with engine.connect() as conn:
                        conn.exec_driver_sql(sql)
                        conn.commit()
                    executed.append(sql)
                    logger.info("迁移: %s", sql)
                except Exception as e:
                    logger.warning("迁移跳过 (%s): %s", col.name, e)

    return executed


def init_db():
    """初始化数据库表（含自动迁移缺失列）"""
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL 未配置：请检查 app.env（本项目已移除 SQLite 兜底库）")
    Base.metadata.create_all(bind=engine)

    migrations = _auto_migrate()
    if migrations:
        logger.info("数据库迁移完成，共 %d 条 ALTER TABLE", len(migrations))
    else:
        logger.info("数据库 schema 已是最新，无需迁移")


def get_db():
    """获取数据库会话"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
