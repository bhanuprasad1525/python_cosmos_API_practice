# impute_and_update.py
import os, asyncio
import numpy as np
import pandas as pd
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from bson import ObjectId
from sklearn.impute import SimpleImputer, KNNImputer
from sklearn.experimental import enable_iterative_imputer  # noqa
from sklearn.impute import IterativeImputer
from sklearn.metrics import mean_squared_error

load_dotenv()
CONN_STRING = os.getenv("COSMOS_CONN_STRING")
DB_NAME = os.getenv("DB_NAME")
COLL_NAME = os.getenv("COLLECTION")

NUMERIC_COLS = ["price", "rating", "stock", "weight_grams"]

async def fetch_docs():
    client = AsyncIOMotorClient(CONN_STRING, tls=True, tlsAllowInvalidCertificates=True)
    db = client[DB_NAME]
    coll = db[COLL_NAME]
    docs = []
    async for d in coll.find({}):
        d["_id"] = str(d["_id"])
        docs.append(d)
    return docs

def evaluate_methods(df):
    X = df[NUMERIC_COLS].copy()
    X2 = X.copy()

    # Mask 10% values
    mask_positions = np.where(~X.isna())
    total = len(mask_positions[0])
    n_mask = max(1, total // 10)
    selected = np.random.choice(total, n_mask, replace=False)

    X_masked = X.copy()
    y_true = []
    coords = []

    for idx in selected:
        r, c = mask_positions[0][idx], mask_positions[1][idx]
        y_true.append(X.iloc[r, c])
        X_masked.iloc[r, c] = np.nan
        coords.append((r, c))

    imputers = {
        "mean": SimpleImputer(strategy="mean"),
        "median": SimpleImputer(strategy="median"),
        "knn": KNNImputer(n_neighbors=5),
        "iterative": IterativeImputer(random_state=0)
    }

    scores = {}
    for name, imp in imputers.items():
        try:
            Ximp = imp.fit_transform(X_masked)
            preds = [Ximp[r][c] for (r, c) in coords]
            scores[name] = mean_squared_error(y_true, preds)
        except:
            scores[name] = float("inf")

    return scores

async def update_db(docs, imputed, method):
    client = AsyncIOMotorClient(CONN_STRING, tls=True, tlsAllowInvalidCertificates=True)
    db = client[DB_NAME]
    coll = db[COLL_NAME]

    for i, doc in enumerate(docs):
        updates = {}
        meta = doc.get("imputed_fields", {})

        for col in NUMERIC_COLS:
            if doc.get(col) is None:
                val = imputed.iloc[i][col]
                if pd.isna(val): continue
                if col == "stock": val = int(round(val))
                updates[col] = float(val)
                meta[col] = {"method": method}

        if updates:
            updates["imputed_at"] = pd.Timestamp.utcnow().isoformat()
            await coll.update_one({"_id": ObjectId(doc["_id"])}, {"$set": updates, "$set": {"imputed_fields": meta}})

async def main(chosen_method=None):
    docs = await fetch_docs()
    df = pd.DataFrame(docs)

    if chosen_method is None:
        scores = evaluate_methods(df)
        chosen_method = min(scores, key=scores.get)
        print("Best method:", chosen_method)

    if chosen_method == "mean":
        imp = SimpleImputer(strategy="mean")
    elif chosen_method == "median":
        imp = SimpleImputer(strategy="median")
    elif chosen_method == "knn":
        imp = KNNImputer(n_neighbors=5)
    elif chosen_method == "iterative":
        imp = IterativeImputer(random_state=0)
    else:
        raise Exception("Unknown method")

    df_imputed = df.copy()
    df_imputed[NUMERIC_COLS] = imp.fit_transform(df[NUMERIC_COLS])

    await update_db(docs, df_imputed, chosen_method)
    print("Imputation complete.")
