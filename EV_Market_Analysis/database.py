"""
Database module for user management and session storage
"""

import sqlite3
import hashlib
import json
from datetime import datetime

DB_PATH = "ev_dashboard.db"

def hash_password(password):
    """Simple password hashing using SHA256"""
    return hashlib.sha256(password.encode()).hexdigest()

def init_database():
    """Initialize SQLite database with users table"""
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Create users table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        email TEXT,
        role TEXT DEFAULT 'viewer',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_login TIMESTAMP
    )
    ''')
    
    # Create user preferences table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS user_preferences (
        user_id INTEGER,
        preference_key TEXT,
        preference_value TEXT,
        FOREIGN KEY (user_id) REFERENCES users (id),
        PRIMARY KEY (user_id, preference_key)
    )
    ''')
    
    # Create saved_views table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS saved_views (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        view_name TEXT,
        filters TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users (id)
    )
    ''')
    
    # Create activity_log table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS activity_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        action TEXT,
        details TEXT,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users (id)
    )
    ''')
    
    # Insert default admin user if not exists
    cursor.execute("SELECT * FROM users WHERE username = 'admin'")
    if not cursor.fetchone():
        hashed = hash_password("admin123")
        cursor.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            ("admin", hashed, "admin")
        )
    
    # Insert demo user
    cursor.execute("SELECT * FROM users WHERE username = 'demo'")
    if not cursor.fetchone():
        hashed = hash_password("demo123")
        cursor.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            ("demo", hashed, "viewer")
        )
    
    conn.commit()
    conn.close()

def verify_user(username, password):
    """Verify user credentials"""
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    password_hash = hash_password(password)
    cursor.execute("SELECT id, password_hash, role FROM users WHERE username = ? AND password_hash = ?", 
                  (username, password_hash))
    result = cursor.fetchone()
    
    conn.close()
    
    if result:
        user_id, stored_hash, role = result
        # Update last login
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE users SET last_login = ? WHERE id = ?", 
                      (datetime.now(), user_id))
        conn.commit()
        conn.close()
        return user_id, role
    
    return None, None

def create_user(username, password, email="", role="viewer"):
    """Create a new user"""
    
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        password_hash = hash_password(password)
        cursor.execute(
            "INSERT INTO users (username, password_hash, email, role) VALUES (?, ?, ?, ?)",
            (username, password_hash, email, role)
        )
        
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        return False

def save_preference(user_id, key, value):
    """Save user preference"""
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute(
        "INSERT OR REPLACE INTO user_preferences (user_id, preference_key, preference_value) VALUES (?, ?, ?)",
        (user_id, key, str(value))
    )
    
    conn.commit()
    conn.close()

def get_preference(user_id, key, default=None):
    """Get user preference"""
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT preference_value FROM user_preferences WHERE user_id = ? AND preference_key = ?",
        (user_id, key)
    )
    result = cursor.fetchone()
    
    conn.close()
    
    if result:
        return result[0]
    return default

def save_view(user_id, view_name, filters):
    """Save a view for user"""
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute(
        "INSERT INTO saved_views (user_id, view_name, filters) VALUES (?, ?, ?)",
        (user_id, view_name, json.dumps(filters))
    )
    
    conn.commit()
    conn.close()

def get_saved_views(user_id):
    """Get user's saved views"""
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT id, view_name, filters, created_at FROM saved_views WHERE user_id = ? ORDER BY created_at DESC",
        (user_id,)
    )
    results = cursor.fetchall()
    
    conn.close()
    
    return results

def log_activity(user_id, action, details=""):
    """Log user activity"""
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute(
        "INSERT INTO activity_log (user_id, action, details) VALUES (?, ?, ?)",
        (user_id, action, details)
    )
    
    conn.commit()
    conn.close()

# Initialize database on module load
init_database()