package io.lumina.agent.api.vo;

import lombok.Data;

import java.io.Serializable;

/**
 * 外部 Agent 连通性测试结果 VO
 *
 * @author Lumina Team
 * @since 3.15.0
 */
@Data
public class ExternalTestVO implements Serializable {

    private static final long serialVersionUID = 1L;

    /** 是否连通 */
    private boolean success;

    /** HTTP 状态码（A2A 协议为 null） */
    private Integer status;

    /** 往返耗时（毫秒） */
    private Long latencyMs;

    /** 响应预览（前 200 字） */
    private String preview;

    /** 失败原因 */
    private String error;
}
