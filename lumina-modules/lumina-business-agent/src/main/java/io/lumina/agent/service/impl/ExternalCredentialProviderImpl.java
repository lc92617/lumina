package io.lumina.agent.service.impl;

import io.lumina.agent.external.ExternalCredentialProvider;
import io.lumina.agent.infrastructure.entity.AgentDO;
import io.lumina.agent.infrastructure.mapper.AgentMapper;
import io.lumina.common.core.BaseContext;
import io.lumina.common.core.ErrorCode;
import io.lumina.common.exception.BusinessException;
import io.lumina.common.util.CryptoUtil;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;
import org.springframework.util.StringUtils;

/**
 * 外部 Agent 凭据供给实现
 *
 * <p>框架层（lumina-agent-core）读不到 {@code lumina_agent} 表，本实现是
 * 业务层与框架层之间唯一的凭据通道：按 agentId 现取现解密，调用方用完即弃。
 *
 * <p>租户隔离：MyBatis-Plus 租户拦截器已在 SQL 层追加租户条件，此处再做一次
 * 显式比对，防止上下文缺失时误取他人凭据。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class ExternalCredentialProviderImpl implements ExternalCredentialProvider {

    private final AgentMapper agentMapper;

    @Override
    public String resolveApiKey(Long agentId) {
        if (agentId == null) {
            return null;
        }
        AgentDO agentDO = agentMapper.selectById(agentId);
        if (agentDO == null || !currentTenantId().equals(agentDO.getTenantId())) {
            throw new BusinessException(ErrorCode.AGENT_NOT_FOUND, "Agent 不存在 id=" + agentId);
        }
        if (!StringUtils.hasText(agentDO.getApiKeyEnc())) {
            return null;
        }
        return CryptoUtil.decrypt(agentDO.getApiKeyEnc());
    }

    private Long currentTenantId() {
        return BaseContext.getTenantId() != null ? BaseContext.getTenantId() : 0L;
    }
}
