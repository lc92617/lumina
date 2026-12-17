-- 持久化变更说明书
-- 变更: 在 lumina_pi_runtime_turn 增加后台记忆提取所需的消息引用、处理时间和租约标识。
-- 回滚: 先备份待处理轮次，再删除 idx_pi_memory_ready、memory_message_id、memory_ready_at 和 memory_claim_token。
-- 影响: 沿用 tenant_id。旧轮次的字段为空，已处理的历史记忆无需重新提取。
ALTER TABLE lumina_pi_runtime_turn
    ADD COLUMN memory_message_id BIGINT NULL,
    ADD COLUMN memory_ready_at DATETIME NULL,
    ADD COLUMN memory_claim_token VARCHAR(36) NULL,
    ADD KEY idx_pi_memory_ready (memory_ready_at, id);
