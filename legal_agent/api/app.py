from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from legal_agent.api.routes import api
from legal_agent.config import WEB_ROOT

app = FastAPI(title="Legal drafting agents")
app.include_router(api)
app.mount("/", StaticFiles(directory=WEB_ROOT, html=True), name="web")
