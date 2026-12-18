from fastapi import FastAPI

from app.api.routes import assets, indices, market, news, sectors

API_PREFIX = "/api"

app = FastAPI(title="Casablanca Stock Exchange API")
app.include_router(market.router, prefix=API_PREFIX)
app.include_router(assets.router, prefix=API_PREFIX)
app.include_router(indices.router, prefix=API_PREFIX)
app.include_router(sectors.router, prefix=API_PREFIX)
app.include_router(news.router, prefix=API_PREFIX)


@app.get(f"{API_PREFIX}/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
