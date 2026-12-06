import sqlite3
from werkzeug.security import generate_password_hash

# --- CHANGE THESE TWO LINES ---
USERNAME = "bheki"
PASSWORD = "diff&gearbox"
# ------------------------------

connection = sqlite3.connect("business.db")
connection.execute("PRAGMA foreign_keys = ON")

# Hash the password so it's safe
hashed_password = generate_password_hash(PASSWORD)

try:
    connection.execute(
        "INSERT INTO users (username, password_hash) VALUES (?, ?)",
        (USERNAME, hashed_password)
    )
    connection.commit()
    print(f"Successfully created user: {USERNAME}")
except sqlite3.IntegrityError:
    print(f"User {USERNAME} already exists. Updating password...")
    connection.execute(
        "UPDATE users SET password_hash = ? WHERE username = ?",
        (hashed_password, USERNAME)
    )
    connection.commit()
    print(f"Updated password for {USERNAME}.")

connection.close()
