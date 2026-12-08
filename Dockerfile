FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY scheduler.py calendar_core.py naver_core.py server.py ./
# 빌더 등록 창의 '컨테이너 포트'는 비우거나 8000 (8080은 사용 불가)
EXPOSE 8000
CMD ["python", "server.py"]
