"""Run the assistant on API_HOST:API_PORT from .env (default 127.0.0.1:8765, stage 5).

    .\\.venv\\Scripts\\python.exe -m assistant
"""
import uvicorn

from assistant.settings import settings

if __name__ == "__main__":
    uvicorn.run("assistant.api:app", host=settings.api_host, port=settings.api_port)
