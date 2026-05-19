FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt ./

RUN pip install --no-cache-dir --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt

COPY . .

ENV PYTHONPATH=/app/src
ENV MCP_HOST=0.0.0.0
ENV MCP_PORT=3000

EXPOSE 3000

CMD ["python", "-c", "from orchestrator_mcp.server import main_sse; main_sse()"]
