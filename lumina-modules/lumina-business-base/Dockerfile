# Business Base 服务 Dockerfile
# 多阶段构建：根目录全量编译 + 单服务提取
# 注意：构建上下文必须是项目根目录（docker build -f lumina-modules/lumina-business-base/Dockerfile .）

# 阶段1：构建应用
FROM maven:3.9-eclipse-temurin-21 AS builder

WORKDIR /app

# 镜像 Maven Central 到国内源（规避直连偶发 Read timed out）
RUN mkdir -p /root/.m2 && printf '%s\n' \
    '<settings>' \
    '  <mirrors>' \
    '    <mirror>' \
    '      <id>central-mirror</id>' \
    '      <mirrorOf>central</mirrorOf>' \
    '      <url>https://mirrors.cloud.tencent.com/nexus/repository/maven-public</url>' \
    '    </mirror>' \
    '  </mirrors>' \
    '</settings>' > /root/.m2/settings.xml

# 复制所有 pom.xml 利用缓存（含聚合器 pom）
COPY pom.xml ./
COPY lumina-common/pom.xml lumina-common/
COPY lumina-framework/pom.xml lumina-framework/
COPY lumina-agent-core/pom.xml lumina-agent-core/
COPY lumina-gateway/pom.xml lumina-gateway/
COPY lumina-modules/pom.xml lumina-modules/
COPY lumina-modules/lumina-business-base/pom.xml lumina-modules/lumina-business-base/
COPY lumina-modules/lumina-business-agent/pom.xml lumina-modules/lumina-business-agent/
COPY lumina-modules/lumina-business-notification/pom.xml lumina-modules/lumina-business-notification/
COPY lumina-standalone/pom.xml lumina-standalone/
# 复制源码并构建
COPY lumina-common lumina-common
COPY lumina-framework lumina-framework
COPY lumina-agent-core lumina-agent-core
COPY lumina-modules/lumina-business-base lumina-modules/lumina-business-base
COPY lumina-modules/lumina-business-notification lumina-modules/lumina-business-notification
# 依赖在 package 时按需下载（go-offline 预热需下载全部插件依赖，耗时不成比例且易卡顿）
RUN printf 'nameserver 223.5.5.5\nnameserver 119.29.29.29\n' > /etc/resolv.conf \
    && mvn -T 1C clean package -pl lumina-modules/lumina-business-base -am -Dmaven.test.skip=true -B

# 阶段2：运行
FROM eclipse-temurin:21-jre-alpine

WORKDIR /app

# 创建非 root 用户并预创建/授权工作目录（必须在 USER 切换前完成，否则 spring 无权写 /app）
RUN addgroup -S spring && adduser -S spring -G spring \
    && mkdir -p /app/data/files /app/logs \
    && chown -R spring:spring /app
USER spring:spring

COPY --from=builder /app/lumina-modules/lumina-business-base/target/*-exec.jar app.jar

EXPOSE 8082

HEALTHCHECK --interval=30s --timeout=3s --start-period=60s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://localhost:8082/actuator/health || exit 1

ENV JAVA_OPTS="-XX:+UseContainerSupport \
               -XX:MaxRAMPercentage=75.0 \
               -XX:InitialRAMPercentage=50.0 \
               -XX:+UseG1GC \
               -XX:+UnlockExperimentalVMOptions \
               -XX:+UseStringDeduplication \
               -Djava.security.egd=file:/dev/./urandom"

ENTRYPOINT ["sh", "-c", "java $JAVA_OPTS -jar app.jar"]
