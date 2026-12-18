-- 持久化变更说明书
-- 变更: 为财富工作台预分配一个系统租户的 Pi Agent，以固定 runtime_key 引用。
-- 回滚: 回退前端和 agent-server 后移除索引及 runtime_key 列，保留 Agent 与关联会话。
-- 影响: 系统租户仅有一个启用的 canonical 投顾 Pi Agent 时，沿用它的模型、工具和会话。否则新增待配置模型的记录。

ALTER TABLE lumina_agent
    ADD COLUMN runtime_key VARCHAR(64) NULL COMMENT '内置运行入口的固定标识',
    ADD UNIQUE KEY uk_agent_runtime_key (runtime_key);

SET @existing_wealth_workspace_agent = (
    SELECT CASE WHEN COUNT(*) = 1 THEN MIN(agent_id) END
    FROM lumina_agent
    WHERE tenant_id = 0 AND agent_type = 'External' AND status = 1 AND deleted = 0
      AND JSON_UNQUOTE(JSON_EXTRACT(IF(JSON_VALID(external_config), external_config, NULL),
        '$.protocol')) = 'PI_RUNTIME'
      AND JSON_UNQUOTE(JSON_EXTRACT(IF(JSON_VALID(external_config), external_config, NULL),
        '$.runtimePromptName')) = 'wealth_advisor'
);

UPDATE lumina_agent
SET runtime_key = 'wealth-workbench'
WHERE agent_id = @existing_wealth_workspace_agent;

INSERT IGNORE INTO lumina_agent
    (agent_name, agent_type, description, tenant_id, tools, external_config, runtime_key)
VALUES
    ('财富工作台投顾', 'External', '财富工作台的固定 Pi Agent', 0,
     'fund_qa,research,wealth_advisor,wealth_kb,finance_data',
     JSON_OBJECT('protocol', 'PI_RUNTIME', 'runtimePromptName', 'wealth_advisor'),
     'wealth-workbench');
