import uvicorn
import os
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
from app.config import settings

if __name__ == '__main__':
    uvicorn.run('app.main:app', host=settings.bind_host, port=settings.bind_port, ws_max_size=65536)
