import sqlite3
from config import Config

db = sqlite3.connect(Config.DATABASE_PATH)
db.row_factory = sqlite3.Row

tables = [
    "users",
    "flocks",
    "mortality_records",
    "flock_transfers",
    "feed_products",
    "feed_purchases",
    "feed_consumption",
    "inventory_items",
    "inventory_transactions",
    "egg_production",
    "egg_sales",
    "customers",
    "financial_records",
    "health_records"
]

for table in tables:

    print("\n" + "=" * 45)
    print("TABLE:", table)

    try:
        columns = [
            row["name"]
            for row in db.execute(
                f"PRAGMA table_info({table})"
            ).fetchall()
        ]

        print("Columns:", columns)

        if "user_id" in columns:
            records = db.execute(
                f"""
                SELECT user_id, COUNT(*) AS total
                FROM {table}
                GROUP BY user_id
                """
            ).fetchall()

            for record in records:
                print(
                    "Farmer ID:",
                    record["user_id"],
                    "| Records:",
                    record["total"]
                )

        else:
            count = db.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            print("Total records:", count)

    except sqlite3.Error as error:
        print("Error:", error)

print("\nDATABASE INSPECTION COMPLETE")

db.close()