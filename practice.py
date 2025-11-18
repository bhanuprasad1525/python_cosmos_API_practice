# main.py
import os
import asyncio
from typing import Optional
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from bson import ObjectId
import pandas as pd

load_dotenv()

CONN_STRING = os.getenv("COSMOS_CONN_STRING")
DB_NAME = os.getenv("DB_NAME")
COLL_NAME = os.getenv("COLLECTION")

app = FastAPI(
    title="Cosmos Products API",
    description="Products CRUD + Load Sample + ML Missing Value Imputation. Open /docs for Swagger UI.",
    version="1.0",
)

client = AsyncIOMotorClient(CONN_STRING, tls=True, tlsAllowInvalidCertificates=True)
db = client[DB_NAME]
collection = db[COLL_NAME]

NUMERIC_COLS = ["price", "rating", "stock", "weight_grams"]

class ProductCreate(BaseModel):
    name: str
    category: Optional[str] = None
    price: Optional[float] = None
    rating: Optional[float] = None
    stock: Optional[int] = None
    weight_grams: Optional[float] = None
    description: Optional[str] = None

def fix_id(doc):
    doc["id"] = str(doc["_id"])
    del doc["_id"]
    return doc

@app.get("/", tags=["health"])
async def root():
    return {"message": "Cosmos App running"}

# -------------------------
# CRUD ENDPOINTS
# -------------------------
@app.post("/products", tags=["products"])
async def create_product(product: ProductCreate):
    res = await collection.insert_one(product.dict(exclude_unset=True))
    return {"id": str(res.inserted_id)}

@app.get("/products", tags=["products"])
async def list_products(limit: int = 100):
    items = []
    async for d in collection.find().limit(limit):
        items.append(fix_id(d))
    return items

@app.get("/products/{id}", tags=["products"])
async def get_product(id: str):
    try:
        oid = ObjectId(id)
    except:
        raise HTTPException(400, "Invalid ID")
    doc = await collection.find_one({"_id": oid})
    if not doc:
        raise HTTPException(404, "Not Found")
    return fix_id(doc)

# -------------------------
# ADMIN — LOAD SAMPLE DATA
# -------------------------
@app.post("/admin/load-sample", tags=["admin"])
async def load_sample(drop_before_insert: bool = False):
    import generate_products
    asyncio.create_task(generate_products.main(drop_before_insert=drop_before_insert))
    return {"message": "Loading 100 products in background..."}

# -------------------------
# ADMIN — RUN IMPUTATION
# -------------------------
@app.post("/admin/run-imputation", tags=["admin"])
async def run_imputation(method: Optional[str] = None):
    import impute_and_update
    asyncio.create_task(impute_and_update.main(chosen_method=method))
    return {"message": "Imputation started...", "method": method or "auto"}

# -------------------------
# ADMIN — MISSINGNESS CHECK
# -------------------------
@app.get("/admin/missingness", tags=["admin"])
async def missingness():
    docs = [doc async for doc in collection.find({})]
    df = pd.DataFrame(docs)
    total = len(df)
    report = {}

    for col in NUMERIC_COLS:
        missing = df[col].isna().sum() if col in df else total
        report[col] = {
            "missing_count": int(missing),
            "missing_pct": round((missing / total) * 100, 2) if total else 0
        }

    return {"total_docs": total, "missingness": report}

@app.get("/admin/imputed", tags=["admin"])
async def list_imputed(limit: int = 10):
    docs = []
    async for d in collection.find({"imputed_fields": {"$exists": True}}).limit(limit):
        docs.append(fix_id(d))
    return docs
