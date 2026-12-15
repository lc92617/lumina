# 多阶段构建：依赖安装与运行镜像分离，减小最终镜像体积
ARG PYTHON_IMAGE=docker-harbor.vsignals.cn/library/python:3.11-slim
FROM ${PYTHON_IMAGE} AS build
WORKDIR /src
COPY requirements.txt .
# 安装依赖到指定目录，便于多阶段复制
RUN pip install --no-cache-dir --target /opt/deps -r requirements.txt
COPY . .


# 运行阶段
FROM ${PYTHON_IMAGE}
ARG WCI_APP_PORT
EXPOSE WCI_APP_PORT
WORKDIR /app

# 从 build 阶段复制已安装的依赖
COPY --from=build /opt/deps /opt/deps
ENV PYTHONPATH=/opt/deps
ENV PATH=/opt/deps/bin:$PATH

# 复制应用代码
COPY --from=build /src /app

# 设置时区
ENV TZ=Asia/Shanghai
RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# startup command（CI/CD 会替换 WCI_APP_PORT 为实际端口）
ENTRYPOINT ["sh","-c","uvicorn main:app --host 0.0.0.0 --port WCI_APP_PORT"]
