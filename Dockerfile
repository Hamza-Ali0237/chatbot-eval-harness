FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY pyproject.toml README.md ./
COPY chatbot_eval ./chatbot_eval
COPY examples ./examples
RUN pip install --no-cache-dir --no-deps .
ENTRYPOINT ["chatbot-eval"]
