import json
from app.models import SessionLocal, SystemConfig

def fetch_industry_strategy() -> dict:
    """从数据库中读取用户手动配置的行业策略"""
    db = SessionLocal()
    try:
        config = db.query(SystemConfig).filter_by(key="industry_strategy").first()
        if config and config.value:
            return json.loads(config.value)
        return {}
    except Exception as e:
        print(f"[Industry Strategy] 读取配置失败: {e}")
        return {}
    finally:
        db.close()

def format_strategy_for_llm(industry: str) -> str:
    """格式化为供 LLM 参考的提示词片段"""
    strategy = fetch_industry_strategy()
    if not strategy:
        return ""
        
    main_view = strategy.get('main_view', '')
    summary = strategy.get('summary', '')
    
    prompt = "\n【当前市场行业配置研究员观点】\n"
    if main_view:
        prompt += f"核心主线观点：\n{main_view}\n"
    if summary:
        prompt += f"策略总结：{summary}\n"
    
    drivers = strategy.get('drivers', [])
    if drivers:
        prompt += "核心驱动逻辑：\n"
        for d in drivers:
            prompt += f"- {d}\n"
            
    if prompt.strip() == "【当前市场行业配置研究员观点】":
        return ""
            
    prompt += f"\n注：用户当前持仓标的所属行业为“{industry}”。请在最终的风控与操作建议中，结合上述研究员的行业配置观点，评价该行业的当前景气度，并给出适当的持仓或调仓建议（例如：若该行业非主线且缺乏驱动，可建议适时向主线调仓）。"
    
    return prompt
