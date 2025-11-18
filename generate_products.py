# generate_products.py
import os, random, uuid, asyncio
from datetime import datetime, timedelta
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv()
CONN_STRING = os.getenv("COSMOS_CONN_STRING")
DB_NAME = os.getenv("DB_NAME")
COLL_NAME = os.getenv("COLLECTION")

CATEGORIES = ["electronics","home","fashion","beauty","toys","sports","books","groceries","automotive","stationery"]

def random_product(i):
    prod = {
        "name": f"Product-{i}-{uuid.uuid4().hex[:6]}",
        "category": random.choice(CATEGORIES),
        "price": round(random.uniform(10, 3000), 2),
        "rating": round(random.uniform(1, 5), 2),
        "stock": random.randint(0, 300),
        "weight_grams": round(random.uniform(100, 3000), 1),
        "description": f"Description for product {i}",
        "created_at": datetime.utcnow().isoformat()
    }

    # Introduce missing values (~20%)
    for key in ["price", "rating", "stock", "weight_grams"]:
        if random.random() < 0.2:
            prod[key] = None

    return prod

async def main(drop_before_insert=False):
    client = AsyncIOMotorClient(CONN_STRING, tls=True, tlsAllowInvalidCertificates=True)
    db = client[DB_NAME]
    coll = db[COLL_NAME]

    if drop_before_insert:
        await coll.drop()

    products = [random_product(i) for i in range(1, 101)]
    await coll.insert_many(products)
    print("Inserted 100 products.")
