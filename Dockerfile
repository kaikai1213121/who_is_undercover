FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# 注入静态资源版本号（epoch 秒），避免客户端命中旧缓存
RUN sed -i "s/__BUILD_VERSION__/$(date +%s)/g" static/index.html

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
