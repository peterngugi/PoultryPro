import sqlite3
from pathlib import Path

from flask import current_app, g


def get_db():

    if "db" not in g:

        database_path = Path(current_app.config["DATABASE_PATH"])

        database_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        g.db = sqlite3.connect(database_path)

        g.db.row_factory = sqlite3.Row

        g.db.execute("PRAGMA foreign_keys = ON")

    return g.db


def close_db(e=None):

    db = g.pop("db", None)

    if db is not None:
        db.close()


def init_db():

    db = get_db()

    # USERS TABLE
    db.execute("""
        CREATE TABLE IF NOT EXISTS users (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            full_name TEXT NOT NULL,

            email TEXT NOT NULL UNIQUE,

            password_hash TEXT NOT NULL,

            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP

        )
    """)
    # FARMER ACCOUNT DATABASE UPGRADE
    user_columns = [
        row["name"]
        for row in db.execute("PRAGMA table_info(users)").fetchall()
    ]

    if "phone_number" not in user_columns:
        db.execute("""
            ALTER TABLE users
            ADD COLUMN phone_number TEXT
        """)

    if "farm_name" not in user_columns:
        db.execute("""
            ALTER TABLE users
            ADD COLUMN farm_name TEXT
        """)

    if "farm_location" not in user_columns:
        db.execute("""
            ALTER TABLE users
            ADD COLUMN farm_location TEXT
        """)

   
    # FLOCKS TABLE
    db.execute("""
        CREATE TABLE IF NOT EXISTS flocks (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            batch_number TEXT NOT NULL UNIQUE,

            breed TEXT NOT NULL,

            bird_type TEXT DEFAULT 'Layers',

            quantity_received INTEGER NOT NULL,

            current_quantity INTEGER NOT NULL,

            purchase_date TEXT NOT NULL,

            hatch_date TEXT,

            supplier TEXT,

            purchase_cost REAL DEFAULT 0,

            house_name TEXT,

            notes TEXT,

            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            user_id INTEGER NOT NULL,

            FOREIGN KEY (user_id) REFERENCES users(id)

        )
    """)

    # MORTALITY RECORDS
    db.execute("""
        CREATE TABLE IF NOT EXISTS mortality_records (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            flock_id INTEGER NOT NULL,

            quantity INTEGER NOT NULL,

            death_date TEXT NOT NULL,

            cause TEXT,

            notes TEXT,

            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (flock_id)
                REFERENCES flocks(id)
                ON DELETE CASCADE

        )
    """)

    # FLOCK TRANSFERS
    db.execute("""
        CREATE TABLE IF NOT EXISTS flock_transfers (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            flock_id INTEGER NOT NULL,

            quantity INTEGER NOT NULL,

            from_house TEXT NOT NULL,

            to_house TEXT NOT NULL,

            transfer_date TEXT NOT NULL,

            notes TEXT,

            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (flock_id)
                REFERENCES flocks(id)
                ON DELETE CASCADE

        )
    """)
    # Feed products
    db.execute("""
        CREATE TABLE IF NOT EXISTS feed_products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            unit TEXT NOT NULL DEFAULT 'kg',
            low_stock_level REAL NOT NULL DEFAULT 50,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            UNIQUE(name, user_id)
        )
    """)

    # Feed purchases
    db.execute("""
        CREATE TABLE IF NOT EXISTS feed_purchases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            feed_id INTEGER NOT NULL,
            quantity_kg REAL NOT NULL,
            unit_cost REAL NOT NULL,
            supplier TEXT,
            purchase_date TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (feed_id) REFERENCES feed_products(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # Feed consumption
    db.execute("""
        CREATE TABLE IF NOT EXISTS feed_consumption (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            feed_id INTEGER NOT NULL,
            flock_id INTEGER NOT NULL,
            quantity_kg REAL NOT NULL,
            consumption_date TEXT NOT NULL,
            notes TEXT,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (feed_id) REFERENCES feed_products(id),
            FOREIGN KEY (flock_id) REFERENCES flocks(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    # General farm inventory items
    db.execute("""
        CREATE TABLE IF NOT EXISTS inventory_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_name TEXT NOT NULL,
            category TEXT NOT NULL,
            unit TEXT NOT NULL DEFAULT 'pieces',
            low_stock_level REAL NOT NULL DEFAULT 5,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            UNIQUE(item_name, user_id)
        )
    """)

    # Inventory stock movements
    db.execute("""
        CREATE TABLE IF NOT EXISTS inventory_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL,
            transaction_type TEXT NOT NULL,
            quantity REAL NOT NULL,
            unit_cost REAL NOT NULL DEFAULT 0,
            supplier TEXT,
            transaction_date TEXT NOT NULL,
            notes TEXT,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (item_id) REFERENCES inventory_items(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
# Daily egg production records
    db.execute("""
        CREATE TABLE IF NOT EXISTS egg_production (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            flock_id INTEGER NOT NULL,
            production_date TEXT NOT NULL,
            small_eggs INTEGER NOT NULL DEFAULT 0,
            medium_eggs INTEGER NOT NULL DEFAULT 0,
            large_eggs INTEGER NOT NULL DEFAULT 0,
            extra_large_eggs INTEGER NOT NULL DEFAULT 0,
            broken_eggs INTEGER NOT NULL DEFAULT 0,
            notes TEXT,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (flock_id) REFERENCES flocks(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # Egg sales records
    db.execute("""
        CREATE TABLE IF NOT EXISTS egg_sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            egg_grade TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            customer TEXT,
            sale_date TEXT NOT NULL,
            notes TEXT,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    # CUSTOMERS TABLE
    db.execute("""
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT,
            email TEXT,
            address TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # UPGRADE EXISTING EGG SALES TABLE

    existing_columns = [
        row["name"]
        for row in db.execute(
            "PRAGMA table_info(egg_sales)"
        ).fetchall()
    ]

    new_columns = {
        "customer_id": "INTEGER",
        "quantity_trays": "INTEGER DEFAULT 0",
        "price_per_tray": "REAL DEFAULT 0",
        "total_amount": "REAL DEFAULT 0",
        "amount_paid": "REAL DEFAULT 0",
        "balance": "REAL DEFAULT 0"
    }

    for column, definition in new_columns.items():

        if column not in existing_columns:

            db.execute(
                f"ALTER TABLE egg_sales ADD COLUMN "
                f"{column} {definition}"
            )
    # FINANCIAL RECORDS
    db.execute("""
        CREATE TABLE IF NOT EXISTS financial_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_type TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT,
            amount REAL NOT NULL,
            transaction_date TEXT NOT NULL,
            payment_method TEXT,
            reference_number TEXT,
            notes TEXT,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    # HEALTH AND VACCINATION RECORDS
    db.execute("""
        CREATE TABLE IF NOT EXISTS health_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            flock_id INTEGER NOT NULL,
            record_type TEXT NOT NULL,
            record_date TEXT NOT NULL,
            product_name TEXT,
            dosage TEXT,
            affected_birds INTEGER DEFAULT 0,
            symptoms TEXT,
            action_taken TEXT,
            next_due_date TEXT,
            administered_by TEXT,
            notes TEXT,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (flock_id) REFERENCES flocks(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
   
    db.commit()