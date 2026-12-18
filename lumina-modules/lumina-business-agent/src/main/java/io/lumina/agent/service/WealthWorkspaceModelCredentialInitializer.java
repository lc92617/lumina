package io.lumina.agent.service;

import io.lumina.agent.infrastructure.mapper.AgentMapper;
import io.lumina.common.util.CryptoUtil;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

/** 首次把部署凭据导入 Lumina 模型管理。 */
@Slf4j
@Component
@RequiredArgsConstructor
public class WealthWorkspaceModelCredentialInitializer {

    private final AgentMapper agentMapper;

    @Value("${LUMINA_WORKSPACE_MODEL_API_KEY:}")
    private String initialApiKey;

    @Scheduled(fixedDelay = 15000)
    public void initializeCredential() {
        if (initialApiKey == null || initialApiKey.isBlank()) {
            return;
        }
        try {
            if (agentMapper.initializeWorkspaceCredential(CryptoUtil.encrypt(initialApiKey)) > 0) {
                initialApiKey = null;
                log.info("已将财富工作台模型凭据导入 Lumina");
            } else if (agentMapper.hasWorkspaceCredential()) {
                initialApiKey = null;
            }
        } catch (RuntimeException e) {
            log.warn("财富工作台模型凭据暂未导入，等待数据库就绪后重试，异常类型={}",
                    e.getClass().getSimpleName());
        }
    }
}
