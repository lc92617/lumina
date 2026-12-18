-- 持久化变更说明书
-- 变更: 使用现有 llm_config 为财富工作台 Agent 预置模型地址、模型名称和类型。
-- 回滚: 恢复该 Agent 迁移前的 llm_config。
-- 影响: 工作台模型凭据保存在 Agent 已有的 api_key_enc 字段，无表结构变更。

UPDATE lumina_agent
SET llm_config = JSON_REMOVE(JSON_SET(
    IF(JSON_VALID(llm_config), llm_config, JSON_OBJECT()),
    '$.modelType', 'openai',
    '$.modelName', 'ext-deepseek-v4-flash',
    '$.baseUrl', 'http://10.1.91.61:3020/v1'
), '$.apiKey', '$.fallbackProviders')
WHERE runtime_key = 'wealth-workbench' AND tenant_id = 0 AND deleted = 0;
