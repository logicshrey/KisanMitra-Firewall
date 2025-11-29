from typing import List, Dict, Any, Optional, Tuple
from pymongo import MongoClient, ASCENDING
from pymongo.errors import ServerSelectionTimeoutError

from .config import MONGODB_URI, DB_NAME


class DB:
    def __init__(self, uri: str = MONGODB_URI, db_name: str = DB_NAME):
        self.uri = uri
        self.db_name = db_name
        self.client: Optional[MongoClient] = None
        self.db = None

    def connect(self) -> Tuple[bool, Optional[str]]:
        try:
            if not self.uri:
                return False, "Missing MONGODB_URI. Set it in .env or environment."
            self.client = MongoClient(self.uri, serverSelectionTimeoutMS=3000)
            # Trigger server selection
            self.client.server_info()
            self.db = self.client[self.db_name]
            return True, None
        except ServerSelectionTimeoutError as e:
            return False, f"MongoDB connection failed: {e}"
        except Exception as e:
            return False, f"Unexpected DB error: {e}"

    def ensure_indexes(self):
        if self.db is None:
            return
        self.db.official_schemes.create_index([("scheme_name", ASCENDING)])
        self.db.official_schemes.create_index([("keywords", ASCENDING)])
        self.db.known_scams.create_index([("scam_type", ASCENDING)])
        self.db.known_scams.create_index([("indicators", ASCENDING)])

    def insert_official_schemes(self, schemes: List[Dict[str, Any]]):
        if self.db is None:
            return
        for s in schemes:
            self.db.official_schemes.update_one(
                {"scheme_name": s.get("scheme_name")},
                {"$set": s},
                upsert=True,
            )

    def insert_known_scams(self, scams: List[Dict[str, Any]]):
        if self.db is None:
            return
        for s in scams:
            self.db.known_scams.update_one(
                {"scam_type": s.get("scam_type")},
                {"$set": s},
                upsert=True,
            )

    def search_official_schemes(self, tokens: List[str]) -> List[Dict[str, Any]]:
        if self.db is None:
            return []
        # Match if any token is in keywords, case-insensitive
        q = {"keywords": {"$in": tokens}}
        return list(self.db.official_schemes.find(q))

    def search_known_scams(self, tokens: List[str]) -> List[Dict[str, Any]]:
        if self.db is None:
            return []
        q = {"indicators": {"$in": tokens}}
        return list(self.db.known_scams.find(q))