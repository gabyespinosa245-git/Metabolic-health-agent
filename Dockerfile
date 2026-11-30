FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY metabolic_health_agent ./metabolic_health_agent
COPY data/synthetic ./data/synthetic

ENV PORT=8080
EXPOSE 8080

CMD ["adk", "web", "--host", "0.0.0.0", "--port", "8080", "."]
