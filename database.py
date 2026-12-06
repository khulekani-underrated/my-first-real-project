import sqlite3

def get_db_connection():
    connection = sqlite3.connect("business.db")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.row_factory = sqlite3.Row
    return connection

def initialise_database():
    connection = get_db_connection()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS vehicles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            registration TEXT NOT NULL,
            make TEXT NOT NULL,
            model TEXT NOT NULL,
            year INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_number TEXT UNIQUE NOT NULL,
            vehicle_id INTEGER NOT NULL,
            problem_reported TEXT NOT NULL,
            diagnosis TEXT,
            work_performed TEXT,
            labour_cost REAL DEFAULT 0,
            parts_cost REAL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'Received',
            date_completed TEXT,
            guarantee_months INTEGER DEFAULT 6,
            guarantee_expiry TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (vehicle_id) REFERENCES vehicles(id)
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            payment_method TEXT NOT NULL,
            payment_date TEXT NOT NULL,
            reference TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (job_id) REFERENCES jobs(id)
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL
        )
    """)
    connection.commit()
    connection.close()

def calculate_guarantee_expiry(date_completed, months):
    from datetime import datetime
    from calendar import monthrange
    if not date_completed or not months:
        return None
    try:
        start = datetime.strptime(date_completed, "%Y-%m-%d")
        months = int(months)
    except (ValueError, TypeError):
        return None
    total_month = start.month - 1 + months
    year = start.year + total_month // 12
    month = total_month % 12 + 1
    day = min(start.day, monthrange(year, month)[1])
    return f"{year:04d}-{month:02d}-{day:02d}"

if __name__ == "__main__":
    initialise_database()
    print("Database initialised successfully!")
