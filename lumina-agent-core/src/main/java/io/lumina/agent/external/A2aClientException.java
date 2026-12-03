package io.lumina.agent.external;

/**
 * A2A 协议层业务异常
 *
 * <p>承载远端返回的"业务性失败"（未返回任务 ID、轮询超时、任务未完成），
 * 与传输层异常（HTTP 错误、JSON-RPC 错误、SSRF 拦截）区分：
 * 前者消息面向最终用户直接可读，后者需要统一加上调用方的前缀。
 *
 * @author Lumina Team
 * @since 3.15.0
 */
public class A2aClientException extends RuntimeException {

    private static final long serialVersionUID = 1L;

    public A2aClientException(String message) {
        super(message);
    }

    public A2aClientException(String message, Throwable cause) {
        super(message, cause);
    }
}
