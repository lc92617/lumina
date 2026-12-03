-- 持久化变更说明书
-- 变更: 新增列 lumina_agent.external_config（TEXT NULL，外部 Agent 协议/端点/模板配置 JSON）、lumina_agent.api_key_enc（TEXT NULL，外部 Agent 访问凭据密文）
-- 回滚: ALTER TABLE lumina_agent DROP COLUMN external_config; ALTER TABLE lumina_agent DROP COLUMN api_key_enc;
-- 影响: 存量行两列均为 NULL（语义=非外部 Agent），不改 agent_type 取值、不加索引；TEXT 列 NULL-able 无 DEFAULT，InnoDB 8.0 ADD COLUMN 走 INSTANT 算法，不锁表不重写行

-- 外部 Agent 纳管：外部 Agent 以 agent_type='External' 标识，
-- 协议/端点/请求模板等配置存 external_config，访问凭据以 AES-GCM 密文存 api_key_enc。
ALTER TABLE `lumina_agent`
    ADD COLUMN `external_config` TEXT NULL
        COMMENT '外部 Agent 配置 JSON（protocol/endpoint/method/headers/bodyTemplate/responseTextPath 等）' AFTER `sub_agents`,
    ADD COLUMN `api_key_enc` TEXT NULL
        COMMENT '外部 Agent 访问凭据密文（AES-GCM，CryptoUtil 加解密）' AFTER `external_config`;
