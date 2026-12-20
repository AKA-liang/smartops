FROM python:3.12-slim
WORKDIR /app

RUN sed -i 's|http://deb.debian.org/debian|https://mirrors.tuna.tsinghua.edu.cn/debian|g; s|http://deb.debian.org/debian-security|https://mirrors.tuna.tsinghua.edu.cn/debian-security|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=5 update \
    && apt-get install -y --no-install-recommends chromium ca-certificates fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

COPY service/requirements.txt .
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt

# 复制整个 test/chanmama 目录；capture 目录运行时通过 volume 持久化
COPY . /app/

ENV PYTHONPATH=/app
ENV CHANMAMA_DB_URL=mysql+pymysql://root:root_pass@mysql-readonly:3306/chanmama
ENV CHANMAMA_PORT=8900
ENV CHANMAMA_BROWSER_PATH=/usr/bin/chromium
ENV CHANMAMA_SESSION_FILE=/app/capture/session.json

EXPOSE 8900

CMD ["uvicorn", "service.server:app", "--host", "0.0.0.0", "--port", "8900"]
