import os
import redis
import mysql.connector
from flask import Flask, jsonify, request

app = Flask(__name__)

# --- Redis (lazy initialization) ---
def get_cache():
    if not hasattr(get_cache, '_cache'):
        get_cache._cache = redis.from_url(os.getenv("REDIS_URL", "redis://redis:6379"))
    return get_cache._cache

# --- MySQL Connection Helper ---
def get_db():
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "mydb")
    )

# --- Create Table on Startup ---
def init_db():
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id INT AUTO_INCREMENT PRIMARY KEY,
                text VARCHAR(200) NOT NULL
            )
        """)
        conn.commit()
        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Warning: Could not initialize database: {e}")

init_db()

# --- Routes ---
@app.route("/")
def index():
    return jsonify({"status": "ok", "message": "Hello from Flask + MySQL + Redis!"})


@app.route("/notes", methods=["GET"])
def get_notes():
    # Try Redis cache first
    cache = get_cache()
    cached = cache.get("all_notes")
    if cached:
        return jsonify({"source": "cache", "notes": cached.decode()})

    conn = get_db()
    cursor = conn.cursor(dictionary=True)  # returns rows as dicts
    cursor.execute("SELECT id, text FROM notes")
    notes = cursor.fetchall()
    cursor.close()
    conn.close()

    # Store in Redis for 30 seconds
    cache.setex("all_notes", 30, str(notes))
    return jsonify({"source": "database", "notes": notes})

@app.route("/hello")
def hello():
    return jsonify({"message": "Hello!"})

@app.route("/notes", methods=["POST"])
def add_note():
    text = request.json.get("text", "")
    cache = get_cache()

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO notes (text) VALUES (%s)", (text,))
    conn.commit()
    new_id = cursor.lastrowid       # get the auto-generated ID
    cursor.close()
    conn.close()

    cache.delete("all_notes")      # invalidate cache on write
    return jsonify({"id": new_id, "text": text}), 201


if __name__ == "__main__":
    app.run(debug=True)