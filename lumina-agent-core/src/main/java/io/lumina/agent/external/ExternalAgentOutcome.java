package io.lumina.agent.external;

import lombok.Data;

import java.io.Serializable;

/**
 * 外部 Agent 调用结果
 *
 * @author Lumina Team
 * @since 3.15.0
 */
@Data
public class ExternalAgentOutcome implements Serializable {

    private static final long serialVersionUID = 1L;

    /** 是否成功 */
    private boolean success;

    /** 远端返回的文本产出 */
    private String text;

    /** 失败原因 */
    private String error;

    /** 调用耗时（毫秒） */
    private Long durationMs;

    /** HTTP 状态码（HTTP/JSON 协议；A2A 协议为 null） */
    private Integer httpStatus;
}
