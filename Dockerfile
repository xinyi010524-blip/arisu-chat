# Zeabur / Docker 部署用的镜像配方。
# 镜像里不含任何私人信息：token、人设、登录状态全部来自
# 环境变量和挂载在 /data 的持久硬盘，所以升级镜像不会丢登录。

FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates git \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir requests

# 安装 Claude Code（官方安装脚本）
RUN curl -fsSL https://claude.ai/install.sh | bash
ENV PATH="/root/.local/bin:${PATH}"

# 关键：把 Claude 的登录状态和机器人的数据都指到 /data。
# 部署时给 /data 挂持久硬盘（Volume），重启/重部署/升级都不用重新扫码。
ENV CLAUDE_CONFIG_DIR=/data/claude
ENV ARISU_DATA_DIR=/data

WORKDIR /app
COPY . .

CMD ["python3", "bot.py"]
