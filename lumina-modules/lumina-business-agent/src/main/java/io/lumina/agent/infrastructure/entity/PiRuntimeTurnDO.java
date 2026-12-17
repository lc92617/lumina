package io.lumina.agent.infrastructure.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableLogic;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

/** Pi 执行器的轮次记录，运行状态由 Pi 序列化。 */
@Data
@TableName("lumina_pi_runtime_turn")
public class PiRuntimeTurnDO {
    @TableId(type = IdType.AUTO)
    private Long id;
    private String turnId;
    private Long tenantId;
    private Long conversationId;
    private String status;
    private String userMessage;
    private Long providerId;
    private String modelName;
    private String modelParams;
    private String promptVersion;
    private String toolNames;
    private String checkpoint;
    private Integer inputTokens;
    private Integer outputTokens;
    private Long memoryMessageId;
    private LocalDateTime expiresAt;
    private LocalDateTime createTime;
    @TableLogic
    private Integer deleted;
}
