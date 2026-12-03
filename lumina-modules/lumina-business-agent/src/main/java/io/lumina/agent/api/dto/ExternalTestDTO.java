package io.lumina.agent.api.dto;

import jakarta.validation.constraints.Size;
import lombok.Data;

import java.io.Serializable;

/**
 * 外部 Agent 连通性测试 DTO
 *
 * @author Lumina Team
 * @since 3.15.0
 */
@Data
public class ExternalTestDTO implements Serializable {

    private static final long serialVersionUID = 1L;

    /**
     * 探针任务文本（为空时使用默认探针）
     *
     * <p>注意：测试会真实调用远端 Agent，可能在对方产生副作用。
     */
    @Size(max = 2000, message = "探针任务长度不能超过 2000 个字符")
    private String task;
}
