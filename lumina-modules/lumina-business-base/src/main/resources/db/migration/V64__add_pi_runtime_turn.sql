-- 持久化变更说明书
-- 变更: 新增 lumina_pi_runtime_turn，保存 Pi 会话轮次、用量和恢复状态。
-- 回滚: 先备份 lumina_pi_runtime_turn，再 DROP TABLE lumina_pi_runtime_turn。
-- 影响: 按 tenant_id 隔离。存量会话及消息无需修改。
CREATE TABLE IF NOT EXISTS lumina_pi_runtime_turn (
    id BIGINT NOT NULL AUTO_INCREMENT,
    turn_id VARCHAR(36) NOT NULL,
    tenant_id BIGINT NOT NULL,
    conversation_id BIGINT NOT NULL,
    status VARCHAR(16) NOT NULL,
    user_message MEDIUMTEXT NOT NULL,
    provider_id BIGINT NOT NULL,
    model_name VARCHAR(160) NOT NULL,
    model_params JSON DEFAULT NULL,
    prompt_version VARCHAR(64) NOT NULL,
    tool_names TEXT NOT NULL,
    checkpoint JSON DEFAULT NULL,
    input_tokens INT DEFAULT NULL,
    output_tokens INT DEFAULT NULL,
    expires_at DATETIME NOT NULL,
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    deleted TINYINT NOT NULL DEFAULT 0,
    PRIMARY KEY (id),
    UNIQUE KEY uk_turn_id (turn_id),
    KEY idx_conversation_id (conversation_id, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
