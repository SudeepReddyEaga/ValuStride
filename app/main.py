import os
import json
import joblib
import redis
import numpy as np
from pathlib import Path
from abc import ABC, abstractmethod
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent
FEATURE_ORDER = [
    "bedrooms", "bathrooms", "sqft_living", "floors",
    "grade", "sqft_above", "sqft_basement", "lat", "sqft_living15"
]

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
redis_client = redis.Redis(
    host=REDIS_HOST,
    port=6379,
    decode_responses=True,
    socket_connect_timeout=1,
    socket_timeout=1,
)

class InferenceStrategy(ABC):
    @abstractmethod
    def predict(self, model, features: np.ndarray) -> int: pass

class DefaultStrategy(InferenceStrategy):
    def predict(self, model, features: np.ndarray) -> int: return int(model.predict(features)[0])

app = FastAPI()
models, reg_model, scaler = None, None, None

def load_assets():
    global models, reg_model, scaler
    model_path = BASE_DIR / "best_models.joblib"
    reg_path = BASE_DIR / "reg_model.joblib"
    scaler_path = BASE_DIR / "scaler.joblib"
    if model_path.exists() and reg_path.exists() and scaler_path.exists():
        models = joblib.load(model_path)
        reg_model = joblib.load(reg_path)
        scaler = joblib.load(scaler_path)

class HouseSchema(BaseModel):
    bedrooms: float; bathrooms: float; sqft_living: float; floors: float
    grade: float; sqft_above: float; sqft_basement: float; lat: float
    sqft_living15: float; model_type: str

@app.get("/health")
async def health():
    if models is None or reg_model is None or scaler is None:
        load_assets()
    return {
        "status": "ok",
        "models_loaded": models is not None and reg_model is not None and scaler is not None,
    }

@app.post("/predict")
async def infer(payload: HouseSchema):
    if models is None or reg_model is None or scaler is None: load_assets()
    if models is None or reg_model is None or scaler is None: raise HTTPException(status_code=500, detail="Models uninitialized.")

    data = payload.model_dump() if hasattr(payload, "model_dump") else payload.dict()
    strategy_name = data.pop('model_type')
    
    # Check cache for stored compound values
    cache_key = f"cache_dual:{strategy_name}:{json.dumps(data, sort_keys=True)}"
    try:
        cached_val = redis_client.get(cache_key)
        if cached_val is not None:
            return json.loads(cached_val)
    except redis.exceptions.RedisError: pass

    if strategy_name not in models:
        raise HTTPException(status_code=400, detail="Invalid Strategy Selection.")

    raw_features = np.array([[data[col] for col in FEATURE_ORDER]])
    scaled_features = scaler.transform(raw_features)
    
    # Generate continuous valuation calculation and discrete tier category routing
    predicted_price = float(reg_model.predict(scaled_features)[0])
    prediction_class = DefaultStrategy().predict(models[strategy_name], scaled_features)

    response_payload = {
        "predicted_price": round(predicted_price, 2),
        "price_class": prediction_class,
        "source": "Live Compute Core Engine"
    }

    try:
        # Cache compound payload maps back onto Redis space
        redis_client.setex(cache_key, 3600, json.dumps({**response_payload, "source": "Redis Cache DB Layer"}))
    except redis.exceptions.RedisError: pass

    return response_payload

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
