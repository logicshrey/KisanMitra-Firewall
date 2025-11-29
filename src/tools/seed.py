from ..db import DB
from ..seed_data import OFFICIAL_SCHEMES, KNOWN_SCAMS


def main():
    db = DB()
    ok, err = db.connect()
    if not ok:
        print(f"DB connect error: {err}")
        return
    db.ensure_indexes()
    db.insert_official_schemes(OFFICIAL_SCHEMES)
    db.insert_known_scams(KNOWN_SCAMS)
    print("Seeded Official Schemes and Known Scams into MongoDB Atlas.")


if __name__ == "__main__":
    main()