
## bot.py  (PostgreSQL SAFE – FULL FIX, nothing removed)

import telebot
from telebot import types
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
import psycopg2
import time
import os
import logging


# ======================
# DATABASE CONNECTION
# ======================
DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set")
    
def get_conn():
    try:
        c = psycopg2.connect(
            DATABASE_URL,
            connect_timeout=5,
            sslmode="require"
        )
        c.autocommit = True
        return c
    except Exception as e:
        print("❌ DB CONNECT ERROR:", e)
        return None
conn = psycopg2.connect(DATABASE_URL)
conn.autocommit = True
cur = conn.cursor()
# =========================================
# ======================
# WALLET DATABASE CONNECTION
# ======================
WALLET_DATABASE_URL = os.environ.get("WALLET_DATABASE_URL")

if not WALLET_DATABASE_URL:
    raise RuntimeError("WALLET_DATABASE_URL is not set")

def get_wallet_conn():
    try:
        c = psycopg2.connect(
            WALLET_DATABASE_URL,
            connect_timeout=5,
            sslmode="require"
        )
        c.autocommit = True
        return c
    except Exception as e:
        print("❌ WALLET DB CONNECT ERROR:", e)
        return None

# ===== GLOBAL CONNECTION (FOR TABLE CREATION) =====
wallet_conn = psycopg2.connect(WALLET_DATABASE_URL)
wallet_conn.autocommit = True
wallet_cur = wallet_conn.cursor()




# ============================================================
# ALL CHAT DATABASE CONNECTION
# ============================================================

ALL_CHAT_DATABASE_URL = os.environ.get(
    "ALL_CHAT_DATABASE_URL"
)

if not ALL_CHAT_DATABASE_URL:
    raise RuntimeError(
        "❌ ALL_CHAT_DATABASE_URL is not set"
    )


def get_all_chat_db_conn():

    try:

        chat_conn = psycopg2.connect(
            ALL_CHAT_DATABASE_URL,
            connect_timeout=10,
            sslmode="require"
        )

        chat_conn.autocommit = False

        return chat_conn

    except Exception as e:

        print(
            "❌ ALL CHAT DATABASE CONNECTION ERROR:",
            repr(e)
        )

        raise


# ============================================================
# ALL CHAT DATABASE CONNECTION READY
# ============================================================



# ============================================================
# BACK DATABASE CONNECTION
# ============================================================

BACK_DB_URL = os.environ.get("BACK_DB_URL")

if not BACK_DB_URL:
    raise RuntimeError(
        "❌ BACK_DB_URL is not set"
    )


def get_back_db_conn():

    try:

        back_conn = psycopg2.connect(
            BACK_DB_URL,
            connect_timeout=10,
            sslmode="require"
        )

        back_conn.autocommit = False

        return back_conn

    except Exception as e:

        print(
            "❌ BACK DATABASE CONNECTION ERROR:",
            repr(e)
        )

        raise


# ============================================================
# BACK  DB DATABASE CONNECTION READY
# ============================================================




# ==========================================
# ENSURE MOVIES_NAME TABLE
# AUTO CREATE + AUTO MIGRATION
# ==========================================

def ensure_movies_name_table():
    conn = None
    cur = None

    try:
        conn = get_conn()
        cur = conn.cursor()

        # 1. CREATE TABLE IF NOT EXISTS
        cur.execute("""
            CREATE TABLE IF NOT EXISTS movies_name (
                id BIGSERIAL PRIMARY KEY,
                group_key TEXT UNIQUE NOT NULL,
                original_title TEXT,
                release_year INTEGER,
                lead_actors TEXT
            )
        """)

        # 2. ENSURE ALL COLUMNS EXIST
        cur.execute("""
            ALTER TABLE movies_name
            ADD COLUMN IF NOT EXISTS group_key TEXT
        """)

        cur.execute("""
            ALTER TABLE movies_name
            ADD COLUMN IF NOT EXISTS original_title TEXT
        """)

        cur.execute("""
            ALTER TABLE movies_name
            ADD COLUMN IF NOT EXISTS release_year INTEGER
        """)

        cur.execute("""
            ALTER TABLE movies_name
            ADD COLUMN IF NOT EXISTS lead_actors TEXT
        """)

        # 3. FIX EMPTY GROUP KEYS IN OLD RECORDS
        # Legacy values are temporary and unique per row.
        cur.execute("""
            UPDATE movies_name
            SET group_key = 'LEGACY_' || id::TEXT
            WHERE group_key IS NULL OR TRIM(group_key) = ''
        """)

        # 4. FIX DUPLICATE GROUP KEYS
        cur.execute("""
            WITH duplicates AS (
                SELECT id,
                       ROW_NUMBER() OVER (
                           PARTITION BY group_key
                           ORDER BY id
                       ) AS rn
                FROM movies_name
            )
            UPDATE movies_name AS m
            SET group_key = 'LEGACY_' || m.id::TEXT
            FROM duplicates AS d
            WHERE m.id = d.id
              AND d.rn > 1
        """)

        # 5. ENSURE UNIQUE + NOT NULL
        cur.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_movies_name_group_key_unique
            ON movies_name(group_key)
        """)

        cur.execute("""
            ALTER TABLE movies_name
            ALTER COLUMN group_key SET NOT NULL
        """)

        conn.commit()

        print("✅ MOVIES_NAME TABLE VERIFIED SUCCESSFULLY")

        try:
            bot.send_message(
                ADMIN_ID,
                "✅ MOVIES_NAME DATABASE FIX SUCCESSFUL\n"
                "All required columns have been verified."
            )
        except Exception:
            pass

    except Exception as e:

        if conn:
            try:
                conn.rollback()
            except Exception:
                pass

        print("❌ MOVIES_NAME TABLE MIGRATION ERROR:", e)

        try:
            bot.send_message(
                ADMIN_ID,
                f"❌ MOVIES_NAME TABLE AUTO FIX ERROR:\n{e}"
            )
        except Exception:
            pass

    finally:
        if cur:
            try:
                cur.close()
            except Exception:
                pass

        if conn:
            try:
                conn.close()
            except Exception:
                pass


# ==========================================
# RUN AUTOMATICALLY WHEN BOT STARTS
# ==========================================
ensure_movies_name_table()




# =============================
# ENSURE BOT_ORDER_ITEMS TABLE STRUCTURE
# =============================

def ensure_bot_order_items_table():

    chat_conn = None

    try:
        # Create a fresh All Chat DB connection
        chat_conn = get_all_chat_db_conn()
        chat_cur = chat_conn.cursor()

        # Create table if it does not exist
        chat_cur.execute("""
            CREATE TABLE IF NOT EXISTS bot_order_items (
                id BIGSERIAL PRIMARY KEY,

                order_id TEXT NOT NULL
                    REFERENCES bot_order(id)
                    ON DELETE CASCADE,

                item_id INTEGER NOT NULL,

                file_id TEXT,

                price INTEGER DEFAULT 0,

                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                UNIQUE(order_id, item_id)
            )
        """)

        def ensure_column(column_name, column_type):

            chat_cur.execute("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = current_schema()
                  AND table_name = 'bot_order_items'
                  AND column_name = %s
            """, (column_name,))

            if not chat_cur.fetchone():

                chat_cur.execute(
                    f"ALTER TABLE bot_order_items ADD COLUMN {column_name} {column_type}"
                )

                print(
                    f"✅ bot_order_items column '{column_name}' added"
                )

            else:
                print(
                    f"✅ bot_order_items column '{column_name}' already exists — SKIPPED"
                )

        # Required column
        ensure_column("file_name", "TEXT")

        chat_conn.commit()

        print(
            "✅ BOT_ORDER_ITEMS TABLE STRUCTURE VERIFIED SUCCESSFULLY"
        )

    except Exception as e:

        if chat_conn:
            chat_conn.rollback()

        print(
            "❌ BOT_ORDER_ITEMS MIGRATION ERROR:",
            repr(e)
        )

        logging.exception(
            "BOT_ORDER_ITEMS MIGRATION FAILED"
        )

        raise

    finally:

        if chat_conn:
            chat_conn.close()


# =============================



# =============================
# ENSURE BOT_ORDER TABLE STRUCTURE
# =============================

def ensure_bot_order_table():

    chat_conn = None

    try:
        # Create a fresh All Chat DB connection
        chat_conn = get_all_chat_db_conn()
        chat_cur = chat_conn.cursor()

        # Create table if it does not exist
        chat_cur.execute("""
            CREATE TABLE IF NOT EXISTS bot_order (
                id TEXT PRIMARY KEY,
                user_id BIGINT,
                movie_id INTEGER,
                item_id INTEGER,
                amount INTEGER,
                paid INTEGER DEFAULT 0,
                pay_ref TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                type VARCHAR(20) DEFAULT 'film'
            )
        """)

        def ensure_column(column_name, column_type):

            chat_cur.execute("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = current_schema()
                  AND table_name = 'bot_order'
                  AND column_name = %s
            """, (column_name,))

            if not chat_cur.fetchone():

                chat_cur.execute(
                    f"ALTER TABLE bot_order ADD COLUMN {column_name} {column_type}"
                )

                print(f"✅ bot_order column '{column_name}' added")

            else:
                print(f"✅ bot_order column '{column_name}' already exists")

        # Required columns
        ensure_column("task_id", "UUID")
        ensure_column("group_key", "TEXT")
        ensure_column("selected_movie_title", "TEXT")
        ensure_column("selected_movie_year", "INTEGER")
        ensure_column("checker_chat_id", "BIGINT")
        ensure_column("checker_message_id", "BIGINT")

        chat_conn.commit()

        print("✅ BOT_ORDER TABLE STRUCTURE VERIFIED SUCCESSFULLY")

    except Exception as e:

        if chat_conn:
            chat_conn.rollback()

        print("❌ BOT_ORDER MIGRATION ERROR:", repr(e))
        logging.exception("BOT_ORDER MIGRATION FAILED")

        raise

    finally:

        if chat_conn:
            chat_conn.close()


# =============================
# RUN MIGRATION ONCE AT STARTUP
# =============================

ensure_bot_order_table()

# RUN MIGRATION ONCE AT STARTUP
# =============================

ensure_bot_order_items_table()


#=== Farko

def ensure_items_table():
    conn = None
    try:
        conn = get_conn()
        cur = conn.cursor()

        # 1️⃣ Create table if not exists
        cur.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id SERIAL PRIMARY KEY,
                title TEXT,
                price INTEGER,
                file_id TEXT,
                file_name TEXT,
                group_key TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                channel_msg_id INTEGER,
                channel_username TEXT
            )
        """)
        conn.commit()

        # 2️⃣ Add column directly safely
        cur.execute("""
            ALTER TABLE items 
            ADD COLUMN IF NOT EXISTS cashback_amount INTEGER DEFAULT 0;
        """)
        conn.commit()

        cur.close()
        print("✅ items table structure verified successfully")

    except Exception as e:
        if conn:
            conn.rollback()
        print("❌ ITEMS TABLE MIGRATION ERROR:", e)
    finally:
        if conn:
            conn.close()

# Gudanar da shi gilma lokacin da script ta tashi
try:
    ensure_items_table()
except Exception as e:
    print("Migration Execution Error:", e)

#=== Karshe
# =============================
# ENSURE ITEMS TABLE
# =============================
def ensure_items_table():
    try:
        conn = get_conn()
        cur = conn.cursor()

        # 1️⃣ Create table if not exists
        cur.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id SERIAL PRIMARY KEY,
                title TEXT,
                price INTEGER,
                file_id TEXT,
                file_name TEXT,
                group_key TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                channel_msg_id INTEGER,
                channel_username TEXT
            )
        """)

        # 2️⃣ Ensure cashback_amount column exists
        cur.execute("""
            SELECT column_name FROM information_schema.columns
            WHERE table_name='items'
            AND column_name='cashback_amount'
        """)
        if not cur.fetchone():
            cur.execute("ALTER TABLE items ADD COLUMN cashback_amount INTEGER DEFAULT 0")

        conn.commit()
        cur.close()
        conn.close()

        print("✅ items table structure verified successfully")

    except Exception as e:
        print("❌ ITEMS TABLE MIGRATION ERROR:", e)

# AUTO DB FIX: ENSURE invite_link COLUMN
# ==========================================
def ensure_vip_invite_column():
    try:
        conn = get_conn()
        cur = conn.cursor()

        # Check if column exists
        cur.execute("""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name='vip_members'
            AND column_name='invite_link'
        """)
        exists = cur.fetchone()

        if not exists:
            cur.execute("""
                ALTER TABLE vip_members
                ADD COLUMN invite_link TEXT DEFAULT NULL
            """)
            conn.commit()

            try:
                bot.send_message(ADMIN_ID, "✅ invite_link column created successfully.")
            except:
                pass
        else:
            try:
                bot.send_message(ADMIN_ID, "ℹ invite_link column already exists.")
            except:
                pass

        cur.close()
        conn.close()

    except Exception as e:
        try:
            bot.send_message(ADMIN_ID, f"❌ DB AUTO FIX ERROR:\n{e}")
        except:
            pass


# Run immediately on startup
ensure_vip_invite_column()


# ============================================
# VIP TABLE AUTO STRUCTURE FIX (RUN ON START)
# ============================================

def ensure_vip_table_structure():
    try:
        conn = get_conn()
        cur = conn.cursor()

        print("🔍 Checking VIP table structure...")

        # ================= CHECK TABLE =================
        cur.execute("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_name = 'vip_members'
            )
        """)
        table_exists = cur.fetchone()[0]

        if not table_exists:
            print("⚠️ vip_members table not found. Creating it...")

            cur.execute("""
                CREATE TABLE vip_members (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT UNIQUE NOT NULL,
                    order_id TEXT,
                    join_date TIMESTAMP,
                    expire_at TIMESTAMP,
                    status TEXT DEFAULT 'active',
                    warn1_sent BOOLEAN DEFAULT FALSE,
                    warn2_sent BOOLEAN DEFAULT FALSE,
                    payment_date TIMESTAMP DEFAULT NOW()
                )
            """)

            conn.commit()
            print("✅ vip_members table created.")

        else:
            print("✅ vip_members table exists. Checking columns...")

            # ================= CHECK COLUMNS =================
            cur.execute("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_name='vip_members'
            """)
            existing_cols = [r[0] for r in cur.fetchall()]

            def add_column(query, col_name):
                if col_name not in existing_cols:
                    print(f"⚠️ Adding missing column: {col_name}")
                    cur.execute(query)

            add_column(
                "ALTER TABLE vip_members ADD COLUMN order_id TEXT",
                "order_id"
            )

            add_column(
                "ALTER TABLE vip_members ADD COLUMN join_date TIMESTAMP",
                "join_date"
            )

            add_column(
                "ALTER TABLE vip_members ADD COLUMN expire_at TIMESTAMP",
                "expire_at"
            )

            add_column(
                "ALTER TABLE vip_members ADD COLUMN status TEXT DEFAULT 'active'",
                "status"
            )

            add_column(
                "ALTER TABLE vip_members ADD COLUMN warn1_sent BOOLEAN DEFAULT FALSE",
                "warn1_sent"
            )

            add_column(
                "ALTER TABLE vip_members ADD COLUMN warn2_sent BOOLEAN DEFAULT FALSE",
                "warn2_sent"
            )

            add_column(
                "ALTER TABLE vip_members ADD COLUMN payment_date TIMESTAMP DEFAULT NOW()",
                "payment_date"
            )

            conn.commit()
            print("✅ VIP table structure verified.")

        cur.close()
        conn.close()

    except Exception as e:
        print("❌ VIP STRUCTURE CHECK FAILED:", e)


# Run automatically when app starts
ensure_vip_table_structure()


# =============================
# ENSURE VIP MEMBERS TABLE
# =============================
def ensure_vip_members_table():
    try:
        # 1️⃣ Create table if not exists
        cur.execute("""
            CREATE TABLE IF NOT EXISTS vip_members (
                id SERIAL PRIMARY KEY,
                user_id BIGINT UNIQUE NOT NULL
            )
        """)

        # 2️⃣ Ensure order_id column
        cur.execute("""
            SELECT column_name FROM information_schema.columns
            WHERE table_name='vip_members'
            AND column_name='order_id'
        """)
        if not cur.fetchone():
            cur.execute("ALTER TABLE vip_members ADD COLUMN order_id TEXT")

        # 3️⃣ Ensure join_date column
        cur.execute("""
            SELECT column_name FROM information_schema.columns
            WHERE table_name='vip_members'
            AND column_name='join_date'
        """)
        if not cur.fetchone():
            cur.execute("ALTER TABLE vip_members ADD COLUMN join_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP")

        # 4️⃣ Ensure expire_at column
        cur.execute("""
            SELECT column_name FROM information_schema.columns
            WHERE table_name='vip_members'
            AND column_name='expire_at'
        """)
        if not cur.fetchone():
            cur.execute("ALTER TABLE vip_members ADD COLUMN expire_at TIMESTAMP")

        # 5️⃣ Ensure status column
        cur.execute("""
            SELECT column_name FROM information_schema.columns
            WHERE table_name='vip_members'
            AND column_name='status'
        """)
        if not cur.fetchone():
            cur.execute("ALTER TABLE vip_members ADD COLUMN status VARCHAR(20) DEFAULT 'active'")

        print("✅ vip_members table structure verified")

    except Exception as e:
        print("❌ VIP MEMBERS MIGRATION ERROR:", e)


# 🔥 Run at startup
ensure_vip_members_table()
# =============================
# ENSURE VIP MEMBERS TABLE
# =============================
def ensure_vip_members_table():
    try:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS vip_members (
                id SERIAL PRIMARY KEY,
                user_id BIGINT UNIQUE NOT NULL
            )
        """)

        # Helper function
        def ensure_column(column_name, column_type):
            cur.execute("""
                SELECT column_name FROM information_schema.columns
                WHERE table_name='vip_members'
                AND column_name=%s
            """, (column_name,))
            if not cur.fetchone():
                cur.execute(f"ALTER TABLE vip_members ADD COLUMN {column_name} {column_type}")

        # Required columns
        ensure_column("order_id", "TEXT")
        ensure_column("join_date", "TIMESTAMP")
        ensure_column("expire_at", "TIMESTAMP")
        ensure_column("status", "VARCHAR(20) DEFAULT 'active'")
        ensure_column("warn1_sent", "BOOLEAN DEFAULT FALSE")
        ensure_column("warn2_sent", "BOOLEAN DEFAULT FALSE")
        ensure_column("payment_date", "TIMESTAMP")

        print("✅ vip_members table structure verified")

    except Exception as e:
        print("❌ VIP MEMBERS MIGRATION ERROR:", e)

# =============================
# ENSURE ORDERS TABLE STRUCTURE
# =============================
def ensure_orders_columns():
    try:
        cur.execute("""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name='orders'
              AND column_name='type'
        """)
        exists = cur.fetchone()

        if not exists:
            cur.execute("ALTER TABLE orders ADD COLUMN type VARCHAR(20) DEFAULT 'film'")
            print("✅ Column 'type' added successfully")
        else:
            print("✅ Column 'type' already exists")

    except Exception as e:
        print("❌ MIGRATION ERROR:", e)


# 🔥 Run migration once at startup
ensure_orders_columns()




# ======================
# GLOBAL STATES
# ======================
TRANSFER_STAGE = {}
admin_states = {}
last_menu_msg = {}
last_category_msg = {}
last_allfilms_msg = {}
allfilms_sessions = {}
cart_sessions = {}
series_sessions = {}
user_states = {}
active_links = {}





# ============================================================
# ALL CHAT DATABASE TABLES
# SHARED BY ALGAITABOT AND ALL WORKERS
# ============================================================

chat_conn = get_all_chat_db_conn()
chat_cur = chat_conn.cursor()


# ================= WORKERS TABLE =================

chat_cur.execute("""
CREATE TABLE IF NOT EXISTS workers (
    worker_id TEXT PRIMARY KEY,
    bot_username TEXT,
    bot_name TEXT,
    status VARCHAR(30) DEFAULT 'offline',
    capabilities JSONB DEFAULT '{}'::jsonb,
    current_task_id UUID,
    last_heartbeat TIMESTAMPTZ,
    last_started_at TIMESTAMPTZ,
    last_stopped_at TIMESTAMPTZ,
    total_tasks INTEGER DEFAULT 0,
    successful_tasks INTEGER DEFAULT 0,
    failed_tasks INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
)
""")


# ================= CUSTOMERS TABLE =================

chat_cur.execute("""
CREATE TABLE IF NOT EXISTS customers (
    user_id BIGINT PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    last_name TEXT,
    real_name TEXT,
    preferred_name TEXT,
    preferred_name_consent BOOLEAN DEFAULT FALSE,
    preferred_language VARCHAR(20) DEFAULT 'ha',
    detected_language VARCHAR(20) DEFAULT 'ha',
    language_mode VARCHAR(20) DEFAULT 'AUTO',
    language_updated_at TIMESTAMPTZ,
    first_seen_at TIMESTAMPTZ DEFAULT NOW(),
    last_interaction_at TIMESTAMPTZ,
    last_session_started_at TIMESTAMPTZ,
    last_session_ended_at TIMESTAMPTZ,
    total_messages BIGINT DEFAULT 0,
    is_blocked BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
)
""")


# ================= TASKS TABLE =================

chat_cur.execute("""
CREATE TABLE IF NOT EXISTS tasks (
    task_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id BIGINT NOT NULL
        REFERENCES customers(user_id)
        ON DELETE CASCADE,
    task_type VARCHAR(100) NOT NULL,
    status VARCHAR(30) DEFAULT 'pending',
    priority INTEGER DEFAULT 5,
    assigned_worker TEXT
        REFERENCES workers(worker_id)
        ON DELETE SET NULL,
    payload JSONB DEFAULT '{}'::jsonb,
    result_json JSONB DEFAULT '{}'::jsonb,
    error_message TEXT,
    attempts INTEGER DEFAULT 0,
    max_attempts INTEGER DEFAULT 5,
    lease_until TIMESTAMPTZ,
    heartbeat_at TIMESTAMPTZ,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
)
""")


# ================= CHAT MESSAGES TABLE =================

chat_cur.execute("""
CREATE TABLE IF NOT EXISTS chat_messages (
    id BIGSERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL
        REFERENCES customers(user_id)
        ON DELETE CASCADE,
    task_id UUID
        REFERENCES tasks(task_id)
        ON DELETE SET NULL,
    telegram_chat_id BIGINT,
    telegram_message_id BIGINT,
    reply_to_message_id BIGINT,
    direction VARCHAR(20) NOT NULL,
    sender_type VARCHAR(20) NOT NULL,
    message_type VARCHAR(50) DEFAULT 'text',
    content TEXT,
    file_id TEXT,
    file_unique_id TEXT,
    file_name TEXT,
    mime_type TEXT,
    file_size BIGINT,
    storage_channel_id BIGINT,
    storage_message_id BIGINT,
    language_code VARCHAR(20),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    expires_at TIMESTAMPTZ
        DEFAULT (NOW() + INTERVAL '12 hours'),
    telegram_deleted BOOLEAN DEFAULT FALSE,
    deleted_at TIMESTAMPTZ
)
""")


# ================= CHAT MESSAGES INDEXES =================

chat_cur.execute("""
CREATE INDEX IF NOT EXISTS idx_chat_messages_user
ON chat_messages(user_id, created_at DESC)
""")

chat_cur.execute("""
CREATE INDEX IF NOT EXISTS idx_chat_messages_expiry
ON chat_messages(expires_at)
""")

chat_cur.execute("""
CREATE INDEX IF NOT EXISTS idx_chat_messages_task
ON chat_messages(task_id)
""")

chat_cur.execute("""
CREATE INDEX IF NOT EXISTS idx_chat_messages_telegram
ON chat_messages(telegram_chat_id, telegram_message_id)
""")


# ================= TASKS INDEXES =================

chat_cur.execute("""
CREATE INDEX IF NOT EXISTS idx_tasks_status_priority
ON tasks(status, priority DESC, created_at)
""")

chat_cur.execute("""
CREATE INDEX IF NOT EXISTS idx_tasks_worker
ON tasks(assigned_worker, status)
""")

chat_cur.execute("""
CREATE INDEX IF NOT EXISTS idx_tasks_user
ON tasks(user_id, created_at DESC)
""")


# ================= WORKERS INDEX =================

chat_cur.execute("""
CREATE INDEX IF NOT EXISTS idx_workers_status
ON workers(status)
""")


# ================= CUSTOMERS INDEX =================

chat_cur.execute("""
CREATE INDEX IF NOT EXISTS idx_customers_last_interaction
ON customers(last_interaction_at)
""")





# ================= MOVIES NAME TABLE =================

chat_cur.execute("""
CREATE TABLE IF NOT EXISTS movies_name (
    id BIGSERIAL PRIMARY KEY,
    group_key TEXT UNIQUE,
    original_title TEXT,
    release_year INTEGER,
    lead_actors TEXT
)
""")

# Ensure all required columns exist even if the table
# was previously created with an incomplete structure.

chat_cur.execute("""
ALTER TABLE movies_name
ADD COLUMN IF NOT EXISTS id BIGSERIAL
""")

chat_cur.execute("""
ALTER TABLE movies_name
ADD COLUMN IF NOT EXISTS group_key TEXT
""")

chat_cur.execute("""
ALTER TABLE movies_name
ADD COLUMN IF NOT EXISTS original_title TEXT
""")

chat_cur.execute("""
ALTER TABLE movies_name
ADD COLUMN IF NOT EXISTS release_year INTEGER
""")

chat_cur.execute("""
ALTER TABLE movies_name
ADD COLUMN IF NOT EXISTS lead_actors TEXT
""")

chat_cur.execute("""
CREATE UNIQUE INDEX IF NOT EXISTS idx_movies_name_group_key
ON movies_name (group_key)
""")



# =========================
# BOT_ORDER TABLE
# =========================

chat_cur.execute("""
CREATE TABLE IF NOT EXISTS bot_order (
    id TEXT PRIMARY KEY,
    user_id BIGINT,
    movie_id INTEGER,
    item_id INTEGER,
    amount INTEGER,
    paid INTEGER DEFAULT 0,
    pay_ref TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    type VARCHAR(20) DEFAULT 'film',

    -- AI TASK CONNECTION
    task_id UUID,

    -- SELECTED MOVIE INFORMATION
    group_key TEXT,
    selected_movie_title TEXT,
    selected_movie_year INTEGER,

    -- MOVIE CHECKER MESSAGE INFORMATION
    checker_chat_id BIGINT,
    checker_message_id BIGINT
)
""")


# =========================
# ADD NEW COLUMNS TO EXISTING TABLE
# =========================

chat_cur.execute("""
ALTER TABLE bot_order
ADD COLUMN IF NOT EXISTS task_id UUID
""")

chat_cur.execute("""
ALTER TABLE bot_order
ADD COLUMN IF NOT EXISTS group_key TEXT
""")

chat_cur.execute("""
ALTER TABLE bot_order
ADD COLUMN IF NOT EXISTS selected_movie_title TEXT
""")

chat_cur.execute("""
ALTER TABLE bot_order
ADD COLUMN IF NOT EXISTS selected_movie_year INTEGER
""")

chat_cur.execute("""
ALTER TABLE bot_order
ADD COLUMN IF NOT EXISTS checker_chat_id BIGINT
""")

chat_cur.execute("""
ALTER TABLE bot_order
ADD COLUMN IF NOT EXISTS checker_message_id BIGINT
""")



# =========================
# BOT_ORDER_ITEMS TABLE
# =========================

chat_cur.execute("""
CREATE TABLE IF NOT EXISTS bot_order_items (
    id BIGSERIAL PRIMARY KEY,

    order_id TEXT NOT NULL
        REFERENCES bot_order(id)
        ON DELETE CASCADE,

    item_id INTEGER NOT NULL,

    file_id TEXT,

    file_name TEXT,

    price INTEGER DEFAULT 0,

    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(order_id, item_id)
)
""")


# ================= USER ACCESS CONTROL TABLE =================

chat_cur.execute("""
CREATE TABLE IF NOT EXISTS public.user_access_control (
    id BIGSERIAL PRIMARY KEY,
    control_type TEXT NOT NULL,
    user_id BIGINT,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    restriction_type TEXT,
    blocked_until TIMESTAMPTZ,
    reason TEXT,
    bot_mode TEXT DEFAULT 'ON',
    response_mode TEXT DEFAULT 'NOTIFY',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),

    CONSTRAINT user_access_control_type_check
    CHECK (control_type IN ('USER', 'GLOBAL')),

    CONSTRAINT user_access_control_status_check
    CHECK (status IN ('ACTIVE', 'BLOCKED', 'OFF')),

    CONSTRAINT user_access_control_restriction_check
    CHECK (
        restriction_type IS NULL
        OR restriction_type IN ('TEMPORARY', 'PERMANENT')
    ),

    CONSTRAINT user_access_control_bot_mode_check
    CHECK (bot_mode IN ('ON', 'OFF')),

    CONSTRAINT user_access_control_response_check
    CHECK (response_mode IN ('NOTIFY', 'SILENT'))
)
""")

chat_cur.execute("""
CREATE UNIQUE INDEX IF NOT EXISTS
user_access_control_global_unique
ON public.user_access_control (control_type)
WHERE control_type = 'GLOBAL'
""")

chat_cur.execute("""
CREATE UNIQUE INDEX IF NOT EXISTS
user_access_control_user_unique
ON public.user_access_control (user_id)
WHERE control_type = 'USER'
""")

chat_cur.execute("""
CREATE INDEX IF NOT EXISTS
user_access_control_blocked_until_idx
ON public.user_access_control (blocked_until)
""")


# ================= SAVE ALL CHAT TABLES =================

chat_conn.commit()

chat_cur.close()
chat_conn.close()

print("✅ ALL CHAT DATABASE TABLES CREATED SUCCESSFULLY")





# ============================================================
# BACK DATABASE - ALL 11 TABLES
# SHARED BACKUP STRUCTURE
# TARGET: BACK_DB ONLY
# ============================================================

back_conn = None
back_cur = None

try:

    # --------------------------------------------------------
    # CONNECT TO BACK DB ONLY
    # --------------------------------------------------------

    back_conn = get_back_db_conn()

    if back_conn is None:
        raise RuntimeError("BACK DB connection returned None")

    back_cur = back_conn.cursor()

    # Prevent simultaneous schema initialization
    # by multiple bot instances.
    back_cur.execute(
        "SELECT pg_advisory_xact_lock(%s)",
        (7348291056712347,)
    )

    # ========================================================
    # 1. WORKERS TABLE
    # ========================================================

    back_cur.execute("""
    CREATE TABLE IF NOT EXISTS workers (
        worker_id TEXT PRIMARY KEY,
        bot_username TEXT,
        bot_name TEXT,
        status VARCHAR(30) DEFAULT 'offline',
        capabilities JSONB DEFAULT '{}'::jsonb,
        current_task_id UUID,
        last_heartbeat TIMESTAMPTZ,
        last_started_at TIMESTAMPTZ,
        last_stopped_at TIMESTAMPTZ,
        total_tasks INTEGER DEFAULT 0,
        successful_tasks INTEGER DEFAULT 0,
        failed_tasks INTEGER DEFAULT 0,
        created_at TIMESTAMPTZ DEFAULT NOW(),
        updated_at TIMESTAMPTZ DEFAULT NOW()
    )
    """)

    # ========================================================
    # 2. CUSTOMERS TABLE
    # ========================================================

    back_cur.execute("""
    CREATE TABLE IF NOT EXISTS customers (
        user_id BIGINT PRIMARY KEY,
        username TEXT,
        first_name TEXT,
        last_name TEXT,
        real_name TEXT,
        preferred_name TEXT,
        preferred_name_consent BOOLEAN DEFAULT FALSE,
        preferred_language VARCHAR(20) DEFAULT 'ha',
        detected_language VARCHAR(20) DEFAULT 'ha',
        language_mode VARCHAR(20) DEFAULT 'AUTO',
        language_updated_at TIMESTAMPTZ,
        first_seen_at TIMESTAMPTZ DEFAULT NOW(),
        last_interaction_at TIMESTAMPTZ,
        last_session_started_at TIMESTAMPTZ,
        last_session_ended_at TIMESTAMPTZ,
        total_messages BIGINT DEFAULT 0,
        is_blocked BOOLEAN DEFAULT FALSE,
        created_at TIMESTAMPTZ DEFAULT NOW(),
        updated_at TIMESTAMPTZ DEFAULT NOW()
    )
    """)

    # ========================================================
    # 3. TASKS TABLE
    # ========================================================

    back_cur.execute("""
    CREATE TABLE IF NOT EXISTS tasks (
        task_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        user_id BIGINT NOT NULL
            REFERENCES customers(user_id)
            ON DELETE CASCADE,
        task_type VARCHAR(100) NOT NULL,
        status VARCHAR(30) DEFAULT 'pending',
        priority INTEGER DEFAULT 5,
        assigned_worker TEXT
            REFERENCES workers(worker_id)
            ON DELETE SET NULL,
        payload JSONB DEFAULT '{}'::jsonb,
        result_json JSONB DEFAULT '{}'::jsonb,
        error_message TEXT,
        attempts INTEGER DEFAULT 0,
        max_attempts INTEGER DEFAULT 5,
        lease_until TIMESTAMPTZ,
        heartbeat_at TIMESTAMPTZ,
        started_at TIMESTAMPTZ,
        completed_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ DEFAULT NOW(),
        updated_at TIMESTAMPTZ DEFAULT NOW()
    )
    """)

    # ========================================================
    # 4. CHAT MESSAGES TABLE
    # ========================================================

    back_cur.execute("""
    CREATE TABLE IF NOT EXISTS chat_messages (
        id BIGSERIAL PRIMARY KEY,
        user_id BIGINT NOT NULL
            REFERENCES customers(user_id)
            ON DELETE CASCADE,
        task_id UUID
            REFERENCES tasks(task_id)
            ON DELETE SET NULL,
        telegram_chat_id BIGINT,
        telegram_message_id BIGINT,
        reply_to_message_id BIGINT,
        direction VARCHAR(20) NOT NULL,
        sender_type VARCHAR(20) NOT NULL,
        message_type VARCHAR(50) DEFAULT 'text',
        content TEXT,
        file_id TEXT,
        file_unique_id TEXT,
        file_name TEXT,
        mime_type TEXT,
        file_size BIGINT,
        storage_channel_id BIGINT,
        storage_message_id BIGINT,
        language_code VARCHAR(20),
        created_at TIMESTAMPTZ DEFAULT NOW(),
        expires_at TIMESTAMPTZ
            DEFAULT (NOW() + INTERVAL '12 hours'),
        telegram_deleted BOOLEAN DEFAULT FALSE,
        deleted_at TIMESTAMPTZ
    )
    """)

    # ========================================================
    # 5. MOVIES NAME TABLE
    # ========================================================

    back_cur.execute("""
    CREATE TABLE IF NOT EXISTS movies_name (
        id BIGSERIAL PRIMARY KEY,
        group_key TEXT UNIQUE,
        original_title TEXT,
        release_year INTEGER,
        lead_actors TEXT
    )
    """)

    back_cur.execute("""
    ALTER TABLE movies_name
    ADD COLUMN IF NOT EXISTS id BIGSERIAL
    """)

    back_cur.execute("""
    ALTER TABLE movies_name
    ADD COLUMN IF NOT EXISTS group_key TEXT
    """)

    back_cur.execute("""
    ALTER TABLE movies_name
    ADD COLUMN IF NOT EXISTS original_title TEXT
    """)

    back_cur.execute("""
    ALTER TABLE movies_name
    ADD COLUMN IF NOT EXISTS release_year INTEGER
    """)

    back_cur.execute("""
    ALTER TABLE movies_name
    ADD COLUMN IF NOT EXISTS lead_actors TEXT
    """)

    back_cur.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS idx_movies_name_group_key
    ON movies_name (group_key)
    """)

    # ========================================================
    # 6. BOT ORDER TABLE
    # ========================================================

    back_cur.execute("""
    CREATE TABLE IF NOT EXISTS bot_order (
        id TEXT PRIMARY KEY,
        user_id BIGINT,
        movie_id INTEGER,
        item_id INTEGER,
        amount INTEGER,
        paid INTEGER DEFAULT 0,
        pay_ref TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        type VARCHAR(20) DEFAULT 'film',

        task_id UUID,

        group_key TEXT,
        selected_movie_title TEXT,
        selected_movie_year INTEGER,

        checker_chat_id BIGINT,
        checker_message_id BIGINT
    )
    """)

    back_cur.execute("""
    ALTER TABLE bot_order
    ADD COLUMN IF NOT EXISTS task_id UUID
    """)

    back_cur.execute("""
    ALTER TABLE bot_order
    ADD COLUMN IF NOT EXISTS group_key TEXT
    """)

    back_cur.execute("""
    ALTER TABLE bot_order
    ADD COLUMN IF NOT EXISTS selected_movie_title TEXT
    """)

    back_cur.execute("""
    ALTER TABLE bot_order
    ADD COLUMN IF NOT EXISTS selected_movie_year INTEGER
    """)

    back_cur.execute("""
    ALTER TABLE bot_order
    ADD COLUMN IF NOT EXISTS checker_chat_id BIGINT
    """)

    back_cur.execute("""
    ALTER TABLE bot_order
    ADD COLUMN IF NOT EXISTS checker_message_id BIGINT
    """)

    # ========================================================
    # 7. BOT ORDER ITEMS TABLE
    # ========================================================

    back_cur.execute("""
    CREATE TABLE IF NOT EXISTS bot_order_items (
        id BIGSERIAL PRIMARY KEY,

        order_id TEXT NOT NULL
            REFERENCES bot_order(id)
            ON DELETE CASCADE,

        item_id INTEGER NOT NULL,

        file_id TEXT,

        file_name TEXT,

        price INTEGER DEFAULT 0,

        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

        UNIQUE(order_id, item_id)
    )
    """)

    # ========================================================
    # 8. BOT ORDER PAYMENT MESSAGES TABLE
    # ========================================================

    back_cur.execute("""
    CREATE TABLE IF NOT EXISTS bot_order_payment_messages (
        order_id TEXT NOT NULL,
        user_id BIGINT NOT NULL,
        message_id BIGINT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL,
        deleted_at TIMESTAMPTZ
    )
    """)

    # ========================================================
    # 9. BOX OFFICE MOVIES TABLE
    # ========================================================

    back_cur.execute("""
    CREATE TABLE IF NOT EXISTS box_office_movies (
        id BIGSERIAL PRIMARY KEY,
        movie_name_year TEXT NOT NULL,
        added_by BIGINT,
        created_at TIMESTAMPTZ DEFAULT NOW()
    )
    """)

    back_cur.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS
    idx_box_office_movies_name_year
    ON box_office_movies (LOWER(TRIM(movie_name_year)))
    """)

    # ========================================================
    # 10. MODELS TABLE
    # ========================================================

    back_cur.execute("""
    CREATE TABLE IF NOT EXISTS models (
        id BIGSERIAL PRIMARY KEY,
        model_name TEXT NOT NULL UNIQUE,
        created_at TIMESTAMPTZ DEFAULT NOW()
    )
    """)

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_models_id
    ON models (id)
    """)

    # ========================================================
    # 11. APIS TABLE
    # ========================================================

    back_cur.execute("""
    CREATE TABLE IF NOT EXISTS apis (
        id BIGSERIAL PRIMARY KEY,

        api_name TEXT,
        api_key TEXT NOT NULL UNIQUE,

        status VARCHAR(10) NOT NULL DEFAULT 'ON'
            CHECK (status IN ('ON', 'OFF')),

        disabled_at TIMESTAMPTZ,
        disabled_reason TEXT,

        last_used_at TIMESTAMPTZ,
        last_error TEXT,

        created_at TIMESTAMPTZ DEFAULT NOW(),
        updated_at TIMESTAMPTZ DEFAULT NOW()
    )
    """)

    # ========================================================
    # ALL CHAT MESSAGES INDEXES
    # ========================================================

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_chat_messages_user
    ON chat_messages(user_id, created_at DESC)
    """)

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_chat_messages_expiry
    ON chat_messages(expires_at)
    """)

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_chat_messages_task
    ON chat_messages(task_id)
    """)

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_chat_messages_telegram
    ON chat_messages(telegram_chat_id, telegram_message_id)
    """)

    # ========================================================
    # TASKS INDEXES
    # ========================================================

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_tasks_status_priority
    ON tasks(status, priority DESC, created_at)
    """)

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_tasks_worker
    ON tasks(assigned_worker, status)
    """)

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_tasks_user
    ON tasks(user_id, created_at DESC)
    """)

    # ========================================================
    # WORKERS INDEX
    # ========================================================

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_workers_status
    ON workers(status)
    """)

    # ========================================================
    # CUSTOMERS INDEX
    # ========================================================

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_customers_last_interaction
    ON customers(last_interaction_at)
    """)

    # ========================================================
    # APIS INDEXES
    # ========================================================

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_apis_status
    ON apis (status, id)
    """)

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS idx_apis_disabled_at
    ON apis (disabled_at)
    WHERE status = 'OFF'
    """)

    # ========================================================
    # USER ACCESS CONTROL TABLE
    # ========================================================

    back_cur.execute("""
    CREATE TABLE IF NOT EXISTS public.user_access_control (
        id BIGSERIAL PRIMARY KEY,
        control_type TEXT NOT NULL,
        user_id BIGINT,
        status TEXT NOT NULL DEFAULT 'ACTIVE',
        restriction_type TEXT,
        blocked_until TIMESTAMPTZ,
        reason TEXT,
        bot_mode TEXT DEFAULT 'ON',
        response_mode TEXT DEFAULT 'NOTIFY',
        created_at TIMESTAMPTZ DEFAULT NOW(),
        updated_at TIMESTAMPTZ DEFAULT NOW(),

        CONSTRAINT user_access_control_type_check
        CHECK (control_type IN ('USER', 'GLOBAL')),

        CONSTRAINT user_access_control_status_check
        CHECK (status IN ('ACTIVE', 'BLOCKED', 'OFF')),

        CONSTRAINT user_access_control_restriction_check
        CHECK (
            restriction_type IS NULL
            OR restriction_type IN ('TEMPORARY', 'PERMANENT')
        ),

        CONSTRAINT user_access_control_bot_mode_check
        CHECK (bot_mode IN ('ON', 'OFF')),

        CONSTRAINT user_access_control_response_check
        CHECK (response_mode IN ('NOTIFY', 'SILENT'))
    )
    """)

    back_cur.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS
    user_access_control_global_unique
    ON public.user_access_control (control_type)
    WHERE control_type = 'GLOBAL'
    """)

    back_cur.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS
    user_access_control_user_unique
    ON public.user_access_control (user_id)
    WHERE control_type = 'USER'
    """)

    back_cur.execute("""
    CREATE INDEX IF NOT EXISTS
    user_access_control_blocked_until_idx
    ON public.user_access_control (blocked_until)
    """)

    # ========================================================
    # SAVE ALL BACK DB TABLES
    # ========================================================

    back_conn.commit()

    print(
        "✅ BACK DB: ALL 11 TABLES CREATED/CHECKED SUCCESSFULLY"
    )

except Exception as e:

    if back_conn:
        back_conn.rollback()

    print(
        "❌ BACK DB TABLE CREATION ERROR:",
        repr(e)
    )

    raise

finally:

    if back_cur:
        back_cur.close()

    if back_conn:
        back_conn.close()


# ============================================================
# BACK DB - ALL 11 TABLES INITIALIZATION FINISHED
# ============================================================





# =========================
# WALLET DATABASE TABLES
# =========================

# -------- WALLET BALANCE --------
wallet_cur.execute("""
CREATE TABLE IF NOT EXISTS wallet_balance (
    user_id BIGINT PRIMARY KEY,
    balance BIGINT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# -------- WALLET TRANSACTIONS --------
wallet_cur.execute("""
CREATE TABLE IF NOT EXISTS wallet_transactions (
    id SERIAL PRIMARY KEY,
    user_id BIGINT NOT NULL,
    amount BIGINT NOT NULL,
    type VARCHAR(30) NOT NULL,
    reference TEXT,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# index domin saurin transaction history
wallet_cur.execute("""
CREATE INDEX IF NOT EXISTS idx_wallet_transactions_user
ON wallet_transactions(user_id)
""")

# -------- WALLET DEPOSITS (PAYSTACK) --------
wallet_cur.execute("""
CREATE TABLE IF NOT EXISTS wallet_deposits (
    id TEXT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    amount BIGINT NOT NULL,
    type VARCHAR(30) DEFAULT 'wallet',
    paystack_ref TEXT UNIQUE,
    status VARCHAR(20) DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    paid_at TIMESTAMP
)
""")

# index domin saurin lookup
wallet_cur.execute("""
CREATE INDEX IF NOT EXISTS idx_wallet_deposits_user
ON wallet_deposits(user_id)
""")

# -------- WALLET WITHDRAWALS (ADMIN USE) --------
wallet_cur.execute("""
CREATE TABLE IF NOT EXISTS wallet_withdrawals (
    id SERIAL PRIMARY KEY,
    user_id BIGINT,
    amount BIGINT,
    status VARCHAR(20) DEFAULT 'pending',
    processed_by BIGINT,
    reference TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    processed_at TIMESTAMP
)
""")

# index domin saurin admin queries
wallet_cur.execute("""
CREATE INDEX IF NOT EXISTS idx_wallet_withdrawals_user
ON wallet_withdrawals(user_id)
""")

#===============
# END DB MyWallet
#===============



# =========================
# DATABASE TABLES (SAFE)
# =========================


# ================= ADMIN NOTES TABLE =================

cur.execute("""
CREATE TABLE IF NOT EXISTS admin_notes (
    id SERIAL PRIMARY KEY,
    admin_id BIGINT NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# ===== INDEX domin saurin fetch =====
cur.execute("""
CREATE INDEX IF NOT EXISTS idx_admin_notes_admin
ON admin_notes(admin_id)
""")


# -------- MOVIES --------
cur.execute("""
CREATE TABLE IF NOT EXISTS movies (
    id SERIAL PRIMARY KEY,
    title TEXT,
    price INTEGER,
    file_id TEXT,
    file_name TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    channel_msg_id INTEGER,
    channel_username TEXT
)
""")

# -------- ITEMS --------
cur.execute("""
CREATE TABLE IF NOT EXISTS items (
    id SERIAL PRIMARY KEY,
    title TEXT,
    price INTEGER,
    file_id TEXT,
    file_name TEXT,
    group_key TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    channel_msg_id INTEGER,
    channel_username TEXT,
    cashback_amount INTEGER DEFAULT 0
)
""")



# -------- ORDERS --------
cur.execute("""
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    user_id BIGINT,
    movie_id INTEGER,
    item_id INTEGER,
    amount INTEGER,
    paid INTEGER DEFAULT 0,
    pay_ref TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    type VARCHAR(20) DEFAULT 'film'
)
""")


# -------- VIP MEMBERS --------
cur.execute("""
CREATE TABLE IF NOT EXISTS vip_members (
    id SERIAL PRIMARY KEY,
    user_id BIGINT UNIQUE NOT NULL,
    order_id TEXT,
    join_date TIMESTAMP,
    expire_at TIMESTAMP,
    status VARCHAR(20) DEFAULT 'active',
    warn1_sent BOOLEAN DEFAULT FALSE,
    warn2_sent BOOLEAN DEFAULT FALSE,
    payment_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    invite_link TEXT DEFAULT NULL
)
""")

# -------- ORDER ITEMS --------
cur.execute("""
CREATE TABLE IF NOT EXISTS order_items (
    id SERIAL PRIMARY KEY,
    order_id TEXT,
    movie_id INTEGER,
    item_id INTEGER,
    price INTEGER,
    file_id TEXT
)
""")

# -------- WEEKLY --------
cur.execute("""
CREATE TABLE IF NOT EXISTS weekly (
    id SERIAL PRIMARY KEY,
    poster_file_id TEXT,
    items TEXT,
    file_name TEXT,
    file_id TEXT,
    channel_msg_id INTEGER,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# -------- CART --------
cur.execute("""
CREATE TABLE IF NOT EXISTS cart (
    id SERIAL PRIMARY KEY,
    user_id BIGINT,
    movie_id INTEGER,
    item_id INTEGER,
    price INTEGER,
    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# -------- REFERRALS --------
cur.execute("""
CREATE TABLE IF NOT EXISTS referrals (
    id SERIAL PRIMARY KEY,
    referrer_id BIGINT,
    referred_id BIGINT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    reward_granted INTEGER DEFAULT 0
)
""")

# -------- REORDERS --------
cur.execute("""
CREATE TABLE IF NOT EXISTS reorders (
    old_order_id INTEGER,
    new_order_id INTEGER,
    user_id BIGINT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (old_order_id, user_id)
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS referral_credits (
    id SERIAL PRIMARY KEY,
    referrer_id BIGINT,
    amount INTEGER,
    used INTEGER DEFAULT 0,
    granted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# -------- USER PREFS --------
cur.execute("""
CREATE TABLE IF NOT EXISTS user_prefs (
    user_id BIGINT PRIMARY KEY,
    lang TEXT DEFAULT 'ha'
)
""")

# -------- USER LIBRARY --------
cur.execute("""
CREATE TABLE IF NOT EXISTS user_library (
    user_id BIGINT NOT NULL,
    movie_id INTEGER,
    item_id INTEGER,
    acquired_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, movie_id, item_id)
)
""")

# -------- BUY ALL TOKENS --------
cur.execute("""
CREATE TABLE IF NOT EXISTS buyall_tokens (
    token TEXT PRIMARY KEY,
    ids TEXT
)
""")

# -------- USER MOVIES --------
cur.execute("""
CREATE TABLE IF NOT EXISTS user_movies (
    id SERIAL PRIMARY KEY,
    user_id BIGINT,
    movie_id INTEGER,
    item_id INTEGER,
    order_id TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    resend_count INTEGER DEFAULT 0
)
""")

# =====================
# SERIES
# =====================
cur.execute("""
CREATE TABLE IF NOT EXISTS series (
    id SERIAL PRIMARY KEY,
    title TEXT,
    file_name TEXT,
    file_id TEXT,
    price INTEGER,
    poster_file_id TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    channel_msg_id INTEGER,
    channel_username TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS series_items (
    id SERIAL PRIMARY KEY,
    series_id INTEGER,
    movie_id INTEGER,
    item_id INTEGER,
    file_id TEXT,
    title TEXT,
    order_id TEXT,
    price INTEGER DEFAULT 0,
    channel_msg_id INTEGER,
    channel_username TEXT,
    file_name TEXT
)
""")

# =====================
# FEEDBACK
# =====================
cur.execute("""
CREATE TABLE IF NOT EXISTS feedbacks (
    id SERIAL PRIMARY KEY,
    order_id TEXT NOT NULL UNIQUE,
    user_id BIGINT NOT NULL,
    mood TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS resend_logs (
    id SERIAL PRIMARY KEY,
    user_id BIGINT,
    used_at TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# =====================
# HAUSA SERIES
# =====================
cur.execute("""
CREATE TABLE IF NOT EXISTS hausa_series (
    id SERIAL PRIMARY KEY,
    title TEXT,
    file_name TEXT,
    file_id TEXT,
    price INTEGER,
    series_id TEXT,
    poster_file_id TEXT,
    channel_msg_id INTEGER,
    channel_username TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS hausa_series_items (
    id SERIAL PRIMARY KEY,
    hausa_series_id INTEGER,
    movie_id INTEGER,
    item_id INTEGER,
    price INTEGER,
    file_id TEXT,
    title TEXT,
    order_id TEXT,
    series_id INTEGER,
    channel_msg_id INTEGER,
    channel_username TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    file_name TEXT
)
""")

# ================= VISITED USERS =================
cur.execute("""
CREATE TABLE IF NOT EXISTS visited_users (
    user_id BIGINT PRIMARY KEY,
    first_name TEXT,
    last_name TEXT,
    username TEXT,
    first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# -------- ADMIN CONTROLS --------
cur.execute("""
CREATE TABLE IF NOT EXISTS admin_controls (
    id SERIAL PRIMARY KEY,
    admin_id BIGINT UNIQUE,
    sendmovie_enabled INTEGER DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# ================= HOW TO BUY =================
cur.execute("""
CREATE TABLE IF NOT EXISTS how_to_buy (
    id SERIAL PRIMARY KEY,
    hausa_text TEXT,
    english_text TEXT,
    media_file_id TEXT,
    media_type TEXT,
    version INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

print("✅ DATABASE READY — BIGINT FIX APPLIED")
import uuid
import re
import json
import requests
import traceback
import random
import difflib
from datetime import datetime, timedelta
import urllib.parse
import os
import hmac
import hashlib
# Store order message temporarily in memory
ORDER_MESSAGES = {}
admin_states = {}
active_links = {}
# --- Admins configuration ---
ADMINS = [6603268127]
MOVIES_NAME = -1005672878790
MOVIE_CHECKER = -1005720534930


ADMIN_SHORT = -1006071517884
AI_NOTIFICATION = -1006020936348 

# Chats where this system must remain silent.
DONT_TALK = (
    100054484884,
    -1003656360408,
)

# Channel/group for adult-content reports.
AD_REPORT = -1004433789999

# Wannan shi ne GROUP ID din da ake tura short videos
CLIP_CHANNEL_VIDEO = -1004449824546

GROUP_MEMBER = "https://t.me/+0vrVTDXxXx82Mzk8"



# ========= CONFIG =========
BOT_TOKEN = os.getenv("BOT_TOKEN")

BOT_MODE = os.getenv("BOT_MODE", "polling")

CASHBACK_PERCENT = 0.10
CASHBACK_LIMIT = 200

CASHBACK = 20

VIP_PRICE = 2000
VIP_DURATION_VALUE = 33
VIP_DURATION_UNIT = "days"

WARNING_1_VALUE = 30
WARNING_1_UNIT = "days"

WARNING_2_VALUE = 32
WARNING_2_UNIT = "days"
ADMIN_ID = 6603268127
OTP_ADMIN_ID = 6603268127
WARNING_GROUP_ID = -1004366360478
# ==========================================
WARNING_1_VALUE = 4  # Misali: Kwana 5 kafin expire
WARNING_2_VALUE = 2  # Misali: Kwana 2 kafin expire



BOT_USERNAME = "Algaitabot"
CHANNEL = "@Algaitamoviestore"

COUNTDOWN_SECONDS = 70
VIP_LINK = "https://t.me/+sRDID76KGO1lMTc8"  # saka permanent group link naka
# ========= DATABASE CONFIG =========
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing")

# Flutterwave
FLW_PUBLIC_KEY = os.getenv("FLW_PUBLIC_KEY")
FLW_SECRET_KEY = os.getenv("FLW_SECRET_KEY")
FLW_WEBHOOK_SECRET = os.getenv("FLW_WEBHOOK_SECRET")
FLW_REDIRECT_URL = os.getenv("FLW_REDIRECT_URL")
WEBHOOK_URL = os.getenv("WEBHOOK_URL")

FLW_BASE = "https://api.flutterwave.com/v3"



BACKUP_HOUR = 10
BACKUP_MINS = 0

BACKUP_REPORT_GROUP_ID = -1005751862374






VIP_GROUP_ID = -1003656360408

# === PAYMENTS / STORAGE ===
PAYMENT_NOTIFY_GROUP = -1003555015230
STORAGE_CHANNEL = -1003520788779

PAYMENT_NOTIFY_GROUP_WALLET = -1003803657269

SEND_ADMIN_PAYMENT_NOTIF = False

ADMIN_USERNAME = "CEOalgaitabot"
#end

# ========= IMPORTS =========
import telebot
import hmac
import hashlib
import requests
from flask import Flask, request
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton


# ========= BOT =========
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")






# ============================================================
# BACK DB AUTO TABLE + COLUMN BUILDER
# ALL CHAT DB -> BACK DB
#
# FEATURES:
# 1. Independent ALL CHAT DB connection
# 2. Independent BACK DB connection
# 3. Automatic URL cleaning for both databases
# 4. Reads every table and every column
# 5. Reports table structure to Telegram
# 6. Creates missing tables in BACK DB
# 7. Adds missing columns to existing BACK DB tables
# 8. Never deletes or truncates existing data
# 9. Stops safely on database connection failures
# 10. Runs once when the bot starts
# ============================================================

import threading
import psycopg2
import re

from urllib.parse import (
    urlsplit,
    urlunsplit,
    unquote,
    quote
)

from psycopg2 import sql
from psycopg2.extras import RealDictCursor


# ============================================================
# GLOBAL SETTINGS
# ============================================================

BACK_SCHEMA_BUILD_STARTED = False

BACK_SCHEMA_BUILD_LOCK = threading.Lock()


# ============================================================
# CUSTOM ERRORS
# ============================================================

class BackDBSourceError(Exception):
    pass


class BackDBDestinationConnectionError(Exception):
    pass


class BackDBTableError(Exception):
    pass


# ============================================================
# DATABASE URL CLEANER
# BUILDER ONLY
# ORIGINAL DATABASE CONNECTIONS REMAIN UNCHANGED
# ============================================================

def back_db_clean_database_url(raw_url, db_name):

    if not raw_url:
        raise RuntimeError(
            f"{db_name} URL is empty."
        )

    try:

        raw_url = str(raw_url).strip()

        parts = urlsplit(raw_url)

        if not parts.scheme or not parts.netloc:
            raise ValueError("Invalid PostgreSQL URL.")

        # Decode database path to remove accidental
        # actual and literal newline characters.
        database_path = unquote(parts.path)

        database_path = (
            database_path
            .replace("\\n", "")
            .replace("\\r", "")
            .replace("\n", "")
            .replace("\r", "")
            .strip()
        )

        # Preserve the slash before database name.
        if not database_path or database_path == "/":
            raise ValueError("Database name is missing.")

        # Encode the cleaned database path again.
        database_path = quote(
            database_path,
            safe="/"
        )

        cleaned_url = urlunsplit((
            parts.scheme,
            parts.netloc,
            database_path,
            parts.query,
            parts.fragment
        ))

        return cleaned_url

    except Exception as e:

        raise RuntimeError(
            f"{db_name} URL cleaning failed: {repr(e)}"
        )


# ============================================================
# ALL CHAT DB CONNECTION
# INDEPENDENT FROM ORIGINAL get_all_chat_db_conn()
# ============================================================

def back_db_builder_get_all_chat_conn():

    try:

        clean_url = back_db_clean_database_url(
            ALL_CHAT_DATABASE_URL,
            "ALL_CHAT_DATABASE_URL"
        )

        conn = psycopg2.connect(
            clean_url,
            connect_timeout=15,
            sslmode="require"
        )

        conn.autocommit = False

        return conn

    except Exception as e:

        raise BackDBSourceError(
            "ALL CHAT DB connection failed: "
            + repr(e)
        )


# ============================================================
# BACK DB CONNECTION
# INDEPENDENT FROM ORIGINAL get_back_db_conn()
# ============================================================

def back_db_builder_get_back_conn():

    try:

        clean_url = back_db_clean_database_url(
            BACK_DB_URL,
            "BACK_DB_URL"
        )

        conn = psycopg2.connect(
            clean_url,
            connect_timeout=15,
            sslmode="require"
        )

        conn.autocommit = False

        return conn

    except Exception as e:

        raise BackDBDestinationConnectionError(
            "BACK DB connection failed: "
            + repr(e)
        )


# ============================================================
# TEST BOTH DATABASE CONNECTIONS
# ============================================================

def back_db_test_connections():

    source_conn = None
    destination_conn = None

    source_cur = None
    destination_cur = None

    try:

        # Test ALL CHAT DB.
        source_conn = back_db_builder_get_all_chat_conn()

        source_cur = source_conn.cursor()

        source_cur.execute(
            "SELECT current_database()"
        )

        source_database = source_cur.fetchone()[0]

        # Test BACK DB.
        destination_conn = back_db_builder_get_back_conn()

        destination_cur = destination_conn.cursor()

        destination_cur.execute(
            "SELECT current_database()"
        )

        destination_database = destination_cur.fetchone()[0]

        return {
            "source": source_database,
            "destination": destination_database
        }

    finally:

        if source_cur:
            source_cur.close()

        if destination_cur:
            destination_cur.close()

        if source_conn:
            source_conn.close()

        if destination_conn:
            destination_conn.close()


# ============================================================
# GET ALL TABLES FROM ALL CHAT DB
# ============================================================

def back_db_get_all_tables():

    conn = None
    cur = None

    try:

        conn = back_db_builder_get_all_chat_conn()

        cur = conn.cursor(
            cursor_factory=RealDictCursor
        )

        cur.execute("""
            SELECT
                n.nspname AS schema_name,
                c.relname AS table_name

            FROM pg_class c

            JOIN pg_namespace n
                ON n.oid = c.relnamespace

            WHERE c.relkind IN ('r', 'p')

              AND n.nspname NOT IN (
                  'pg_catalog',
                  'information_schema'
              )

              AND n.nspname NOT LIKE 'pg_toast%'
              AND n.nspname NOT LIKE 'pg_temp_%'

            ORDER BY
                n.nspname,
                c.relname
        """)

        return cur.fetchall()

    except Exception as e:

        raise BackDBSourceError(
            "Could not read ALL CHAT DB tables: "
            + repr(e)
        )

    finally:

        if cur:
            cur.close()

        if conn:
            conn.close()


# ============================================================
# GET ALL COLUMNS FROM ONE TABLE
# ============================================================

def back_db_get_table_columns(
    schema_name,
    table_name
):

    conn = None
    cur = None

    try:

        conn = back_db_builder_get_all_chat_conn()

        cur = conn.cursor(
            cursor_factory=RealDictCursor
        )

        cur.execute("""
            SELECT

                a.attname AS column_name,

                pg_catalog.format_type(
                    a.atttypid,
                    a.atttypmod
                ) AS column_type,

                a.attnotnull AS is_not_null,

                a.attidentity AS identity_type,

                a.attgenerated AS generated_type,

                pg_catalog.pg_get_expr(
                    ad.adbin,
                    ad.adrelid
                ) AS column_default

            FROM pg_attribute a

            JOIN pg_class c
                ON c.oid = a.attrelid

            JOIN pg_namespace n
                ON n.oid = c.relnamespace

            LEFT JOIN pg_attrdef ad
                ON ad.adrelid = c.oid
               AND ad.adnum = a.attnum

            WHERE n.nspname = %s
              AND c.relname = %s

              AND a.attnum > 0
              AND NOT a.attisdropped

            ORDER BY a.attnum

        """, (
            schema_name,
            table_name
        ))

        return cur.fetchall()

    except Exception as e:

        raise BackDBSourceError(
            f"Could not read ALL CHAT columns "
            f"{schema_name}.{table_name}: {repr(e)}"
        )

    finally:

        if cur:
            cur.close()

        if conn:
            conn.close()


# ============================================================
# GET EXISTING BACK DB COLUMNS
# ============================================================

def back_db_get_existing_columns(
    conn,
    schema_name,
    table_name
):

    cur = conn.cursor()

    try:

        cur.execute("""
            SELECT column_name

            FROM information_schema.columns

            WHERE table_schema = %s
              AND table_name = %s

        """, (
            schema_name,
            table_name
        ))

        return {
            row[0]
            for row in cur.fetchall()
        }

    finally:

        cur.close()


# ============================================================
# BUILD COLUMN DEFINITION
# ============================================================

def back_db_build_column_definition(column):

    name = column["column_name"]

    col_type = column["column_type"]

    identity_type = column["identity_type"]

    generated_type = column["generated_type"]

    default_value = column["column_default"]

    not_null = column["is_not_null"]

    definition = [
        sql.Identifier(name),
        sql.SQL(" "),
        sql.SQL(col_type)
    ]

    # Identity column.
    if identity_type == "a":

        definition.append(
            sql.SQL(
                " GENERATED ALWAYS AS IDENTITY"
            )
        )

    elif identity_type == "d":

        definition.append(
            sql.SQL(
                " GENERATED BY DEFAULT AS IDENTITY"
            )
        )

    # Generated column.
    elif generated_type:

        if default_value:

            definition.extend([
                sql.SQL(" GENERATED ALWAYS AS ("),
                sql.SQL(default_value),
                sql.SQL(") STORED")
            ])

    # Normal default.
    elif default_value:

        if default_value.strip().lower().startswith(
            "nextval("
        ):

            definition.append(
                sql.SQL(
                    " GENERATED BY DEFAULT AS IDENTITY"
                )
            )

        else:

            definition.extend([
                sql.SQL(" DEFAULT "),
                sql.SQL(default_value)
            ])

    if not_null:

        definition.append(
            sql.SQL(" NOT NULL")
        )

    return sql.Composed(definition)


# ============================================================
# CREATE TABLE OR ADD MISSING COLUMNS IN BACK DB
# ============================================================

def back_db_create_or_update_table(
    schema_name,
    table_name,
    columns
):

    conn = None
    cur = None

    try:

        # Connect to BACK DB.
        conn = back_db_builder_get_back_conn()

        cur = conn.cursor()

        # Create schema if missing.
        cur.execute(
            sql.SQL(
                "CREATE SCHEMA IF NOT EXISTS {}"
            ).format(
                sql.Identifier(schema_name)
            )
        )

        # Check table existence.
        cur.execute("""
            SELECT EXISTS (

                SELECT 1

                FROM information_schema.tables

                WHERE table_schema = %s
                  AND table_name = %s

            )
        """, (
            schema_name,
            table_name
        ))

        table_exists = cur.fetchone()[0]

        # ----------------------------------------------------
        # TABLE DOES NOT EXIST
        # CREATE COMPLETE TABLE
        # ----------------------------------------------------

        if not table_exists:

            definitions = [
                back_db_build_column_definition(col)
                for col in columns
            ]

            if not definitions:

                raise RuntimeError(
                    f"No columns found for "
                    f"{schema_name}.{table_name}"
                )

            create_query = sql.SQL(
                "CREATE TABLE {}.{} ({})"
            ).format(
                sql.Identifier(schema_name),
                sql.Identifier(table_name),
                sql.SQL(", ").join(definitions)
            )

            cur.execute(create_query)

            conn.commit()

            return {
                "created": True,
                "added_columns": [
                    col["column_name"]
                    for col in columns
                ]
            }

        # ----------------------------------------------------
        # TABLE ALREADY EXISTS
        # ADD ONLY MISSING COLUMNS
        # ----------------------------------------------------

        existing_columns = back_db_get_existing_columns(
            conn,
            schema_name,
            table_name
        )

        added_columns = []

        for column in columns:

            column_name = column["column_name"]

            if column_name in existing_columns:
                continue

            definition = back_db_build_column_definition(
                column
            )

            add_query = sql.SQL(
                "ALTER TABLE {}.{} ADD COLUMN {}"
            ).format(
                sql.Identifier(schema_name),
                sql.Identifier(table_name),
                definition
            )

            cur.execute(add_query)

            added_columns.append(column_name)

        conn.commit()

        return {
            "created": False,
            "added_columns": added_columns
        }

    except BackDBDestinationConnectionError:
        raise

    except Exception as e:

        if conn:
            conn.rollback()

        raise BackDBTableError(
            f"Could not build "
            f"{schema_name}.{table_name}: {repr(e)}"
        )

    finally:

        if cur:
            cur.close()

        if conn:
            conn.close()


# ============================================================
# TELEGRAM REPORT SENDER
# SPLITS LONG MESSAGES SAFELY
# ============================================================

def back_db_send_telegram_report(
    text,
    max_length=3500
):

    try:

        if not text:
            return

        lines = text.split("\n")

        current_message = ""

        for line in lines:

            next_message = (
                current_message + line + "\n"
            )

            if len(next_message) > max_length:

                if current_message:

                    bot.send_message(
                        ADMIN_ID,
                        current_message
                    )

                current_message = line + "\n"

            else:

                current_message = next_message

        if current_message:

            bot.send_message(
                ADMIN_ID,
                current_message
            )

    except Exception as e:

        print(
            "BACK DB TELEGRAM REPORT ERROR:",
            repr(e)
        )


# ============================================================
# FORMAT TABLE STRUCTURE FOR TELEGRAM
# ============================================================

def back_db_format_table_report(
    index,
    total,
    schema_name,
    table_name,
    columns
):

    report = (
        f"📁 TABLE {index}/{total}\n"
        f"TABLE NAME: {schema_name}.{table_name}\n\n"
        f"COLUMNS:\n\n"
    )

    for column_index, column in enumerate(
        columns,
        start=1
    ):

        report += (
            f"{column_index}. "
            f"{column['column_name']}\n"
            f"   TYPE: {column['column_type']}\n"
        )

        if column["is_not_null"]:
            report += "   NOT NULL: YES\n"

        if column["identity_type"]:
            report += "   IDENTITY: YES\n"

        if column["generated_type"]:
            report += "   GENERATED: YES\n"

        report += "\n"

    report += (
        "✅ ALL COLUMNS READ FROM ALL CHAT DB."
    )

    return report


# ============================================================
# MAIN BUILDER
# ============================================================

def back_db_auto_schema_builder():

    global BACK_SCHEMA_BUILD_STARTED

    with BACK_SCHEMA_BUILD_LOCK:

        if BACK_SCHEMA_BUILD_STARTED:
            return

        BACK_SCHEMA_BUILD_STARTED = True

    total_tables = 0

    completed_tables = 0

    created_tables = 0

    added_columns_total = 0

    failed_tables = []

    try:

        # ----------------------------------------------------
        # START
        # ----------------------------------------------------

        bot.send_message(
            ADMIN_ID,
            "I started work..⏳️"
        )

        # ----------------------------------------------------
        # STEP 1: TEST BOTH CONNECTIONS
        # ----------------------------------------------------

        database_info = back_db_test_connections()

        print(
            "BACK DB BUILDER CONNECTIONS READY:",
            database_info
        )

        bot.send_message(
            ADMIN_ID,
            "✅ DATABASE CONNECTIONS READY.\n\n"
            "ALL CHAT DB: CONNECTED\n"
            "BACK DB: CONNECTED\n\n"
            "Starting table scan..."
        )

        # ----------------------------------------------------
        # STEP 2: READ ALL TABLES FROM ALL CHAT DB
        # ----------------------------------------------------

        tables = back_db_get_all_tables()

        total_tables = len(tables)

        bot.send_message(
            ADMIN_ID,
            f"🔍 ALL CHAT DB TABLES FOUND: "
            f"{total_tables}"
        )

        # ----------------------------------------------------
        # STEP 3: PROCESS EACH TABLE
        # ----------------------------------------------------

        for index, table in enumerate(
            tables,
            start=1
        ):

            schema_name = table["schema_name"]

            table_name = table["table_name"]

            # ------------------------------------------------
            # A: RETURN TO ALL CHAT DB AND READ COLUMNS
            # ------------------------------------------------

            try:

                columns = back_db_get_table_columns(
                    schema_name,
                    table_name
                )

            except BackDBSourceError:
                raise

            # ------------------------------------------------
            # B: SEND TABLE NAME AND ALL COLUMNS TO TELEGRAM
            # ------------------------------------------------

            table_report = back_db_format_table_report(
                index,
                total_tables,
                schema_name,
                table_name,
                columns
            )

            back_db_send_telegram_report(
                table_report
            )

            # ------------------------------------------------
            # C: NOW GO TO BACK DB AND CREATE TABLE
            # ------------------------------------------------

            bot.send_message(
                ADMIN_ID,
                f"⏳ CREATING IN BACK DB:\n"
                f"{schema_name}.{table_name}"
            )

            try:

                result = back_db_create_or_update_table(
                    schema_name,
                    table_name,
                    columns
                )

                if result["created"]:

                    created_tables += 1

                    status = "NEW TABLE CREATED ✅"

                else:

                    status = "TABLE ALREADY EXISTS ✅"

                added_columns = result["added_columns"]

                added_columns_total += len(
                    added_columns
                )

                if added_columns:

                    added_text = (
                        "\n\n➕ COLUMNS ADDED:\n"
                        + "\n".join(
                            added_columns
                        )
                    )

                else:

                    added_text = (
                        "\n\nℹ️ NO MISSING COLUMNS."
                    )

                bot.send_message(
                    ADMIN_ID,
                    f"✅ BACK DB COMPLETED\n"
                    f"TABLE: {schema_name}.{table_name}\n"
                    f"STATUS: {status}"
                    f"{added_text}"
                )

                completed_tables += 1

            except BackDBDestinationConnectionError:
                # Stop immediately if BACK DB connection fails.
                raise

            except BackDBTableError as table_error:

                failed_tables.append(
                    f"{schema_name}.{table_name}: "
                    f"{repr(table_error)}"
                )

                print(
                    "BACK DB TABLE BUILD ERROR:",
                    repr(table_error)
                )

                bot.send_message(
                    ADMIN_ID,
                    f"❌ TABLE BUILD ERROR:\n"
                    f"{schema_name}.{table_name}\n\n"
                    f"{repr(table_error)}"
                )

                # Continue to next table only for a
                # table-specific error.
                continue

        # ----------------------------------------------------
        # STEP 4: FINAL REPORT
        # ----------------------------------------------------

        final_report = (
            "🎉 BACK DB TABLE BUILD FINISHED.\n\n"

            f"TOTAL TABLES: {total_tables}\n"

            f"COMPLETED: {completed_tables}\n"

            f"NEW TABLES CREATED: {created_tables}\n"

            f"NEW COLUMNS ADDED: "
            f"{added_columns_total}\n"

            f"FAILED TABLES: {len(failed_tables)}\n\n"

            "ALL CHAT DB SCAN FINISHED."
        )

        if failed_tables:

            final_report += (
                "\n\n❌ FAILED TABLES:\n"
                + "\n".join(failed_tables[:15])
            )

            if len(failed_tables) > 15:

                final_report += (
                    f"\n...AND "
                    f"{len(failed_tables) - 15} MORE."
                )

        bot.send_message(
            ADMIN_ID,
            final_report
        )

    # --------------------------------------------------------
    # ALL CHAT DB CONNECTION FAILURE
    # --------------------------------------------------------

    except BackDBSourceError as e:

        print(
            "BACK DB SOURCE ERROR:",
            repr(e)
        )

        try:

            bot.send_message(
                ADMIN_ID,
                "❌ ALL CHAT DB CONNECTION ERROR.\n\n"
                + repr(e)
                + "\n\n"
                "BUILDER STOPPED SAFELY."
            )

        except Exception as notify_error:

            print(
                "ADMIN NOTIFICATION ERROR:",
                repr(notify_error)
            )

    # --------------------------------------------------------
    # BACK DB CONNECTION FAILURE
    # --------------------------------------------------------

    except BackDBDestinationConnectionError as e:

        print(
            "BACK DB DESTINATION CONNECTION ERROR:",
            repr(e)
        )

        try:

            bot.send_message(
                ADMIN_ID,
                "❌ BACK DB CONNECTION ERROR.\n\n"
                + repr(e)
                + "\n\n"
                "BUILDER STOPPED SAFELY.\n"
                "NO MORE TABLES WILL BE PROCESSED."
            )

        except Exception as notify_error:

            print(
                "ADMIN NOTIFICATION ERROR:",
                repr(notify_error)
            )

    # --------------------------------------------------------
    # OTHER UNEXPECTED ERROR
    # --------------------------------------------------------

    except Exception as e:

        print(
            "BACK DB BUILDER UNEXPECTED ERROR:",
            repr(e)
        )

        try:

            bot.send_message(
                ADMIN_ID,
                "❌ BACK DB BUILDER ERROR:\n\n"
                + repr(e)
            )

        except Exception as notify_error:

            print(
                "ADMIN NOTIFICATION ERROR:",
                repr(notify_error)
            )


# ============================================================
# START AUTOMATICALLY WHEN BOT STARTS
# CALL ONCE AFTER bot, ADMIN_ID AND ENVIRONMENT VARIABLES EXIST
# ============================================================

def start_back_db_auto_schema_builder():

    thread = threading.Thread(
        target=back_db_auto_schema_builder,
        daemon=True
    )

    thread.start()


start_back_db_auto_schema_builder()

# ============================================================
# END BACK DB AUTO BUILDER
# ============================================================





# ============================================================
# MOVIES_NAME AUTO BACKUP
# ALL CHAT DB -> BACK DB
#
# EXACT ROW COPY
# PRESERVE ID, GROUP_KEY AND ALL VALUES
# NEVER OVERWRITE EXISTING ROWS
# NEVER DELETE ANY ROW
# ============================================================

import threading
import psycopg2


MOVIES_NAME_BACKUP_STARTED = False
MOVIES_NAME_BACKUP_LOCK = threading.Lock()


# ============================================================
# MAIN BACKUP FUNCTION
# ============================================================

def backup_movies_name_to_back_db():

    global MOVIES_NAME_BACKUP_STARTED

    with MOVIES_NAME_BACKUP_LOCK:

        if MOVIES_NAME_BACKUP_STARTED:
            print("MOVIES_NAME BACKUP ALREADY STARTED.")
            return

        MOVIES_NAME_BACKUP_STARTED = True

    source_conn = None
    destination_conn = None

    source_cur = None
    destination_cur = None

    copied_count = 0
    inserted_count = 0
    already_existing_count = 0

    batch_size = 500

    columns = [
        "id",
        "group_key",
        "original_title",
        "release_year",
        "lead_actors"
    ]

    try:

        # ----------------------------------------------------
        # 1. CONNECT TO ALL CHAT DB
        # ----------------------------------------------------

        source_conn = get_all_chat_db_conn()

        if source_conn is None:
            raise RuntimeError(
                "ALL CHAT DB connection returned None."
            )

        # Named cursor allows batch reading.
        source_cur = source_conn.cursor(
            name="movies_name_backup_source_cursor"
        )

        source_cur.itersize = batch_size

        source_cur.execute("""
            SELECT
                id,
                group_key,
                original_title,
                release_year,
                lead_actors
            FROM public.movies_name
            ORDER BY id
        """)

        # ----------------------------------------------------
        # 2. CONNECT TO BACK DB
        # ----------------------------------------------------

        destination_conn = get_back_db_conn()

        if destination_conn is None:
            raise RuntimeError(
                "BACK DB connection returned None."
            )

        destination_cur = destination_conn.cursor()

        # ----------------------------------------------------
        # 3. GET SOURCE ROW COUNT
        # ----------------------------------------------------

        count_cur = source_conn.cursor()

        count_cur.execute("""
            SELECT COUNT(*)
            FROM public.movies_name
        """)

        source_total = count_cur.fetchone()[0]

        count_cur.close()

        # ----------------------------------------------------
        # 4. READ AND COPY IN BATCHES
        # ----------------------------------------------------

        insert_query = """
            INSERT INTO public.movies_name (
                id,
                group_key,
                original_title,
                release_year,
                lead_actors
            )
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT DO NOTHING
        """

        verify_query = """
            SELECT
                id,
                group_key,
                original_title,
                release_year,
                lead_actors
            FROM public.movies_name
            WHERE id = ANY(%s)
        """

        while True:

            batch = source_cur.fetchmany(batch_size)

            if not batch:
                break

            # Preserve every original value.
            destination_cur.executemany(
                insert_query,
                batch
            )

            batch_inserted = destination_cur.rowcount

            if batch_inserted < 0:
                batch_inserted = 0

            inserted_count += batch_inserted

            # ------------------------------------------------
            # 5. VERIFY EVERY ROW IN THIS BATCH
            # ------------------------------------------------

            batch_ids = [
                row[0]
                for row in batch
            ]

            destination_cur.execute(
                verify_query,
                (batch_ids,)
            )

            destination_rows = {
                row[0]: row
                for row in destination_cur.fetchall()
            }

            for original_row in batch:

                original_id = original_row[0]

                saved_row = destination_rows.get(
                    original_id
                )

                if saved_row is None:

                    raise RuntimeError(
                        "BACKUP VERIFICATION FAILED: "
                        f"Missing ID {original_id}"
                    )

                # Compare every column exactly.
                if tuple(saved_row) != tuple(original_row):

                    raise RuntimeError(
                        "BACKUP DATA MISMATCH: "
                        f"ID {original_id}. "
                        "Existing BACK DB row was NOT overwritten."
                    )

            copied_count += len(batch)

            already_existing_count = (
                copied_count - inserted_count
            )

            print(
                "MOVIES_NAME BACKUP PROGRESS:",
                copied_count,
                "/",
                source_total,
                "| INSERTED:",
                inserted_count,
                "| ALREADY EXISTING:",
                already_existing_count
            )

        # ----------------------------------------------------
        # 6. FINAL ROW COUNT CHECK
        # ----------------------------------------------------

        destination_cur.execute("""
            SELECT COUNT(*)
            FROM public.movies_name
        """)

        destination_total = destination_cur.fetchone()[0]

        if copied_count != source_total:

            raise RuntimeError(
                "SOURCE ROW COUNT MISMATCH: "
                f"Read {copied_count}, expected {source_total}."
            )

        # All source rows must now be present in BACK DB.
        # Destination may contain older additional rows.
        if destination_total < source_total:

            raise RuntimeError(
                "BACK DB ROW COUNT IS LESS THAN SOURCE."
            )

        # ----------------------------------------------------
        # 7. UPDATE SERIAL SEQUENCE SAFELY
        # ----------------------------------------------------

        destination_cur.execute("""
            SELECT pg_get_serial_sequence(
                'public.movies_name',
                'id'
            )
        """)

        sequence_name = destination_cur.fetchone()[0]

        if sequence_name:

            destination_cur.execute("""
                SELECT MAX(id)
                FROM public.movies_name
            """)

            max_id = destination_cur.fetchone()[0]

            if max_id is not None:

                destination_cur.execute(
                    """
                    SELECT setval(
                        %s::regclass,
                        %s,
                        TRUE
                    )
                    """,
                    (sequence_name, max_id)
                )

        # ----------------------------------------------------
        # 8. COMMIT ONLY AFTER ALL VERIFICATIONS
        # ----------------------------------------------------

        destination_conn.commit()

        source_conn.rollback()

        print(
            "========================================"
        )

        print(
            "MOVIES_NAME BACKUP SUCCESSFUL"
        )

        print(
            "ALL CHAT ROWS:",
            source_total
        )

        print(
            "BACK DB ROWS:",
            destination_total
        )

        print(
            "NEW ROWS INSERTED:",
            inserted_count
        )

        print(
            "ALREADY EXISTING:",
            already_existing_count
        )

        print(
            "VERIFIED ROWS:",
            copied_count
        )

        print(
            "========================================"
        )

        # ----------------------------------------------------
        # 9. ADMIN SUCCESS MESSAGE
        # ----------------------------------------------------

        try:

            bot.send_message(
                ADMIN_ID,
                "✅ MOVIES_NAME BACKUP COMPLETED.\n\n"
                f"ALL CHAT ROWS: {source_total}\n"
                f"BACK DB ROWS: {destination_total}\n"
                f"NEW ROWS INSERTED: {inserted_count}\n"
                f"ALREADY EXISTING: {already_existing_count}\n"
                f"VERIFIED ROWS: {copied_count}\n\n"
                "✅ All source rows verified.\n"
                "✅ Existing BACK DB rows preserved.\n"
                "✅ No rows deleted or overwritten."
            )

        except Exception as notify_error:

            print(
                "MOVIES_NAME ADMIN NOTIFICATION ERROR:",
                repr(notify_error)
            )

    except Exception as e:

        if destination_conn:
            destination_conn.rollback()

        print(
            "MOVIES_NAME BACKUP ERROR:",
            repr(e)
        )

        try:

            bot.send_message(
                ADMIN_ID,
                "❌ MOVIES_NAME BACKUP FAILED.\n\n"
                + repr(e)
                + "\n\n"
                "BACKUP TRANSACTION ROLLED BACK.\n"
                "Existing BACK DB rows were not deleted."
            )

        except Exception as notify_error:

            print(
                "MOVIES_NAME ERROR NOTIFICATION FAILED:",
                repr(notify_error)
            )

    finally:

        if source_cur:
            source_cur.close()

        if destination_cur:
            destination_cur.close()

        if source_conn:
            source_conn.close()

        if destination_conn:
            destination_conn.close()


# ============================================================
# START AUTOMATICALLY IN BACKGROUND
# CALL ONCE WHEN BOT STARTS
# ============================================================

def start_movies_name_auto_backup():

    backup_thread = threading.Thread(
        target=backup_movies_name_to_back_db,
        daemon=True,
        name="MOVIES_NAME_BACKUP"
    )

    backup_thread.start()


start_movies_name_auto_backup()

# ============================================================
# END MOVIES_NAME AUTO BACKUP
# ============================================================





# ========= FLASK =========
app = Flask(__name__)


import time
import requests

def create_flutterwave_payment(user_id, order_id, amount, title):
    # ================= HEADERS =================
    headers = {
        "Authorization": f"Bearer {FLW_SECRET_KEY}",
        "Content-Type": "application/json"
    }

    # ================= PAYLOAD (FLUTTERWAVE FORMAT) =================
    payload = {
        "tx_ref": f"{order_id}_{int(time.time())}",  # ✅ Kamar yadda muka yi a baya
        "amount": str(amount),
        "currency": "NGN",
        "redirect_url": FLW_REDIRECT_URL,
        "payment_options": "card,ussd,banktransfer",
        "customer": {
            "email": f"user{user_id}@engrservice.com",
            "name": f"User {user_id}"
        },
        "customizations": {
            "title": "Payment for " + title[:40],
            "description": f"Order ID: {order_id}"
        },
        "meta": {
            "order_id": str(order_id),
            "user_id": user_id,
            "title": title[:50]
        }
    }

    # ================= REQUEST =================
    try:
        r = requests.post(
            "https://api.flutterwave.com/v3/payments",
            json=payload,
            headers=headers,
            timeout=30
        )
        
        data = r.json()
        
        # Duba idan komai yayi nasara
        if data.get("status") != "success":
            print(f"Flutterwave Error: {data.get('message')}")
            return None

        # Flutterwave tana dawo da link din a 'data' -> 'link'
        return data["data"]["link"]
        
    except Exception as e:
        print(f"Request Error: {e}")
        return None




# ========= HOME / KEEP ALIVE =========
@app.route("/")
def home():
    return "OK", 200


# ========= FLUTTERWAVE CALLBACK PAGE =========
@app.route("/flutterwave-callback", methods=["GET"])
def flutterwave_callback():
    return """
    <html>
    <head>
        <title>Payment Successful</title>
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <meta http-equiv="refresh" content="5;url=https://t.me/Algaitabot">
        <style>
            body {
                margin: 0;
                padding: 0;
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
                background-color: #f4f7f6;
                font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            }
            .card {
                background: white;
                padding: 40px;
                border-radius: 20px;
                box-shadow: 0 10px 25px rgba(0,0,0,0.1);
                text-align: center;
                width: 90%;
                max-width: 400px;
            }
            .icon {
                font-size: 70px;
                color: #2ecc71;
                margin-bottom: 20px;
            }
            h2 {
                color: #2c3e50;
                margin-bottom: 10px;
            }
            p {
                color: #7f8c8d;
                font-size: 18px;
                line-height: 1.6;
            }
            .btn {
                display: inline-block;
                margin-top: 25px;
                padding: 12px 30px;
                background-color: #0088cc;
                color: white;
                text-decoration: none;
                border-radius: 50px;
                font-weight: bold;
                transition: background 0.3s;
            }
            .btn:hover {
                background-color: #0077b5;
            }
        </style>
    </head>
    <body>
        <div class="card">
            <div class="icon">✅</div>
            <h2>BIYA YA NASARA</h2>
            <p>An tabbatar da biyan ka cikin nasara.</p>
            <p>Zaka iya rufe browser ka koma Telegram yanzu.</p>
            <a href="https://t.me/Algaitabot" class="btn">KOMawa TELEGRAM</a>
        </div>
    </body>
    </html>
    """

# ========= FEEDBACK =========
def send_feedback_prompt(user_id, order_id):
    try:
        conn = get_conn()          # ✅ ABIN DA YA RASA
        cur = conn.cursor()

        cur.execute(
            "SELECT 1 FROM feedbacks WHERE order_id = %s",
            (order_id,)
        )
        exists = cur.fetchone()

        cur.close()
        conn.close()

    except Exception as e:
        print("FEEDBACK DB ERROR:", e)
        try:
            cur.close()
            conn.close()
        except:
            pass
        return  # DB ta kasa tashi → kar bot ya mutu

    if exists:
        return

    kb = InlineKeyboardMarkup()
    kb.add(
        InlineKeyboardButton("😁 Very good", callback_data=f"feedback:very:{order_id}"),
        InlineKeyboardButton("🙂 Good", callback_data=f"feedback:good:{order_id}")
    )
    kb.add(
        InlineKeyboardButton("😓 Not sure", callback_data=f"feedback:neutral:{order_id}"),
        InlineKeyboardButton("😠 Angry", callback_data=f"feedback:angry:{order_id}")
    )

    try:
        bot.send_message(
            user_id,
            "We hope you enjoyed your shopping 🥰\nPlease choose how you’re feeling right now👇👇.",
            reply_markup=kb
        )
        print("✅ Feedback prompt sent:", user_id, order_id)
    except Exception as e:
        print("FEEDBACK SEND ERROR:", e)




import html

def clean_html(text):
    if not text:
        return ""
    return html.escape(str(text))

@app.route("/webhook", methods=["POST"])
def flutterwave_webhook():
    try:
        # ================= SECURITY & VALIDATION (FLUTTERWAVE) =================
        signature = request.headers.get("verif-hash")
        if not signature: 
            return "Missing signature", 401

        if signature != FLW_WEBHOOK_SECRET: 
            return "Invalid signature", 401

        # ================= PAYLOAD =================
        payload = request.json or {}
        data = payload.get("data", {})

        status = (data.get("status") or "").lower()
        if status not in ("successful", "success"): 
            return "Ignored", 200

        raw_reference = data.get("tx_ref")
        currency = data.get("currency")

        # Safe amount conversion
        try:
            paid_amount = int(float(data.get("amount", 0)))
        except:
            paid_amount = 0

        # ✅ FIX REFERENCE: Ciro order_id ta hanyar split (kamar yadda aka gyara maka)
        order_id = raw_reference.split("_")[0] if raw_reference else None

        if not order_id:
            return "Order ID missing", 200

        # ================= DB =================
        conn = get_conn()
        cur = conn.cursor()

        cur.execute(
            """
            SELECT user_id, amount, paid, type
            FROM orders
            WHERE id=%s
            """,
            (order_id,)
        )
        row = cur.fetchone()

        if row:
            user_id, expected_amount, paid, order_type = row
        else:
            order_type = None

        # =====================================================
        # ================= WALLET TOPUP ======================
        # =====================================================

        if not row:
            wallet_conn = get_wallet_conn()
            wallet_cur = wallet_conn.cursor()

            wallet_cur.execute(
                """
                SELECT user_id, amount, status
                FROM wallet_deposits
                WHERE id=%s
                """,
                (order_id,)
            )

            dep = wallet_cur.fetchone()

            if not dep:
                wallet_cur.close()
                wallet_conn.close()
                cur.close()
                conn.close()

                # ================= AI ORDER FALLBACK =================
                # Ana kiran mataimaki ne kawai idan babu order a orders
                # kuma babu deposit a wallet_deposits.
                ai_order_handler = globals().get("handle_ai_order_payment")
                if callable(ai_order_handler):
                    try:
                        ai_handled = ai_order_handler(
                            order_id=order_id,
                            raw_reference=raw_reference,
                            paid_amount=paid_amount,
                            currency=currency,
                            payload=data
                        )
                        if ai_handled:
                            return "OK", 200
                    except Exception as ai_error:
                        print(f"AI Order Webhook Handler Error: {ai_error}")

                return "Order not found", 200

            user_id, expected_amount, status = dep

            if status == "success":
                wallet_cur.close()
                wallet_conn.close()
                cur.close()
                conn.close()
                return "Already processed", 200

            # ✅ GYARA: Maimakon != expected_amount, mun yi amfani da < domin amincewa da biya
            if paid_amount < expected_amount or currency != "NGN":
                wallet_cur.close()
                wallet_conn.close()
                cur.close()
                conn.close()
                return "Wrong payment", 200

            wallet_cur.execute(
                """
                UPDATE wallet_deposits
                SET status='success',
                    paystack_ref=%s,
                    paid_at=NOW()
                WHERE id=%s
                """,
                (raw_reference, order_id)
            )

            wallet_cur.execute(
                """
                INSERT INTO wallet_balance (user_id, balance)
                VALUES (%s,%s)
                ON CONFLICT (user_id)
                DO UPDATE SET
                balance = wallet_balance.balance + EXCLUDED.balance,
                updated_at = NOW()
                """,
                (user_id, paid_amount)
            )

            wallet_cur.execute(
                """
                INSERT INTO wallet_transactions
                (user_id, amount, type, reference, description)
                VALUES (%s,%s,'deposit',%s,'Wallet Top-up')
                """,
                (user_id, paid_amount, order_id)
            )

            wallet_conn.commit()
            wallet_cur.close()
            wallet_conn.close()

            # ================= DELETE ORIGINAL ORDER MESSAGE =================
            if order_id in ORDER_MESSAGES:
                chat_id, message_id = ORDER_MESSAGES[order_id]
                try:
                    bot.delete_message(chat_id, message_id)
                except:
                    pass
                del ORDER_MESSAGES[order_id]

            # ================= USER INFO =================
            cur.execute(
                """
                SELECT first_name, last_name
                FROM visited_users
                WHERE user_id=%s
                """,
                (user_id,)
            )
            u = cur.fetchone()

            if u and (u[0] or u[1]):
                full_name = f"{u[0] or ''} {u[1] or ''}".strip()
            else:
                try:
                    chat = bot.get_chat(user_id)
                    full_name = f"{chat.first_name or ''} {chat.last_name or ''}".strip()
                except:
                    full_name = "User"

            try:
                chat = bot.get_chat(user_id)
                tg_username = f"@{chat.username}" if chat.username else "unknown"
            except:
                tg_username = "unknown"

            safe_full_name_topup = clean_html(full_name)

            wallet_kb = InlineKeyboardMarkup()
            wallet_kb.add(
                InlineKeyboardButton(
                    "🏦MY WALLET💵",
                    callback_data="wallet"
                )
            )

            bot.send_message(
                user_id,
                f"""🎉 <b>CONGRATULATIONS MALAM {safe_full_name_topup}</b>

💰 <b>Your wallet credited:</b> ₦{paid_amount}

🗃 <b>Order ID:</b> <code>{order_id}</code>

Your deposit was successful.

Use the button below to open your wallet.
""",
                parse_mode="HTML",
                reply_markup=wallet_kb
            )

            if PAYMENT_NOTIFY_GROUP:
                from datetime import datetime, timedelta
                now = (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")

                bot.send_message(
                    PAYMENT_NOTIFY_GROUP,
                    f"""💰 <b>TOP-UP SUCCESSFUL</b>

👤 <b>Name:</b> {safe_full_name_topup}
🔗 <b>Username:</b> {clean_html(tg_username)}
🆔 <b>User ID:</b> <code>{user_id}</code>

💳 <b>Top-up:</b> ₦{paid_amount}

🗃 <b>Order ID:</b> <code>{order_id}</code>
📊 <b>Status:</b> success

⏰ <b>Time:</b> {now}
""",
                    parse_mode="HTML"
                )

            cur.close()
            conn.close()
            return "OK", 200

        if paid == 1:
            cur.close()
            conn.close()
            return "Already processed", 200

        # ✅ GYARA: Maimakon != expected_amount, mun yi amfani da < domin amincewa da biya
        if paid_amount < expected_amount or currency != "NGN":
            cur.close()
            conn.close()
            return "Wrong payment", 200

        # ================= MARK AS PAID =================
        cur.execute(
            "UPDATE orders SET paid=1 WHERE id=%s",
            (order_id,)
        )

        # ================= DELETE ORIGINAL ORDER MESSAGE =================
        if order_id in ORDER_MESSAGES:
            chat_id, message_id = ORDER_MESSAGES[order_id]
            try:
                bot.delete_message(chat_id, message_id)
            except:
                pass
            del ORDER_MESSAGES[order_id]

        # ================= USER INFO =================
        cur.execute(
            """
            SELECT first_name, last_name
            FROM visited_users
            WHERE user_id=%s
            """,
            (user_id,)
        )
        u = cur.fetchone()

        if u and (u[0] or u[1]):
            full_name = f"{u[0] or ''} {u[1] or ''}".strip()
        else:
            try:
                chat = bot.get_chat(user_id)
                full_name = f"{chat.first_name or ''} {chat.last_name or ''}".strip()
            except:
                full_name = "User"

        try:
            chat = bot.get_chat(user_id)
            tg_username = f"@{chat.username}" if chat.username else "unknown"
        except:
            tg_username = "unknown"

        safe_full_name = clean_html(full_name)
        safe_tg_username = clean_html(tg_username)

        # =====================================================
        # ================== FILM ORDER =======================
        # =====================================================
        if order_type == "film":
            cur.execute(
                """
                SELECT i.title, i.group_key, COALESCE(i.cashback_amount, 0)
                FROM order_items oi
                JOIN items i ON i.id = oi.item_id
                WHERE oi.order_id=%s
                """,
                (order_id,)
            )
            rows = cur.fetchall()

            if not rows:
                cur.close()
                conn.close()
                return "Empty order", 200

            groups = {}
            total_custom_cashback = 0

            for title, group_key, cb_amount in rows:
                key = group_key or f"single_{title}"
                if key not in groups:
                    groups[key] = {"title": title, "count": 0}
                    if cb_amount and cb_amount > 0:
                        total_custom_cashback += cb_amount
                groups[key]["count"] += 1

            lines = []
            for g in groups.values():
                if g["count"] > 1:
                    lines.append(f"{g['title']} ({g['count']})")
                else:
                    lines.append(f"{g['title']}")

            titles_text = ", ".join(lines) if lines else "N/A"
            safe_titles_text = clean_html(titles_text)

            # ================= CASHBACK REWARD LOGIC =================
            if total_custom_cashback > 0:
                cashback = total_custom_cashback
                is_custom_cashback = True
            else:
                cashback = (paid_amount // 200) * CASHBACK
                if cashback > 200:
                    cashback = 200
                is_custom_cashback = False

            if cashback > 0:
                wallet_conn = get_wallet_conn()
                wallet_cur = wallet_conn.cursor()

                wallet_cur.execute(
                    """
                    INSERT INTO wallet_balance (user_id, balance)
                    VALUES (%s,%s)
                    ON CONFLICT (user_id)
                    DO UPDATE SET
                    balance = wallet_balance.balance + EXCLUDED.balance,
                    updated_at = NOW()
                    """,
                    (user_id, cashback)
                )

                wallet_cur.execute(
                    """
                    INSERT INTO wallet_transactions
                    (user_id, amount, type, reference, description)
                    VALUES (%s,%s,'cashback',%s,'Movie Cashback Reward')
                    """,
                    (user_id, cashback, order_id)
                )

                wallet_cur.execute(
                    """
                    SELECT balance FROM wallet_balance WHERE user_id=%s
                    """,
                    (user_id,)
                )
                user_balance_row = wallet_cur.fetchone()
                user_wallet_balance = user_balance_row[0] if user_balance_row else 0

                wallet_conn.commit()
                wallet_cur.close()
                wallet_conn.close()

                cb_kb = InlineKeyboardMarkup()
                cb_kb.add(
                    InlineKeyboardButton(
                        "💼 View Wallet", 
                        callback_data=f"view_cb_bal:{user_wallet_balance}",
                        style="primary"
                    )
                )

                cb_text = (
                    f"🎁 <b>Cashback Reward</b>🎉\n\n"
                    f"Wallet ID: <code>{user_id}</code>\n"
                    f"You received ₦{cashback} cashback,\n"
                    f"View your wallet to see available balance"
                )

                bot.send_message(user_id, cb_text, parse_mode="HTML", reply_markup=cb_kb)

            conn.commit()
            cur.close()
            conn.close()

            # ================= SABON TSARIN SAKON PAYMENT SUCCESSFUL =================
            kb = InlineKeyboardMarkup()
            kb.add(
                InlineKeyboardButton(
                    "⬇️ DOWNLOAD NOW",
                    callback_data=f"deliver:{order_id}",
                    style="success"
                )
            )

            success_text = (
                f"🎉 <b>PAYMENT SUCCESSFUL!</b>\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"Mun Gode {safe_full_name}\n\n"
                f"🎬 <b>Film:</b> {safe_titles_text}\n"
                f"💵 <b>Amount Paid:</b> ₦{paid_amount}\n"
                f"━━━━━━━━━━━━━━━━━━\n"
                f"🎁 <b>Cashback Earned:</b> ₦{cashback}\n\n"
                f"✅ Biyan ya kammala! 😊\n"
                f"Danna DOWNLOAD domin sauke fim din\n"
                f"👇👇👇"
            )

            bot.send_message(user_id, success_text, parse_mode="HTML", reply_markup=kb)

            if PAYMENT_NOTIFY_GROUP:
                from datetime import datetime, timedelta
                now = (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")

                bot.send_message(
                    PAYMENT_NOTIFY_GROUP,
                    f"""✅ <b>NEW PAYMENT RECEIVED</b>

👤 <b>Name:</b> {safe_full_name}
🔗 <b>Username:</b> {safe_tg_username}
🆔 <b>User ID:</b> <code>{user_id}</code>

🎬 <b>Items:</b> {safe_titles_text}
🗃 <b>Order ID:</b> <code>{order_id}</code>

💰 <b>Amount:</b> ₦{paid_amount}
⏰ <b>Time:</b> {now}
""",
                    parse_mode="HTML"
                )

            return "OK", 200

        # =====================================================
        # ================== VIP ORDER ========================
        # =====================================================
        elif order_type == "vip":
            from datetime import datetime, timedelta

            start_date = datetime.now()
            end_date = start_date + (
                timedelta(minutes=VIP_DURATION_VALUE)
                if VIP_DURATION_UNIT == "minutes"
                else timedelta(days=VIP_DURATION_VALUE)
            )

            start_local = start_date + timedelta(hours=1)
            end_local = end_date + timedelta(hours=1)

            already_in_group = False
            try:
                member = bot.get_chat_member(VIP_GROUP_ID, user_id)
                if member.status in ["member", "administrator", "creator"]:
                    already_in_group = True
            except:
                already_in_group = False

            if already_in_group:
                cur.execute(
                    """
                    INSERT INTO vip_members
                    (user_id, order_id, join_date, expire_at, status, warn1_sent, warn2_sent, payment_date)
                    VALUES (%s,%s,%s,%s,'active',FALSE,FALSE,NOW())
                    ON CONFLICT (user_id)
                    DO UPDATE SET
                        order_id = EXCLUDED.order_id,
                        join_date = EXCLUDED.join_date,
                        expire_at = EXCLUDED.expire_at,
                        status = 'active',
                        warn1_sent = FALSE,
                        warn2_sent = FALSE,
                        payment_date = NOW()
                    """,
                    (user_id, order_id, start_date, end_date)
                )

                conn.commit()
                cur.close()
                conn.close()

                bot.send_message(
                    user_id,
                    f"""💎 <b>AN SABUNTA VIP NAKA</b>

Muna tayaka murnar sabunta biyan VIP ɗinka.

Domin more samun duk fim ɗin da ranka yake so,
ci gaba da ziyartar VIP Group kawai.

📅 <b>Ka biya a yau:</b> {start_local.strftime("%Y-%m-%d")}
⏳ <b>Sake biya aranar ko kafin:</b> {end_local.strftime("%Y-%m-%d")}

Na gode da kasancewa tare da mu 🙏""",
                    parse_mode="HTML"
                )

                if PAYMENT_NOTIFY_GROUP:
                    now = (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")

                    bot.send_message(
                        PAYMENT_NOTIFY_GROUP,
                        f"""💎 <b>VIP RENEWAL PAYMENT</b>

👤 <b>Name:</b> {safe_full_name}
🔗 <b>Username:</b> {safe_tg_username}
🆔 <b>User ID:</b> <code>{user_id}</code>

🗃 <b>Order ID:</b> <code>{order_id}</code>

💰 <b>Amount:</b> ₦{paid_amount}
⏰ <b>Time:</b> {now}
""",
                        parse_mode="HTML"
                    )

                try:
                    bot.send_message(
                        ADMIN_ID,
                        f"🔔 VIP RENEWAL\n\n👤 {safe_full_name}\n🆔 {user_id}\n💰 ₦{paid_amount}\n\nYa sabunta VIP dinsa."
                    )
                except:
                    pass

            else:
                cur.execute(
                    """
                    INSERT INTO vip_members
                    (user_id, order_id, join_date, expire_at, status, warn1_sent, warn2_sent, payment_date)
                    VALUES (%s,%s,NULL,NULL,'active',FALSE,FALSE,NOW())
                    ON CONFLICT (user_id)
                    DO UPDATE SET
                        order_id = EXCLUDED.order_id,
                        join_date = NULL,
                        expire_at = NULL,
                        status = 'active',
                        warn1_sent = FALSE,
                        warn2_sent = FALSE,
                        payment_date = NOW()
                    """,
                    (user_id, order_id)
                )

                conn.commit()
                cur.close()
                conn.close()

                vip_kb = InlineKeyboardMarkup()
                vip_kb.add(
                    InlineKeyboardButton(
                        "🔐 JOIN VIP GROUP",
                        callback_data=f"vipnow:{order_id}"
                    )
                )

                bot.send_message(
                    user_id,
                    f"""💎 <b>VIP SUBSCRIPTION ACTIVATED</b>

👤 <b>Name:</b> {safe_full_name}
🆔 <b>User ID:</b> <code>{user_id}</code>

💳 <b>Amount Paid:</b> ₦{paid_amount}

📅 <b>Start Date:</b> {start_local.strftime("%Y-%m-%d")}
⏳ <b>End Date:</b> {end_local.strftime("%Y-%m-%d")}

🔐 Click the button below to join the VIP Group.
""",
                    parse_mode="HTML",
                    reply_markup=vip_kb
                )

                if PAYMENT_NOTIFY_GROUP:
                    now = (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")

                    bot.send_message(
                        PAYMENT_NOTIFY_GROUP,
                        f"""💎 <b>NEW VIP SUBSCRIPTION</b>

👤 <b>Name:</b> {safe_full_name}
🔗 <b>Username:</b> {safe_tg_username}
🆔 <b>User ID:</b> <code>{user_id}</code>

🗃 <b>Order ID:</b> <code>{order_id}</code>

💰 <b>Amount:</b> ₦{paid_amount}
⏰ <b>Time:</b> {now}
""",
                        parse_mode="HTML"
                    )

            return "OK", 200

        return "OK", 200

    except Exception as e:
        print(f"Webhook Error: {e}")
        return "Internal Error", 500




# 
# ========= TELEGRAM WEBHOOK =========
@app.route("/telegram", methods=["POST"])
def telegram_webhook():
    update = telebot.types.Update.de_json(
        request.stream.read().decode("utf-8")
    )
    bot.process_new_updates([update])
    return "OK", 200




# ============================================================
# MOVIE ORIGINAL NAME RECOGNITION SYSTEM
# COMPLETE VERSION - BACK DATABASE
#
# MAIN DATABASE (READ ONLY):
#   items
#   series
#
# BACK DATABASE (WRITE ONLY):
#   movies_name
#
# POSTER RELATION:
#   series.file_id = items.file_id
#
# NO ALTER TABLE
# NO INSERT / UPDATE / DELETE IN MAIN DATABASE
# NO ALL CHAT DATABASE
# NO CHANGE TO ADD MOVIE
# NO CHANGE TO FILM UPDATER
# NO ORDER_ITEMS MODIFICATION
# ============================================================

import re
import uuid
import threading

from telebot.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    InputMediaPhoto
)


# ============================================================
# REQUIRED EXISTING VARIABLES
# ============================================================
#
# bot
# ADMINS
# MOVIES_NAME
# get_conn()
# get_back_db_conn()
#
# BACK DB movies_name table:
# group_key
# original_title
# release_year
# lead_actors
#
# ============================================================


# ============================================================
# GLOBAL MEMORY
# ============================================================

MOVIES_NAME_BATCH = []

MOVIES_NAME_PROCESSING = False

MOVIES_NAME_LOCK = threading.RLock()

MOVIES_NAME_ACTIVE = {}


# ============================================================
# NORMALIZE TITLE
# CASE AND EXTRA SPACES ARE IGNORED.
# LETTERS AND PUNCTUATION MUST MATCH.
# ============================================================

def movies_name_normalize(value):

    return re.sub(
        r"\s+",
        " ",
        str(value or "").strip()
    ).casefold()


# ============================================================
# CHANNEL / ADMIN SECURITY
# ============================================================

def movies_name_is_admin(message):

    sender = getattr(
        message,
        "from_user",
        None
    )

    if sender and sender.id in ADMINS:
        return True

    sender_chat = getattr(
        message,
        "sender_chat",
        None
    )

    # Telegram may hide the individual publisher
    # of a channel post.
    #
    # Only trusted admins should have permission
    # to publish in this private channel.

    if (
        sender_chat
        and sender_chat.id == MOVIES_NAME
    ):
        return True

    return False


# ============================================================
# PARSE MOVIE CAPTION
#
# FIRST LINE:
#   ADMIN TITLE
#
# OPTIONAL LINES BEFORE ORIGINAL TITLE:
#   LEAD ACTORS
#
# REQUIRED:
#   ORIGINAL TITLE - YEAR
#
# OPTIONAL AFTER YEAR:
#   PRICE / OTHER TEXT
#
# UPDATE:
#   MUST BE FINAL NON-EMPTY LINE
# ============================================================

def movies_name_parse(text):

    lines = [
        line.strip()
        for line in (text or "").splitlines()
        if line.strip()
    ]

    if len(lines) < 2:
        return None

    update_mode = False

    # UPDATE only works when it is the last line.

    if lines[-1].casefold() == "update":

        update_mode = True
        lines.pop()

    if len(lines) < 2:
        return None

    admin_title = lines[0]

    if not admin_title:
        return None

    year_pattern = re.compile(
        r"^(.+?)\s*-\s*((?:18|19|20|21)\d{2})$"
    )

    original_title = None
    release_year = None
    original_index = None

    for index in range(1, len(lines)):

        match = year_pattern.match(
            lines[index]
        )

        if match:

            original_title = match.group(1).strip()

            release_year = int(match.group(2))

            original_index = index

            break

    if not original_title or not release_year:
        return None

    # Lines before original title are actors.
    # Price and other lines after the year are ignored.

    actor_lines = lines[1:original_index]

    lead_actors = (
        "\n".join(actor_lines).strip()
        if actor_lines
        else None
    )

    return {

        "admin_title": admin_title,

        "original_title": original_title,

        "release_year": release_year,

        "lead_actors": lead_actors,

        "update_mode": update_mode

    }


# ============================================================
# FIND EXACT MOVIE AND POSTER
#
# READ ONLY:
#   items
#   series
#
# POSTER:
#   series.file_id = items.file_id
#
# SAME GROUP KEY = ONE MOVIE
# DIFFERENT GROUP KEYS = DIFFERENT MOVIES
# ============================================================

def movies_name_find_candidates(admin_title):

    conn = None
    cur = None

    try:

        conn = get_conn()
        cur = conn.cursor()

        normalized_title = movies_name_normalize(
            admin_title
        )

        cur.execute(
            """
            SELECT
                i.id,
                i.group_key,
                i.title,
                s.poster_file_id

            FROM items i

            LEFT JOIN series s
                ON s.file_id = i.file_id

            WHERE
                LOWER(
                    REGEXP_REPLACE(
                        BTRIM(i.title),
                        '[[:space:]]+',
                        ' ',
                        'g'
                    )
                ) = LOWER(%s)

            ORDER BY i.id ASC
            """,
            (normalized_title,)
        )

        rows = cur.fetchall()

        if not rows:

            return {
                "status": "not_found",
                "candidates": []
            }

        groups = {}

        missing_group_key = False

        for (
            item_id,
            group_key,
            db_title,
            poster_file_id
        ) in rows:

            # Final exact comparison.

            if (
                movies_name_normalize(db_title)
                != normalized_title
            ):
                continue

            if (
                not group_key
                or not str(group_key).strip()
            ):

                missing_group_key = True
                continue

            key = str(group_key)

            if key not in groups:

                groups[key] = {

                    "group_key": key,

                    "title": db_title,

                    "poster_file_id": poster_file_id,

                    "item_ids": [item_id]

                }

            else:

                if item_id not in groups[key]["item_ids"]:

                    groups[key]["item_ids"].append(
                        item_id
                    )

                if (
                    not groups[key]["poster_file_id"]
                    and poster_file_id
                ):

                    groups[key]["poster_file_id"] = (
                        poster_file_id
                    )

        # Do not guess when matching items
        # have missing group keys.

        if missing_group_key:

            return {

                "status": "missing_group_key",

                "candidates": []

            }

        candidates = list(groups.values())

        if not candidates:

            return {

                "status": "not_found",

                "candidates": []

            }

        if len(candidates) > 1:

            return {

                "status": "duplicate",

                "candidates": candidates,

                "count": len(candidates)

            }

        return {

            "status": "success",

            "group_key": candidates[0]["group_key"],

            "candidates": candidates

        }

    except Exception as e:

        print(
            "❌ ITEMS / SERIES SEARCH ERROR:",
            repr(e)
        )

        return {

            "status": "database_error",

            "candidates": [],

            "error": str(e)

        }

    finally:

        if cur:
            cur.close()

        if conn:
            conn.close()


# ============================================================
# SAVE / UPDATE MOVIES_NAME
#
# IMPORTANT:
# ALL WRITING NOW GOES TO BACK DATABASE.
#
# INSERT:
#   ONLY WHEN UPDATE IS ABSENT
#   EXISTING RECORD IS REJECTED
#
# UPDATE:
#   ONLY WHEN FINAL UPDATE MARKER EXISTS
#   EXISTING RECORD MUST BE FOUND
#
# OLD ACTORS ARE PRESERVED IF OMITTED
# ============================================================

def movies_name_save(
    group_key,
    original_title,
    release_year,
    lead_actors,
    update_mode=False
):

    conn = None
    cur = None

    try:

        # BACK DATABASE ONLY.
        # ALL CHAT DATABASE IS NO LONGER USED HERE.

        conn = get_back_db_conn()

        if conn is None:

            raise RuntimeError(
                "BACK DATABASE CONNECTION FAILED"
            )

        cur = conn.cursor()

        # ================= UPDATE MODE =================

        if update_mode:

            cur.execute(
                """
                UPDATE public.movies_name

                SET
                    original_title = %s,

                    release_year = %s,

                    lead_actors = COALESCE(
                        %s,
                        lead_actors
                    )

                WHERE group_key = %s

                RETURNING group_key
                """,
                (
                    original_title,
                    release_year,
                    lead_actors,
                    group_key
                )
            )

            updated = cur.fetchone()

            if not updated:

                conn.rollback()

                return {
                    "status": "update_not_found"
                }

            conn.commit()

            return {
                "status": "updated"
            }

        # ================= INSERT MODE =================

        cur.execute(
            """
            INSERT INTO public.movies_name (
                group_key,
                original_title,
                release_year,
                lead_actors
            )

            VALUES (%s, %s, %s, %s)

            ON CONFLICT (group_key)
            DO NOTHING

            RETURNING group_key
            """,
            (
                group_key,
                original_title,
                release_year,
                lead_actors
            )
        )

        inserted = cur.fetchone()

        if not inserted:

            conn.rollback()

            return {
                "status": "already_exists"
            }

        conn.commit()

        return {
            "status": "inserted"
        }

    except Exception as e:

        if conn:
            conn.rollback()

        print(
            "❌ BACK DB MOVIES_NAME SAVE ERROR:",
            repr(e)
        )

        return {

            "status": "database_error",

            "error": str(e)

        }

    finally:

        if cur:
            cur.close()

        if conn:
            conn.close()


# ============================================================
# PROCESS SELECTED MOVIE
# ============================================================

def movies_name_process_selected(
    item,
    movie_data,
    group_key
):

    result = movies_name_save(

        group_key=group_key,

        original_title=movie_data["original_title"],

        release_year=movie_data["release_year"],

        lead_actors=movie_data["lead_actors"],

        update_mode=movie_data["update_mode"]

    )

    status = result["status"]

    if status == "inserted":

        action = "INSERTED"

    elif status == "updated":

        action = "UPDATED"

    elif status == "already_exists":

        return {

            "success": False,

            "reason": (
                "DUPLICATE RECORD.\n"
                "This group_key already exists.\n"
                "Nothing was changed.\n"
                "Use UPDATE as the final caption line."
            )

        }

    elif status == "update_not_found":

        return {

            "success": False,

            "reason": (
                "UPDATE REJECTED.\n"
                "No existing movies_name record was found.\n"
                "No new record was created."
            )

        }

    else:

        return {

            "success": False,

            "reason": (
                "DATABASE ERROR:\n"
                + result.get("error", "Unknown error")
            )

        }

    return {

        "success": True,

        "action": action,

        "group_key": group_key,

        "admin_title": movie_data["admin_title"]

    }


# ============================================================
# ERROR REPORT
#
# EDIT THE ORIGINAL CHANNEL POST INSTEAD OF
# SENDING A NEW ERROR MESSAGE EVERY TIME.
#
# ORIGINAL CAPTION/TEXT IS PRESERVED.
# ============================================================

def movies_name_send_error(item, index, reason):

    try:

        original_text = (
            item.get("text", "") or ""
        )

        error_text = (
            f"❌ MOVIE ERROR\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"Item: {index}\n\n"
            f"Reason:\n{reason}"
        )

        message_id = item.get("message_id")

        if not message_id:

            print(
                "❌ ERROR REPORT: Original message ID missing:",
                index
            )

            return

        if item.get("photo_file_id"):

            caption = (
                original_text[:650]
                + "\n\n"
                + error_text
            )

            bot.edit_message_caption(

                caption=caption[:1024],

                chat_id=MOVIES_NAME,

                message_id=message_id,

                parse_mode=None

            )

        else:

            text = (
                original_text[:2500]
                + "\n\n"
                + error_text
            )

            bot.edit_message_text(

                text[:4096],

                chat_id=MOVIES_NAME,

                message_id=message_id,

                parse_mode=None

            )

    except Exception as e:

        print(
            "❌ ERROR REPORT EDIT FAILED:",
            repr(e)
        )


# ============================================================
# PROGRESS
# ============================================================

def movies_name_update_progress(active):

    try:

        bot.edit_message_text(

            (
                f"⏳ Work done "
                f"{active['index']}/{active['total']}\n"
                f"✅ Successful: {active['successful']}\n"
                f"🆕 Inserted: {active['inserted']}\n"
                f"🔄 Updated: {active['updated']}\n"
                f"❌ Failed: {active['failed']}"
            ),

            MOVIES_NAME,

            active["progress_message_id"],

            parse_mode=None

        )

    except Exception as e:

        print(
            "⚠️ PROGRESS UPDATE ERROR:",
            repr(e)
        )


# ============================================================
# KEYBOARD
#
# ROW 1: YES | NEXT
# ROW 2: BACK | NO
# ============================================================

def movies_name_selection_keyboard(token):

    kb = InlineKeyboardMarkup()

    kb.row(

        InlineKeyboardButton(
            "Yes ✅",
            callback_data=f"mn:yes:{token}"
        ),

        InlineKeyboardButton(
            "Next ➡️",
            callback_data=f"mn:next:{token}"
        )

    )

    kb.row(

        InlineKeyboardButton(
            "↖️ Back",
            callback_data=f"mn:back:{token}"
        ),

        InlineKeyboardButton(
            "No ❌",
            callback_data=f"mn:no:{token}"
        )

    )

    return kb


# ============================================================
# SHOW POSTER / CANDIDATE
# ============================================================

def movies_name_show_candidate(active):

    candidates = active["candidates"]

    page = active["page"]

    candidate = candidates[page]

    total = len(candidates)

    caption = (

        "⚠️ AN SAMU FINA-FINAI MASU SUNA IRI DAYA\n"
        "━━━━━━━━━━━━━━━━━━\n\n"

        f"Admin title: {active['movie_data']['admin_title']}\n\n"

        f"Candidate: {page + 1}/{total}\n\n"

        f"Group Key:\n{candidate['group_key']}\n\n"

        "Shin wannan ne fim ɗin da kake nufi?\n\n"

        "Yes = Zaɓi wannan fim\n"
        "Next = Fim na gaba\n"
        "Back = Fim na baya\n"
        "No = Soke dukkan batch ɗin"

    )

    keyboard = movies_name_selection_keyboard(
        active["token"]
    )

    photo = candidate.get("poster_file_id")

    old_message_id = active.get(
        "selection_message_id"
    )

    # ================= POSTER AVAILABLE =================

    if photo:

        if old_message_id:

            try:

                bot.edit_message_media(

                    media=InputMediaPhoto(
                        media=photo,
                        caption=caption
                    ),

                    chat_id=MOVIES_NAME,

                    message_id=old_message_id,

                    reply_markup=keyboard

                )

                return

            except Exception as e:

                print(
                    "⚠️ POSTER EDIT ERROR:",
                    repr(e)
                )

                try:

                    bot.delete_message(
                        MOVIES_NAME,
                        old_message_id
                    )

                except Exception:
                    pass

        msg = bot.send_photo(

            MOVIES_NAME,

            photo,

            caption=caption,

            parse_mode=None,

            reply_markup=keyboard

        )

    # ================= POSTER NOT AVAILABLE =================

    else:

        text = (
            caption
            + "\n\n⚠️ Ba a samu poster ta series.file_id ba."
            + "\nBa za a iya tabbatar da wannan fim ta hoto ba."
        )

        if old_message_id:

            try:

                bot.edit_message_text(

                    text,

                    MOVIES_NAME,

                    old_message_id,

                    reply_markup=keyboard,

                    parse_mode=None

                )

                return

            except Exception:
                pass

        msg = bot.send_message(

            MOVIES_NAME,

            text,

            parse_mode=None,

            reply_markup=keyboard

        )

    active["selection_message_id"] = msg.message_id


# ============================================================
# FINISH BATCH
#
# EDIT EXISTING PROGRESS MESSAGE.
# DO NOT SEND ANOTHER FINAL MESSAGE.
# ============================================================

def movies_name_finish_batch(token):

    global MOVIES_NAME_PROCESSING

    active = MOVIES_NAME_ACTIVE.get(token)

    if not active:
        return

    try:

        final_text = (
            "🏁 MOVIES BATCH COMPLETED\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"📦 Total: {active['total']}\n"
            f"✅ Successful: {active['successful']}\n"
            f"🆕 New records: {active['inserted']}\n"
            f"🔄 Updated records: {active['updated']}\n"
            f"❌ Failed: {active['failed']}\n\n"
            "All items have been processed."
        )

        bot.edit_message_text(

            final_text,

            MOVIES_NAME,

            active["progress_message_id"],

            parse_mode=None

        )

    except Exception as e:

        print(
            "❌ FINAL REPORT EDIT ERROR:",
            repr(e)
        )

    finally:

        with MOVIES_NAME_LOCK:

            MOVIES_NAME_ACTIVE.pop(token, None)

            MOVIES_NAME_PROCESSING = False

        print(
            "✅ MOVIES BATCH FINISHED"
        )


# ============================================================
# PROCESS NEXT ITEM IN BATCH
# ============================================================

def movies_name_process_next(token):

    active = MOVIES_NAME_ACTIVE.get(token)

    if not active:
        return

    try:

        while active["index"] < active["total"]:

            if token not in MOVIES_NAME_ACTIVE:
                return

            index = active["index"]

            item = active["batch"][index]

            try:

                # ================= PARSE =================

                movie_data = movies_name_parse(
                    item.get("text", "")
                )

                if not movie_data:

                    active["failed"] += 1

                    movies_name_send_error(

                        item,

                        index + 1,

                        (
                            "INVALID CAPTION FORMAT.\n\n"
                            "Expected:\n"
                            "Admin title\n"
                            "Optional actors\n"
                            "Original title - YEAR\n"
                            "Optional price / extra lines\n"
                            "Optional final UPDATE"
                        )

                    )

                    active["index"] += 1

                    movies_name_update_progress(active)

                    continue

                # ================= SEARCH MAIN DATABASE =================

                match = movies_name_find_candidates(
                    movie_data["admin_title"]
                )

                status = match["status"]

                if status == "not_found":

                    active["failed"] += 1

                    movies_name_send_error(

                        item,

                        index + 1,

                        "MOVIE NOT FOUND IN ITEMS. Exact title match failed."

                    )

                    active["index"] += 1

                    movies_name_update_progress(active)

                    continue

                if status == "missing_group_key":

                    active["failed"] += 1

                    movies_name_send_error(

                        item,

                        index + 1,

                        "Matching item has a missing group_key. Saving rejected."

                    )

                    active["index"] += 1

                    movies_name_update_progress(active)

                    continue

                if status == "database_error":

                    active["failed"] += 1

                    movies_name_send_error(

                        item,

                        index + 1,

                        "ITEMS / SERIES DATABASE ERROR:\n"
                        + match.get("error", "")

                    )

                    active["index"] += 1

                    movies_name_update_progress(active)

                    continue

                # ================= MULTIPLE GROUP KEYS =================

                if status == "duplicate":

                    active["current_item"] = item

                    active["movie_data"] = movie_data

                    active["candidates"] = match["candidates"]

                    active["page"] = 0

                    active["waiting_selection"] = True

                    movies_name_show_candidate(active)

                    print(
                        "⚠️ ADMIN SELECTION REQUIRED:",
                        movie_data["admin_title"]
                    )

                    return

                # ================= ONE GROUP KEY =================

                group_key = match["group_key"]

                result = movies_name_process_selected(

                    item,

                    movie_data,

                    group_key

                )

                if result["success"]:

                    active["successful"] += 1

                    if result["action"] == "INSERTED":

                        active["inserted"] += 1

                    elif result["action"] == "UPDATED":

                        active["updated"] += 1

                    print(
                        "✅ MOVIE SAVED:",
                        result["action"],
                        group_key
                    )

                else:

                    active["failed"] += 1

                    movies_name_send_error(

                        item,

                        index + 1,

                        result["reason"]

                    )

                active["index"] += 1

                movies_name_update_progress(active)

            except Exception as e:

                active["failed"] += 1

                movies_name_send_error(

                    item,

                    index + 1,

                    "UNEXPECTED ERROR:\n" + repr(e)

                )

                active["index"] += 1

                movies_name_update_progress(active)

        movies_name_finish_batch(token)

    except Exception as e:

        print(
            "🔥 BATCH PROCESSING ERROR:",
            repr(e)
        )

        movies_name_finish_batch(token)


# ============================================================
# CANCEL ENTIRE BATCH
# ============================================================

def movies_name_cancel_batch(token):

    global MOVIES_NAME_PROCESSING

    active = MOVIES_NAME_ACTIVE.get(token)

    if not active:
        return

    remaining = (
        active["total"] - active["index"]
    )

    with MOVIES_NAME_LOCK:

        MOVIES_NAME_ACTIVE.pop(token, None)

        MOVIES_NAME_BATCH.clear()

        MOVIES_NAME_PROCESSING = False

    try:

        bot.edit_message_text(

            (
                "🚫 MOVIES BATCH CANCELLED\n"
                "━━━━━━━━━━━━━━━━━━\n"
                "Admin cancelled the operation.\n\n"
                f"Remaining items discarded: {remaining}\n"
                "No further processing will continue."
            ),

            MOVIES_NAME,

            active["progress_message_id"],

            parse_mode=None

        )

    except Exception as e:

        print(
            "❌ CANCEL MESSAGE EDIT ERROR:",
            repr(e)
        )

    print(
        "🚫 MOVIES BATCH CANCELLED"
    )


# ============================================================
# CALLBACK HANDLER
# YES / NEXT / BACK / NO
# ============================================================

@bot.callback_query_handler(
    func=lambda c: (
        c.data
        and c.data.startswith("mn:")
    )
)
def movies_name_selection_callback(c):

    try:

        # ================= ADMIN SECURITY =================

        if c.from_user.id not in ADMINS:

            bot.answer_callback_query(

                c.id,

                "⛔ Ba ka da izinin yin wannan aikin.",

                show_alert=True

            )

            return

        # ================= CHANNEL SECURITY =================

        if (
            not c.message
            or c.message.chat.id != MOVIES_NAME
        ):

            bot.answer_callback_query(

                c.id,

                "Invalid channel.",

                show_alert=True

            )

            return

        parts = c.data.split(":")

        if len(parts) != 3:
            return

        action = parts[1]

        token = parts[2]

        active = MOVIES_NAME_ACTIVE.get(token)

        if not active:

            bot.answer_callback_query(

                c.id,

                "Wannan aikin ya ƙare ko an soke shi.",

                show_alert=True

            )

            return

        if not active.get("waiting_selection"):

            bot.answer_callback_query(

                c.id,

                "Babu zaɓin da ake jira.",

                show_alert=True

            )

            return

        # ================= NEXT =================

        if action == "next":

            if (
                active["page"]
                >= len(active["candidates"]) - 1
            ):

                bot.answer_callback_query(

                    c.id,

                    "❌ Babu wani fim a page din gaba!",

                    show_alert=True

                )

                return

            active["page"] += 1

            movies_name_show_candidate(active)

            bot.answer_callback_query(
                c.id,
                "An buɗe fim na gaba."
            )

            return

        # ================= BACK =================

        if action == "back":

            if active["page"] <= 0:

                bot.answer_callback_query(

                    c.id,

                    "❌ Babu wani fim a page din baya!",

                    show_alert=True

                )

                return

            active["page"] -= 1

            movies_name_show_candidate(active)

            bot.answer_callback_query(
                c.id,
                "An koma fim na baya."
            )

            return

        # ================= NO =================

        if action == "no":

            bot.answer_callback_query(

                c.id,

                "An soke batch ɗin.",

                show_alert=True

            )

            movies_name_cancel_batch(token)

            return

        # ================= YES =================

        if action == "yes":

            # Prevent double-clicks.

            active["waiting_selection"] = False

            candidate = active["candidates"][
                active["page"]
            ]

            group_key = candidate["group_key"]

            item = active["current_item"]

            movie_data = active["movie_data"]

            bot.answer_callback_query(

                c.id,

                "Ana adana fim ɗin da ka zaɓa..."

            )

            try:

                result = movies_name_process_selected(

                    item,

                    movie_data,

                    group_key

                )

                if result["success"]:

                    active["successful"] += 1

                    if result["action"] == "INSERTED":

                        active["inserted"] += 1

                    elif result["action"] == "UPDATED":

                        active["updated"] += 1

                    print(
                        "✅ ADMIN SELECTED:",
                        group_key
                    )

                else:

                    active["failed"] += 1

                    movies_name_send_error(

                        item,

                        active["index"] + 1,

                        result["reason"]

                    )

            except Exception as e:

                active["failed"] += 1

                movies_name_send_error(

                    item,

                    active["index"] + 1,

                    "SELECTION SAVE ERROR:\n" + repr(e)

                )

            # ================= NEXT BATCH ITEM =================

            active["index"] += 1

            active["current_item"] = None

            active["movie_data"] = None

            active["candidates"] = []

            active["page"] = 0

            active["selection_message_id"] = None

            movies_name_update_progress(active)

            threading.Thread(

                target=movies_name_process_next,

                args=(token,),

                daemon=True

            ).start()

            return

    except Exception as e:

        print(
            "🔥 MOVIES CALLBACK ERROR:",
            repr(e)
        )

        try:

            bot.answer_callback_query(

                c.id,

                "An samu kuskuren system.",

                show_alert=True

            )

        except Exception:
            pass


# ============================================================
# PRIVATE CHANNEL HANDLER
# PHOTO / TEXT COLLECTION
# WAIT FOR DONE
# ============================================================

@bot.channel_post_handler(
    content_types=["photo", "text"]
)
def movies_name_channel_handler(m):

    global MOVIES_NAME_PROCESSING

    try:

        # ================= CHANNEL CHECK =================

        if m.chat.id != MOVIES_NAME:
            return

        # ================= ADMIN CHECK =================

        if not movies_name_is_admin(m):
            return

        # ================= READ INPUT =================

        if m.content_type == "photo":

            incoming_text = m.caption or ""

            photo_file_id = m.photo[-1].file_id

        elif m.content_type == "text":

            incoming_text = m.text or ""

            photo_file_id = None

        else:
            return

        # ================= DONE COMMAND =================

        if (
            m.content_type == "text"
            and incoming_text.strip().casefold() == "done"
        ):

            with MOVIES_NAME_LOCK:

                if MOVIES_NAME_PROCESSING:

                    bot.send_message(

                        MOVIES_NAME,

                        "⚠️ Another batch is currently processing.",

                        parse_mode=None

                    )

                    return

                if not MOVIES_NAME_BATCH:

                    bot.send_message(

                        MOVIES_NAME,

                        "⚠️ No movies waiting for processing.",

                        parse_mode=None

                    )

                    return

                batch = list(MOVIES_NAME_BATCH)

                MOVIES_NAME_BATCH.clear()

                MOVIES_NAME_PROCESSING = True

                token = uuid.uuid4().hex[:10]

                progress = bot.send_message(

                    MOVIES_NAME,

                    f"⏳ Work done 0/{len(batch)}",

                    parse_mode=None

                )

                MOVIES_NAME_ACTIVE[token] = {

                    "token": token,

                    "batch": batch,

                    "index": 0,

                    "total": len(batch),

                    "successful": 0,

                    "failed": 0,

                    "inserted": 0,

                    "updated": 0,

                    "progress_message_id": progress.message_id,

                    "waiting_selection": False,

                    "current_item": None,

                    "movie_data": None,

                    "candidates": [],

                    "page": 0,

                    "selection_message_id": None

                }

            threading.Thread(

                target=movies_name_process_next,

                args=(token,),

                daemon=True

            ).start()

            return

        # ================= BLOCK WHILE PROCESSING =================

        with MOVIES_NAME_LOCK:

            if MOVIES_NAME_PROCESSING:

                bot.send_message(

                    MOVIES_NAME,

                    "⚠️ Ana sarrafa batch na yanzu. Jira ya gama.",

                    parse_mode=None

                )

                return

            MOVIES_NAME_BATCH.append({

                "message_id": m.message_id,

                "photo_file_id": photo_file_id,

                "text": incoming_text,

                "content_type": m.content_type

            })

            current_total = len(
                MOVIES_NAME_BATCH
            )

        # Silent collection until DONE.

        print(
            f"📥 MOVIES_NAME COLLECTED: {current_total}"
        )

    except Exception as e:

        print(
            "🔥 MOVIES_NAME CHANNEL HANDLER ERROR:",
            repr(e)
        )


# ============================================================
# END OF MOVIE ORIGINAL NAME SYSTEM
# ============================================================









# ============================================================
# ALGAITA BOT — INCREMENTAL ALL CHAT -> BACK DB ARCHIVE
# ============================================================
# PURPOSE
#   * Back up every non-system table in ALL CHAT DB.
#   * EXCLUDE movies_name (it lives permanently in BACK DB).
#   * Copy every row and every column; never delete BACK DB rows.
#   * Detect inserts and updates using row fingerprints.
#   * Keep stable UUID/TEXT/natural keys unchanged.
#   * Move SERIAL/BIGSERIAL archive IDs into a separate range:
#       first archive ID = source ID + 10000 (minimum 10001)
#       later source generations continue above the existing archive max.
#   * Keep a source->archive identity map so incremental updates target
#     the exact archived row, even after ALL CHAT DB is replaced/reset.
#   * Preserve source IDs in the map; application recovery uses stable
#     business identities (task UUID, order UUID/TEXT ID, Telegram IDs),
#     never the shifted archive-only serial IDs.
#   * Do not create/delete/poll tasks. This file is backup-only.
#   * Telegram group receives only final success, no-change, or failure reports.
#
# INTEGRATION
#   Paste this complete system into ChatBotnew.py at module level, after bot
#   and both database URL variables are defined, and before bot.polling().
#   Do not import it as a separate module: the automatic bootstrap reads the
#   main file's globals. Set BACKUP_REPORT_GROUP_ID in the main settings.
#
# REQUIREMENTS
#   psycopg2, ALL_CHAT_DATABASE_URL, BACK_DB_URL
# ============================================================

import os
import json
import time
import uuid
import hashlib
import logging
import threading
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import urlsplit, urlunsplit, unquote, quote

import psycopg2
from psycopg2 import sql
from psycopg2.extras import RealDictCursor, Json


# ============================================================
# USER SETTINGS — CHANGE ONLY THESE VALUES
# ============================================================

# Read the values already defined at the TOP of ChatBotnew.py.
# This system is intended to be pasted into that SAME file at module level.
# Change BACKUP_HOUR / BACKUP_MINS / BACKUP_REPORT_GROUP_ID only once,
# in the main settings section near the top of ChatBotnew.py.
BACKUP_HOUR = globals().get("BACKUP_HOUR", 5)
BACKUP_MINS = globals().get("BACKUP_MINS", 0)
BACKUP_REPORT_GROUP_ID = globals().get("BACKUP_REPORT_GROUP_ID", 0)

# Archive serial IDs are kept away from the fresh All Chat ID range.
BACKUP_ID_OFFSET = 10000

# Batch size controls memory use; every row is still checked.
BACKUP_BATCH_SIZE = 500
BACKUP_CONNECT_TIMEOUT = 20
BACKUP_RETRY_SECONDS = 60

# These names are internal bookkeeping, not application data tables.
BACKUP_INTERNAL_TABLES = {
    "_backup_instance_meta",
    "_backup_row_map",
    "_backup_run_log",
}


_BACKUP_THREAD = None
_BACKUP_THREAD_LOCK = threading.Lock()
_BACKUP_RUN_LOCK = threading.Lock()
_BACKUP_STOP_EVENT = threading.Event()
_BACKUP_SOURCE_URL_OVERRIDE = None
_BACKUP_DESTINATION_URL_OVERRIDE = None
_BACKUP_LAST_GROUP_SEND_ERROR = None
_BACKUP_LAST_GROUP_SEND_OK = None
_BACKUP_SCHEDULER_STARTED_AT = None


def _backup_admin_targets():
    """Find the bot owner's private Telegram ID from common main-file names."""
    candidates = []
    for name in ("BACKUP_ADMIN_ID", "ADMIN_ID", "OWNER_ID", "CREATOR_ID", "ADMIN_IDS"):
        value = globals().get(name)
        if value is None:
            continue
        if isinstance(value, (list, tuple, set)):
            candidates.extend(value)
        elif isinstance(value, dict):
            candidates.extend(value.keys())
        else:
            candidates.append(value)
    result = []
    for value in candidates:
        try:
            target = int(value)
            if target > 0 and target not in result:
                result.append(target)
        except (TypeError, ValueError):
            continue
    return result


def _backup_platform_details():
    """Return safe runtime details; never include database URLs or secrets."""
    import socket
    return {
        "host": socket.gethostname(),
        "render": "yes" if os.getenv("RENDER") or os.getenv("RENDER_SERVICE_ID") else "not detected",
        "service": os.getenv("RENDER_SERVICE_NAME") or os.getenv("RENDER_SERVICE_ID") or "unknown",
        "python": __import__("sys").version.split()[0],
        "timezone": datetime.now().astimezone().tzname() or "unknown",
    }


def _backup_admin_notify(bot_instance, message):
    """Send diagnostics to the configured private admin ID(s)."""
    targets = _backup_admin_targets()
    if not targets:
        logging.error("BACKUP ADMIN REPORT NOT SENT: no positive ADMIN_ID/OWNER_ID found in main file")
        return {"ok": False, "error": "No admin ID found. Define ADMIN_ID or BACKUP_ADMIN_ID."}
    errors = []
    sent = []
    for target in targets:
        try:
            bot_instance.send_message(target, str(message)[:3900])
            sent.append(target)
        except Exception as exc:
            errors.append(f"{target}: {type(exc).__name__}: {exc}")
            logging.exception("BACKUP ADMIN TELEGRAM REPORT FAILED for %s", target)
    return {"ok": bool(sent), "sent_to": sent, "error": "; ".join(errors) if errors else None}


def _backup_group_send_test(bot_instance, message):
    """Attempt a real group message and retain the exact Telegram failure."""
    global _BACKUP_LAST_GROUP_SEND_ERROR, _BACKUP_LAST_GROUP_SEND_OK
    try:
        _backup_send(bot_instance, message)
        _BACKUP_LAST_GROUP_SEND_OK = True
        _BACKUP_LAST_GROUP_SEND_ERROR = None
        return {"ok": True, "error": None}
    except Exception as exc:
        _BACKUP_LAST_GROUP_SEND_OK = False
        _BACKUP_LAST_GROUP_SEND_ERROR = f"{type(exc).__name__}: {exc}"
        logging.exception("BACKUP GROUP MESSAGE FAILED")
        return {"ok": False, "error": _BACKUP_LAST_GROUP_SEND_ERROR}


def _backup_send_group_report_chunks(bot_instance, lines, max_chars=3400):
    """Send a long per-table report as several Telegram messages."""
    chunks = []
    current = ""
    for line in lines:
        candidate = line if not current else current + "\n" + line
        if len(candidate) > max_chars and current:
            chunks.append(current)
            current = line
        else:
            current = candidate
    if current:
        chunks.append(current)
    results = []
    for index, chunk in enumerate(chunks, 1):
        header = f"\n[Part {index}/{len(chunks)}]" if len(chunks) > 1 else ""
        results.append(_backup_group_send_test(bot_instance, chunk + header))
    return {"ok": bool(results) and all(x.get("ok") for x in results),
            "error": "; ".join(x.get("error") for x in results if x.get("error")) or None,
            "parts": len(chunks)}


def _backup_destination_table_count(destination_conn, schema_name, table_name):
    cur = destination_conn.cursor()
    try:
        cur.execute(sql.SQL("SELECT COUNT(*) FROM {}.{}").format(
            sql.Identifier(schema_name), sql.Identifier(table_name)))
        return int(cur.fetchone()[0])
    finally:
        cur.close()


class BackupSourceError(RuntimeError):
    pass


class BackupDestinationError(RuntimeError):
    pass


class BackupSchemaError(RuntimeError):
    pass


class BackupCopyError(RuntimeError):
    pass


def _backup_clean_url(raw_url, label):
    if not raw_url:
        raise RuntimeError(f"{label} is empty")
    parts = urlsplit(str(raw_url).strip())
    if not parts.scheme or not parts.netloc:
        raise RuntimeError(f"{label} is not a valid PostgreSQL URL")
    path = unquote(parts.path or "")
    path = (path.replace("\\n", "").replace("\\r", "")
                .replace("\n", "").replace("\r", "").strip())
    if not path or path == "/":
        raise RuntimeError(f"{label} has no database name")
    return urlunsplit((parts.scheme, parts.netloc, quote(path, safe="/"),
                       parts.query, parts.fragment))


def _backup_connect_source():
    try:
        conn = psycopg2.connect(
            _backup_clean_url(_BACKUP_SOURCE_URL_OVERRIDE or os.getenv("ALL_CHAT_DATABASE_URL"), "ALL_CHAT_DATABASE_URL"),
            connect_timeout=BACKUP_CONNECT_TIMEOUT,
            sslmode="require",
        )
        conn.set_session(isolation_level="REPEATABLE READ", readonly=False, autocommit=False)
        return conn
    except Exception as exc:
        raise BackupSourceError(f"ALL CHAT DB connection failed: {exc!r}") from exc


def _backup_connect_destination():
    try:
        conn = psycopg2.connect(
            _backup_clean_url(_BACKUP_DESTINATION_URL_OVERRIDE or os.getenv("BACK_DB_URL"), "BACK_DB_URL"),
            connect_timeout=BACKUP_CONNECT_TIMEOUT,
            sslmode="require",
        )
        conn.autocommit = False
        return conn
    except Exception as exc:
        raise BackupDestinationError(f"BACK DB connection failed: {exc!r}") from exc


def _backup_send(bot_instance, message):
    group_id = int(BACKUP_REPORT_GROUP_ID or 0)
    if not group_id:
        raise RuntimeError("Set BACKUP_REPORT_GROUP_ID before enabling backup")
    if bot_instance is None:
        raise RuntimeError("Telegram bot instance was not supplied to start_backup_scheduler(bot)")
    # Telegram message limit is 4096. Keep margin for HTML-free plain text.
    message = str(message or "")
    while message:
        part = message[:3900]
        if len(message) > 3900:
            split_at = part.rfind("\n")
            if split_at > 1000:
                part = part[:split_at]
        bot_instance.send_message(group_id, part)
        message = message[len(part):].lstrip("\n")


def _backup_notify(bot_instance, message):
    """Group reporting must never prevent the database backup itself."""
    result = _backup_group_send_test(bot_instance, message)
    if not result["ok"]:
        logging.error("BACKUP TELEGRAM GROUP REPORT FAILED: %s", result["error"])
    return bool(result["ok"])



def _backup_order_tables_by_foreign_keys(source_conn, tables):
    """Topologically order parent tables before child tables for FK-safe inserts."""
    nodes = {(x["schema_name"], x["table_name"]): x for x in tables}
    deps = {key: set() for key in nodes}
    cur = source_conn.cursor()
    try:
        cur.execute("""
            SELECT pn.nspname AS parent_schema, pc.relname AS parent_table,
                   cn.nspname AS child_schema, cc.relname AS child_table
            FROM pg_constraint fk
            JOIN pg_class cc ON cc.oid=fk.conrelid
            JOIN pg_namespace cn ON cn.oid=cc.relnamespace
            JOIN pg_class pc ON pc.oid=fk.confrelid
            JOIN pg_namespace pn ON pn.oid=pc.relnamespace
            WHERE fk.contype='f'
        """)
        for parent_schema, parent_table, child_schema, child_table in cur.fetchall():
            parent = (parent_schema, parent_table)
            child = (child_schema, child_table)
            if parent in nodes and child in nodes and parent != child:
                deps[child].add(parent)
    finally:
        cur.close()
    ordered = []
    remaining = set(nodes)
    while remaining:
        ready = sorted((key for key in remaining if not (deps[key] & remaining)))
        if not ready:
            # Cyclic FK group: keep deterministic order; rows are still
            # protected by transactional failure rather than silently skipped.
            ordered.extend(nodes[key] for key in sorted(remaining))
            break
        for key in ready:
            ordered.append(nodes[key])
            remaining.remove(key)
    return ordered


def _backup_source_generation(source_conn):
    """Persist one UUID per physical All Chat database generation."""
    cur = source_conn.cursor()
    try:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS public._backup_instance_meta (
                singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
                generation_id UUID NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        cur.execute("""
            INSERT INTO public._backup_instance_meta(singleton, generation_id)
            VALUES (TRUE, %s)
            ON CONFLICT (singleton) DO NOTHING
        """, (str(uuid.uuid4()),))
        cur.execute("SELECT generation_id FROM public._backup_instance_meta WHERE singleton=TRUE")
        row = cur.fetchone()
        if not row:
            raise BackupSourceError("Could not establish All Chat database generation ID")
        source_conn.commit()
        return str(row[0])
    except Exception:
        source_conn.rollback()
        raise
    finally:
        cur.close()


def _backup_ensure_metadata(destination_conn):
    cur = destination_conn.cursor()
    try:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS public._backup_row_map (
                source_generation TEXT NOT NULL,
                schema_name TEXT NOT NULL,
                table_name TEXT NOT NULL,
                source_key TEXT NOT NULL,
                backup_key JSONB NOT NULL,
                source_hash TEXT NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY(source_generation, schema_name, table_name, source_key)
            )
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_backup_row_map_table
            ON public._backup_row_map(schema_name, table_name)
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS public._backup_run_log (
                run_id UUID PRIMARY KEY,
                source_generation TEXT NOT NULL,
                started_at TIMESTAMPTZ NOT NULL,
                completed_at TIMESTAMPTZ,
                tables_checked INTEGER NOT NULL DEFAULT 0,
                rows_seen BIGINT NOT NULL DEFAULT 0,
                rows_inserted BIGINT NOT NULL DEFAULT 0,
                rows_updated BIGINT NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                details JSONB NOT NULL DEFAULT '{}'::jsonb
            )
        """)
        # Session-level lock remains held across per-table commits.
        cur.execute("SELECT pg_try_advisory_lock(%s)", (7348291056712347,))
        locked = bool(cur.fetchone()[0])
        if not locked:
            raise RuntimeError("Another backup process already holds the BACK DB lock")
        destination_conn.commit()
        return True
    except Exception:
        destination_conn.rollback()
        raise
    finally:
        cur.close()


def _backup_list_tables(source_conn):
    cur = source_conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("""
            SELECT n.nspname AS schema_name, c.relname AS table_name
            FROM pg_class c
            JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE c.relkind IN ('r','p')
              AND n.nspname NOT IN ('pg_catalog','information_schema')
              AND n.nspname NOT LIKE 'pg_toast%%'
              AND n.nspname NOT LIKE 'pg_temp_%%'
              AND NOT (n.nspname='public' AND c.relname = ANY(%s))
              AND c.relname <> 'movies_name'
            ORDER BY n.nspname,c.relname
        """, (list(BACKUP_INTERNAL_TABLES),))
        return cur.fetchall()
    finally:
        cur.close()


def _backup_table_columns(conn, schema_name, table_name):
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("""
            SELECT column_name, data_type, udt_name, is_nullable,
                   column_default, is_identity, identity_generation,
                   ordinal_position
            FROM information_schema.columns
            WHERE table_schema=%s AND table_name=%s
            ORDER BY ordinal_position
        """, (schema_name, table_name))
        return cur.fetchall()
    finally:
        cur.close()


def _backup_table_pk(conn, schema_name, table_name):
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT a.attname
            FROM pg_index i
            JOIN pg_class c ON c.oid=i.indrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace
            JOIN unnest(i.indkey) WITH ORDINALITY AS k(attnum, ord) ON TRUE
            JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum=k.attnum
            WHERE i.indisprimary AND n.nspname=%s AND c.relname=%s
            ORDER BY k.ord
        """, (schema_name, table_name))
        return [r[0] for r in cur.fetchall()]
    finally:
        cur.close()


def _backup_is_auto_column(column_meta):
    return bool(column_meta.get("is_identity") == "YES" or
                (column_meta.get("column_default") and
                 "nextval(" in str(column_meta.get("column_default")).lower()))


def _backup_destination_key_is_unique(destination_conn, schema_name, table_name, key_columns):
    """Verify that a destination key can safely identify one row without a PK constraint."""
    if not key_columns:
        return False
    cur = destination_conn.cursor()
    try:
        null_test = sql.SQL(" OR ").join(
            sql.SQL("{} IS NULL").format(sql.Identifier(col)) for col in key_columns
        )
        cur.execute(sql.SQL("SELECT 1 FROM {}.{} WHERE {} LIMIT 1").format(
            sql.Identifier(schema_name), sql.Identifier(table_name), null_test))
        if cur.fetchone():
            return False
        group_cols = sql.SQL(",").join(sql.Identifier(col) for col in key_columns)
        cur.execute(sql.SQL("SELECT 1 FROM {}.{} GROUP BY {} HAVING COUNT(*) > 1 LIMIT 1").format(
            sql.Identifier(schema_name), sql.Identifier(table_name), group_cols))
        return cur.fetchone() is None
    finally:
        cur.close()


def _backup_schema_check(source_conn, destination_conn, schema_name, table_name):
    src = _backup_table_columns(source_conn, schema_name, table_name)
    dst = _backup_table_columns(destination_conn, schema_name, table_name)
    if not dst:
        raise BackupSchemaError(f"BACK DB table missing: {schema_name}.{table_name}")
    src_names = [x["column_name"] for x in src]
    dst_names = [x["column_name"] for x in dst]
    missing = [x for x in src_names if x not in dst_names]
    extra = [x for x in dst_names if x not in src_names]
    type_mismatch = []
    dst_by_name = {x["column_name"]: x for x in dst}
    for col in src:
        other = dst_by_name.get(col["column_name"])
        if other and (col.get("udt_name") != other.get("udt_name") or
                      col.get("data_type") != other.get("data_type")):
            type_mismatch.append((col["column_name"], col.get("data_type"),
                                  other.get("data_type")))
    src_pk = _backup_table_pk(source_conn, schema_name, table_name)
    dst_pk = _backup_table_pk(destination_conn, schema_name, table_name)
    pk_mismatch = (src_pk != dst_pk)
    ledger_pk_compatible = (
        table_name == "bot_order_payment_messages"
        and set(src_names) >= {"order_id", "user_id", "message_id"}
        and (not src_pk or not dst_pk)
    )
    # Some legacy BACK DB tables were created without carrying over the
    # source PRIMARY KEY. For tables with a configured stable natural key,
    # allow this specific case: rows are matched/updated by that natural key,
    # while SERIAL IDs are still archived in the +10000 range via row map.
    natural_key_columns = {
        "box_office_movies": ["movie_name_year"],
        "models": ["model_name"],
        "apis": ["api_key"],
        "bot_order_payment_messages": ["order_id", "user_id", "message_id"],
    }
    safe_natural_key_fallback = (
        bool(src_pk) and not dst_pk
        and table_name in natural_key_columns
        and all(col in src_names and col in dst_names
                for col in natural_key_columns[table_name])
    )
    # Older BACK DB tables may have the same PK column(s) and data types but
    # lack the PRIMARY KEY constraint. Permit this only after proving the
    # existing destination values are non-NULL and unique. Row identity remains
    # the source PK and SERIAL archive IDs still use the +10000 mapping.
    safe_missing_pk_fallback = (
        bool(src_pk) and not dst_pk
        and all(col in src_names and col in dst_names for col in src_pk)
        and _backup_destination_key_is_unique(destination_conn, schema_name,
                                              table_name, src_pk)
    )
    if missing or extra or type_mismatch or (pk_mismatch and not (
            ledger_pk_compatible or safe_natural_key_fallback or safe_missing_pk_fallback)):
        raise BackupSchemaError(
            f"Schema mismatch {schema_name}.{table_name}; missing={missing}; "
            f"extra={extra}; type_mismatch={type_mismatch}; "
            f"source_pk={src_pk}; back_pk={dst_pk}"
        )
    # Match source nullability when source permits NULL. This is a safe
    # relaxation and prevents a BACK DB NOT NULL constraint from rejecting
    # legitimate rows (e.g. manually uploaded bot_order_items with NULL item_id).
    dst_by_name = {x["column_name"]: x for x in dst}
    relax = [x["column_name"] for x in src
             if x.get("is_nullable") == "YES"
             and dst_by_name.get(x["column_name"], {}).get("is_nullable") == "NO"]
    if relax:
        cur = destination_conn.cursor()
        try:
            for col_name in relax:
                cur.execute(sql.SQL("ALTER TABLE {}.{} ALTER COLUMN {} DROP NOT NULL").format(
                    sql.Identifier(schema_name), sql.Identifier(table_name), sql.Identifier(col_name)))
            destination_conn.commit()
        except Exception:
            destination_conn.rollback()
            raise
        finally:
            cur.close()
    return src, dst


def _backup_jsonable(value):
    if isinstance(value, dict):
        return {str(k): _backup_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_backup_jsonable(v) for v in value]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime,)):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    return value


def _backup_row_hash(row, columns):
    payload = {c: _backup_jsonable(row.get(c)) for c in columns}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _backup_logical_key_columns(table_name, columns, pk_columns):
    # bot_order_items MUST use its real primary key (normally id).
    # PostgreSQL UNIQUE(order_id, item_id) permits multiple NULL item_id rows,
    # so (order_id, item_id) is NOT a safe row identity for manual uploads.
    # Using the source PK plus source-generation mapping preserves every file
    # row and prevents different NULL-item rows from overwriting one another.
    if table_name == "bot_order_items":
        if not pk_columns:
            raise BackupSchemaError(
                "bot_order_items has no primary key; refusing backup because "
                "multiple rows may share order_id and NULL item_id. Add/use a "
                "real unique row ID before backing up this table."
            )
        return list(pk_columns)

    # These keys are used only where the application schema defines them as
    # stable business identities across All Chat database generations.
    natural = {
        "box_office_movies": ["movie_name_year"],
        "models": ["model_name"],
        "apis": ["api_key"],
        "bot_order_payment_messages": ["order_id", "user_id", "message_id"],
    }
    wanted = natural.get(table_name)
    if wanted and all(x in columns for x in wanted):
        return list(wanted)
    if pk_columns:
        return list(pk_columns)
    # Last-resort identity for a table without a declared unique key.
    # _backup_process_table detects duplicate identical keys and fails safely
    # instead of silently collapsing multiple physical rows into one.
    return list(columns)


def _backup_key_text(values):
    return json.dumps(_backup_jsonable(values), sort_keys=True, separators=(",", ":"), default=str)


def _backup_load_map(destination_conn, generation, schema_name, table_name):
    cur = destination_conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute("""
            SELECT source_key,backup_key,source_hash
            FROM public._backup_row_map
            WHERE source_generation=%s AND schema_name=%s AND table_name=%s
        """, (generation, schema_name, table_name))
        return {r["source_key"]: r for r in cur.fetchall()}
    finally:
        cur.close()


def _backup_max_pk(destination_conn, schema_name, table_name, pk_column):
    cur = destination_conn.cursor()
    try:
        q = sql.SQL("SELECT COALESCE(MAX({}),0) FROM {}.{}").format(
            sql.Identifier(pk_column), sql.Identifier(schema_name), sql.Identifier(table_name))
        cur.execute(q)
        return int(cur.fetchone()[0] or 0)
    finally:
        cur.close()


def _backup_pg_value(value, column_meta=None):
    """Adapt JSON/JSONB values without flattening or losing nested content.

    psycopg2 cannot adapt a raw Python dict.  JSON/JSONB columns must be sent
    through psycopg2.extras.Json.  Lists/tuples are wrapped only when the
    source column is JSON/JSONB, so native PostgreSQL array columns keep their
    normal psycopg2 adaptation behavior.
    """
    meta = column_meta or {}
    data_type = str(meta.get("data_type") or "").lower()
    udt_name = str(meta.get("udt_name") or "").lower()
    is_json_column = data_type in ("json", "jsonb") or udt_name in ("json", "jsonb")

    if is_json_column or isinstance(value, dict):
        if value is None:
            return None
        return Json(
            value,
            dumps=lambda obj: json.dumps(
                obj, ensure_ascii=False, separators=(",", ":"), default=str
            ),
        )
    return value


def _backup_upsert_row(destination_conn, schema_name, table_name,
                       columns, pk_columns, row_data, backup_key_values,
                       column_meta=None):
    values = dict(row_data)
    meta_by_name = {item.get("column_name"): item for item in (column_meta or [])}
    adapted_values = {name: _backup_pg_value(values.get(name), meta_by_name.get(name))
                      for name in columns}
    if pk_columns:
        values.update(backup_key_values)
        names = list(columns)
        placeholders = sql.SQL(",").join(sql.Placeholder() for _ in names)
        identifiers = sql.SQL(",").join(sql.Identifier(n) for n in names)
        pk_sql = sql.SQL(",").join(sql.Identifier(n) for n in pk_columns)
        update_cols = [n for n in names if n not in pk_columns]
        if update_cols:
            update_sql = sql.SQL(",").join(
                sql.SQL("{}=EXCLUDED.{}").format(sql.Identifier(n), sql.Identifier(n))
                for n in update_cols)
            conflict_sql = sql.SQL("ON CONFLICT ({}) DO UPDATE SET {}").format(pk_sql, update_sql)
        else:
            conflict_sql = sql.SQL("ON CONFLICT ({}) DO NOTHING").format(pk_sql)
        query = sql.SQL("INSERT INTO {}.{} ({}) VALUES ({}) {}").format(
            sql.Identifier(schema_name), sql.Identifier(table_name), identifiers,
            placeholders, conflict_sql)
        cur = destination_conn.cursor()
        try:
            cur.execute(query, [adapted_values.get(n) for n in names])
            return cur.rowcount
        finally:
            cur.close()

    # No declared destination primary key: use the configured stable natural
    # identity, not the archive SERIAL id stored alongside it in the map.
    natural_keys = {
        "box_office_movies": ["movie_name_year"],
        "models": ["model_name"],
        "apis": ["api_key"],
        "bot_order_payment_messages": ["order_id", "user_id", "message_id"],
    }
    configured = natural_keys.get(table_name, [])
    key_cols = (configured if configured and all(k in backup_key_values for k in configured)
                else list(backup_key_values.keys()))
    where_sql = sql.SQL(" AND ").join(
        sql.SQL("{} IS NOT DISTINCT FROM %s").format(sql.Identifier(n)) for n in key_cols)
    cur = destination_conn.cursor()
    try:
        cur.execute(sql.SQL("SELECT 1 FROM {}.{} WHERE {} LIMIT 1").format(
            sql.Identifier(schema_name), sql.Identifier(table_name), where_sql),
            [backup_key_values[n] for n in key_cols])
        exists = cur.fetchone() is not None
        if exists:
            update_cols = [n for n in columns if n not in key_cols]
            if update_cols:
                set_sql = sql.SQL(",").join(
                    sql.SQL("{}=%s").format(sql.Identifier(n)) for n in update_cols)
                cur.execute(sql.SQL("UPDATE {}.{} SET {} WHERE {}").format(
                    sql.Identifier(schema_name), sql.Identifier(table_name), set_sql, where_sql),
                    [adapted_values.get(n) for n in update_cols] +
                    [_backup_pg_value(backup_key_values[n], meta_by_name.get(n)) for n in key_cols])
            return 2
        names = list(columns)
        cur.execute(sql.SQL("INSERT INTO {}.{} ({}) VALUES ({})").format(
            sql.Identifier(schema_name), sql.Identifier(table_name),
            sql.SQL(",").join(sql.Identifier(n) for n in names),
            sql.SQL(",").join(sql.Placeholder() for _ in names)),
            [adapted_values.get(n) for n in names])
        return 1
    finally:
        cur.close()


def _backup_write_map(destination_conn, generation, schema_name, table_name,
                      source_key, backup_key, row_hash):
    cur = destination_conn.cursor()
    try:
        cur.execute("""
            INSERT INTO public._backup_row_map
                (source_generation,schema_name,table_name,source_key,backup_key,source_hash,updated_at)
            VALUES (%s,%s,%s,%s,%s::jsonb,%s,NOW())
            ON CONFLICT(source_generation,schema_name,table_name,source_key)
            DO UPDATE SET backup_key=EXCLUDED.backup_key,
                          source_hash=EXCLUDED.source_hash,
                          updated_at=NOW()
        """, (generation, schema_name, table_name, source_key,
              json.dumps(backup_key, default=str), row_hash))
    finally:
        cur.close()


def _backup_process_table(source_conn, destination_conn, generation,
                          schema_name, table_name, source_meta, destination_meta):
    columns = [x["column_name"] for x in source_meta]
    source_pk = _backup_table_pk(source_conn, schema_name, table_name)
    destination_pk = _backup_table_pk(destination_conn, schema_name, table_name)
    pk = list(source_pk)
    key_cols = _backup_logical_key_columns(table_name, columns, source_pk)
    write_pk = list(source_pk)
    if destination_pk != source_pk:
        natural_key_tables = {
            "box_office_movies": ["movie_name_year"],
            "models": ["model_name"],
            "apis": ["api_key"],
            "bot_order_payment_messages": ["order_id", "user_id", "message_id"],
        }
        can_use_natural_key = (
            bool(source_pk) and not destination_pk
            and table_name in natural_key_tables
            and all(col in columns for col in natural_key_tables[table_name])
        )
        ledger_compatible = (
            table_name == "bot_order_payment_messages"
            and set(columns) >= {"order_id", "user_id", "message_id"}
            and (not destination_pk or not source_pk)
        )
        safe_missing_pk_fallback = (
            bool(source_pk) and not destination_pk
            and all(col in columns for col in source_pk)
            and _backup_destination_key_is_unique(destination_conn, schema_name,
                                                  table_name, source_pk)
        )
        if can_use_natural_key or ledger_compatible or safe_missing_pk_fallback:
            # Keep source_pk for +10000 ID generation and identity mapping,
            # but do not use ON CONFLICT(source PK) when BACK DB has no PK.
            write_pk = []
            if ledger_compatible:
                pk = []
                key_cols = _backup_logical_key_columns(table_name, columns, pk)
        else:
            raise BackupSchemaError(
                f"Primary-key mismatch {schema_name}.{table_name}: "
                f"source={source_pk}, back={destination_pk}; "
                "destination key is absent, nullable, or duplicated")

    auto_pk = None
    if len(source_pk) == 1:
        pk_meta = next((x for x in source_meta if x["column_name"] == source_pk[0]), None)
        if pk_meta and _backup_is_auto_column(pk_meta) and pk_meta.get("data_type") in (
            "smallint", "integer", "bigint"):
            auto_pk = pk[0]

    # Stable business keys can be reconciled across All Chat database rotations.
    # Pure serial-PK tables need the source generation in their map key because
    # a replacement All Chat DB can reuse the same small serial numbers.
    map_generation = generation if (auto_pk is None and key_cols == pk) else (
        generation if (auto_pk is not None and key_cols == pk) else "stable")
    mapped = _backup_load_map(destination_conn, map_generation, schema_name, table_name)
    next_backup_id = None
    if auto_pk:
        next_backup_id = _backup_max_pk(destination_conn, schema_name, table_name, auto_pk) + 1

    src_cur = source_conn.cursor(name="backup_src_" + uuid.uuid4().hex[:12],
                                 cursor_factory=RealDictCursor)
    src_cur.itersize = BACKUP_BATCH_SIZE
    select_query = sql.SQL("SELECT * FROM {}.{}").format(
        sql.Identifier(schema_name), sql.Identifier(table_name))
    # ORDER BY only stable scalar identity columns. A key made from every
    # column in a legacy no-PK table may include non-orderable JSON types.
    if pk or key_cols != columns:
        select_query += sql.SQL(" ORDER BY {} ").format(
            sql.SQL(",").join(sql.Identifier(k) for k in key_cols))
    src_cur.execute(select_query)

    seen = 0
    inserted = 0
    updated = 0
    unchanged = 0
    # A table without a primary/natural key can fall back to all columns.
    # Identical physical rows then have the same fingerprint; detect this and
    # stop rather than silently overwriting/collapsing one of those rows.
    seen_fallback_keys = set() if (not pk and key_cols == columns) else None
    try:
        while True:
            batch = src_cur.fetchmany(BACKUP_BATCH_SIZE)
            if not batch:
                break
            for source_row_obj in batch:
                source_row = dict(source_row_obj)
                seen += 1
                source_identity = {k: source_row.get(k) for k in key_cols}
                source_key = _backup_key_text(source_identity)
                if seen_fallback_keys is not None:
                    if source_key in seen_fallback_keys:
                        raise BackupSchemaError(
                            f"Duplicate indistinguishable rows found in "
                            f"{schema_name}.{table_name}; this table has no "
                            "primary/natural unique key. Backup stopped to "
                            "prevent silent row loss."
                        )
                    seen_fallback_keys.add(source_key)
                row_hash = _backup_row_hash(source_row, columns)
                previous = mapped.get(source_key)

                if previous and previous.get("source_hash") == row_hash:
                    unchanged += 1
                    continue

                if previous:
                    backup_key = previous.get("backup_key") or source_identity
                    if isinstance(backup_key, str):
                        backup_key = json.loads(backup_key)
                else:
                    backup_key = dict(source_identity)
                    if auto_pk:
                        source_id = int(source_row[auto_pk])
                        # First source generation uses source_id + 10000.
                        # A later generation always continues above the current
                        # archive maximum, preventing collision with old archive rows.
                        candidate = source_id + BACKUP_ID_OFFSET
                        archive_id = max(candidate, int(next_backup_id))
                        backup_key[auto_pk] = archive_id
                        next_backup_id = archive_id + 1

                backup_row = dict(source_row)
                if auto_pk:
                    backup_row[auto_pk] = backup_key[auto_pk]

                # If a configured stable natural key already exists in Back DB,
                # reuse its archive serial ID. bot_order_items is deliberately
                # excluded here and uses its source primary key instead.
                if auto_pk and key_cols != pk:
                    check_cur = destination_conn.cursor(cursor_factory=RealDictCursor)
                    try:
                        check_where = sql.SQL(" AND ").join(
                            sql.SQL("{} IS NOT DISTINCT FROM %s").format(sql.Identifier(k))
                            for k in key_cols)
                        if table_name == "box_office_movies" and key_cols == ["movie_name_year"]:
                            check_cur.execute(sql.SQL("SELECT {} FROM {}.{} WHERE LOWER(TRIM(movie_name_year))=LOWER(TRIM(%s)) LIMIT 1").format(
                                sql.Identifier(auto_pk), sql.Identifier(schema_name),
                                sql.Identifier(table_name)), (source_row.get("movie_name_year"),))
                        else:
                            check_cur.execute(sql.SQL("SELECT {} FROM {}.{} WHERE {} LIMIT 1").format(
                                sql.Identifier(auto_pk), sql.Identifier(schema_name),
                                sql.Identifier(table_name), check_where),
                                [source_row.get(k) for k in key_cols])
                        existing_natural = check_cur.fetchone()
                        if existing_natural:
                            backup_key[auto_pk] = int(existing_natural[auto_pk])
                            backup_row[auto_pk] = backup_key[auto_pk]
                    finally:
                        check_cur.close()

                affected = _backup_upsert_row(
                    destination_conn, schema_name, table_name,
                    columns, write_pk, backup_row, backup_key,
                    column_meta=source_meta)
                if affected == 1:
                    inserted += 1
                elif affected == 2:
                    updated += 1
                else:
                    updated += 1

                _backup_write_map(destination_conn, map_generation, schema_name,
                                  table_name, source_key, backup_key, row_hash)

            # Commit row data and its identity map together, table by table.
            destination_conn.commit()
            mapped = _backup_load_map(destination_conn, map_generation, schema_name, table_name)
    except Exception:
        destination_conn.rollback()
        raise
    finally:
        src_cur.close()

    # Keep the destination serial/identity sequence above every archived ID.
    if auto_pk:
        cur = destination_conn.cursor()
        try:
            cur.execute("SELECT pg_get_serial_sequence(%s,%s)",
                        (f'"{schema_name}"."{table_name}"', auto_pk))
            sequence_name = cur.fetchone()[0]
            if sequence_name:
                max_id = _backup_max_pk(destination_conn, schema_name, table_name, auto_pk)
                cur.execute("SELECT setval(%s, %s, %s)",
                            (sequence_name, max(max_id, 1), bool(max_id)))
                destination_conn.commit()
        finally:
            cur.close()

    return {"rows_seen": seen, "inserted": inserted,
            "updated": updated, "unchanged": unchanged}





def _backup_validate_fk_targets(source_conn):
    """Fail safely if a shifted SERIAL PK is referenced by another table.

    The supplied Algaita schema references stable keys (UUID task_id, TEXT
    worker_id/order_id, and Telegram user_id). Its SERIAL ids are surrogate
    row IDs with no inbound FK. If a future table adds an FK to one of those
    serial IDs, stop rather than silently writing a broken relationship.
    """
    cur = source_conn.cursor()
    try:
        cur.execute("""
            SELECT cn.nspname AS child_schema, cc.relname AS child_table,
                   ca.attname AS child_column, pn.nspname AS parent_schema,
                   pc.relname AS parent_table, pa.attname AS parent_column,
                   pa.attidentity, pg_catalog.pg_get_expr(ad.adbin, ad.adrelid) AS default_expr
            FROM pg_constraint fk
            JOIN pg_class cc ON cc.oid=fk.conrelid
            JOIN pg_namespace cn ON cn.oid=cc.relnamespace
            JOIN pg_class pc ON pc.oid=fk.confrelid
            JOIN pg_namespace pn ON pn.oid=pc.relnamespace
            JOIN unnest(fk.conkey, fk.confkey) WITH ORDINALITY AS k(child_attnum,parent_attnum,ord) ON TRUE
            JOIN pg_attribute ca ON ca.attrelid=cc.oid AND ca.attnum=k.child_attnum
            JOIN pg_attribute pa ON pa.attrelid=pc.oid AND pa.attnum=k.parent_attnum
            LEFT JOIN pg_attrdef ad ON ad.adrelid=pc.oid AND ad.adnum=pa.attnum
            WHERE fk.contype='f'
        """)
        rows = cur.fetchall()
        unsafe = []
        for child_schema, child_table, child_col, parent_schema, parent_table, parent_col, identity, default_expr in rows:
            is_serial = bool(identity) or bool(default_expr and "nextval(" in str(default_expr).lower())
            if is_serial:
                unsafe.append(f"{child_schema}.{child_table}.{child_col} -> {parent_schema}.{parent_table}.{parent_col}")
        if unsafe:
            raise BackupSchemaError(
                "Backup ID offset would require remapping foreign keys; "
                "these serial-key relationships were found: " + "; ".join(unsafe)
            )
    finally:
        cur.close()


def _backup_detect_and_rotate_reset_generation(source_conn, destination_conn, generation, tables):
    """Detect a TRUNCATE/sequence reset even if the source metadata row survived."""
    reset_tables = []
    for table in tables:
        schema_name, table_name = table["schema_name"], table["table_name"]
        src_meta = _backup_table_columns(source_conn, schema_name, table_name)
        columns = [x["column_name"] for x in src_meta]
        pk = _backup_table_pk(source_conn, schema_name, table_name)
        key_cols = _backup_logical_key_columns(table_name, columns, pk)
        if len(pk) != 1 or key_cols != pk:
            continue
        pk_meta = next((x for x in src_meta if x["column_name"] == pk[0]), None)
        if not pk_meta or not _backup_is_auto_column(pk_meta) or pk_meta.get("data_type") not in ("smallint", "integer", "bigint"):
            continue
        src_cur = source_conn.cursor()
        try:
            src_cur.execute(sql.SQL("SELECT COALESCE(MAX({}),0) FROM {}.{}").format(
                sql.Identifier(pk[0]), sql.Identifier(schema_name), sql.Identifier(table_name)))
            source_max = int(src_cur.fetchone()[0] or 0)
        finally:
            src_cur.close()
        old_map = _backup_load_map(destination_conn, generation, schema_name, table_name)
        mapped_max = 0
        for source_key in old_map:
            try:
                key_obj = json.loads(source_key)
                mapped_max = max(mapped_max, int(key_obj.get(pk[0]) or 0))
            except Exception:
                continue
        if mapped_max and source_max < mapped_max:
            reset_tables.append(f"{schema_name}.{table_name}: source_max={source_max}, archived_source_max={mapped_max}")

    if not reset_tables:
        return generation, []

    new_generation = str(uuid.uuid4())
    cur = source_conn.cursor()
    try:
        cur.execute("UPDATE public._backup_instance_meta SET generation_id=%s WHERE singleton=TRUE",
                    (new_generation,))
        source_conn.commit()
    except Exception:
        source_conn.rollback()
        raise
    finally:
        cur.close()
    logging.warning("ALL CHAT SERIAL ID RESET DETECTED; new backup generation=%s; tables=%s",
                    new_generation, reset_tables)
    return new_generation, reset_tables


def _backup_table_has_changes(source_conn, destination_conn, map_generation,
                              schema_name, table_name, source_meta):
    columns = [x["column_name"] for x in source_meta]
    pk = _backup_table_pk(source_conn, schema_name, table_name)
    dest_pk = _backup_table_pk(destination_conn, schema_name, table_name)
    if (table_name == "bot_order_payment_messages" and
            set(columns) >= {"order_id", "user_id", "message_id"} and
            (not dest_pk or not pk)):
        pk = []
    key_cols = _backup_logical_key_columns(table_name, columns, pk)
    mapped = _backup_load_map(destination_conn, map_generation, schema_name, table_name)
    cur = source_conn.cursor(name="backup_check_" + uuid.uuid4().hex[:12],
                             cursor_factory=RealDictCursor)
    cur.itersize = BACKUP_BATCH_SIZE
    select_query = sql.SQL("SELECT * FROM {}.{}").format(
        sql.Identifier(schema_name), sql.Identifier(table_name))
    if pk or key_cols != columns:
        select_query += sql.SQL(" ORDER BY {} ").format(
            sql.SQL(",").join(sql.Identifier(k) for k in key_cols))
    cur.execute(select_query)
    try:
        while True:
            batch = cur.fetchmany(BACKUP_BATCH_SIZE)
            if not batch:
                return False
            for obj in batch:
                row = dict(obj)
                key = _backup_key_text({k: row.get(k) for k in key_cols})
                old = mapped.get(key)
                if not old or old.get("source_hash") != _backup_row_hash(row, columns):
                    return True
    finally:
        cur.close()


def run_back_db_backup(bot_instance):
    """Run one incremental backup. Returns a summary dictionary."""
    if not _BACKUP_RUN_LOCK.acquire(blocking=False):
        logging.warning("BACKUP SKIPPED: another backup is already running")
        return {"status": "skipped", "reason": "already_running"}

    source_conn = destination_conn = None
    run_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc)
    report_started = False
    backup_lock_acquired = False
    totals = {"tables": 0, "rows_seen": 0, "inserted": 0, "updated": 0, "unchanged": 0}
    table_counts = {}
    table_results = {}
    stage = "starting"
    current_table = None
    try:
        stage = "connecting_to_all_chat_db"
        source_conn = _backup_connect_source()
        stage = "reading_all_chat_generation"
        generation = _backup_source_generation(source_conn)
        stage = "connecting_to_back_db"
        destination_conn = _backup_connect_destination()
        stage = "checking_back_db_lock_and_metadata"
        backup_lock_acquired = _backup_ensure_metadata(destination_conn)

        # Read all table names and row counts first. movies_name is excluded.
        stage = "listing_all_chat_tables"
        tables = _backup_order_tables_by_foreign_keys(
            source_conn, _backup_list_tables(source_conn))
        stage = "validating_foreign_keys"
        _backup_validate_fk_targets(source_conn)
        for t in tables:
            schema_name, table_name = t["schema_name"], t["table_name"]
            cur = source_conn.cursor()
            try:
                cur.execute(sql.SQL("SELECT COUNT(*) FROM {}.{}").format(
                    sql.Identifier(schema_name), sql.Identifier(table_name)))
                table_counts[f"{schema_name}.{table_name}"] = int(cur.fetchone()[0])
            finally:
                cur.close()

        # Validate schemas before copying any rows.
        stage = "validating_table_schemas"
        schema_cache = {}
        for t in tables:
            key = (t["schema_name"], t["table_name"])
            schema_cache[key] = _backup_schema_check(source_conn, destination_conn, *key)

        # Detect a reused/truncated All Chat database even if its internal
        # generation marker was accidentally retained. This prevents old
        # serial IDs (e.g. 1..24) from overwriting earlier archive rows.
        generation, reset_details = _backup_detect_and_rotate_reset_generation(
            source_conn, destination_conn, generation, tables)

        # Insert run record only after schema validation.
        cur = destination_conn.cursor()
        try:
            cur.execute("""
                INSERT INTO public._backup_run_log
                    (run_id,source_generation,started_at,status,details)
                VALUES (%s,%s,%s,'checking',%s::jsonb)
            """, (run_id, generation, started_at,
                  json.dumps({"row_counts": table_counts}, default=str)))
            destination_conn.commit()
        finally:
            cur.close()

        # Preflight every table before writing. This guarantees the STARTED
        # report is sent before the first backup row is copied, and a clean
        # database produces no Telegram notification at all.
        stage = "checking_for_new_or_changed_rows"
        changed_tables = []
        for t in tables:
            schema_name, table_name = t["schema_name"], t["table_name"]
            src_meta, _ = schema_cache[(schema_name, table_name)]
            pk = _backup_table_pk(source_conn, schema_name, table_name)
            dest_pk = _backup_table_pk(destination_conn, schema_name, table_name)
            cols = [x["column_name"] for x in src_meta]
            if (table_name == "bot_order_payment_messages" and
                    set(cols) >= {"order_id", "user_id", "message_id"} and
                    (not dest_pk or not pk)):
                pk = []
            key_cols = _backup_logical_key_columns(table_name, cols, pk)
            auto_pk_check = None
            if len(pk) == 1:
                pk_meta = next((x for x in src_meta if x["column_name"] == pk[0]), None)
                if pk_meta and _backup_is_auto_column(pk_meta) and pk_meta.get("data_type") in ("smallint", "integer", "bigint"):
                    auto_pk_check = pk[0]
            map_generation = generation if (auto_pk_check is not None and key_cols == pk) else (
                generation if (auto_pk_check is None and key_cols == pk) else "stable")
            if _backup_table_has_changes(source_conn, destination_conn, map_generation,
                                          schema_name, table_name, src_meta):
                changed_tables.append((schema_name, table_name))

        any_changes = bool(changed_tables)
        if any_changes:
            stage = "copying_rows_to_back_db"
            report_started = True

            for t in tables:
                schema_name, table_name = t["schema_name"], t["table_name"]
                current_table = f"{schema_name}.{table_name}"
                src_meta, dst_meta = schema_cache[(schema_name, table_name)]
                result = _backup_process_table(
                    source_conn, destination_conn, generation,
                    schema_name, table_name, src_meta, dst_meta)
                table_results[f"{schema_name}.{table_name}"] = result
                totals["tables"] += 1
                totals["rows_seen"] += result["rows_seen"]
                totals["inserted"] += result["inserted"]
                totals["updated"] += result["updated"]
                totals["unchanged"] += result["unchanged"]
        else:
            stage = "no_changes_recording_check"
            for t in tables:
                schema_name, table_name = t["schema_name"], t["table_name"]
                src_meta, _ = schema_cache[(schema_name, table_name)]
                cur = source_conn.cursor()
                try:
                    cur.execute(sql.SQL("SELECT COUNT(*) FROM {}.{}").format(
                        sql.Identifier(schema_name), sql.Identifier(table_name)))
                    rows_seen = int(cur.fetchone()[0])
                finally:
                    cur.close()
                totals["tables"] += 1
                totals["rows_seen"] += rows_seen

        if not any_changes:
            cur = destination_conn.cursor()
            try:
                cur.execute("""
                    INSERT INTO public._backup_run_log
                        (run_id,source_generation,started_at,completed_at,tables_checked,
                         rows_seen,rows_inserted,rows_updated,status,details)
                    VALUES (%s,%s,%s,NOW(),%s,%s,0,0,'no_changes',%s::jsonb)
                    ON CONFLICT(run_id) DO UPDATE SET completed_at=NOW(),status='no_changes',
                        tables_checked=EXCLUDED.tables_checked,rows_seen=EXCLUDED.rows_seen,
                        details=EXCLUDED.details
                """, (run_id, generation, started_at, totals["tables"], totals["rows_seen"],
                      json.dumps({"row_counts": table_counts}, default=str)))
                destination_conn.commit()
            finally:
                cur.close()
            logging.info("BACKUP CHECK COMPLETE: no new or changed rows")
            for t in tables:
                schema_name, table_name = t["schema_name"], t["table_name"]
                key = f"{schema_name}.{table_name}"
                back_count = _backup_destination_table_count(destination_conn, schema_name, table_name)
                source_count = table_counts.get(key, 0)
                table_results[key] = {"all_chat_rows": source_count, "back_db_rows": back_count,
                                      "inserted": 0, "updated": 0, "unchanged": source_count}
            return {"status": "no_changes", "stage": stage,
                    **totals, "table_counts": table_counts,
                    "table_results": table_results}

        stage = "writing_backup_run_log"
        completed_at = datetime.now(timezone.utc)
        cur = destination_conn.cursor()
        try:
            cur.execute("""
                INSERT INTO public._backup_run_log
                    (run_id,source_generation,started_at,completed_at,tables_checked,
                     rows_seen,rows_inserted,rows_updated,status,details)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'success',%s::jsonb)
                ON CONFLICT(run_id) DO UPDATE SET completed_at=EXCLUDED.completed_at,
                    tables_checked=EXCLUDED.tables_checked,rows_seen=EXCLUDED.rows_seen,
                    rows_inserted=EXCLUDED.rows_inserted,rows_updated=EXCLUDED.rows_updated,
                    status='success',details=EXCLUDED.details
            """, (run_id, generation, started_at, completed_at, totals["tables"],
                  totals["rows_seen"], totals["inserted"], totals["updated"],
                  json.dumps({"row_counts": table_counts, "tables": table_results}, default=str)))
            destination_conn.commit()
        finally:
            cur.close()

        interval_seconds = _backup_interval_seconds()
        next_run_at = datetime.now().astimezone() + __import__("datetime").timedelta(seconds=interval_seconds)
        finish = [
            "🟢 ALL CHAT → BACK DB BACKUP",
            "━━━━━━━━━━━━━━━━━━",
            f"📊 TABLES: {len(tables)} | 📦 ALL CHAT ROWS: {totals['rows_seen']:,}",
            f"🆕 NEW: {totals['inserted']:,} | 🔄 UPDATED: {totals['updated']:,} | ✅ SAME: {totals['unchanged']:,}",
            "",
            "📋 TABLES (ALL CHAT = BACK DB):"
        ]
        for t in tables:
            schema_name, table_name = t["schema_name"], t["table_name"]
            key = f"{schema_name}.{table_name}"
            result = table_results.get(key, {})
            source_count = table_counts.get(key, 0)
            back_count = _backup_destination_table_count(destination_conn, schema_name, table_name)
            finish.append(
                f"🟢 {table_name} ({source_count:,}) = {table_name} ({back_count:,}) | "
                f"NEW {result.get('inserted', 0):,} · UPDATED {result.get('updated', 0):,} · "
                f"SAME {result.get('unchanged', 0):,}"
            )
        finish.extend([
            "━━━━━━━━━━━━━━━━━━",
            "✅ BACKUP COMPLETED",
            f"🕒 Time: {completed_at.astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')}",
            f"⏭ Next: {next_run_at.strftime('%Y-%m-%d %H:%M:%S %Z')}",
            "🚫 Excluded: movies_name"
        ])
        group_result = _backup_send_group_report_chunks(bot_instance, finish)
        return {"status": "success", "stage": "completed",
                "group_report": group_result, **totals, "table_counts": table_counts,
                "table_results": table_results}

    except Exception as exc:
        logging.exception("BACK DB AUTOMATIC BACKUP FAILED")
        if destination_conn:
            try:
                destination_conn.rollback()
            except Exception:
                pass
        logging.error("Backup failed at stage=%s table=%s: %r", stage, current_table, exc)
        try:
            error_lines = [
                "🔴 BACKUP FAILED",
                "━━━━━━━━━━━━━━━━━━",
                f"🕒 Time: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')}",
                f"⚠️ Stage: {stage}",
                f"❌ Table: {current_table or 'Not reached'}",
                f"Error: {type(exc).__name__}: {str(exc)[:1800]}",
                "No successful completion is being reported."
            ]
            _backup_notify(bot_instance, "\n".join(error_lines))
        except Exception:
            logging.exception("BACKUP FAILURE REPORT COULD NOT BE SENT")
        return {"status": "error", "stage": stage,
                "error_type": type(exc).__name__, "error": str(exc), **totals}
    finally:
        if source_conn:
            try:
                source_conn.close()
            except Exception:
                pass
        if destination_conn:
            if backup_lock_acquired:
                try:
                    lock_cur = destination_conn.cursor()
                    lock_cur.execute("SELECT pg_advisory_unlock(%s)", (7348291056712347,))
                    lock_cur.close()
                    destination_conn.commit()
                except Exception:
                    logging.exception("BACKUP ADVISORY LOCK RELEASE FAILED")
            try:
                destination_conn.close()
            except Exception:
                pass
        _BACKUP_RUN_LOCK.release()


def _backup_interval_seconds():
    hour = int(BACKUP_HOUR or 0)
    mins = int(BACKUP_MINS or 0)
    if hour < 0 or mins < 0:
        raise ValueError("BACKUP_HOUR and BACKUP_MINS cannot be negative")
    if hour and mins:
        raise ValueError("Set only one: BACKUP_HOUR or BACKUP_MINS; the other must be 0")
    if hour:
        return hour * 3600
    if mins:
        return mins * 60
    return 0


def _backup_scheduler_loop(bot_instance):
    """Quiet scheduler: only final success, no-work, or error reports go to the group."""
    interval = _backup_interval_seconds()
    if interval <= 0:
        logging.info("BACKUP DISABLED: BACKUP_HOUR=0 and BACKUP_MINS=0")
        return

    logging.info("BACKUP scheduler active; interval=%s seconds", interval)
    while not _BACKUP_STOP_EVENT.wait(interval):
        try:
            result = run_back_db_backup(bot_instance)
            finished_at = datetime.now().astimezone()
            next_run_at = finished_at + __import__("datetime").timedelta(seconds=interval)

            if result.get("status") == "no_changes":
                message = (
                    "ℹ️ NO BACKUP NOW\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    f"🕒 Time: {finished_at.strftime('%Y-%m-%d %H:%M:%S %Z')}\n"
                    f"⏭ Next: {next_run_at.strftime('%Y-%m-%d %H:%M:%S %Z')}\n"
                    "✅ All tables checked; Back DB is already up to date."
                )
                _backup_notify(bot_instance, message)
            elif result.get("status") == "success":
                # Detailed per-table success report was already sent by run_back_db_backup.
                logging.info("BACKUP cycle completed successfully: %s", result)
            elif result.get("status") == "error":
                # The backup function already sent the single final error report.
                logging.error("BACKUP cycle failed: stage=%s error=%s", result.get("stage"), result.get("error"))
            elif result.get("status") == "skipped":
                logging.warning("BACKUP cycle skipped: %s", result.get("reason"))
        except Exception as exc:
            logging.exception("UNHANDLED BACKUP SCHEDULER ERROR")
            try:
                _backup_notify(
                    bot_instance,
                    "🔴 BACKUP FAILED\n"
                    "━━━━━━━━━━━━━━━━━━\n"
                    f"🕒 Time: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')}\n"
                    f"❌ Scheduler error: {type(exc).__name__}: {str(exc)[:1800]}"
                )
            except Exception:
                logging.exception("SCHEDULER FAILURE MESSAGE COULD NOT BE SENT")


def start_backup_scheduler(bot_instance, all_chat_database_url=None, back_db_url=None):
    """Start the quiet periodic backup after bot and DB URLs are ready."""
    global _BACKUP_THREAD, _BACKUP_SOURCE_URL_OVERRIDE, _BACKUP_DESTINATION_URL_OVERRIDE
    global _BACKUP_SCHEDULER_STARTED_AT
    with _BACKUP_THREAD_LOCK:
        if _BACKUP_THREAD and _BACKUP_THREAD.is_alive():
            logging.warning("BACKUP scheduler start ignored: thread is already alive")
            return False
        interval = _backup_interval_seconds()
        if all_chat_database_url:
            _BACKUP_SOURCE_URL_OVERRIDE = str(all_chat_database_url)
        if back_db_url:
            _BACKUP_DESTINATION_URL_OVERRIDE = str(back_db_url)
        if interval <= 0:
            logging.info("Automatic backup disabled by settings")
            return False
        if bot_instance is None:
            raise ValueError("Pass the Telegram bot object: start_backup_scheduler(bot)")

        if not BACKUP_REPORT_GROUP_ID:
            raise ValueError("Set BACKUP_REPORT_GROUP_ID to the backup report group ID")

        _BACKUP_STOP_EVENT.clear()
        _BACKUP_SCHEDULER_STARTED_AT = datetime.now().astimezone()
        next_run = _BACKUP_SCHEDULER_STARTED_AT + __import__("datetime").timedelta(seconds=interval)

        _BACKUP_THREAD = threading.Thread(
            target=_backup_scheduler_loop,
            args=(bot_instance,),
            name="back-db-auto-backup",
            daemon=True,
        )
        _BACKUP_THREAD.start()
        logging.info("BACKUP scheduler thread started; next run=%s", next_run)
        return True

def stop_backup_scheduler():
    """Optional graceful stop; normal bot shutdown may simply terminate the daemon."""
    _BACKUP_STOP_EVENT.set()


# ============================================================
# AUTOMATIC STARTUP — NO MANUAL SCHEDULER CALL REQUIRED
#
# IMPORTANT:
#   Paste this complete system at module level in the MAIN Bot 1 file,
#   AFTER `bot` and the database URL settings have been defined.
#   It will then start itself once. Do NOT put it inside a message handler.
#
#   It reads BACKUP_HOUR, BACKUP_MINS and BACKUP_REPORT_GROUP_ID from
#   the settings already defined near the TOP of the main Bot 1 file.
# ============================================================

_BACKUP_AUTO_BOOTSTRAP_THREAD = None
_BACKUP_AUTO_BOOTSTRAP_LOCK = threading.Lock()


def _backup_auto_bootstrap():
    """Wait briefly for main bot globals, then start the scheduler exactly once."""
    global _BACKUP_AUTO_BOOTSTRAP_THREAD
    max_wait_seconds = 180
    check_every_seconds = 2
    waited = 0
    last_reason = None

    while waited <= max_wait_seconds and not _BACKUP_STOP_EVENT.is_set():
        main_bot = globals().get("bot")
        source_url = (globals().get("ALL_CHAT_DATABASE_URL")
                      or os.getenv("ALL_CHAT_DATABASE_URL"))
        destination_url = (globals().get("BACK_DB_URL")
                           or os.getenv("BACK_DB_URL"))

        missing = []
        if main_bot is None:
            missing.append("bot object")
        if not source_url:
            missing.append("ALL_CHAT_DATABASE_URL")
        if not destination_url:
            missing.append("BACK_DB_URL")

        if not missing:
            try:
                started = start_backup_scheduler(
                    main_bot,
                    source_url,
                    destination_url,
                )
                logging.info("BACKUP automatic bootstrap completed; started=%s", started)
                return
            except Exception as exc:
                last_reason = f"{type(exc).__name__}: {exc}"
                logging.exception("BACKUP AUTOMATIC STARTUP FAILED")
                return

        last_reason = "Waiting for: " + ", ".join(missing)
        logging.info("BACKUP auto-start waiting (%ss): %s", waited, last_reason)
        time.sleep(check_every_seconds)
        waited += check_every_seconds

    logging.error("BACKUP AUTO-START ABORTED after %s seconds: %s", max_wait_seconds, last_reason)


def start_backup_auto_on_import():
    """Launch the bootstrap thread once when this code is loaded."""
    global _BACKUP_AUTO_BOOTSTRAP_THREAD
    with _BACKUP_AUTO_BOOTSTRAP_LOCK:
        if (_BACKUP_AUTO_BOOTSTRAP_THREAD is not None
                and _BACKUP_AUTO_BOOTSTRAP_THREAD.is_alive()):
            logging.warning("BACKUP auto-bootstrap already running; duplicate start ignored")
            return False
        _BACKUP_AUTO_BOOTSTRAP_THREAD = threading.Thread(
            target=_backup_auto_bootstrap,
            name="back-db-auto-bootstrap",
            daemon=True,
        )
        _BACKUP_AUTO_BOOTSTRAP_THREAD.start()
        logging.info("BACKUP auto-bootstrap thread launched")
        return True


# This call is intentionally at module level, like the old MOVIES_NAME
# automatic backup starter. It does not run inside a Telegram message handler.
start_backup_auto_on_import()

# ============================================================
# END BACKUP SYSTEM
# ============================================================












# ============================================================
# ALG AITA BOT — SINGLE COMBINED MODULE
# SECTION 1: BOT 1 PRIVATE VIDEO RECEIVER SYSTEM
# SECTION 2 (AT THE BOTTOM): MOVIE CHECKER + AI + ORDER SYSTEM
# Debug notifications are disabled.
# ============================================================

# BOT 1 — VIDEO RECEIVER SYSTEM
# PRIVATE DM ONLY
# VIDEO ONLY — NO IMAGE SYSTEM YET
# 50MB LIMIT
# ADULT CONTENT CAPTION CHECK
# DONT_TALK CHAT PROTECTION
# ADMIN ADD-MOVIE SYSTEM PROTECTED
# CLIP GROUP INVITE BUTTON
# ============================================================

import os
import re
import html
import logging
import threading

from datetime import datetime, timezone
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton


# ============================================================
# CONFIGURATION
# ============================================================

CLIP_MAX_SIZE = 50 * 1024 * 1024


# Admin must remain unaffected by this system.
CLIP_ADMIN_ID = int(ADMIN_ID)

_CLIP_LINK_LOCK = threading.RLock()


# ============================================================
# ADMIN USER ACCESS CONTROL — ALL CHAT DB ONLY
# ============================================================

USER_ACCESS_WARNING_TEXT = (
    "Yi hakuri, An dakatar dakai da karbar hoto ko video \n"
    "Dalili👇\n"
    "KA KARYA WASU DOKOKI \n"
    "1: Banda turo bidiyo ko hoto na BATSA\n"
    "2: Karka turo hoto da yake dauke da hotunan fina finai dayawa\n"
    "NI BA MUTUM BANE, YANA KAWO MIN CUNKOSO \n\n"
    "Daga sanda na gano wani hulda mara kyau nakan dakatar da mutum na wasu lokuta kafin na bude shi\n\n"
    "DAN ALLAH KA KIYAYE \n"
    "KASAN ME ZAKA TURO A LOKACI NA GABA"
)

_USER_ACCESS_TABLE_READY = False
_USER_ACCESS_TABLE_LOCK = threading.RLock()


def user_access_ensure_all_chat_schema():
    """Create/upgrade access-control metadata in All Chat DB only."""
    global _USER_ACCESS_TABLE_READY
    if _USER_ACCESS_TABLE_READY:
        return
    with _USER_ACCESS_TABLE_LOCK:
        if _USER_ACCESS_TABLE_READY:
            return
        conn = get_all_chat_db_conn()
        cur = None
        try:
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS public.user_access_control (
                    id BIGSERIAL PRIMARY KEY,
                    control_type TEXT NOT NULL,
                    user_id BIGINT,
                    status TEXT NOT NULL DEFAULT 'ACTIVE',
                    restriction_type TEXT,
                    blocked_until TIMESTAMPTZ,
                    reason TEXT,
                    bot_mode TEXT DEFAULT 'ON',
                    response_mode TEXT DEFAULT 'NOTIFY',
                    user_name TEXT,
                    username TEXT,
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    updated_at TIMESTAMPTZ DEFAULT NOW(),
                    CONSTRAINT user_access_control_type_check
                    CHECK (control_type IN ('USER', 'GLOBAL')),
                    CONSTRAINT user_access_control_status_check
                    CHECK (status IN ('ACTIVE', 'BLOCKED', 'OFF')),
                    CONSTRAINT user_access_control_restriction_check
                    CHECK (restriction_type IS NULL OR restriction_type IN ('TEMPORARY', 'PERMANENT')),
                    CONSTRAINT user_access_control_bot_mode_check
                    CHECK (bot_mode IN ('ON', 'OFF')),
                    CONSTRAINT user_access_control_response_check
                    CHECK (response_mode IN ('NOTIFY', 'SILENT'))
                )
            """)
            cur.execute("""
                ALTER TABLE public.user_access_control
                ADD COLUMN IF NOT EXISTS user_name TEXT
            """)
            cur.execute("""
                ALTER TABLE public.user_access_control
                ADD COLUMN IF NOT EXISTS username TEXT
            """)
            cur.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS user_access_control_global_unique
                ON public.user_access_control (control_type)
                WHERE control_type = 'GLOBAL'
            """)
            cur.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS user_access_control_user_unique
                ON public.user_access_control (user_id)
                WHERE control_type = 'USER'
            """)
            cur.execute("""
                CREATE INDEX IF NOT EXISTS user_access_control_blocked_until_idx
                ON public.user_access_control (blocked_until)
            """)
            conn.commit()
            _USER_ACCESS_TABLE_READY = True
        except Exception:
            conn.rollback()
            logging.exception("USER ACCESS CONTROL SCHEMA CHECK FAILED")
            raise
        finally:
            if cur:
                cur.close()
            conn.close()


def user_access_admin_only(message):
    return bool(
        message and message.from_user
        and int(message.from_user.id) == int(CLIP_ADMIN_ID)
    )


def user_access_get_user_details(cur, user_id):
    cur.execute("""
        SELECT
            COALESCE(NULLIF(BTRIM(CONCAT_WS(' ', first_name, last_name)), ''), 'Unknown') AS user_name,
            COALESCE(username, '') AS username
        FROM public.customers
        WHERE user_id=%s
        LIMIT 1
    """, (int(user_id),))
    row = cur.fetchone()
    if row and (row[0] or row[1]):
        return str(row[0] or "Unknown"), str(row[1] or "")
    try:
        telegram_chat = bot.get_chat(int(user_id))
        first_name = str(getattr(telegram_chat, "first_name", "") or "").strip()
        last_name = str(getattr(telegram_chat, "last_name", "") or "").strip()
        full_name = " ".join(x for x in (first_name, last_name) if x) or "Unknown"
        username = str(getattr(telegram_chat, "username", "") or "")
        return full_name, username
    except Exception:
        return (str(row[0] or "Unknown"), str(row[1] or "")) if row else ("Unknown", "")


def user_access_set_user(user_id, status, restriction_type=None,
                         blocked_until=None, reason=None):
    user_access_ensure_all_chat_schema()
    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        user_name, username = user_access_get_user_details(cur, user_id)
        cur.execute("""
            INSERT INTO public.user_access_control
                (control_type, user_id, status, restriction_type,
                 blocked_until, reason, bot_mode, response_mode,
                 user_name, username, updated_at)
            VALUES ('USER', %s, %s, %s, %s, %s, 'ON', 'NOTIFY',
                    %s, %s, NOW())
            ON CONFLICT (user_id) WHERE control_type='USER'
            DO UPDATE SET
                status=EXCLUDED.status,
                restriction_type=EXCLUDED.restriction_type,
                blocked_until=EXCLUDED.blocked_until,
                reason=EXCLUDED.reason,
                user_name=EXCLUDED.user_name,
                username=EXCLUDED.username,
                updated_at=NOW()
        """, (
            int(user_id), status, restriction_type, blocked_until,
            reason, user_name, username
        ))
        conn.commit()
        return user_name, username
    except Exception:
        conn.rollback()
        raise
    finally:
        if cur:
            cur.close()
        conn.close()


def user_access_set_global(mode):
    user_access_ensure_all_chat_schema()
    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO public.user_access_control
                (control_type, status, bot_mode, response_mode, reason, updated_at)
            VALUES ('GLOBAL', %s, %s, 'SILENT', NULL, NOW())
            ON CONFLICT (control_type) WHERE control_type='GLOBAL'
            DO UPDATE SET
                status=EXCLUDED.status,
                bot_mode=EXCLUDED.bot_mode,
                reason=NULL,
                updated_at=NOW()
        """, ('OFF' if mode == 'OFF' else 'ACTIVE', mode))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        if cur:
            cur.close()
        conn.close()


def user_access_check_media(user):
    """
    Check only when a private user sends media.
    Returns: (allowed, temporary_notice).
    No Back DB access and no background expiry scanner.
    """
    user_id = int(user.id)
    user_access_ensure_all_chat_schema()
    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT bot_mode
            FROM public.user_access_control
            WHERE control_type='GLOBAL'
            LIMIT 1
        """)
        global_row = cur.fetchone()
        if global_row and str(global_row[0] or 'ON').upper() == 'OFF':
            conn.commit()
            return False, False

        cur.execute("""
            SELECT status, restriction_type, blocked_until
            FROM public.user_access_control
            WHERE control_type='USER' AND user_id=%s
            LIMIT 1
        """, (user_id,))
        row = cur.fetchone()
        if not row:
            conn.commit()
            return True, False

        status = str(row[0] or 'ACTIVE').upper()
        restriction_type = str(row[1] or '').upper()
        blocked_until = row[2]

        if status != 'BLOCKED':
            conn.commit()
            return True, False

        if restriction_type == 'TEMPORARY' and blocked_until is not None:
            cur.execute("""
                UPDATE public.user_access_control
                SET status='ACTIVE', restriction_type=NULL,
                    blocked_until=NULL, reason=NULL, updated_at=NOW()
                WHERE control_type='USER' AND user_id=%s
                  AND status='BLOCKED' AND blocked_until <= NOW()
            """, (user_id,))
            if cur.rowcount:
                conn.commit()
                return True, False
            conn.commit()
            return False, True

        conn.commit()
        # Permanent block is silent. Unknown/indefinite block is also silent.
        return False, False
    except Exception:
        conn.rollback()
        logging.exception("USER ACCESS CHECK FAILED — MEDIA HELD SILENTLY user=%s", user_id)
        return False, False
    finally:
        if cur:
            cur.close()
        conn.close()


def user_access_parse_duration(value):
    match = re.fullmatch(r'\s*(\d+)\s*(h|hr|hrs|hour|hours|m|min|mins|minute|minutes)\s*', value or '', re.I)
    if not match:
        return None
    amount = int(match.group(1))
    unit = match.group(2).lower()
    if amount <= 0:
        return None
    return amount * (3600 if unit in ('h', 'hr', 'hrs', 'hour', 'hours') else 60)


def user_access_command_target(message, command):
    parts = (message.text or '').strip().split()
    if command == 'stop':
        if len(parts) == 3:
            duration_text, target_text = parts[1], parts[2]
        elif len(parts) == 2 and message.reply_to_message and message.reply_to_message.from_user:
            duration_text = parts[1]
            target_text = str(message.reply_to_message.from_user.id)
        else:
            return None, None
        seconds = user_access_parse_duration(duration_text)
        if not seconds:
            return None, None
        try:
            target_id = int(target_text)
        except Exception:
            return None, None
        return target_id, seconds
    if len(parts) == 2:
        try:
            return int(parts[1]), None
        except Exception:
            return None, None
    if len(parts) == 1 and message.reply_to_message and message.reply_to_message.from_user:
        return int(message.reply_to_message.from_user.id), None
    return None, None


@bot.message_handler(commands=['block'])
def user_access_block_command(message):
    if not user_access_admin_only(message):
        return
    target_id, _ = user_access_command_target(message, 'block')
    if not target_id or target_id <= 0:
        bot.reply_to(message, "Amfani: /block\\nUSER_ID")
        return
    try:
        name, username = user_access_set_user(
            target_id, 'BLOCKED', 'PERMANENT', None,
            'Admin permanent block'
        )
        bot.reply_to(
            message,
            f"🚫 An block user.\\nSuna: {name}\\nUsername: @{username or 'Babu username'}\\nID: {target_id}"
        )
    except Exception as error:
        logging.exception("ADMIN /block FAILED")
        bot.reply_to(message, f"❌ An kasa block user: {str(error)[:1000]}")


@bot.message_handler(commands=['unblock'])
def user_access_unblock_command(message):
    if not user_access_admin_only(message):
        return
    target_id, _ = user_access_command_target(message, 'unblock')
    if not target_id or target_id <= 0:
        bot.reply_to(message, "Amfani: /unblock\\nUSER_ID")
        return
    try:
        name, username = user_access_set_user(
            target_id, 'ACTIVE', None, None, None
        )
        bot.reply_to(
            message,
            f"✅ An bude user.\\nSuna: {name}\\nUsername: @{username or 'Babu username'}\\nID: {target_id}"
        )
    except Exception as error:
        logging.exception("ADMIN /unblock FAILED")
        bot.reply_to(message, f"❌ An kasa unblock user: {str(error)[:1000]}")


@bot.message_handler(commands=['stop'])
def user_access_stop_command(message):
    if not user_access_admin_only(message):
        return
    target_id, seconds = user_access_command_target(message, 'stop')
    if not target_id or target_id <= 0 or not seconds:
        bot.reply_to(
            message,
            "Amfani:\\n/stop 1h USER_ID\\n/stop 30h USER_ID\\n/stop 20mins USER_ID"
        )
        return
    try:
        from datetime import timedelta
        until = datetime.now(timezone.utc) + timedelta(seconds=seconds)
        name, username = user_access_set_user(
            target_id, 'BLOCKED', 'TEMPORARY', until,
            f'Temporary restriction for {seconds} seconds'
        )
        bot.reply_to(
            message,
            f"⏳ An dakatar da user na {seconds} seconds.\\n"
            f"Suna: {name}\\nUsername: @{username or 'Babu username'}\\n"
            f"ID: {target_id}\\n"
            f"An dakatar: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}\\n"
            f"Za a bude: {until.strftime('%Y-%m-%d %H:%M:%S UTC')}"
        )
    except Exception as error:
        logging.exception("ADMIN /stop FAILED")
        bot.reply_to(message, f"❌ An kasa dakatar da user: {str(error)[:1000]}")


@bot.message_handler(commands=['stopwork'])
def user_access_stopwork_command(message):
    if not user_access_admin_only(message):
        return
    try:
        user_access_set_global('OFF')
        bot.reply_to(message, "🔴 BOT WORK STOPPED. Ba za a karɓi sabon hoto ko video ba.")
    except Exception as error:
        logging.exception("ADMIN /stopwork FAILED")
        bot.reply_to(message, f"❌ An kasa kashe karɓar aiki: {str(error)[:1000]}")


@bot.message_handler(commands=['startwork'])
def user_access_startwork_command(message):
    if not user_access_admin_only(message):
        return
    try:
        user_access_set_global('ON')
        bot.reply_to(message, "🟢 BOT WORK STARTED. An sake buɗe karɓar hoto da video.")
    except Exception as error:
        logging.exception("ADMIN /startwork FAILED")
        bot.reply_to(message, f"❌ An kasa buɗe karɓar aiki: {str(error)[:1000]}")




# ============================================================
# HELPERS
# ============================================================

def clip_is_private_user(message):

    if not message or not message.chat:
        return False

    if message.chat.id in DONT_TALK:
        return False

    if message.chat.type != "private":
        return False

    if not message.from_user:
        return False

    if message.from_user.is_bot:
        return False

    # Protect admin and existing admin handlers.
    if int(message.from_user.id) == CLIP_ADMIN_ID:
        return False

    return True


def clip_get_user_name(user):

    parts = [
        getattr(user, "first_name", "") or "",
        getattr(user, "last_name", "") or ""
    ]

    return " ".join(
        item.strip()
        for item in parts
        if item.strip()
    ) or "Unknown"


def clip_get_user_tag(user):

    username = getattr(user, "username", None)

    return f"@{username}" if username else "Babu username"


def clip_get_video_info(message):

    if message.video:

        item = message.video

        return {
            "file_id": item.file_id,
            "file_unique_id": item.file_unique_id,
            "file_size": int(item.file_size or 0),
            "file_name": None,
            "mime_type": item.mime_type or "video/mp4",
            "file_type": "video"
        }

    if message.document:

        item = message.document

        mime = (item.mime_type or "").lower()

        if not mime.startswith("video/"):
            return None

        return {
            "file_id": item.file_id,
            "file_unique_id": item.file_unique_id,
            "file_size": int(item.file_size or 0),
            "file_name": item.file_name,
            "mime_type": item.mime_type,
            "file_type": "document_video"
        }

    return None


def clip_format_size(size):

    return f"{int(size or 0) / (1024 * 1024):.2f} MB"


def clip_build_user_media_caption(user, original_caption=None, media_label="Media"):
    """Build a Telegram media caption identifying the original DM sender."""
    full_name = clip_get_user_name(user)
    username = clip_get_user_tag(user)
    caption = (
        f"<b>{media_label} daga user</b>\n"
        f"<b>Suna:</b> {html.escape(full_name)}\n"
        f"<b>Username:</b> {html.escape(username)}\n"
        f"<b>User ID:</b> <code>{int(user.id)}</code>"
    )
    if original_caption:
        caption += f"\n\n<b>Caption na user:</b> {html.escape(str(original_caption))}"
    return caption[:1024]


# ============================================================
# ADULT CONTENT CAPTION CHECK
# ============================================================

CLIP_ADULT_KEYWORDS = [

    # English
    "porn",
    "pornography",
    "xxx",
    "sex film",
    "sex video",
    "adult video",
    "adult movie",
    "nude",
    "nudity",
    "erotic",
    "hentai",
    "sexual content",
    "18+ adult",

    # Hausa
    "batsa",
    "finafinan batsa",
    "fim din batsa",
    "bidiyon batsa",
    "tsiraici",
    "tsiraici",
    "lalata",
]


def clip_is_adult_caption(caption):

    caption = (caption or "").lower()

    normalized = re.sub(
        r"[\W_]+",
        " ",
        caption
    )

    for keyword in CLIP_ADULT_KEYWORDS:

        keyword = keyword.lower()

        if keyword in normalized:
            return True

    return False


# ============================================================
# REPORT ADULT CONTENT TO ADMIN REPORT CHANNEL
# ============================================================

def clip_send_adult_report(message, video_info):

    user = message.from_user

    full_name = clip_get_user_name(user)
    username = clip_get_user_tag(user)

    caption = (
        "🚨 VIDEO CONTENT REPORT\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"User Full Name: {full_name}\n"
        f"Username: {username}\n"
        f"User ID: {user.id}\n"
        f"Chat ID: {message.chat.id}\n"
        f"Message ID: {message.message_id}\n"
        f"Video Size: {clip_format_size(video_info['file_size'])}\n"
        f"File Name: {video_info['file_name'] or 'Unknown'}\n"
        f"File Unique ID: {video_info['file_unique_id']}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"User Caption:\n{message.caption or 'No caption'}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"Report Time: {datetime.now(timezone.utc).isoformat()}"
    )

    try:

        # Send the actual video with its report details.
        bot.copy_message(
            chat_id=AD_REPORT,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
            caption=caption[:1024]
        )

    except Exception:

        logging.exception(
            "CLIP ADULT REPORT VIDEO COPY FAILED"
        )

        # Still send the report details if video copy fails.
        bot.send_message(
            AD_REPORT,
            caption[:3900]
        )


# ============================================================
# ADULT CONTENT RESPONSE
# ============================================================

def clip_reply_adult_content(message):

    bot.reply_to(
        message,
        "Anan muna siyar da fina-finan da aka fassara zuwa harshen Hausa kawai.\n"
        "Bamu da alaka da fina-finan batsa."
    )


# ============================================================
# GET CLIP GROUP INVITE LINK
# ============================================================

def clip_create_group_invite(user_id):

    with _CLIP_LINK_LOCK:

        try:

            invite = bot.create_chat_invite_link(
                chat_id=CLIP_CHANNEL_VIDEO,
                name=f"clip-user-{user_id}",
                member_limit=1
            )

            return invite.invite_link

        except Exception:

            logging.exception(
                "CLIP GROUP INVITE FAILED — USING GROUP_MEMBER"
            )

            return GROUP_MEMBER


# ============================================================
# SEND GROUP BUTTON TO USER
# ============================================================

def clip_send_group_button(message):

    user_id = int(message.from_user.id)

    invite_link = clip_create_group_invite(
        user_id
    )

    keyboard = InlineKeyboardMarkup()

    keyboard.add(
        InlineKeyboardButton(
            "🎬 SHIGA GROUP KA AIKA VIDEO",
            url=invite_link,
            style="primary"
        )
    )

    bot.reply_to(
        message,
        "Wannan short video ka tura min shi a wannan group idan kana son Full dinsa\n"
        "Zan binciko maka shi\n"
        "Ga Group din nawa\n"
        "👇👇👇👇👇",
        reply_markup=keyboard
    )


# ============================================================
# MAIN VIDEO RECEIVER
# PRIVATE USERS ONLY
# ============================================================

# ============================================================
# VIDEO CONFIRMATION GATE — VALIDATE FIRST, CREATE TASK ONLY ON EH
# ============================================================

_CLIP_VIDEO_CONFIRMATIONS = {}
_CLIP_VIDEO_CONFIRM_LOCK = threading.RLock()


@bot.message_handler(
    content_types=["video", "document"],
    func=lambda message: clip_is_private_user(message)
)
def bot1_clip_video_receiver(message):
    video_info = group_clip_get_video(message)
    if not video_info:
        return

    access_allowed, temporary_notice = user_access_check_media(message.from_user)
    if not access_allowed:
        if temporary_notice:
            bot.reply_to(message, USER_ACCESS_WARNING_TEXT)
        return

    if video_info["file_size"] <= 0:
        bot.reply_to(message, "❌ Ba a iya karanta girman bidiyon ba.")
        return

    if video_info["file_size"] > CLIP_MAX_SIZE:
        bot.reply_to(
            message,
            "Kayi hakuri bidiyon daka turo yayi bazan sarraba bidiyon da ya hausa 50MB ba😔\n\n"
            "Rage bidiyon ka turo minti kadan daga ciki😊\n\n"
            "Sorry, the video you sent is larger than my 50MB limit.😔\n\n"
            "Please trim it to a shorter clip and send it again.😊"
        )
        return

    if group_clip_is_adult_caption(message.caption or ""):
        try:
            clip_send_adult_report(message, video_info)
        except Exception:
            logging.exception("PRIVATE ADULT VIDEO REPORT FAILED")
        clip_reply_adult_content(message)
        return

    try:
        if group_clip_pending_count(message.from_user.id) >= 10:
            group_clip_send_pending_limit_notice(message)
            return
    except Exception:
        logging.exception("VIDEO PENDING LIMIT PRE-CHECK FAILED")
        bot.reply_to(message, "An samu matsala wajen duba pending orders. Ka sake gwadawa anjima.")
        return

    keyboard = InlineKeyboardMarkup()
    keyboard.row(
        InlineKeyboardButton("EH🎬", callback_data=f"clipvideo_yes:{message.message_id}", style="primary"),
        InlineKeyboardButton("A'A❌", callback_data=f"clipvideo_no:{message.message_id}", style="success")
    )
    prompt = bot.reply_to(
        message,
        "Naga bidiyon da ka turo. Shin kana bukatar Full Complete dinsa ne?",
        reply_markup=keyboard
    )
    with _CLIP_VIDEO_CONFIRM_LOCK:
        _CLIP_VIDEO_CONFIRMATIONS[(int(message.from_user.id), int(message.message_id))] = {
            "message": message,
            "video_info": video_info,
            "prompt_chat_id": int(prompt.chat.id),
            "prompt_message_id": int(prompt.message_id),
            "original_message_id": int(message.message_id),
            "processing": False
        }


@bot.callback_query_handler(
    func=lambda call: bool(call.data and call.data.startswith("clipvideo_yes:"))
)
def bot1_clip_video_yes_callback(call):
    if not call.message or not call.from_user:
        return
    user_id = int(call.from_user.id)
    original_id = int(call.data.split(":", 1)[1])
    with _CLIP_VIDEO_CONFIRM_LOCK:
        entry_key = (user_id, original_id)
        entry = _CLIP_VIDEO_CONFIRMATIONS.get(entry_key)
        if not entry:
            bot.answer_callback_query(call.id, "Wannan tambayar ta ƙare ko ba taka ba.", show_alert=True)
            return
        if entry.get("processing"):
            bot.answer_callback_query(call.id, "Ana sarrafa wannan aikin yanzu.", show_alert=True)
            return
        entry["processing"] = True

    message = entry["message"]
    video_info = entry["video_info"]
    try:
        # Preserve the existing relay -> acknowledgement -> task flow.
        copied = bot.copy_message(
            chat_id=CLIP_CHANNEL_VIDEO,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
            caption=clip_build_user_media_caption(
                message.from_user, message.caption, "VIDEO"
            ),
            parse_mode="HTML"
        )
        # Edit the existing question (already replying to the original video)
        # into the established acknowledgement and remove the EH/A'A buttons.
        ack_message = bot.edit_message_text(
            "<b>MADALLA NA KARBI BIDIYONKA INA BINCIKAWA 😊</b>\n\n"
            "<b>Dan Allah ka jira idan na samu video din zan sanar da kai🤗</b>",
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            parse_mode="HTML",
            reply_markup=None
        )
        task_id = group_clip_create_task(
            message,
            video_info,
            ack_message,
            source_chat_id=CLIP_CHANNEL_VIDEO,
            source_message_id=int(copied.message_id)
        )
        if not task_id:
            try:
                bot.delete_message(CLIP_CHANNEL_VIDEO, int(copied.message_id))
            except Exception:
                logging.exception("DUPLICATE COPIED GROUP VIDEO CLEANUP FAILED")
            bot.send_message(message.chat.id, "An riga an karɓi wannan bidiyon. Don Allah kada ka sake turawa.")
            return
        with _CLIP_VIDEO_CONFIRM_LOCK:
            _CLIP_VIDEO_CONFIRMATIONS.pop((user_id, original_id), None)
        bot.answer_callback_query(call.id, "An karɓi bidiyon. Mun fara bincike.")
        try:
            bot.edit_message_reply_markup(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                reply_markup=None
            )
        except Exception:
            logging.exception("VIDEO CONFIRM BUTTON REMOVAL FAILED")
    except Exception:
        logging.exception("CONFIRMED PRIVATE VIDEO TASK FLOW FAILED")
        try:
            bot.delete_message(message.chat.id, message.message_id)
        except Exception:
            logging.exception("CONFIRMED VIDEO FAILURE ORIGINAL DELETE FAILED")
        try:
            if "ack_message" in locals() and ack_message:
                bot.delete_message(message.chat.id, ack_message.message_id)
        except Exception:
            logging.exception("CONFIRMED VIDEO FAILURE ACK DELETE FAILED")
        try:
            bot.send_message(
                message.chat.id,
                "❌ An samu matsala wajen karɓar bidiyonka. Don Allah ka sake gwadawa anjima."
            )
        except Exception:
            logging.exception("CONFIRMED VIDEO FAILURE NOTICE FAILED")
        try:
            if "copied" in locals() and copied:
                bot.delete_message(CLIP_CHANNEL_VIDEO, int(copied.message_id))
        except Exception:
            logging.exception("CONFIRMED VIDEO ORPHAN COPY CLEANUP FAILED")
        with _CLIP_VIDEO_CONFIRM_LOCK:
            failed_entry = _CLIP_VIDEO_CONFIRMATIONS.get((user_id, original_id))
            if failed_entry:
                failed_entry["processing"] = False
        bot.answer_callback_query(call.id, "An samu matsala. Ka sake gwadawa.", show_alert=True)


@bot.callback_query_handler(
    func=lambda call: bool(call.data and call.data.startswith("clipvideo_no:"))
)
def bot1_clip_video_no_callback(call):
    if not call.message or not call.from_user:
        return
    user_id = int(call.from_user.id)
    original_id = int(call.data.split(":", 1)[1])
    with _CLIP_VIDEO_CONFIRM_LOCK:
        entry_key = (user_id, original_id)
        entry = _CLIP_VIDEO_CONFIRMATIONS.get(entry_key)
        if not entry:
            bot.answer_callback_query(call.id, "Wannan tambayar ta ƙare ko ba taka ba.", show_alert=True)
            return
        _CLIP_VIDEO_CONFIRMATIONS.pop(entry_key, None)
    response = (
        "Kayi Hakuri Umarnin da nake kai yanzu shine Dubawa customer gajeran video idan sun turo\n\n"
        "Idan ba wannan ne nufin ka ba to ya fita a Hurumin aikina\n"
        "Nagode Sai na sake jin ka🙏🥰"
    )
    try:
        bot.edit_message_text(
            response,
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=None
        )
        bot.answer_callback_query(call.id, "An karɓi zaɓinka.")
    except Exception:
        logging.exception("VIDEO DECLINE RESPONSE FAILED")
        bot.answer_callback_query(call.id, "An kasa aika amsar. Ka sake gwadawa.", show_alert=True)


# ============================================================
# END OF FILE 1
# Paste FILE 2 immediately below this file in the same Python module.
# FILE 2 is a continuation of this file and uses its existing globals/helpers.
# ============================================================


# ============================================================
# SECTION 2 — MOVIE CHECKER SYSTEM (KEPT AT THE BOTTOM)
# ============================================================

# ============================================================
# AIfims.py — BOT 1 GROUP VIDEO + AI MOVIE MATCHING + ORDER
# Uses the existing bot and existing database connection functions.
# All Chat DB: customers, tasks, chat_messages,
#              bot_order, bot_order_items
# Back DB:     movies_name + exact-identity recovery only (via get_back_db_conn()).
# Task identity is UUID; bot_order identity is its stable TEXT order UUID.
# Archive-only BIGSERIAL IDs are never used to identify tasks/orders.
# Task creation, task polling, worker scans, and new task inserts remain All Chat DB-only.
# Movie DB:    items (via get_conn())
# ============================================================

import os, re, json, time, uuid, html, random, logging, threading, unicodedata, traceback
from datetime import datetime, timezone
from telebot import types
from telebot.types import ChatPermissions
from psycopg2.extras import RealDictCursor

# ============================================================
# 1. CONFIGURATION — CHANGE THESE VALUES HERE WHENEVER NEEDED
# ============================================================
CLIP_CHANNEL_VIDEO = -1004449824546
CLIP_ADMIN_ID = int(ADMIN_ID)
CLIP_REPORT_ID = AD_REPORT

# These are the Telegram group IDs from your main configuration.
# You can change either ID here at any time without editing other functions.
MOVIES_NAME = -1005672878790
MOVIE_CHECKER = -1005720534930
ADMIN_SHORT = -1006071517884

CLIP_MAX_SIZE = 50 * 1024 * 1024
CLIP_BAN_SECONDS = 24 * 60 * 60
CLIP_USER_RESTRICTION_SECONDS = 2 * 60 * 60
CLIP_RESULT_CHECK_INTERVAL = 2
CLIP_RESULT_THREAD_STARTED = False
_CLIP_RESULT_LOCK = threading.Lock()
_CLIP_RESULT_DELIVERY_LOCK = threading.Lock()
# Wakes the result worker immediately after Bot 1 commits a new AI task.
_CLIP_RESULT_WAKE_EVENT = threading.Event()
# Active Change Movie sessions: one pending replacement per operator.
_CHANGE_MOVIE_SESSIONS = {}
_CHANGE_MOVIE_LOCK = threading.Lock()

# Independent AI Movie Checker review sessions (separate from Change Movie).
_AI_REVIEW_SESSIONS = {}       # operator_id -> active task session
_AI_REVIEW_TASK_LOCKS = {}     # task_id -> operator_id
_AI_REVIEW_LOCK = threading.RLock()
# FUTURE EXTENSION BOUNDARY:
# The planned Akwai/Babu-to-order workflow must use its own callback prefixes,
# session registry, and task locks. It may reuse existing order/payment/delivery
# helpers, but must not take over Change Movie or AI review handlers.

# ============================================================
# DEBUG DISABLED — compatibility helper only
# ============================================================
def group_clip_debug(*args, **kwargs):
    return None


AI_MOVIE_COMPANY_PRIORITY = (
    "Algaita", "Sultan", "Mega", "Fikira", "Gwani", "C man",
    "D love", "Ysf Zamani", "Badawa", "Alhussain", "Ss Record",
    "Pk studio", "Dan Talaka", "SAY", "Mai Maggi", "YC2k", "Muhabbat",
)

# ============================================================
# 2. COMMON HELPERS
# ============================================================
def group_clip_user_name(user):
    parts = [getattr(user, "first_name", "") or "", getattr(user, "last_name", "") or ""]
    return " ".join(x.strip() for x in parts if x.strip()) or "Unknown"


def group_clip_username(user):
    return f"@{user.username}" if getattr(user, "username", None) else "Babu username"


def group_clip_safe(value):
    return html.escape(str(value or ""))


def group_clip_json_dict(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            result = json.loads(value)
            return result if isinstance(result, dict) else {}
        except Exception:
            return {}
    return {}


def group_clip_normalize_words(value):
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    value = "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", value)).strip()


def group_clip_title_match_key(value):
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]|\{[^}]*\}", " ", text)
    text = re.sub(r"\biii\b", " 3 ", text)
    text = re.sub(r"\bii\b", " 2 ", text)
    text = re.sub(r"\biv\b", " 4 ", text)
    text = re.sub(r"\bi\b", " 1 ", text)
    text = re.sub(r"\bv\b", " 5 ", text)
    text = re.sub(r"\bsi\s*([0-9]+)\b", r" \1 ", text)
    text = re.sub(r"\bs([0-9]+)\b", r" \1 ", text)
    return group_clip_normalize_words(text)


def group_clip_title_similarity(a, b):
    from difflib import SequenceMatcher
    ka, kb = group_clip_title_match_key(a), group_clip_title_match_key(b)
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 1.0
    ta, tb = set(ka.split()), set(kb.split())
    overlap = len(ta & tb) / max(1, len(ta | tb))
    return max(SequenceMatcher(None, ka, kb).ratio(), overlap)


# ============================================================
# 3. GROUP REPLIES
# ============================================================
GROUP_CLIP_REPLY_MESSAGES = (
    "Malam {name} kaje ka huta ina kan bincika bidiyo dinka zan aika da sakamako a Private Chat🤗",
    "Malam {name} aikinka zan shiga yanzu\nKa duba Private chat ka karbi Complete ba fim din😍",
    "Yallabai {name} Karka damu zan duba wannan gajeren video zan turama cikakken sa A Private chat 😎",
    "Aha naga wannan sakon naka malam {name}\nZan duba video din zan sa maka cikakken sa a Private chat 🥰🙏",
    "Yauwa na ga wannan video din🥳\nKarka damu malam {name} zan bincika shi kuma zan tura maka cikakken a Private chat 🤠",
)


def group_clip_send_random_group_reply(message):
    name = getattr(message.from_user, "first_name", None) or group_clip_user_name(message.from_user) or "Aboki"
    text = random.choice(GROUP_CLIP_REPLY_MESSAGES).format(name=group_clip_safe(name))
    return bot.copy_message(message.chat.id, message.chat.id, message.message_id,
                            caption=f"<b>{text}</b>", parse_mode="HTML",
                            reply_to_message_id=message.message_id)


# ============================================================
# 4. TWO-HOUR RESTRICTION + ADMIN NOTICE
# ============================================================
def group_clip_restrict_user_2_hours(message):
    user, group_id = message.from_user, message.chat.id
    try:
        bot.restrict_chat_member(
            chat_id=group_id, user_id=user.id,
            until_date=int(time.time()) + CLIP_USER_RESTRICTION_SECONDS,
            permissions=ChatPermissions(
                can_send_messages=False, can_send_audios=False,
                can_send_documents=False, can_send_photos=False,
                can_send_videos=False, can_send_video_notes=False,
                can_send_voice_notes=False, can_send_polls=False,
                can_send_other_messages=False, can_add_web_page_previews=False))
        bot.send_message(CLIP_ADMIN_ID,
            "✅ AN DAKATAR DA USER NA TSAYIN 2 HOURS\n━━━━━━━━━━━━━━━━━━━━\n"
            f"User: {group_clip_safe(group_clip_user_name(user))}\n"
            f"User ID: <code>{user.id}</code>\nGroup ID: <code>{group_id}</code>\n"
            f"Message ID: <code>{message.message_id}</code>\n━━━━━━━━━━━━━━━━━━━━", parse_mode="HTML")
        return True
    except Exception as error:
        logging.exception("GROUP USER 2-HOUR RESTRICTION FAILED")
        try:
            bot.send_message(CLIP_ADMIN_ID,
                "❌ AN KASA DAKATAR DA USER\n"
                f"User: {group_clip_safe(group_clip_user_name(user))}\n"
                f"User ID: <code>{user.id}</code>\nGroup ID: <code>{group_id}</code>\n"
                f"Dalili: {group_clip_safe(str(error)[:2000])}", parse_mode="HTML")
        except Exception:
            logging.exception("RESTRICTION FAILURE ADMIN NOTICE FAILED")
        return False


# ============================================================
# 5. ADMIN /unban USER_ID
# ============================================================
@bot.message_handler(commands=["unban"])
def group_clip_admin_unban(message):
    if not message.from_user or int(message.from_user.id) != CLIP_ADMIN_ID:
        return
    parts = (message.text or "").strip().split()
    if len(parts) != 2:
        bot.reply_to(message, "<b>Amfani:</b>\n/unban USER_ID\n\n<b>Misali:</b>\n/unban 9383838383", parse_mode="HTML")
        return
    try:
        target_id = int(parts[1])
        if target_id <= 0:
            raise ValueError("Invalid user ID")
        bot.restrict_chat_member(
            chat_id=CLIP_CHANNEL_VIDEO, user_id=target_id,
            permissions=ChatPermissions(
                can_send_messages=True, can_send_audios=True,
                can_send_documents=True, can_send_photos=True,
                can_send_videos=True, can_send_video_notes=True,
                can_send_voice_notes=True, can_send_polls=True,
                can_send_other_messages=True, can_add_web_page_previews=True))
        bot.reply_to(message,
            "<b>✅ AN BUƊE USER NASARA!</b>\n"
            f"User ID: <code>{target_id}</code>\nGroup ID: <code>{CLIP_CHANNEL_VIDEO}</code>", parse_mode="HTML")
    except ValueError:
        bot.reply_to(message, "<b>❌ User ID bai dace ba.</b>\nMisali: /unban 9383838383", parse_mode="HTML")
    except Exception as error:
        logging.exception("ADMIN UNBAN COMMAND FAILED")
        bot.reply_to(message, f"<b>❌ AN KASA BUƊE USER</b>\n{group_clip_safe(str(error)[:2000])}", parse_mode="HTML")


# ============================================================
# 6. FILTER + VIDEO DETECTION
# ============================================================
def group_clip_is_valid(message):
    return bool(message and message.chat and message.chat.id == CLIP_CHANNEL_VIDEO
                and message.chat.type in ("group", "supergroup")
                and message.from_user and not message.from_user.is_bot
                and int(message.from_user.id) != CLIP_ADMIN_ID)


def group_clip_get_video(message):
    if message.video:
        item = message.video
        return {"file_id": item.file_id, "file_unique_id": item.file_unique_id,
                "file_size": int(item.file_size or 0), "file_name": None,
                "mime_type": item.mime_type or "video/mp4", "file_type": "video"}
    if message.document and (message.document.mime_type or "").lower().startswith("video/"):
        item = message.document
        return {"file_id": item.file_id, "file_unique_id": item.file_unique_id,
                "file_size": int(item.file_size or 0), "file_name": item.file_name,
                "mime_type": item.mime_type, "file_type": "document_video"}
    return None


def group_clip_oversize_video(message):
    try:
        bot.copy_message(message.from_user.id, message.chat.id, message.message_id)
        bot.send_message(message.from_user.id,
            "<b>Wannan Video da ka tura a group yayi girma.</b>\n"
            "Bani da izinin sarrafa video da ya wuce 50MB.\n\n"
            "Ka rage girmansa ka sake aiko shi a Group din☺️\n\nMun gode.", parse_mode="HTML")
    except Exception:
        logging.exception("OVERSIZE VIDEO USER DM FAILED")
    finally:
        try:
            bot.delete_message(message.chat.id, message.message_id)
        except Exception:
            logging.exception("OVERSIZE VIDEO GROUP DELETE FAILED")
    return False


# ============================================================
# 7. ADULT CAPTION PROTECTION
# ============================================================
GROUP_CLIP_ADULT_KEYWORDS = (
    "porn", "porno", "pornography", "xxx", "sex", "sexual", "sex video", "sex film",
    "adult", "adult video", "adult movie", "nude", "nudes", "nudity", "naked", "erotic",
    "hentai", "blowjob", "handjob", "onlyfans", "milf", "rape", "incest", "orgasm",
    "masturbation", "batsa", "tsiraici", "iskanci", "karuwanci", "lalata",
    "bidiyon batsa", "hotunan batsa", "finafinan batsa", "fim din batsa")


def group_clip_normalize_caption(caption):
    value = unicodedata.normalize("NFKC", caption or "").lower()
    value = "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))
    for old, new in {"@":"a", "0":"o", "1":"i", "!":"i", "3":"e", "4":"a", "5":"s", "$":"s", "7":"t", "8":"b"}.items():
        value = value.replace(old, new)
    return re.sub(r"[^a-z0-9]+", "", value)


def group_clip_is_adult_caption(caption):
    normalized = group_clip_normalize_caption(caption)
    return any(group_clip_normalize_caption(word) in normalized for word in GROUP_CLIP_ADULT_KEYWORDS)


def group_clip_send_report(message, video_info):
    user = message.from_user
    report = ("🚨 GROUP VIDEO CONTENT REPORT\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Name: {group_clip_user_name(user)}\nUsername: {group_clip_username(user)}\n"
        f"User ID: {user.id}\nGroup ID: {message.chat.id}\nMessage ID: {message.message_id}\n"
        f"File Size: {video_info['file_size']}\nFile Name: {video_info['file_name'] or 'Unknown'}\n"
        f"File Unique ID: {video_info['file_unique_id']}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Original Caption:\n{message.caption or 'No caption'}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"Report Time: {datetime.now(timezone.utc).isoformat()}")
    try:
        bot.copy_message(CLIP_REPORT_ID, message.chat.id, message.message_id)
    except Exception:
        logging.exception("ADULT REPORT VIDEO COPY FAILED")
    bot.send_message(CLIP_REPORT_ID, report[:3900])


def group_clip_remove_and_restrict(message):
    try:
        bot.delete_message(message.chat.id, message.message_id)
    except Exception:
        logging.exception("ADULT MESSAGE DELETE FAILED")
    try:
        bot.restrict_chat_member(
            chat_id=message.chat.id, user_id=message.from_user.id,
            until_date=int(time.time()) + CLIP_BAN_SECONDS,
            permissions=ChatPermissions(
                can_send_messages=False, can_send_audios=False, can_send_documents=False,
                can_send_photos=False, can_send_videos=False, can_send_video_notes=False,
                can_send_voice_notes=False, can_send_polls=False,
                can_send_other_messages=False, can_add_web_page_previews=False))
    except Exception:
        logging.exception("24-HOUR RESTRICTION FAILED")


# ============================================================
# 8. DM ACKNOWLEDGEMENT + FAILURE NOTICE
# ============================================================
def group_clip_send_acknowledgement(message):
    return bot.copy_message(
        chat_id=message.from_user.id, from_chat_id=message.chat.id,
        message_id=message.message_id,
        caption="<b>MADALLA NA KARBI BIDIYONKA INA BINCIKAWA 😊</b>\n\n"
                "<b>Dan Allah ka jira idan na samu video din zan sanar da kai🤗</b>",
        parse_mode="HTML")


def group_clip_private_message_failed(message):
    user = message.from_user
    try:
        bot.delete_message(message.chat.id, message.message_id)
    except Exception:
        logging.exception("FAILED TO DELETE GROUP VIDEO")
    mention = f'<a href="tg://user?id={user.id}">{group_clip_safe(group_clip_user_name(user))}</a>'
    try:
        bot.send_message(message.chat.id,
            f"<b>Yi hakuri malam {mention}</b>\n\n"
            "<b>Aikin ka bazai kammala ba.\nDa bukatar kaje AlgaitaBot ka taba &lt;start&gt;.\n"
            "Sannan kazo ka turo video din anan group.\n\nMun gode🙏</b>", parse_mode="HTML")
    except Exception:
        logging.exception("PRIVATE MESSAGE FAILURE NOTICE FAILED")


# ============================================================
# 9. TASK CREATION — ALL CHAT DB
# ============================================================
def group_clip_create_task(message, video_info, ack_message,
                           source_chat_id=None, source_message_id=None):
    """
    Create the AI task using the original private-chat user identity,
    while storing the copied message IDs from CLIP_CHANNEL_VIDEO.
    """
    user = message.from_user
    source_chat_id = int(source_chat_id if source_chat_id is not None else message.chat.id)
    source_message_id = int(source_message_id if source_message_id is not None else message.message_id)
    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id FROM chat_messages WHERE telegram_chat_id=%s AND telegram_message_id=%s LIMIT 1",
            (source_chat_id, source_message_id)
        )
        if cur.fetchone():
            conn.rollback()
            return None

        cur.execute("""
            INSERT INTO customers (user_id, username, first_name, last_name,
                first_seen_at, last_interaction_at, total_messages, updated_at)
            VALUES (%s,%s,%s,%s,NOW(),NOW(),1,NOW())
            ON CONFLICT (user_id) DO UPDATE SET
                username=EXCLUDED.username, first_name=EXCLUDED.first_name,
                last_name=EXCLUDED.last_name, last_interaction_at=NOW(),
                total_messages=customers.total_messages+1, updated_at=NOW()
        """, (user.id, user.username, user.first_name, user.last_name))

        payload = {
            "source": "telegram_group",
            "telegram_chat_id": source_chat_id,
            "telegram_message_id": source_message_id,
            "file_id_bot1": video_info["file_id"],
            "file_unique_id": video_info["file_unique_id"],
            "file_size": video_info["file_size"],
            "file_name": video_info["file_name"],
            "mime_type": video_info["mime_type"],
            "file_type": video_info["file_type"],
            "caption": message.caption or "",
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "user_id": user.id,
            "user_video_chat_id": int(message.chat.id),
            "user_video_message_id": int(message.message_id),
            "ack_chat_id": user.id,
            "ack_message_id": int(ack_message.message_id),
            "bot1_delivered": False,
            "movie_order_created": False
        }
        cur.execute("""
            INSERT INTO tasks (user_id,task_type,status,priority,payload)
            VALUES (%s,'movie_identification','pending',5,%s::jsonb) RETURNING task_id
        """, (user.id, json.dumps(payload)))
        task_id = cur.fetchone()[0]

        cur.execute("""
            INSERT INTO chat_messages (user_id,task_id,telegram_chat_id,telegram_message_id,
                direction,sender_type,message_type,content,file_id,file_unique_id,file_name,
                mime_type,file_size,language_code)
            VALUES (%s,%s,%s,%s,'incoming','user','video',%s,%s,%s,%s,%s,%s,%s)
        """, (user.id, task_id, source_chat_id, source_message_id, message.caption or "",
              video_info["file_id"], video_info["file_unique_id"], video_info["file_name"],
              video_info["mime_type"], video_info["file_size"], getattr(user, "language_code", None)))
        conn.commit()
        _CLIP_RESULT_WAKE_EVENT.set()
        logging.info("PRIVATE VIDEO TASK CREATED: %s", task_id)
        return str(task_id)
    except Exception:
        conn.rollback()
        logging.exception("PRIVATE VIDEO TASK CREATION FAILED")
        raise
    finally:
        if cur:
            cur.close()
        conn.close()


# ============================================================
# ADMIN_SHORT — CHANNEL MEDIA -> AI TASK ONLY (NO ORDER/PAYMENT)
# Only posts inside this channel are accepted by this route.
# Private DM users continue through the original paid workflow.
# ============================================================

def group_clip_admin_short_get_media(message):
    if getattr(message, "video", None):
        item = message.video
        return {
            "file_id": str(item.file_id),
            "file_unique_id": str(getattr(item, "file_unique_id", "") or ""),
            "file_size": int(getattr(item, "file_size", 0) or 0),
            "file_name": None,
            "mime_type": getattr(item, "mime_type", None) or "video/mp4",
            "file_type": "video",
            "media_type": "video"
        }

    if getattr(message, "document", None):
        item = message.document
        mime = str(getattr(item, "mime_type", "") or "").lower()
        if not mime.startswith("video/"):
            return None
        return {
            "file_id": str(item.file_id),
            "file_unique_id": str(getattr(item, "file_unique_id", "") or ""),
            "file_size": int(getattr(item, "file_size", 0) or 0),
            "file_name": getattr(item, "file_name", None),
            "mime_type": getattr(item, "mime_type", None) or "video/mp4",
            "file_type": "document_video",
            "media_type": "video"
        }

    photos = getattr(message, "photo", None)
    if photos:
        item = photos[-1]
        return {
            "file_id": str(item.file_id),
            "file_unique_id": str(getattr(item, "file_unique_id", "") or ""),
            "file_size": int(getattr(item, "file_size", 0) or 0),
            "file_name": None,
            "mime_type": "image/jpeg",
            "file_type": "photo",
            "media_type": "image"
        }
    return None


def group_clip_admin_short_create_task(message, media, relay_message=None):
    """Queue ADMIN_SHORT media for AI recognition without creating a customer order."""
    channel_id = int(message.chat.id)
    message_id = int(message.message_id)
    relay_chat_id = int(relay_message.chat.id) if relay_message else channel_id
    relay_message_id = int(relay_message.message_id) if relay_message else message_id
    relay_media = media
    if relay_message and getattr(relay_message, "photo", None):
        relayed_photo = relay_message.photo[-1]
        relay_media = dict(media)
        relay_media["file_id"] = str(relayed_photo.file_id)
        relay_media["file_unique_id"] = str(getattr(relayed_photo, "file_unique_id", "") or media.get("file_unique_id") or "")
        relay_media["file_size"] = int(getattr(relayed_photo, "file_size", 0) or media.get("file_size") or 0)
    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT task_id
            FROM tasks
            WHERE payload->>'source'='admin_short'
              AND payload->>'admin_short_chat_id'=%s
              AND payload->>'admin_short_message_id'=%s
            ORDER BY created_at DESC
            LIMIT 1
        """, (str(channel_id), str(message_id)))
        existing = cur.fetchone()
        if existing:
            conn.rollback()
            return str(existing[0]), False

        cur.execute("""
            INSERT INTO customers (
                user_id, username, first_name, last_name,
                first_seen_at, last_interaction_at, total_messages, updated_at
            )
            VALUES (%s,NULL,'ADMIN_SHORT','CHANNEL',NOW(),NOW(),1,NOW())
            ON CONFLICT (user_id) DO UPDATE SET
                last_interaction_at=NOW(),
                total_messages=customers.total_messages+1,
                updated_at=NOW()
        """, (int(CLIP_ADMIN_ID),))

        payload = {
            "source": "admin_short",
            "source_type": "admin_short_channel",
            "admin_short_chat_id": channel_id,
            "admin_short_message_id": message_id,
            "telegram_chat_id": relay_chat_id,
            "telegram_message_id": relay_message_id,
            "source_chat_id": relay_chat_id,
            "source_message_id": relay_message_id,
            "admin_short_relay_chat_id": relay_chat_id,
            "admin_short_relay_message_id": relay_message_id,
            "file_id_bot1": relay_media["file_id"],
            "file_unique_id": relay_media["file_unique_id"],
            "file_size": int(relay_media["file_size"] or 0),
            "file_name": relay_media.get("file_name"),
            "mime_type": relay_media["mime_type"],
            "file_type": relay_media["file_type"],
            "media_type": relay_media["media_type"],
            "caption": getattr(message, "caption", None) or "",
            "user_id": int(CLIP_ADMIN_ID),
            "username": None,
            "first_name": "ADMIN_SHORT",
            "last_name": "CHANNEL",
            "bot1_delivered": False,
            "movie_order_created": False,
            "admin_short_result_sent": False
        }
        if media["media_type"] == "image":
            payload["photo_file_id"] = relay_media["file_id"]
            payload["admin_short_original_photo_file_id"] = media["file_id"]

        cur.execute("""
            INSERT INTO tasks (user_id,task_type,status,priority,payload)
            VALUES (%s,'movie_identification','pending',5,%s::jsonb)
            RETURNING task_id
        """, (int(CLIP_ADMIN_ID), json.dumps(payload, ensure_ascii=False)))
        task_id = str(cur.fetchone()[0])
        payload["task_id"] = task_id
        cur.execute("""
            UPDATE tasks
            SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
                updated_at=NOW()
            WHERE task_id=%s
        """, (json.dumps({"task_id": task_id}), task_id))

        if media["media_type"] == "image":
            cur.execute("""
                INSERT INTO chat_messages (
                    user_id,task_id,telegram_chat_id,telegram_message_id,
                    direction,sender_type,message_type,content,file_id,file_unique_id,
                    file_name,mime_type,file_size,language_code
                )
                VALUES (%s,%s,%s,%s,'incoming','user','photo',%s,%s,%s,NULL,'image/jpeg',%s,NULL)
                ON CONFLICT DO NOTHING
            """, (
                int(CLIP_ADMIN_ID), task_id, relay_chat_id, relay_message_id,
                getattr(message, "caption", None) or "",
                relay_media["file_id"], relay_media["file_unique_id"],
                int(relay_media["file_size"] or 0)
            ))
        conn.commit()
        _CLIP_RESULT_WAKE_EVENT.set()
        logging.info("ADMIN_SHORT AI TASK CREATED task=%s message=%s", task_id, message_id)
        return task_id, True
    except Exception:
        conn.rollback()
        logging.exception("ADMIN_SHORT TASK CREATION FAILED")
        raise
    finally:
        if cur:
            cur.close()
        conn.close()


@bot.channel_post_handler(content_types=["video", "photo", "document"])
def group_clip_admin_short_channel_receiver(message):
    if not message or not message.chat or int(message.chat.id) != int(ADMIN_SHORT):
        return
    media = group_clip_admin_short_get_media(message)
    if not media:
        logging.info("ADMIN_SHORT ignored unsupported document message=%s", getattr(message, "message_id", None))
        return
    try:
        relay_message = None
        if media["media_type"] == "image":
            # Match the established video pipeline: copy media into Clip first,
            # then store the copied Clip chat/message IDs in the AI task.
            relay_message = bot.copy_message(
                chat_id=int(CLIP_CHANNEL_VIDEO),
                from_chat_id=int(message.chat.id),
                message_id=int(message.message_id)
            )
        task_id, created = group_clip_admin_short_create_task(
            message, media, relay_message=relay_message
        )
        if not created and relay_message:
            try:
                bot.delete_message(int(CLIP_CHANNEL_VIDEO), int(relay_message.message_id))
            except Exception:
                logging.exception("DUPLICATE ADMIN_SHORT PHOTO RELAY CLEANUP FAILED")
        if created:
            logging.info("ADMIN_SHORT media queued for AI task=%s", task_id)
    except Exception:
        logging.exception("ADMIN_SHORT MEDIA RECEIVE FAILED")
        try:
            bot.send_message(
                int(ADMIN_SHORT),
                "❌ An kasa saka wannan hoto/bidiyo cikin tsarin binciken AI. "
                "An rubuta kuskuren a log."
            )
        except Exception:
            logging.exception("ADMIN_SHORT FAILURE NOTICE FAILED")


def group_clip_admin_short_send_ai_result(task_id, payload, result_json):
    """
    Publish the complete AI result as readable text in ADMIN_SHORT.
    This path deliberately does not search the movie catalogue, create orders,
    create payment links, or send anything to a customer.
    """
    payload = group_clip_json_dict(payload)
    result_json = group_clip_json_dict(result_json)
    if not result_json:
        raise ValueError("ADMIN_SHORT AI result bai ƙunshi bayanai ba.")

    conn = get_all_chat_db_conn()
    cur = None
    claimed = False
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE tasks
            SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
                updated_at=NOW()
            WHERE task_id=%s
              AND COALESCE(payload->>'admin_short_result_sent','false') <> 'true'
              AND COALESCE(payload->>'admin_short_result_sending','false') <> 'true'
        """, (json.dumps({"admin_short_result_sending": True}), str(task_id)))
        claimed = cur.rowcount == 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        if cur:
            cur.close()
        conn.close()

    if not claimed:
        return

    try:
        rendered = json.dumps(result_json, ensure_ascii=False, indent=2, default=str)
        header = (
            "🎬 AI MOVIE IDENTIFICATION RESULT\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"Task ID: {task_id}\n"
            "Source: ADMIN_SHORT\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
        )
        # Telegram message limit is 4096 characters. Keep a safety margin.
        chunks = []
        remaining = header + rendered
        while remaining:
            if len(remaining) <= 3600:
                chunks.append(remaining)
                break
            split_at = remaining.rfind("\n", 0, 3600)
            if split_at < 1000:
                split_at = 3600
            chunks.append(remaining[:split_at])
            remaining = remaining[split_at:].lstrip("\n")

        sent_ids = []
        for index, chunk in enumerate(chunks, start=1):
            prefix = f"[{index}/{len(chunks)}]\n" if len(chunks) > 1 else ""
            sent = bot.send_message(
                int(ADMIN_SHORT),
                prefix + chunk,
                disable_web_page_preview=True
            )
            sent_ids.append(int(sent.message_id))
            time.sleep(0.4)

        conn = get_all_chat_db_conn()
        cur = None
        try:
            cur = conn.cursor()
            cur.execute("""
                UPDATE tasks
                SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
                    updated_at=NOW()
                WHERE task_id=%s
            """, (json.dumps({
                "admin_short_result_sending": False,
                "admin_short_result_sent": True,
                "admin_short_result_message_ids": sent_ids,
                "bot1_delivered": True,
                "movie_order_created": False
            }), str(task_id)))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            if cur:
                cur.close()
            conn.close()
    except Exception as send_error:
        logging.exception("ADMIN_SHORT AI RESULT SEND FAILED task=%s", task_id)
        try:
            conn = get_all_chat_db_conn()
            cur = None
            try:
                cur = conn.cursor()
                cur.execute("""
                    UPDATE tasks
                    SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
                        updated_at=NOW()
                    WHERE task_id=%s
                """, (json.dumps({
                    "admin_short_result_sending": False,
                    "admin_short_result_send_failed": True,
                    "admin_short_result_send_error": str(send_error)[:1000],
                    "bot1_delivered": True
                }), str(task_id)))
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                if cur:
                    cur.close()
                conn.close()
        except Exception:
            logging.exception("ADMIN_SHORT FAILED RESULT STATE SAVE FAILED task=%s", task_id)
        raise


# ============================================================
# 10. AI RESULT EXTRACTION
# ============================================================
def group_clip_extract_ai_movie(result):
    result = group_clip_json_dict(result)
    title = result.get("movie_title") or result.get("title") or result.get("film_title") or result.get("movie")
    year = result.get("movie_year") or result.get("year") or result.get("release_year")
    if isinstance(title, dict):
        title = title.get("title") or title.get("name")
    title = str(title or "").strip()
    if not title:
        raise ValueError("AI result bai ƙunshi movie title ba.")
    match = re.search(r"\b(19\d{2}|20\d{2})\b", str(year or ""))
    if not match:
        match = re.search(r"\b(19\d{2}|20\d{2})\b", title)
    if not match:
        raise ValueError("AI result bai ƙunshi shekarar fim ba.")
    release_year = int(match.group(1))
    clean_title = re.sub(r"\s*[-(]?\b(19\d{2}|20\d{2})\b[)]?\s*$", "", title).strip() or title
    # Company is metadata wherever it appears; the year remains a separate exact key.
    try:
        clean_title, _company = group_clip_strip_company_from_title(clean_title)
    except Exception:
        pass
    return clean_title, release_year


# ============================================================
# 11. ORIGINAL MOVIE NAME SEARCH — BACK DB
# ============================================================
def group_clip_original_title_alias_keys(value):
    """Return the main title and parenthesized aliases without weakening year checks."""
    raw = str(value or "")
    values = [raw]
    values.extend(re.findall(r"\(([^()]*)\)|\[([^\]]*)\]|\{([^}]*)\}", raw))
    flattened = []
    for item in values:
        if isinstance(item, tuple):
            flattened.extend(x for x in item if x)
        else:
            flattened.append(item)
    keys = set()
    for item in flattened:
        # The year is validated separately by the exact SQL release_year filter.
        item = re.sub(r"\b(?:19|20)\d{2}\b", " ", str(item))
        key = group_clip_title_match_key(item)
        if key:
            keys.add(key)
    # Also compare the complete string after removing brackets; this handles
    # entries such as RAM (Rapid Action Mission) 2022.
    stripped = re.sub(r"\([^)]*\)|\[[^]]*\]|\{[^}]*\}", " ", raw)
    stripped = re.sub(r"\b(?:19|20)\d{2}\b", " ", stripped)
    key = group_clip_title_match_key(stripped)
    if key:
        keys.add(key)
    return keys


def group_clip_find_movie_group_keys(original_title, release_year):
    """Find every matching original-title group key; release year is always exact."""
    conn = get_back_db_conn()
    cur = None
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT id,group_key,original_title,release_year
            FROM movies_name
            WHERE release_year=%s
            ORDER BY id ASC
        """, (int(release_year),))
        year_rows = cur.fetchall() or []
        target_keys = group_clip_original_title_alias_keys(original_title)
        matched_rows = []
        method = None
        for row in year_rows:
            aliases = group_clip_original_title_alias_keys(row.get("original_title"))
            if target_keys & aliases:
                matched_rows.append(row)
        if matched_rows:
            method = "exact_or_parenthetical_alias"
        else:
            scored = []
            for row in year_rows:
                aliases = group_clip_original_title_alias_keys(row.get("original_title"))
                score = max((group_clip_title_similarity(k, a) for k in target_keys for a in aliases), default=0)
                # Fuzzy is deliberately conservative and still only among exact-year rows.
                if score >= 0.88:
                    scored.append((score, row))
            if scored:
                best = max(score for score, _ in scored)
                matched_rows = [row for score, row in scored if score >= best - 0.01]
                method = f"strict_year_fuzzy_{best:.3f}"
        output, seen = [], set()
        for row in matched_rows:
            key = row.get("group_key")
            if key and key not in seen:
                seen.add(key)
                output.append({"group_key": key, "original_title": row.get("original_title"),
                               "release_year": row.get("release_year"), "match_method": method})
        return output
    finally:
        if cur: cur.close()
        conn.close()


def group_clip_find_movie_group_keys_latest(original_title, release_year):
    """Compatibility wrapper: return ALL matching group keys, not only one latest row."""
    return group_clip_find_movie_group_keys(original_title, release_year)


# ============================================================
# 12. ITEMS SEARCH — MOVIE DB (get_conn)
# ============================================================
def group_clip_fetch_items_for_group_keys(group_keys):
    if not group_keys:
        return []
    conn = get_conn()
    cur = None
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT id,title,price,file_id,group_key,
                   CASE WHEN EXISTS (
                       SELECT 1 FROM information_schema.columns
                       WHERE table_name='items' AND column_name='file_name'
                   ) THEN NULL ELSE NULL END AS file_name
            FROM items WHERE group_key = ANY(%s) ORDER BY id ASC
        """, (list(group_keys),))
        rows = cur.fetchall() or []
        # Read file_name only when the existing catalogue has that column.
        cur.execute("""SELECT EXISTS (SELECT 1 FROM information_schema.columns
                     WHERE table_name='items' AND column_name='file_name') AS has_file_name""")
        has_file_name_row = cur.fetchone() or {}
        if bool(has_file_name_row.get("has_file_name")):
            cur.execute("SELECT id,file_name FROM items WHERE group_key=ANY(%s)", (list(group_keys),))
            names = {int(r['id']): r.get('file_name') for r in cur.fetchall()}
            for row in rows: row['file_name'] = names.get(int(row['id']))
        return rows
    finally:
        if cur: cur.close()
        conn.close()


# ============================================================
# 13. COMPANY DETECTION + PRIORITY
# ============================================================
def group_clip_detect_company(title):
    """Detect only a configured dubbing company, wherever it appears in an item title."""
    text = str(title or "")
    normalized = " " + group_clip_normalize_words(text) + " "
    # Priority order is intentional: the first company found is the strongest label.
    for company in AI_MOVIE_COMPANY_PRIORITY:
        token = " " + group_clip_normalize_words(company) + " "
        if token.strip() and token in normalized:
            return company
    # Brackets are supported, but arbitrary bracket text is not a company.
    for section in re.findall(r"\(([^()]*)\)|\[([^]]*)\]|\{([^}]*)\}", text):
        for candidate in section:
            candidate_key = group_clip_normalize_words(candidate)
            for company in AI_MOVIE_COMPANY_PRIORITY:
                if candidate_key == group_clip_normalize_words(company):
                    return company
    return None


def group_clip_strip_company_from_title(title):
    """Remove only recognized company metadata; retain release years and movie tokens."""
    text = str(title or "")
    company = group_clip_detect_company(text)
    if not company:
        return re.sub(r"\s+", " ", text).strip(), None
    # Remove parenthesized/bracketed company labels.
    text = re.sub(r"[\(\[\{]\s*" + re.escape(company) + r"\s*[\)\]\}]", " ", text, flags=re.I)
    # Remove standalone company token anywhere, never numeric year tokens.
    text = re.sub(r"(?<![A-Za-z0-9])" + re.escape(company) + r"(?![A-Za-z0-9])", " ", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip(" -_")
    return text, company



def group_clip_select_movie_group(group_rows, item_rows):
    by_group = {}
    movie_by_group = {str(x.get("group_key")): x for x in group_rows if x.get("group_key")}
    for item in item_rows:
        if item.get("group_key"):
            by_group.setdefault(str(item["group_key"]), []).append(item)
    candidates = []
    for key, movie in movie_by_group.items():
        usable = [x for x in by_group.get(key, []) if x.get("file_id")]
        if usable:
            company_matches = [group_clip_detect_company(x.get("title") or "") for x in usable]
            movie_company = group_clip_detect_company(movie.get("original_title") or "")
            if movie_company:
                company_matches.append(movie_company)
            company_matches = [x for x in company_matches if x]
            company = None
            if company_matches:
                known = [x for x in company_matches if x.casefold() in {v.casefold() for v in AI_MOVIE_COMPANY_PRIORITY}]
                if known:
                    company = min(known, key=lambda x: next(i for i,v in enumerate(AI_MOVIE_COMPANY_PRIORITY) if v.casefold()==x.casefold()))
                else:
                    company = company_matches[0]
            candidates.append({"group_key":key,"items":sorted(usable,key=lambda x:int(x["id"])),
                               "first_item_id":min(int(x["id"]) for x in usable),
                               "latest_item_id":max(int(x["id"]) for x in usable),"company":company})
    if not candidates:
        return None, "no_files"
    known_rank = {name.casefold(): i for i, name in enumerate(AI_MOVIE_COMPANY_PRIORITY)}
    ranked = [x for x in candidates if x["company"] and x["company"].casefold() in known_rank]
    if ranked:
        chosen = min(ranked,key=lambda x:(known_rank[x["company"].casefold()],-x["latest_item_id"]))
        reason = "company_priority"
    else:
        unknown = [x for x in candidates if x["company"]]
        if unknown:
            chosen = max(unknown,key=lambda x:x["latest_item_id"])
            reason = "new_company"
        else:
            chosen = max(candidates,key=lambda x:x["latest_item_id"])
            reason = "latest_inserted"
    for item in chosen["items"]:
        item["_company"] = chosen.get("company")
    return chosen, reason



# ============================================================
# 14. CREATE ORDER — ALL CHAT DB
# ============================================================
def group_clip_create_ai_order(task_id,user_id,selected_movie,movie_title,movie_year):
    """
    Reuse one unpaid AI order per customer and movie group_key, even when
    the next request has a different task_id. A paid order is never reused.
    """
    if not task_id:
        raise ValueError("AI task_id babu — ba za a iya kirkirar order ba.")

    user_id = int(user_id)
    task_id = str(task_id)
    selected_items = sorted(selected_movie["items"], key=lambda x: int(x["id"]))
    if not selected_items:
        raise ValueError("Selected movie group has no file_id.")

    first_item = selected_items[0]
    total = int(first_item.get("price") or 0)
    if total <= 0:
        raise ValueError("Farashin fim bai dace ba.")

    group_key = str(selected_movie["group_key"])
    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()

        # Confirm this task belongs to the requesting customer.
        cur.execute("""
            SELECT user_id FROM tasks WHERE task_id=%s FOR UPDATE
        """, (task_id,))
        task_row = cur.fetchone()
        if not task_row:
            # Read-only recovery for an already-created task after DB rotation.
            # New order creation remains in All Chat DB.
            back_conn = None
            back_cur = None
            try:
                back_conn = get_back_db_conn()
                back_cur = back_conn.cursor()
                back_cur.execute("SELECT user_id FROM tasks WHERE task_id=%s LIMIT 1", (task_id,))
                task_row = back_cur.fetchone()
            finally:
                if back_cur: back_cur.close()
                if back_conn: back_conn.close()
        if not task_row:
            raise ValueError("Ba a samu task_id a All Chat ko Back DB ba; an hana kirkirar order.")
        if task_row[0] is None or int(task_row[0]) != user_id:
            raise ValueError("Task din ba na wannan user_id ba ne; an hana kirkirar order.")

        # Serialize requests for the same user + movie, including different tasks.
        cur.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            (f"ai-order:{user_id}:{group_key}",)
        )

        # IMPORTANT: Search by user + group_key, NOT task_id.
        cur.execute("""
            SELECT id,amount,paid,group_key,task_id
            FROM bot_order
            WHERE user_id=%s AND group_key=%s AND paid=0 AND type='AI order'
            ORDER BY created_at DESC
            LIMIT 1
            FOR UPDATE
        """, (user_id, group_key))
        existing = cur.fetchone()

        # Reuse an older pending order from Back only when the active All Chat
        # database has no matching order. This is lookup/reuse, not new creation.
        if not existing:
            back_conn = None
            back_cur = None
            try:
                back_conn = get_back_db_conn()
                back_cur = back_conn.cursor(cursor_factory=RealDictCursor)
                back_cur.execute("""
                    SELECT id,amount,paid,group_key,task_id
                    FROM bot_order
                    WHERE user_id=%s AND group_key=%s AND paid=0 AND type='AI order'
                    ORDER BY created_at DESC
                    LIMIT 1
                """, (user_id, group_key))
                back_existing = back_cur.fetchone()
                if back_existing:
                    existing = (back_existing.get("id"), back_existing.get("amount"),
                                back_existing.get("paid"), back_existing.get("group_key"),
                                back_existing.get("task_id"))
                    logging.warning("MATCHING PENDING ORDER REUSED FROM BACK DB user=%s group=%s order=%s",
                                    user_id, group_key, back_existing.get("id"))
            finally:
                if back_cur: back_cur.close()
                if back_conn: back_conn.close()

        if existing:
            order_id = str(existing[0])
            old_amount = int(existing[1] or total)
            # Attach the existing order to the newly completed task without
            # changing bot_order.task_id (delivery/recovery still has its origin).
            cur.execute("""
                UPDATE tasks
                SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
                    updated_at=NOW()
                WHERE task_id=%s AND user_id=%s
            """, (json.dumps({
                "movie_order_created": True,
                "bot_order_id": order_id,
                "selected_group_key": group_key,
                "selected_movie_title": movie_title,
                "selected_movie_year": int(movie_year),
                "reused_pending_order": True
            }), task_id, user_id))
            # Legacy task may exist only in Back after DB rotation; do not
            # recreate it in All Chat. The reused order remains where found.
            conn.commit()
            return order_id, old_amount, selected_items

        # No unpaid order for this exact movie/customer: create a new one.
        order_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO bot_order (id,user_id,movie_id,item_id,amount,paid,pay_ref,type,
                task_id,group_key,selected_movie_title,selected_movie_year)
            VALUES (%s,%s,NULL,%s,%s,0,NULL,'AI order',%s,%s,%s,%s)
        """, (order_id,user_id,int(first_item["id"]),total,task_id,group_key,
              movie_title,int(movie_year)))

        # Additive columns let each order row retain its group and original filename.
        cur.execute("ALTER TABLE bot_order_items ADD COLUMN IF NOT EXISTS group_key TEXT")
        cur.execute("ALTER TABLE bot_order_items ADD COLUMN IF NOT EXISTS file_name TEXT")
        for item in selected_items:
            cur.execute("""
                INSERT INTO bot_order_items(order_id,item_id,file_id,price,file_name,group_key)
                VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(order_id,item_id) DO NOTHING
            """, (order_id,int(item["id"]),item["file_id"],int(item.get("price") or total),
                  item.get("file_name"),group_key))

        cur.execute("""
            UPDATE tasks
            SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
                updated_at=NOW()
            WHERE task_id=%s AND user_id=%s
        """, (json.dumps({
            "movie_order_created": True,
            "bot_order_id": order_id,
            "selected_group_key": group_key,
            "selected_movie_title": movie_title,
            "selected_movie_year": int(movie_year),
            "reused_pending_order": False
        }), task_id, user_id))
        # A historical task may exist only in Back. The new order remains
        # in All Chat; task creation and polling are never moved to Back.
        conn.commit()
        return order_id,total,selected_items
    except Exception:
        conn.rollback()
        logging.exception("AI BOT ORDER CREATION/REUSE FAILED")
        raise
    finally:
        if cur:
            cur.close()
        conn.close()


def group_clip_ensure_order_message_table(conn):
    """
    Durable message history for each order.
    This supplements the existing tasks.payload fields and makes repeated
    View Orders presses able to find every earlier payment DM.
    """
    cur = conn.cursor()
    try:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS bot_order_payment_messages (
                order_id TEXT NOT NULL,
                user_id BIGINT NOT NULL,
                message_id BIGINT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                deleted_at TIMESTAMPTZ,
                PRIMARY KEY (order_id, user_id, message_id)
            )
        """)
        cur.execute("""
            CREATE INDEX IF NOT EXISTS idx_bot_order_payment_messages_lookup
            ON bot_order_payment_messages (order_id, user_id)
        """)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def group_clip_collect_order_message_ids(order_id, user_id, task_id=None):
    """Read stored message IDs from All Chat first; use Back only if none exist.

    This is a narrow recovery path for message cleanup only. It does not move,
    poll, create, or update tasks in Back DB.
    """
    order_id = str(order_id)
    user_id = int(user_id)
    message_ids = set()
    source = "all_chat"

    def collect_from_connection(conn, create_ledger=False):
        found = set()
        cur = None
        try:
            if create_ledger:
                group_clip_ensure_order_message_table(conn)
            cur = conn.cursor(cursor_factory=RealDictCursor)
            try:
                cur.execute("""
                    SELECT message_id
                    FROM bot_order_payment_messages
                    WHERE order_id=%s AND user_id=%s AND deleted_at IS NULL
                """, (order_id, user_id))
                for row in cur.fetchall() or []:
                    if row.get("message_id"):
                        found.add(int(row["message_id"]))
            except Exception:
                # Older Back DB snapshots may not yet have the newer ledger;
                # continue to the legacy tasks.payload lookup below.
                logging.info("ORDER MESSAGE LEDGER TABLE NOT AVAILABLE during lookup")

            # Legacy IDs stored in task payloads. This is a targeted lookup for
            # deletion IDs, not task polling or task processing.
            cur.execute("""
                SELECT payload
                FROM tasks
                WHERE (%s IS NOT NULL AND task_id=%s)
                   OR payload->>'bot_order_id'=%s
            """, (str(task_id) if task_id else None,
                  str(task_id) if task_id else None, order_id))
            for row in cur.fetchall() or []:
                payload = group_clip_json_dict(row.get("payload"))
                chat_id = int(payload.get("order_message_chat_id") or user_id)
                message_id = payload.get("order_message_id")
                if message_id and chat_id == user_id:
                    found.add(int(message_id))
        finally:
            if cur:
                cur.close()
        return found

    conn = None
    try:
        conn = get_all_chat_db_conn()
        message_ids = collect_from_connection(conn, create_ledger=True)
    except Exception:
        logging.exception("ALL CHAT ORDER MESSAGE ID LOOKUP FAILED order=%s", order_id)
    finally:
        if conn:
            conn.close()

    # Strict fallback: Back DB is not opened if All Chat returned any IDs.
    if not message_ids:
        back_conn = None
        try:
            back_conn = get_back_db_conn()
            message_ids = collect_from_connection(back_conn, create_ledger=False)
            if message_ids:
                source = "back"
                logging.warning(
                    "ORDER MESSAGE IDS RECOVERED FROM BACK DB order=%s count=%s",
                    order_id, len(message_ids)
                )
        except Exception:
            # Back DB may predate the message-ledger table. Try its legacy task
            # payload independently so older saved IDs can still be recovered.
            logging.exception("BACK DB ORDER MESSAGE ID LOOKUP FAILED order=%s", order_id)
        finally:
            if back_conn:
                back_conn.close()

    return message_ids, source


def group_clip_delete_previous_order_message(order_id, user_id):
    """Delete prior payment/order DMs, consulting Back only when All Chat has no IDs."""
    order_id = str(order_id)
    user_id = int(user_id)
    order_row, _ = group_clip_fetch_order_with_back_fallback(order_id)
    task_id = (order_row or {}).get("task_id")
    message_ids, source = group_clip_collect_order_message_ids(
        order_id, user_id, task_id=task_id
    )

    deleted_ids = set()
    for message_id in message_ids:
        try:
            bot.delete_message(user_id, int(message_id))
            deleted_ids.add(int(message_id))
        except Exception:
            # Do not search Back merely because Telegram says a known ID is
            # already deleted/unavailable; fallback is for missing IDs only.
            logging.info(
                "Old order DM already absent or cannot be deleted: order=%s message=%s",
                order_id, message_id
            )

    # Update the exact database from which the IDs were recovered.
    # Task rows are only touched for this cleanup marker; task polling remains
    # All Chat DB-only everywhere else.
    if deleted_ids:
        conn = None
        cur = None
        try:
            conn = get_back_db_conn() if source == "back" else get_all_chat_db_conn()
            cur = conn.cursor()
            cur.execute("""
                UPDATE bot_order_payment_messages
                SET deleted_at=NOW()
                WHERE order_id=%s AND user_id=%s AND message_id = ANY(%s)
            """, (order_id, user_id, list(deleted_ids)))
            if source != "back":
                cur.execute("""
                    UPDATE tasks
                    SET payload=COALESCE(payload,'{}'::jsonb)||
                        '{"order_message_id":null}'::jsonb,
                        updated_at=NOW()
                    WHERE (%s IS NOT NULL AND task_id=%s)
                       OR payload->>'bot_order_id'=%s
                """, (str(task_id) if task_id else None,
                      str(task_id) if task_id else None, order_id))
            conn.commit()
        except Exception:
            if conn:
                conn.rollback()
            logging.exception(
                "ORDER MESSAGE DELETE LEDGER UPDATE FAILED source=%s order=%s",
                source, order_id
            )
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    return len(deleted_ids)


def group_clip_save_order_message(order_id, user_id, sent, db_source="all_chat"):
    """Persist each new payment DM in both the durable ledger and legacy task payload."""
    if not sent:
        return
    order_id = str(order_id)
    user_id = int(user_id)
    message_id = int(sent.message_id)

    conn = get_back_db_conn() if str(db_source) == "back" else get_all_chat_db_conn()
    cur = None
    try:
        group_clip_ensure_order_message_table(conn)
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO bot_order_payment_messages
                (order_id,user_id,message_id,created_at,deleted_at)
            VALUES (%s,%s,%s,NOW(),NULL)
            ON CONFLICT (order_id,user_id,message_id)
            DO UPDATE SET deleted_at=NULL
        """, (order_id, user_id, message_id))

        # New task payload writes remain All Chat-only. For an order recovered
        # from Back, the durable message ledger is sufficient for later cleanup.
        if str(db_source) != "back":
            cur.execute("""
                UPDATE tasks
                SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
                    updated_at=NOW()
                WHERE task_id=(SELECT task_id FROM bot_order WHERE id=%s LIMIT 1)
                   OR payload->>'bot_order_id'=%s
            """, (json.dumps({
                "order_message_chat_id": user_id,
                "order_message_id": message_id
            }), order_id, order_id))
        conn.commit()
    except Exception:
        conn.rollback()
        logging.exception("LATEST ORDER DM MESSAGE SAVE FAILED order=%s", order_id)
    finally:
        if cur:
            cur.close()
        conn.close()



# ============================================================
# 15. FLUTTERWAVE PAYMENT URL
# ============================================================
def group_clip_extract_payment_url(result):
    if isinstance(result,str): return result.strip()
    if isinstance(result,dict):
        for key in ("payment_url","link","url","checkout_url"):
            if result.get(key): return str(result[key]).strip()
    return None


def group_clip_create_payment_link(user_id,order_id,amount,display_title):
    helper = globals().get("create_flutterwave_payment")
    if not callable(helper):
        raise RuntimeError("create_flutterwave_payment() bai samu ba a main bot.")
    result = helper(int(user_id),str(order_id),int(amount),str(display_title))
    url = group_clip_extract_payment_url(result)
    if not url:
        raise RuntimeError("Flutterwave helper bai dawo da payment URL da aka gane ba.")
    return url


# ============================================================
# 16. MOVIE CHECKER — SEND USER VIDEO + PENDING + CHANGE BUTTON
# ============================================================
def group_clip_checker_caption(payload,movie_title,movie_year,order_id):
    full_name = (str(payload.get("first_name") or "")+" "+str(payload.get("last_name") or "")).strip() or "Unknown"
    username = "@"+str(payload["username"]) if payload.get("username") else "No username"
    return ("<b>🎬 AI MOVIE ORDER — PENDING</b>\n━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>User:</b> {group_clip_safe(full_name)}\n<b>Username:</b> {group_clip_safe(username)}\n"
        f"<b>User ID:</b> <code>{int(payload.get('user_id') or 0)}</code>\n"
        f"<b>Movie:</b> {group_clip_safe(movie_title)}\n<b>Year:</b> {int(movie_year)}\n"
        f"<b>Order ID:</b> <code>{group_clip_safe(order_id)}</code>\n"
        "<b>Status:</b> ⏳ PENDING ORDER\n━━━━━━━━━━━━━━━━━━━━\n"
        "<i>Admin: ka duba ko fim din da aka zaba shi ne daidai.</i>")


def group_clip_send_checker_pending(payload,order_id,movie_title,movie_year):
    if not MOVIE_CHECKER:
        raise RuntimeError("MOVIE_CHECKER bai da Telegram group ID. Duba CONFIGURATION a saman AIfims.py.")
    keyboard = types.InlineKeyboardMarkup()
    keyboard.add(types.InlineKeyboardButton("🔄 Change Movie",callback_data=f"changer:{order_id}"))
    sent = bot.copy_message(
        chat_id=MOVIE_CHECKER,from_chat_id=int(payload["telegram_chat_id"]),
        message_id=int(payload["telegram_message_id"]),
        caption=group_clip_checker_caption(payload,movie_title,movie_year,order_id),
        parse_mode="HTML",reply_markup=keyboard)
    _, order_source = group_clip_fetch_order_with_back_fallback(order_id)
    conn = get_back_db_conn() if order_source == "back" else get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        cur.execute("UPDATE bot_order SET checker_chat_id=%s,checker_message_id=%s WHERE id=%s",
                    (MOVIE_CHECKER,sent.message_id,str(order_id)))
        conn.commit()
    except Exception:
        conn.rollback()
        logging.exception("FAILED TO SAVE CHECKER MESSAGE IDS")
        raise
    finally:
        if cur: cur.close()
        conn.close()
    return sent


# ============================================================
# 17. SEND PAYMENT LINK TO CUSTOMER
# ============================================================
def group_clip_company_label(movie_title, selected_items):
    names = [x.get("_company") or group_clip_detect_company(x.get("title") or "") for x in selected_items]
    title_company = group_clip_detect_company(movie_title)
    if title_company:
        names.append(title_company)
    names = [x for x in names if x]
    if names:
        known = [x for x in names if x.casefold() in {v.casefold() for v in AI_MOVIE_COMPANY_PRIORITY}]
        if known:
            return min(known, key=lambda x: next(i for i,v in enumerate(AI_MOVIE_COMPANY_PRIORITY) if v.casefold()==x.casefold()))
        return names[0]
    return "Complete"


def group_clip_payment_caption(amount, company_label):
    return ("<b> You can buy full movie now</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>Complete</b>       │  <b>Fassarar {group_clip_safe(company_label)}</b>\n"
            f"<b>Amount</b>          │  <b>₦{int(amount):,}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"
            "Biya yanzu domin samun cikakken fim ɗin.\n\n"
            "<b>Click here 👇👇</b>")


def group_clip_send_payment_to_user(user_id,order_id,amount,movie_title,movie_year,payment_url,
                                    payload=None,selected_items=None,db_source="all_chat"):
    group_clip_delete_previous_order_message(order_id, user_id)
    keyboard = types.InlineKeyboardMarkup()
    keyboard.add(types.InlineKeyboardButton("💳 Pay ₦%s" % f"{int(amount):,}",url=payment_url,style="primary"))
    keyboard.add(types.InlineKeyboardButton("👛 Pay with Wallet",callback_data=f"walletpay:{order_id}",style="success"))
    company_label = group_clip_company_label(movie_title, selected_items or [])
    caption = group_clip_payment_caption(amount,company_label)
    if payload and payload.get("telegram_chat_id") and payload.get("telegram_message_id"):
        sent = bot.copy_message(chat_id=int(user_id),from_chat_id=int(payload["telegram_chat_id"]),
                                message_id=int(payload["telegram_message_id"]),caption=caption,
                                parse_mode="HTML",reply_markup=keyboard)
    else:
        sent = bot.send_message(int(user_id),caption,parse_mode="HTML",reply_markup=keyboard)
    group_clip_save_order_message(order_id, user_id, sent, db_source=db_source)
    return sent


def group_clip_pending_count(user_id):
    """Count distinct unpaid AI orders; an All Chat paid row overrides stale Back state."""
    user_id = int(user_id)
    def read_order_states(conn):
        cur = conn.cursor()
        try:
            cur.execute("SELECT id,paid FROM bot_order WHERE user_id=%s AND type='AI order'", (user_id,))
            return {str(row[0]): int(row[1] or 0) for row in (cur.fetchall() or []) if row and row[0]}
        finally:
            cur.close()

    all_conn = get_all_chat_db_conn()
    try:
        all_states = read_order_states(all_conn)
    finally:
        all_conn.close()

    back_conn = None
    try:
        back_conn = get_back_db_conn()
        back_states = read_order_states(back_conn)
    except Exception:
        logging.exception("BACK DB PENDING ORDER COMPLETENESS CHECK FAILED user=%s", user_id)
        back_states = {}
    finally:
        if back_conn:
            back_conn.close()

    pending_ids = {oid for oid, paid in all_states.items() if paid == 0}
    for oid, paid in back_states.items():
        if paid != 0:
            continue
        # If All Chat has the same exact order ID marked paid, never resurrect it.
        if oid in all_states and all_states[oid] != 0:
            continue
        pending_ids.add(oid)
    return len(pending_ids)


def group_clip_send_pending_limit_notice(message):
    """Stop a new submission before creating a task when 10 unpaid AI orders exist."""
    keyboard = types.InlineKeyboardMarkup()
    keyboard.add(types.InlineKeyboardButton(
        "View Orders", callback_data="ai_view_orders", style="success"
    ))
    caption = (
        "<b>BAZA'A SAKE KARBAR VIDEO KO HOTO DAGA GAREKA</b>\\n"
        "<b>HAR SAI KA KAMMALA BIYAN PENDING ORDERS DINKA</b>"
    )
    return bot.copy_message(
        chat_id=int(message.from_user.id),
        from_chat_id=int(message.chat.id),
        message_id=int(message.message_id),
        caption=caption,
        parse_mode="HTML",
        reply_markup=keyboard
    )


def group_clip_send_pending_block(message, task_id):
    keyboard = types.InlineKeyboardMarkup()
    keyboard.add(types.InlineKeyboardButton("View Orders",callback_data="ai_view_orders",style="success"))
    caption = ("<b>BAZA'A SAKE KARBAR VIDEO DAGA GAREKA</b>\n"
               "<b>HAR SAI KA KAMMALA BIYAN PENDING ORDERS DINKA</b>")
    sent = bot.copy_message(chat_id=message.from_user.id,from_chat_id=message.chat.id,
                             message_id=message.message_id,caption=caption,
                             parse_mode="HTML",reply_markup=keyboard)
    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        cur.execute("UPDATE tasks SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,updated_at=NOW() WHERE task_id=%s",
                    (json.dumps({"pending_blocked":True,"bot1_delivered":True,"blocked_dm_chat_id":sent.chat.id,
                                 "blocked_dm_message_id":sent.message_id}),str(task_id)))
        conn.commit()
    except Exception:
        conn.rollback(); raise
    finally:
        if cur: cur.close()
        conn.close()
    return sent


def group_clip_fetch_pending_orders_with_back_fallback(user_id):
    """Return every exact pending order for this user, merging missing Back rows.

    A list operation cannot know whether it is incomplete from All Chat alone.
    Therefore this user-triggered View Pending Orders lookup checks Back's
    pending-order index/list too, but All Chat rows remain authoritative and
    Back rows are added only when their exact order ID is absent.
    """
    user_id = int(user_id)

    def fetch_orders(conn):
        cur = conn.cursor(cursor_factory=RealDictCursor)
        try:
            cur.execute("""SELECT o.id,o.user_id,o.amount,o.paid,o.type,o.task_id,o.group_key,o.selected_movie_title,
                       o.selected_movie_year,o.created_at,t.payload
                FROM bot_order o LEFT JOIN tasks t ON t.task_id=o.task_id
                WHERE o.user_id=%s AND o.type='AI order'
                ORDER BY o.created_at ASC""", (user_id,))
            return cur.fetchall() or []
        finally:
            cur.close()

    all_conn = get_all_chat_db_conn()
    try:
        all_orders = fetch_orders(all_conn)
    finally:
        all_conn.close()

    all_by_id = {}
    by_id = {}
    for order in all_orders:
        oid = str(order.get("id") or "")
        if not oid or int(order.get("user_id") or 0) != user_id:
            continue
        all_by_id[oid] = order
        if int(order.get("paid") or 0) == 0:
            by_id[oid] = order

    # This is a user-requested completeness check, not task polling. It avoids
    # hiding an older pending order that survived only in Back after DB rotation.
    back_orders = []
    back_conn = None
    try:
        back_conn = get_back_db_conn()
        back_orders = fetch_orders(back_conn)
    except Exception:
        logging.exception("PENDING ORDER BACKUP COMPLETENESS CHECK FAILED; retaining All Chat results")
    finally:
        if back_conn:
            back_conn.close()

    for back_order in back_orders:
        oid = str(back_order.get("id") or "")
        if not oid or int(back_order.get("user_id") or 0) != user_id:
            continue
        if int(back_order.get("paid") or 0) != 0:
            continue
        all_version = all_by_id.get(oid)
        if all_version and int(all_version.get("paid") or 0) != 0:
            # A stale unpaid backup copy must not revive an order already paid
            # in the active All Chat database.
            continue
        current = by_id.get(oid)
        if current is None:
            back_order["payload"] = group_clip_json_dict(back_order.get("payload"))
            by_id[oid] = back_order
            logging.warning("PENDING ORDER RECOVERED FROM BACK DB user=%s order=%s", user_id, oid)
            continue
        conflicts = []
        for key in ("user_id", "task_id", "group_key", "type"):
            av, bv = current.get(key), back_order.get(key)
            if av not in (None, "", 0) and bv not in (None, "", 0) and str(av) != str(bv):
                conflicts.append(key)
        if conflicts:
            logging.error("PENDING ORDER BACKUP ROW REJECTED order=%s fields=%s", oid, conflicts)
            continue
        for key in ("amount", "task_id", "selected_movie_title", "selected_movie_year", "created_at"):
            if current.get(key) in (None, "", 0) and back_order.get(key) not in (None, "", 0):
                current[key] = back_order[key]
        current_payload = group_clip_json_dict(current.get("payload"))
        back_payload = group_clip_json_dict(back_order.get("payload"))
        for key, value in back_payload.items():
            if current_payload.get(key) in (None, "") and value not in (None, ""):
                current_payload[key] = value
        current["payload"] = current_payload

    orders = list(by_id.values())
    orders.sort(key=lambda x: str(x.get("created_at") or ""))

    # Recover only missing source Telegram identifiers by the exact task UUID.
    for order in orders:
        payload = group_clip_json_dict(order.get("payload"))
        task_id = str(order.get("task_id") or "").strip()
        missing = [k for k in ("telegram_chat_id", "telegram_message_id") if payload.get(k) in (None, "")]
        if task_id and missing:
            task_row, task_source = group_clip_fetch_task_with_back_fallback(
                task_id, required_payload_keys=missing, expected_user_id=user_id)
            saved = group_clip_json_dict(task_row.get("payload") if task_row else {})
            for key in missing:
                if payload.get(key) in (None, "") and saved.get(key) not in (None, ""):
                    payload[key] = saved[key]
            order["payload"] = payload
            if task_source == "back":
                logging.warning("PENDING ORDER SOURCE IDS RECOVERED FROM BACK task=%s", task_id)
    return orders, ("all_chat" if all_orders else ("back" if orders else "all_chat"))


@bot.callback_query_handler(func=lambda c: bool(c.data and c.data == "ai_view_orders"))
def group_clip_view_pending_orders(call):
    user_id = int(call.from_user.id)
    try:
        loading_keyboard = types.InlineKeyboardMarkup()
        loading_keyboard.add(types.InlineKeyboardButton(
            "⏳ Ana loda orders...", callback_data="ai_view_orders", style="primary"
        ))
        try:
            bot.edit_message_reply_markup(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                reply_markup=loading_keyboard
            )
        except Exception:
            logging.exception("VIEW ORDERS LOADING BUTTON UPDATE FAILED")
        bot.answer_callback_query(call.id, "Ana loda pending orders ɗinka...")
        orders, orders_source = group_clip_fetch_pending_orders_with_back_fallback(user_id)

        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            logging.exception("VIEW ORDERS MESSAGE DELETE FAILED")

        if not orders:
            bot.send_message(user_id, "Babu pending orders a yanzu.")
            return
        logging.info("VIEW PENDING ORDERS user=%s source=%s count=%s", user_id, orders_source, len(orders))

        sent_count = 0
        failures = []
        for order in orders:
            oid = str(order["id"])
            try:
                payload = group_clip_recover_task_message_payload(
                    order.get("payload"), task_id=order.get("task_id"),
                    required_keys=["blocked_dm_message_id"]
                )
                old_dm_id = payload.get("blocked_dm_message_id")
                if old_dm_id:
                    try:
                        bot.delete_message(user_id, int(old_dm_id))
                    except Exception:
                        logging.info("OLD PENDING BLOCK NOTICE NOT DELETED user=%s message=%s",
                                     user_id, old_dm_id)

                amount = int(order["amount"] or 0)
                title = order.get("selected_movie_title") or "Complete"
                year = int(order.get("selected_movie_year") or 0)
                link = group_clip_create_payment_link(
                    user_id, oid, amount, f"{title} ({year})"
                )
                group_clip_delete_previous_order_message(oid, user_id)
                sent = group_clip_send_payment_to_user(
                    user_id, oid, amount, title, year, link, payload=payload,
                    db_source=orders_source
                )
                sent_count += 1
            except Exception as order_error:
                logging.exception("VIEW PENDING ORDER FAILED user=%s order=%s", user_id, oid)
                failures.append((oid, str(order_error)[:500]))
            # Avoid hammering Telegram when a customer has many pending orders.
            time.sleep(1.0)

        if failures:
            details = "\n".join(
                f"Order: {oid} — {reason}" for oid, reason in failures[:15]
            )
            try:
                bot.send_message(
                    CLIP_ADMIN_ID,
                    "<b>⚠️ VIEW PENDING ORDERS — PARTIAL FAILURE</b>\n"
                    f"<b>User ID:</b> <code>{user_id}</code>\n"
                    f"<b>Successfully sent:</b> {sent_count}/{len(orders)}\n"
                    f"<b>Failed:</b> {len(failures)}\n\n"
                    f"<code>{group_clip_safe(details)[:3000]}</code>",
                    parse_mode="HTML"
                )
            except Exception:
                logging.exception("VIEW PENDING ORDERS ADMIN ERROR NOTICE FAILED")

    except Exception as error:
        logging.exception("VIEW PENDING AI ORDERS FAILED user=%s", user_id)
        try:
            bot.send_message(
                CLIP_ADMIN_ID,
                "<b>❌ VIEW PENDING ORDERS — SYSTEM ERROR</b>\\n"
                f"<b>User ID:</b> <code>{user_id}</code>\\n"
                f"<code>{group_clip_safe(str(error)[:3000])}</code>",
                parse_mode="HTML"
            )
        except Exception:
            logging.exception("VIEW PENDING ORDERS SYSTEM ERROR ADMIN NOTICE FAILED")



def _group_clip_task_identity_conflicts(all_row, back_row):
    """Return identity fields that disagree; never merge records across identities."""
    if not all_row or not back_row:
        return []
    conflicts = []
    if str(all_row.get("task_id") or "") != str(back_row.get("task_id") or ""):
        conflicts.append("task_id")
    if all_row.get("user_id") not in (None, "") and back_row.get("user_id") not in (None, ""):
        if int(all_row["user_id"]) != int(back_row["user_id"]):
            conflicts.append("user_id")
    ap = group_clip_json_dict(all_row.get("payload"))
    bp = group_clip_json_dict(back_row.get("payload"))
    for key in (
        "source", "user_id", "telegram_chat_id", "telegram_message_id",
        "user_photo_chat_id", "user_photo_message_id", "file_unique_id",
        "checker_chat_id", "checker_message_id"
    ):
        av, bv = ap.get(key), bp.get(key)
        if av not in (None, "", 0) and bv not in (None, "", 0) and str(av) != str(bv):
            conflicts.append("payload." + key)
    return conflicts


def group_clip_fetch_task_with_back_fallback(task_id, required_payload_keys=None,
                                             expected_user_id=None):
    """Fetch one exact UUID task from All Chat; consult Back only for missing data.

    A task UUID is the immutable identity. Numeric chat_messages IDs and any
    shifted archive serial IDs are never used to identify a task. If a Back row
    conflicts on user/source Telegram identity, it is rejected rather than merged.
    """
    task_id = str(task_id or "").strip()
    if not task_id:
        return None, "all_chat"
    try:
        task_id = str(uuid.UUID(task_id))
    except Exception:
        logging.warning("TASK FALLBACK REJECTED: invalid UUID identity=%r", task_id)
        return None, "all_chat"

    def read_task(conn):
        cur = None
        try:
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute("""SELECT task_id,user_id,payload,status,result_json
                FROM tasks WHERE task_id=%s LIMIT 1""", (task_id,))
            row = cur.fetchone()
            if row and str(row.get("task_id")) != task_id:
                raise LookupError("Database returned a task with a different UUID")
            return row
        finally:
            if cur:
                cur.close()

    conn = get_all_chat_db_conn()
    try:
        all_row = read_task(conn)
    finally:
        conn.close()

    required_payload_keys = list(required_payload_keys or [])
    all_payload = group_clip_json_dict(all_row.get("payload") if all_row else {})
    if expected_user_id not in (None, "") and all_row and all_row.get("user_id") not in (None, ""):
        if int(all_row.get("user_id") or 0) != int(expected_user_id):
            logging.error("TASK IDENTITY MISMATCH IN ALL CHAT task=%s expected_user=%s actual_user=%s",
                          task_id, expected_user_id, all_row.get("user_id"))
            return None, "identity_mismatch"

    missing = ((not all_row) or all_row.get("user_id") in (None, "") or
               all_row.get("status") in (None, "") or
               any(all_payload.get(k) in (None, "") for k in required_payload_keys))
    if not missing:
        all_row["payload"] = all_payload
        return all_row, "all_chat"

    back_conn = get_back_db_conn()
    try:
        back_row = read_task(back_conn)
    finally:
        back_conn.close()

    if not back_row:
        if all_row:
            all_row["payload"] = all_payload
        return all_row, "all_chat"

    if expected_user_id not in (None, "") and int(back_row.get("user_id") or 0) != int(expected_user_id):
        logging.error("TASK BACKUP IDENTITY REJECTED task=%s expected_user=%s actual_user=%s",
                      task_id, expected_user_id, back_row.get("user_id"))
        return all_row, "identity_mismatch"

    conflicts = _group_clip_task_identity_conflicts(all_row, back_row)
    if conflicts:
        logging.error("TASK BACKUP ROW REJECTED — IDENTITY CONFLICT task=%s fields=%s",
                      task_id, conflicts)
        if all_row:
            all_row["payload"] = all_payload
        return all_row, "identity_mismatch"

    back_payload = group_clip_json_dict(back_row.get("payload"))
    if not all_row:
        back_row["payload"] = back_payload
        logging.warning("TASK ROW RECOVERED FROM BACK DB task=%s", task_id)
        return back_row, "back"

    merged = dict(all_row)
    merged_payload = dict(all_payload)
    for key, value in back_payload.items():
        if merged_payload.get(key) in (None, "") and value not in (None, ""):
            merged_payload[key] = value
    for key in ("user_id", "status", "result_json"):
        if merged.get(key) in (None, "") and back_row.get(key) not in (None, ""):
            merged[key] = back_row[key]
    merged["payload"] = merged_payload
    if any(all_payload.get(k) in (None, "") and back_payload.get(k) not in (None, "")
           for k in required_payload_keys):
        logging.warning("TASK REQUIRED FIELDS RECOVERED FROM BACK DB task=%s", task_id)
    return merged, "all_chat"


def group_clip_update_task_with_back_fallback(task_id, values, status=None):
    """Update All Chat first; update Back only when the exact UUID row is absent.

    A connection/query failure is NOT interpreted as a missing row and never
    causes a blind write to Back DB.
    """
    task_id = str(task_id or "").strip()
    if not task_id:
        return False, "all_chat"
    try:
        task_id = str(uuid.UUID(task_id))
    except Exception:
        logging.error("TASK UPDATE REJECTED: invalid UUID %r", task_id)
        return False, "identity_mismatch"
    payload_json = json.dumps(values or {})

    # All Chat connection errors propagate; they must not trigger a Back write.
    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        if status is None:
            cur.execute("""UPDATE tasks SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
                updated_at=NOW() WHERE task_id=%s""", (payload_json, task_id))
        else:
            cur.execute("""UPDATE tasks SET status=%s,
                payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
                updated_at=NOW() WHERE task_id=%s""", (status, payload_json, task_id))
        changed = cur.rowcount
        if changed:
            conn.commit()
            return True, "all_chat"
        # Confirm absence in the same healthy All Chat connection.
        cur.execute("SELECT 1 FROM tasks WHERE task_id=%s LIMIT 1", (task_id,))
        exists = cur.fetchone() is not None
        conn.commit()
        if exists:
            return False, "all_chat"
    except Exception:
        conn.rollback()
        logging.exception("ALL CHAT TASK UPDATE FAILED; refusing unsafe Back fallback task=%s", task_id)
        raise
    finally:
        if cur:
            cur.close()
        conn.close()

    back_conn = get_back_db_conn()
    back_cur = None
    try:
        back_cur = back_conn.cursor()
        if status is None:
            back_cur.execute("""UPDATE tasks SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
                updated_at=NOW() WHERE task_id=%s""", (payload_json, task_id))
        else:
            back_cur.execute("""UPDATE tasks SET status=%s,
                payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
                updated_at=NOW() WHERE task_id=%s""", (status, payload_json, task_id))
        changed = back_cur.rowcount
        back_conn.commit()
        if changed:
            logging.warning("TASK UPDATE RECOVERED IN BACK DB task=%s", task_id)
            return True, "back"
        return False, "back"
    except Exception:
        back_conn.rollback()
        logging.exception("BACK DB TASK UPDATE FAILED task=%s", task_id)
        raise
    finally:
        if back_cur:
            back_cur.close()
        back_conn.close()


def group_clip_recover_task_message_payload(payload, task_id=None, required_keys=None):
    """Fill missing source/message fields from All Chat; consult Back only for missing fields."""
    payload = dict(group_clip_json_dict(payload))
    task_id = str(task_id or payload.get("task_id") or "").strip()
    required_keys = list(required_keys or [])
    missing = [key for key in required_keys if payload.get(key) in (None, "")]
    if not task_id or not missing:
        return payload

    task_row, source = group_clip_fetch_task_with_back_fallback(
        task_id, required_payload_keys=missing,
        expected_user_id=payload.get("user_id")
    )
    saved_payload = group_clip_json_dict(task_row.get("payload") if task_row else {})
    for key in missing:
        if payload.get(key) in (None, "") and saved_payload.get(key) not in (None, ""):
            payload[key] = saved_payload[key]
    if source == "back":
        logging.warning("TASK MESSAGE PAYLOAD RECOVERED FROM BACK DB task=%s fields=%s", task_id, missing)
    return payload


def group_clip_delete_user_submission(payload, task_id=None):
    """Delete the user's original video/ack messages, with ID-only Back fallback."""
    payload = group_clip_recover_task_message_payload(
        payload, task_id=task_id,
        required_keys=["user_video_message_id", "ack_message_id", "not_found_ack_message_id"]
    )
    user_id = int(payload.get("user_id") or 0)
    video_chat_id = int(payload.get("user_video_chat_id") or user_id)
    video_message_id = payload.get("user_video_message_id")
    ack_chat_id = int(payload.get("ack_chat_id") or user_id)
    ack_message_id = payload.get("ack_message_id")

    if video_message_id:
        try:
            bot.delete_message(video_chat_id, int(video_message_id))
        except Exception:
            logging.exception("FAILED TO DELETE CUSTOMER ORIGINAL VIDEO")
    if ack_message_id:
        try:
            bot.delete_message(ack_chat_id, int(ack_message_id))
        except Exception:
            logging.exception("FAILED TO DELETE CUSTOMER VIDEO ACKNOWLEDGEMENT")

    not_found_ack_chat_id = int(payload.get("not_found_ack_chat_id") or user_id)
    not_found_ack_message_id = payload.get("not_found_ack_message_id")
    if not_found_ack_message_id:
        try:
            bot.delete_message(not_found_ack_chat_id, int(not_found_ack_message_id))
        except Exception:
            logging.exception("FAILED TO DELETE NOT-FOUND ADMIN-REVIEW ACKNOWLEDGEMENT")


def group_clip_send_ai_not_identified_to_user(payload, task_id=None):
    """Return the exact submitted video with a clear not-found/admin-review caption."""
    payload = group_clip_recover_task_message_payload(
        payload, task_id=task_id,
        required_keys=["telegram_chat_id", "telegram_message_id"]
    )
    user_id = int(payload["user_id"])
    caption = (
        "<b>Na duba bidiyon da ka turo amma Gaskiya na riga na duba fina-finan da suke bangarena ban samu fim din ba.</b>\n\n"
        "<b>Amma ka dan kara jira kadan domin na aika bidiyon zuwa ga Admin domin ya duba maka fim din.</b>"
    )
    sent = bot.copy_message(
        chat_id=user_id,
        from_chat_id=int(payload["telegram_chat_id"]),
        message_id=int(payload["telegram_message_id"]),
        caption=caption,
        parse_mode="HTML"
    )
    group_clip_delete_user_submission(payload, task_id=task_id or payload.get("task_id"))
    return sent


def group_clip_send_not_found_to_user(payload, task_id=None):
    """Tell the user the checker admin confirmed that the movie is unavailable."""
    payload = group_clip_recover_task_message_payload(
        payload, task_id=task_id,
        required_keys=["telegram_chat_id", "telegram_message_id"]
    )
    user_id = int(payload["user_id"])
    caption = (
        "<b>Kayi hakuri, Admin ya duba kuma ya tabbatar mana cewa babu wannan fim din a garemu (Bamu dashi).</b>\n\n"
        "<b>Mun gode da amfani da AlgaitaBot🙏</b>"
    )

    # Copy the exact submitted video first, then remove the original DM video
    # and acknowledgement. This preserves the association with this request.
    sent = bot.copy_message(
        chat_id=user_id,
        from_chat_id=int(payload["telegram_chat_id"]),
        message_id=int(payload["telegram_message_id"]),
        caption=caption,
        parse_mode="HTML"
    )
    group_clip_delete_user_submission(payload, task_id=task_id or payload.get("task_id"))
    return sent


def group_clip_send_not_found_to_checker(payload, movie_title, movie_year, task_id):
    payload = group_clip_recover_task_message_payload(
        payload, task_id=task_id,
        required_keys=["telegram_chat_id", "telegram_message_id"]
    )
    if not MOVIE_CHECKER:
        raise RuntimeError("MOVIE_CHECKER bai da Telegram group ID. Duba CONFIGURATION a saman AIfims.py.")
    full_name = (str(payload.get("first_name") or "") + " " +
                 str(payload.get("last_name") or "")).strip() or "Unknown"
    caption = (
        "<b>🔎 AI MOVIE — ADMIN REVIEW REQUIRED</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>User:</b> {group_clip_safe(full_name)}\n"
        f"<b>User ID:</b> <code>{int(payload.get('user_id') or 0)}</code>\n"
        f"<b>AI title:</b> {group_clip_safe(movie_title)}\n"
        f"<b>Year:</b> {int(movie_year)}\n"
        f"<b>Task ID:</b> <code>{group_clip_safe(task_id)}</code>\n"
        "<b>Status:</b> ⚠️ NOT FOUND IN MOVIE DATABASE\n"
        "Admin: a duba ko akwai wannan fim ko a yi masa rajista."
    )
    keyboard = types.InlineKeyboardMarkup()
    keyboard.row(
        types.InlineKeyboardButton("Akwai ✅", callback_data=f"aireview_yes:{task_id}"),
        types.InlineKeyboardButton("Babu ❌", callback_data=f"aireview_no:{task_id}")
    )
    return bot.copy_message(chat_id=MOVIE_CHECKER,
                            from_chat_id=int(payload["telegram_chat_id"]),
                            message_id=int(payload["telegram_message_id"]),
                            caption=caption,parse_mode="HTML",
                            reply_markup=keyboard)


def group_clip_mark_task_not_found(
    task_id,
    checker_message_id=None,
    not_found_ack_message_id=None,
    user_id=None
):
    updated, source = group_clip_update_task_with_back_fallback(task_id, {
        "bot1_delivered": True, "movie_order_created": False,
        "movie_not_found": True, "checker_message_id": checker_message_id,
        "checker_chat_id": MOVIE_CHECKER if checker_message_id else None,
        "not_found_ack_chat_id": int(user_id) if user_id else None,
        "not_found_ack_message_id": not_found_ack_message_id
    })
    if not updated:
        raise LookupError(f"Ba a sami task {task_id} a All Chat ko Back DB ba.")
    logging.info("TASK MARKED NOT-FOUND source=%s task=%s", source, task_id)


# ============================================================
# 18. PROCESS AI RESULT — LOOKUP -> SELECT -> ORDER -> CHECKER -> PAY
# Recovery: if an order already exists, continue the unfinished delivery
# instead of returning and leaving that order stuck.
# ============================================================
def group_clip_route_explicit_video(task_id, payload, result_json):
    """Warn a user about an AI-identified explicit video; never create an order or checker post."""
    payload = group_clip_recover_task_message_payload(
        payload, task_id=task_id,
        required_keys=["telegram_chat_id", "telegram_message_id", "user_video_message_id", "ack_message_id"]
    )
    payload["task_id"] = str(task_id)
    result_json = group_clip_json_dict(result_json)
    user_id = int(payload.get("user_id") or 0)
    source_chat_id = int(payload.get("telegram_chat_id") or 0)
    source_message_id = int(payload.get("telegram_message_id") or 0)
    if not user_id or not source_chat_id or not source_message_id:
        raise ValueError("Explicit video task bai da cikakken user/source message.")

    admin_caption = (
        "<b>🚨 AN GANO BIDiyon BATSA</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>Sunan user:</b> {group_clip_safe(group_clip_user_name(type('User', (), {'first_name': payload.get('first_name'), 'last_name': payload.get('last_name')})()))}\n"
        f"<b>User ID:</b> <code>{user_id}</code>\n"
        f"<b>User Tag:</b> {group_clip_safe('@' + str(payload.get('username')).lstrip('@') if payload.get('username') else 'Babu username')}\n"
        f"<b>Task ID:</b> <code>{group_clip_safe(task_id)}</code>\n"
        "User ya turo bidiyon da AI ta gano na batsa ne."
    )
    if not payload.get("explicit_content_admin_notified"):
        admin_message = bot.copy_message(
            chat_id=int(CLIP_ADMIN_ID), from_chat_id=source_chat_id,
            message_id=source_message_id, caption=admin_caption,
            parse_mode="HTML"
        )
        conn = get_all_chat_db_conn()
        cur = None
        try:
            cur = conn.cursor()
            cur.execute("""UPDATE tasks SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
                updated_at=NOW() WHERE task_id=%s""", (
                json.dumps({"explicit_content_admin_notified": True,
                            "explicit_content_admin_message_id": int(admin_message.message_id),
                            "explicit_content_admin_chat_id": int(CLIP_ADMIN_ID)}), str(task_id)))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            if cur: cur.close()
            conn.close()
        payload["explicit_content_admin_notified"] = True

    user_caption = (
        "<b>Na duba wannan video daka turo kuma naga video ne na batsa</b>\n\n"
        "<b>CIKIN GIRMAMAWA NAKE GARGADINKA</b>\n"
        "<b>KARKA SAKE TURO IRIN WANNAN VIDEO</b>\n"
        "Idan bakaji gargadin da na maka ba kuma zan kai rahoto zuwa hukumar Telegram.\n\n"
        "Sannan zanyi block din ka, Na gode Fatan Zaka kiyaye gaba🤝"
    )
    sent = bot.copy_message(
        chat_id=user_id, from_chat_id=source_chat_id,
        message_id=source_message_id, caption=user_caption,
        parse_mode="HTML"
    )
    group_clip_delete_user_submission(payload, task_id=task_id)

    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""UPDATE tasks SET status='completed',
            payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb, updated_at=NOW()
            WHERE task_id=%s""", (json.dumps({
                "bot1_delivered": True, "movie_order_created": False,
                "explicit_content_warning_sent": True,
                "explicit_content_user_message_id": int(sent.message_id),
                "explicit_content_type": "video"
            }), str(task_id)))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        if cur: cur.close()
        conn.close()
    return sent


def group_clip_process_completed_task(task_id,payload,result_json):
    payload = group_clip_recover_task_message_payload(
        payload, task_id=task_id,
        required_keys=["telegram_chat_id", "telegram_message_id", "user_video_message_id", "ack_message_id"]
    )
    payload["task_id"] = str(task_id)
    result_json = group_clip_json_dict(result_json)
    if not payload or not result_json:
        raise ValueError("Task payload/result_json babu ko ba su dace ba.")
    user_id = int(payload["user_id"])
    group_clip_debug("An samu COMPLETE daga AI — an fara karanta sakamakon", task_id,
                     {"user_id": user_id, "result_json": result_json})

    # ADMIN_SHORT is a free information-only route. Never enter catalogue
    # matching, bot_order creation, Flutterwave, wallet, or customer delivery.
    if str(payload.get("source") or "") == "admin_short":
        group_clip_admin_short_send_ai_result(task_id, payload, result_json)
        return

    # Bot2 explicit-content classification: private warning + Admin evidence only.
    # It must never enter movie matching, Movie Checker, or order/payment creation.
    result_type = str(result_json.get("result_type") or "").strip().casefold()
    moderation_label = str(result_json.get("moderation_label") or "").strip().casefold()
    if result_type == "explicit_nudity" and str(result_json.get("media_type") or payload.get("media_type") or "video").casefold() == "video":
        group_clip_route_explicit_video(task_id, payload, result_json)
        return

    if str(payload.get("source") or "") == "telegram_private_photo" or str(payload.get("media_type") or "").lower() == "image":
        photo_system_process_completed_task(task_id, payload, result_json)
        return

    movie_title,movie_year = group_clip_extract_ai_movie(result_json)
    group_clip_debug("An samu amsa daga AI", task_id,
                     {"movie_title": movie_title, "movie_year": movie_year})

    # If the task already has an order, recover the saved selection and resume.
    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT id,user_id,amount,group_key,selected_movie_title,selected_movie_year,
                   checker_chat_id,checker_message_id,task_id
            FROM bot_order WHERE task_id=%s ORDER BY created_at DESC LIMIT 1
        """,(str(task_id),))
        existing = cur.fetchone()
    finally:
        if cur: cur.close()
        conn.close()

    existing_order_source = "all_chat"
    if existing and int(existing.get("user_id") or 0) != int(user_id):
        logging.error("EXISTING AI ORDER IDENTITY MISMATCH task=%s expected_user=%s actual_user=%s",
                      task_id, user_id, existing.get("user_id"))
        existing = None
    existing_missing = (not existing) or any(
        existing.get(k) in (None, "") for k in ("id", "amount", "group_key", "selected_movie_title", "task_id")
    )
    if existing_missing:
        back_conn = None
        back_cur = None
        try:
            back_conn = get_back_db_conn()
            back_cur = back_conn.cursor(cursor_factory=RealDictCursor)
            back_cur.execute("""SELECT id,user_id,amount,group_key,selected_movie_title,selected_movie_year,
                checker_chat_id,checker_message_id,task_id FROM bot_order
                WHERE task_id=%s ORDER BY created_at DESC LIMIT 1""", (str(task_id),))
            back_existing = back_cur.fetchone()
            if back_existing:
                # task_id is UUID; user_id and task_id must both match the
                # originating task before any Back order fields are accepted.
                identity_ok = (
                    str(back_existing.get("task_id") or "") == str(task_id)
                    and int(back_existing.get("user_id") or 0) == int(user_id)
                )
                if existing and identity_ok:
                    for key in ("id", "amount", "group_key", "selected_movie_title",
                                "selected_movie_year", "checker_chat_id", "checker_message_id", "task_id"):
                        if existing.get(key) in (None, "") and back_existing.get(key) not in (None, ""):
                            existing[key] = back_existing[key]
                elif not existing and identity_ok:
                    existing = back_existing
                    existing_order_source = "back"
                elif not identity_ok:
                    logging.error("EXISTING AI ORDER BACKUP ROW REJECTED task=%s expected_user=%s actual_user=%s",
                                  task_id, user_id, back_existing.get("user_id"))
                logging.warning("EXISTING AI ORDER BACKUP CHECK task=%s order=%s accepted=%s",
                                task_id, back_existing.get("id"), identity_ok)
        finally:
            if back_cur: back_cur.close()
            if back_conn: back_conn.close()

    if existing:
        order_id = str(existing["id"])
        amount = int(existing["amount"])
        movie_title = existing.get("selected_movie_title") or movie_title
        movie_year = int(existing.get("selected_movie_year") or movie_year)
        group_clip_debug("An gano tsohon order; ana ci gaba daga inda aka tsaya",task_id,
                         {"order_id":order_id,"checker_message_id":existing.get("checker_message_id")})
        checker_message_id = existing.get("checker_message_id")
        if checker_message_id:
            checker_message = type("SentMessage", (), {"message_id": int(checker_message_id)})()
        else:
            checker_message = group_clip_send_checker_pending(payload,order_id,movie_title,movie_year)
        # Payment link creation is safe to retry only if the existing helper
        # creates/returns a valid link for the same order reference.
        payment_url = group_clip_create_payment_link(
            user_id,order_id,amount,f"{movie_title} ({movie_year})")
        payment_message = group_clip_send_payment_to_user(user_id,order_id,amount,movie_title,movie_year,payment_url,
                                        payload=payload,selected_items=group_clip_fetch_items_for_group_keys([existing.get("group_key")]) if existing.get("group_key") else [],
                                        db_source=existing_order_source)
        group_clip_delete_user_submission(payload, task_id=task_id)
        conn = get_all_chat_db_conn()
        cur = None
        try:
            cur = conn.cursor()
            cur.execute("""
                UPDATE tasks SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,updated_at=NOW()
                WHERE task_id=(SELECT task_id FROM bot_order WHERE id=%s LIMIT 1)
            """,(json.dumps({"bot1_delivered":True,"movie_order_created":True,
                               "bot_order_id":order_id,"checker_message_id":checker_message.message_id,
                               "checker_chat_id":MOVIE_CHECKER,"order_message_chat_id":user_id,
                               "order_message_id":getattr(payment_message,"message_id",None)}),str(order_id)))
            cur.execute("UPDATE tasks SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,updated_at=NOW() WHERE task_id=%s",
                        (json.dumps({"bot1_delivered":True,"movie_order_created":True,"bot_order_id":order_id}),str(task_id)))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            if cur: cur.close()
            conn.close()
        group_clip_debug("An kammala recovery na tsohon order",task_id,{"order_id":order_id})
        return

    group_clip_debug("An shiga binciken sunan a movies_name — Back DB", task_id,
                     {"movie_title": movie_title, "year": movie_year})
    movie_groups = group_clip_find_movie_group_keys(movie_title,movie_year)
    if not movie_groups:
        group_clip_debug("Ba a samu fim din ba — ana sanar da user kuma ana tura bidiyo zuwa Movie Checker",
                         task_id,{"movie_title":movie_title,"year":movie_year})
        checker_message = None
        try:
            checker_message = group_clip_send_not_found_to_checker(payload,movie_title,movie_year,task_id)
            group_clip_debug("An tura bidiyon da ba a samu ba zuwa Movie Checker domin admin review",
                             task_id,{"checker_chat_id":MOVIE_CHECKER,
                                      "checker_message_id":checker_message.message_id})
        except Exception:
            group_clip_debug("An kasa tura not-found video zuwa Movie Checker",task_id,
                             error=traceback.format_exc())
        not_found_ack = None
        try:
            not_found_ack = group_clip_send_ai_not_identified_to_user(payload, task_id=task_id)
            group_clip_debug("An aika sakon rashin samun fim zuwa user a caption na bidiyo",
                             task_id,{"user_id":user_id,
                                      "not_found_ack_message_id":getattr(not_found_ack,"message_id",None)})
        except Exception:
            group_clip_debug("An kasa aika not-found zuwa user",task_id,error=traceback.format_exc())
            raise
        group_clip_mark_task_not_found(
            task_id,
            getattr(checker_message,"message_id",None),
            getattr(not_found_ack,"message_id",None),
            user_id
        )
        return

    group_clip_debug("An samo sunan fim a movies_name",task_id,{"matches":movie_groups})
    group_keys = [x["group_key"] for x in movie_groups]
    group_clip_debug("An shiga binciken items — Movie DB",task_id,{"group_keys":group_keys})
    items = group_clip_fetch_items_for_group_keys(group_keys)
    group_clip_debug("An dawo da sakamakon items daga Movie DB",task_id,
                     {"items_count":len(items),
                      "items":[{"id":x.get("id"),"title":x.get("title"),
                                "group_key":x.get("group_key"),"has_file_id":bool(x.get("file_id"))}
                               for x in items[:30]]})
    selected,reason = group_clip_select_movie_group(movie_groups,items)
    if not selected:
        group_clip_debug("An samu sunan fim amma babu file mai file_id — ana sanar da user kuma a tura wa admin",
                         task_id,{"group_keys":group_keys,"items_count":len(items),
                                  "movie_title":movie_title,"year":movie_year})
        checker_message = None
        try:
            checker_message = group_clip_send_not_found_to_checker(payload,movie_title,movie_year,task_id)
            group_clip_debug("An tura bidiyon da babu file zuwa Movie Checker domin admin review",
                             task_id,{"checker_chat_id":MOVIE_CHECKER,
                                      "checker_message_id":checker_message.message_id})
        except Exception:
            group_clip_debug("An kasa tura bidiyon no-file zuwa Movie Checker",task_id,
                             error=traceback.format_exc())
        not_found_ack = None
        try:
            not_found_ack = group_clip_send_ai_not_identified_to_user(payload, task_id=task_id)
            group_clip_debug("An aika sakon rashin samun file zuwa user a caption na bidiyo",
                             task_id,{"user_id":user_id,
                                      "not_found_ack_message_id":getattr(not_found_ack,"message_id",None)})
        except Exception:
            group_clip_debug("An kasa aika sakon no-file zuwa user",task_id,error=traceback.format_exc())
            raise
        group_clip_mark_task_not_found(
            task_id,
            getattr(checker_message,"message_id",None),
            getattr(not_found_ack,"message_id",None),
            user_id
        )
        return

    group_clip_debug("An zabi fim daga items",task_id,
                     {"selected_group_key":selected.get("group_key"),"reason":reason,
                      "company":selected.get("company"),
                      "selected_items_count":len(selected.get("items",[]))})
    logging.info("AI MOVIE CHOSEN title=%s year=%s group=%s reason=%s company=%s",
                 movie_title,movie_year,selected["group_key"],reason,selected.get("company"))

    group_clip_debug("An fara kirkirar order a bot_order da bot_order_items",task_id)
    order_id,amount,selected_items = group_clip_create_ai_order(
        task_id,user_id,selected,movie_title,movie_year)
    group_clip_debug("An kirkiri order cikin nasara",task_id,
                     {"order_id":order_id,"amount":amount,"selected_items_count":len(selected_items)})

    group_clip_debug("Ana tura bidiyo zuwa Telegram Movie Checker",task_id,
                     {"checker_chat_id":MOVIE_CHECKER,"order_id":order_id})
    checker_message = group_clip_send_checker_pending(payload,order_id,movie_title,movie_year)
    group_clip_debug("An tura bidiyo zuwa Movie Checker; an ajiye message ID",task_id,
                     {"checker_message_id":checker_message.message_id,"checker_chat_id":MOVIE_CHECKER})

    group_clip_debug("Ana kiran Flutterwave domin samar da payment link",task_id,
                     {"order_id":order_id,"amount":amount})
    payment_url = group_clip_create_payment_link(user_id,order_id,amount,
                                                  f"{movie_title} ({movie_year})")
    group_clip_debug("Flutterwave ya dawo da payment URL",task_id,
                     {"order_id":order_id,"url_received":bool(payment_url)})
    group_clip_debug("Ana aika Pay Now zuwa DM na user",task_id,
                     {"user_id":user_id,"order_id":order_id})
    _, order_storage_source = group_clip_fetch_order_with_back_fallback(order_id)
    payment_message = group_clip_send_payment_to_user(
        user_id,order_id,amount,movie_title,movie_year,payment_url,payload=payload,
        selected_items=selected_items,db_source=order_storage_source)
    group_clip_delete_user_submission(payload, task_id=task_id)
    group_clip_debug("An aika sakon Pay Now ga user",task_id,
                     {"user_id":user_id,"telegram_message_id":payment_message.message_id})

    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE tasks SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,updated_at=NOW()
            WHERE task_id=(SELECT task_id FROM bot_order WHERE id=%s LIMIT 1)
        """,(json.dumps({"bot1_delivered":True,"movie_order_created":True,
                           "bot_order_id":order_id,"checker_message_id":checker_message.message_id,
                           "checker_chat_id":MOVIE_CHECKER,"order_message_chat_id":user_id,
                           "order_message_id":payment_message.message_id}),str(order_id)))
        cur.execute("UPDATE tasks SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,updated_at=NOW() WHERE task_id=%s",
                    (json.dumps({"bot1_delivered":True,"movie_order_created":True,"bot_order_id":order_id}),str(task_id)))
        conn.commit()
    except Exception:
        conn.rollback()
        logging.exception("FAILED TO MARK TASK DELIVERED %s",task_id)
        raise
    finally:
        if cur: cur.close()
        conn.close()
    logging.info("AI MOVIE ORDER SENT: task=%s order=%s",task_id,order_id)
    group_clip_debug("An kammala duk matakai — user ya samu payment link",task_id,
                     {"order_id":order_id,"user_id":user_id})


# ============================================================
# ADMIN COMMAND — DELETE ALL UNPAID ORDERS FOR ONE USER
# Usage:
# /aioders delete
# USER_ID
# Paid orders (paid=1) are never deleted.
# ============================================================

@bot.message_handler(commands=["aioders"])
def group_clip_admin_delete_pending_orders(message):
    if not message.from_user or int(message.from_user.id) != int(CLIP_ADMIN_ID):
        return

    parts = (message.text or "").strip().split()
    if len(parts) != 3 or parts[1].casefold() != "delete":
        bot.reply_to(
            message,
            "<b>Amfani:</b>\n"
            "/aioders delete\n"
            "USER_ID\n\n"
            "<b>Misali:</b>\n"
            "/aioders delete\n"
            "123456789",
            parse_mode="HTML"
        )
        return

    try:
        target_user_id = int(parts[2])
        if target_user_id <= 0:
            raise ValueError("User ID bai dace ba.")

        conn = get_all_chat_db_conn()
        cur = None
        try:
            cur = conn.cursor()
            # Delete child rows first; the paid=0 filter protects every paid order.
            cur.execute("""
                DELETE FROM bot_order_items
                WHERE order_id IN (
                    SELECT id FROM bot_order
                    WHERE user_id=%s AND paid=0
                )
            """, (target_user_id,))
            deleted_items = int(cur.rowcount or 0)

            cur.execute("""
                DELETE FROM bot_order
                WHERE user_id=%s AND paid=0
            """, (target_user_id,))
            deleted_orders = int(cur.rowcount or 0)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            if cur:
                cur.close()
            conn.close()

        bot.reply_to(
            message,
            "<b>✅ AN GOGE PENDING ORDERS</b>\n"
            f"<b>User ID:</b> <code>{target_user_id}</code>\n"
            f"<b>Orders da aka goge:</b> {deleted_orders}\n"
            f"<b>Order items da aka goge:</b> {deleted_items}\n"
            "<b>Paid orders:</b> Ba a taɓa su ba.",
            parse_mode="HTML"
        )
    except ValueError as error:
        bot.reply_to(message, f"<b>❌ {group_clip_safe(error)}</b>", parse_mode="HTML")
    except Exception as error:
        logging.exception("ADMIN DELETE PENDING ORDERS FAILED user=%s", parts[2] if len(parts) > 2 else "unknown")
        bot.reply_to(
            message,
            "<b>❌ An kasa goge pending orders.</b>\n"
            f"{group_clip_safe(str(error)[:1500])}",
            parse_mode="HTML"
        )


# ============================================================
# 19. COMPLETED TASK WORKER — SLEEPS WHEN THERE IS NO ACTIVE WORK
# ============================================================
def group_clip_has_active_tasks():
    """Return True while any movie-identification task still needs Bot 1/AI work."""
    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT EXISTS (
                SELECT 1
                FROM tasks
                WHERE task_type='movie_identification'
                  AND status IN ('pending','processing','completed')
                  AND COALESCE(payload->>'bot1_delivered','false') <> 'true'
            )
        """)
        row = cur.fetchone()
        return bool(row and row[0])
    finally:
        if cur:
            cur.close()
        conn.close()


def group_clip_check_completed_tasks():
    if not _CLIP_RESULT_DELIVERY_LOCK.acquire(blocking=False):
        return
    try:
        conn = get_all_chat_db_conn()
        cur = None
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT task_id,payload,result_json FROM tasks
                WHERE status='completed' AND task_type='movie_identification'
                  AND COALESCE(payload->>'bot1_delivered','false')!='true'
                ORDER BY completed_at ASC NULLS LAST,created_at ASC LIMIT 100
            """)
            rows = cur.fetchall()
            if rows:
                group_clip_debug("Worker ya samu completed tasks daga All Chat DB",
                                 details={"completed_tasks_found":len(rows)})
        finally:
            if cur: cur.close()
            conn.close()
        for task_id,payload,result_json in rows:
            task_error = None
            for attempt in range(1, 4):
                try:
                    group_clip_process_completed_task(task_id,payload,result_json)
                    task_error = None
                    break
                except Exception as error:
                    task_error = error
                    logging.exception("AI MOVIE PROCESSING FAILED task=%s attempt=%s/3",
                                      task_id, attempt)
                    if attempt < 3:
                        time.sleep(min(attempt, 2))
            if task_error is not None:
                # Keep status='completed' and bot1_delivered unchanged. The task
                # remains eligible for the next worker cycle after this alert.
                logging.error("AI MOVIE TASK LEFT COMPLETED FOR RETRY task=%s", task_id)
                try:
                    bot.send_message(
                        CLIP_ADMIN_ID,
                        "<b>❌ AI MOVIE TASK — DB/PROCESSING ERROR</b>\n"
                        f"<b>Task ID:</b> <code>{group_clip_safe(task_id)}</code>\n"
                        "<b>Attempts:</b> 3\n"
                        "<b>Status:</b> COMPLETED (an bar shi domin sake gwadawa)\n\n"
                        f"<code>{group_clip_safe(repr(task_error))[:3000]}</code>",
                        parse_mode="HTML"
                    )
                except Exception:
                    logging.exception("FAILED TO NOTIFY ADMIN ABOUT AI TASK FAILURE task=%s", task_id)

    finally:
        _CLIP_RESULT_DELIVERY_LOCK.release()


def group_clip_result_worker():
    logging.info("AIFIMS RESULT WORKER STARTED — IDLE POLLING ENABLED")
    group_clip_debug("AIfims result worker ya fara aiki")
    idle_since = None

    while True:
        # Clear first, then inspect the DB. This ordering prevents a newly
        # committed task's wake-up signal from being lost between the check
        # and the wait below.
        _CLIP_RESULT_WAKE_EVENT.clear()
        try:
            group_clip_check_completed_tasks()
            active_work = group_clip_has_active_tasks()
        except Exception:
            logging.exception("AIFIMS RESULT WORKER ERROR — WILL RETRY")
            # A DB error must not put the worker to sleep indefinitely.
            _CLIP_RESULT_WAKE_EVENT.wait(CLIP_RESULT_CHECK_INTERVAL)
            continue

        if active_work:
            # Any active task resets the idle grace timer. Continue polling
            # while Bot 2 may still be processing pending/processing tasks.
            idle_since = None
            _CLIP_RESULT_WAKE_EVENT.wait(CLIP_RESULT_CHECK_INTERVAL)
            continue

        # No active task: keep checking the DB at the normal interval for
        # ten full minutes. Do not sleep for the whole grace period.
        now = time.monotonic()
        if idle_since is None:
            idle_since = now
            logging.info(
                "AIFIMS RESULT WORKER IDLE — CONTINUING DB POLLING FOR 10 MINUTES"
            )

        idle_elapsed = now - idle_since
        remaining_grace = 600 - idle_elapsed

        if remaining_grace > 0:
            _CLIP_RESULT_WAKE_EVENT.wait(
                min(CLIP_RESULT_CHECK_INTERVAL, remaining_grace)
            )
            continue

        # Ten minutes of repeated empty DB checks have elapsed. One more DB
        # check has just completed above; only now enter deep sleep.
        logging.info(
            "AIFIMS RESULT WORKER IDLE FOR 10 MINUTES — ENTERING DEEP SLEEP"
        )
        idle_since = None
        _CLIP_RESULT_WAKE_EVENT.wait()
        logging.info("AIFIMS RESULT WORKER WOKE — NEW TASK SIGNAL RECEIVED")


def group_clip_start_result_worker():
    global CLIP_RESULT_THREAD_STARTED
    with _CLIP_RESULT_LOCK:
        if CLIP_RESULT_THREAD_STARTED:
            return
        threading.Thread(target=group_clip_result_worker,daemon=True,
                         name="AIfimsResultWorker").start()
        CLIP_RESULT_THREAD_STARTED = True
        logging.info("AIFIMS RESULT WORKER STARTED")


# ============================================================
# AI ORDER RECOVERY — READ BACK DB ONLY WHEN ALL CHAT LACKS THE ORDER
# Tasks, task polling, and all new writes remain in All Chat DB.
# ============================================================
_AI_ORDER_RECOVERY_SELECT = """
    SELECT id,user_id,amount,paid,type,group_key,selected_movie_title,
           selected_movie_year,task_id,checker_chat_id,checker_message_id
    FROM bot_order WHERE id=%s LIMIT 1
"""


def group_clip_fetch_order_with_back_fallback(order_id, required_fields=None):
    """Read the exact TEXT order ID from All Chat; use Back only for missing data.

    bot_order.id is a stable TEXT/UUID business key, not a serial ID. Back rows
    are accepted only when the exact id and any available user/task/group/type
    identity fields agree. Similar titles or numeric archive IDs are never used.
    """
    order_id = str(order_id or "").strip()
    if not order_id:
        return None, "all_chat"

    def read_order(conn):
        cur = None
        try:
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute(_AI_ORDER_RECOVERY_SELECT, (order_id,))
            row = cur.fetchone()
            if row and str(row.get("id") or "") != order_id:
                raise LookupError("Database returned an order with a different id")
            return row
        finally:
            if cur:
                cur.close()

    conn = get_all_chat_db_conn()
    try:
        order = read_order(conn)
    finally:
        conn.close()

    required_fields = tuple(required_fields or (
        "user_id", "amount", "paid", "group_key", "selected_movie_title", "task_id"
    ))
    missing = (not order) or any(order.get(key) in (None, "") for key in required_fields)
    if order and int(order.get("amount") or 0) <= 0:
        missing = True
    if not missing:
        return order, "all_chat"

    back_conn = get_back_db_conn()
    try:
        back_order = read_order(back_conn)
    finally:
        back_conn.close()

    if not back_order:
        return order, "all_chat"

    if order:
        conflicts = []
        for key in ("id", "user_id", "task_id", "group_key", "type"):
            av, bv = order.get(key), back_order.get(key)
            if av not in (None, "", 0) and bv not in (None, "", 0) and str(av) != str(bv):
                conflicts.append(key)
        if conflicts:
            logging.error("ORDER BACKUP ROW REJECTED — IDENTITY CONFLICT order=%s fields=%s",
                          order_id, conflicts)
            return order, "identity_mismatch"
        for key, value in back_order.items():
            field_missing = order.get(key) in (None, "")
            if key == "amount" and int(order.get("amount") or 0) <= 0:
                field_missing = True
            if field_missing and value not in (None, ""):
                order[key] = value
        logging.warning("AI ORDER MISSING FIELDS RECOVERED FROM BACK DB order=%s", order_id)
        return order, "all_chat"

    # All Chat has no row. The exact TEXT id is the immutable order identity.
    logging.warning("AI ORDER RECOVERED FROM BACK DB order=%s; All Chat has no row", order_id)
    return back_order, "back"


# ============================================================
# 21. MARK ORDER PAID — CALL FROM VERIFIED FLUTTERWAVE WEBHOOK
# ============================================================
def group_clip_mark_ai_order_paid(order_id,verified_reference=None):
    order, source = group_clip_fetch_order_with_back_fallback(order_id)
    if not order:
        raise LookupError(f"AI order not found in All Chat or Back DB: {order_id}")

    paid = int(order.get("paid") or 0)
    if paid != 1:
        conn = get_back_db_conn() if source == "back" else get_all_chat_db_conn()
        cur = None
        try:
            cur = conn.cursor()
            cur.execute(
                "UPDATE bot_order SET paid=1,pay_ref=COALESCE(%s,pay_ref) WHERE id=%s AND paid=0",
                (verified_reference, str(order_id))
            )
            if cur.rowcount != 1:
                conn.rollback()
                raise RuntimeError(f"Could not mark AI order paid: {order_id}")
            conn.commit()
        except Exception:
            conn.rollback()
            logging.exception("AI ORDER PAID UPDATE FAILED source=%s order=%s", source, order_id)
            raise
        finally:
            if cur:
                cur.close()
            conn.close()

    # Delete stored customer payment messages. The helper reads All Chat first
    # and consults Back only when All Chat has no saved IDs. Task polling and
    # normal task processing remain All Chat DB-only.
    try:
        group_clip_delete_previous_order_message(
            order_id, int(order.get("user_id") or 0)
        )
    except Exception:
        logging.exception("PAID ORDER CUSTOMER MESSAGE DELETE FAILED order=%s", order_id)

    checker_chat_id = order.get("checker_chat_id")
    checker_message_id = order.get("checker_message_id")
    if checker_chat_id and checker_message_id:
        try:
            caption = (
                "<b>🎬 AI MOVIE ORDER</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                f"<b>Movie:</b> {group_clip_safe(order.get('selected_movie_title'))}\n"
                f"<b>Year:</b> {int(order.get('selected_movie_year') or 0)}\n"
                f"<b>User ID:</b> <code>{int(order.get('user_id') or 0)}</code>\n"
                f"<b>Order ID:</b> <code>{group_clip_safe(order_id)}</code>\n"
                "<b>Status:</b> ✅ PAID\n━━━━━━━━━━━━━━━━━━━━"
            )
            bot.edit_message_caption(
                chat_id=int(checker_chat_id), message_id=int(checker_message_id),
                caption=caption, parse_mode="HTML", reply_markup=None
            )
        except Exception:
            logging.exception("ORDER PAID BUT CHECKER MESSAGE EDIT FAILED order=%s", order_id)
    return True


# ============================================================
# 22. MAIN GROUP VIDEO RECEIVER — ORIGINAL FLOW PRESERVED
# ============================================================
@bot.message_handler(content_types=["video","document"],
                     func=lambda message: False)
def bot1_group_video_receiver(message):
    try:
        video_info = group_clip_get_video(message)
        if not video_info or video_info["file_size"] <= 0:
            return
        if video_info["file_size"] > CLIP_MAX_SIZE:
            group_clip_oversize_video(message)
            return
        if group_clip_is_adult_caption(message.caption or ""):
            try: group_clip_send_report(message,video_info)
            except Exception: logging.exception("ADULT REPORT FAILED")
            group_clip_remove_and_restrict(message)
            return
        try:
            ack_message = group_clip_send_acknowledgement(message)
        except Exception:
            logging.exception("CANNOT SEND ACKNOWLEDGEMENT")
            group_clip_private_message_failed(message)
            return
        try:
            task_id = group_clip_create_task(message,video_info,ack_message)
            if not task_id:
                logging.warning("DUPLICATE GROUP VIDEO MESSAGE %s",message.message_id)
                return
            logging.info("GROUP VIDEO ACCEPTED TASK=%s",task_id)
        except Exception:
            logging.exception("GROUP VIDEO TASK SAVE FAILED")
            try:
                bot.edit_message_caption(chat_id=message.from_user.id,message_id=ack_message.message_id,
                    caption="<b>Yi hakuri, an samu matsala wajen ajiye bidiyonka.\nDon Allah ka sake gwadawa anjima.</b>",
                    parse_mode="HTML")
            except Exception: logging.exception("TASK FAILURE NOTICE FAILED")
            return
        try:
            if group_clip_pending_count(message.from_user.id) >= 10:
                try:
                    if ack_message:
                        bot.delete_message(message.from_user.id,ack_message.message_id)
                except Exception:
                    pass
                group_clip_send_pending_block(message,task_id)
                group_clip_send_random_group_reply(message)
                group_clip_restrict_user_2_hours(message)
                return
        except Exception:
            logging.exception("PENDING ORDER LIMIT CHECK FAILED")
        try: group_clip_send_random_group_reply(message)
        except Exception: logging.exception("RANDOM GROUP REPLY FAILED")
        group_clip_restrict_user_2_hours(message)
    except Exception:
        logging.exception("UNHANDLED MAIN VIDEO HANDLER ERROR")
        raise


# ============================================================
# 23. START WORKER ONCE AFTER BOT INITIALIZATION
# ============================================================
group_clip_start_result_worker()

# ============================================================
# END AIfims.py
# ============================================================




# ============================================================
# Buttons block
# 20. CHANGE MOVIE — MULTI-OPERATOR INDEPENDENT SESSIONS
# ============================================================

_CHANGE_MOVIE_SESSIONS = {}       # operator_id -> session
_CHANGE_MOVIE_ORDER_LOCKS = {}    # order_id -> operator_id
_CHANGE_MOVIE_LOCK = threading.RLock()


def group_clip_change_movie_file_id(message):
    if getattr(message, "video", None):
        return message.video.file_id
    if getattr(message, "document", None):
        return message.document.file_id
    return None


# ============================================================
# GET ORIGINAL FILE NAME
# ============================================================

def group_clip_change_movie_file_name(message):

    if getattr(message, "document", None):
        return (
            getattr(message.document, "file_name", None)
            or "unknown_file"
        ).strip()

    if getattr(message, "video", None):
        return (
            getattr(message.video, "file_name", None)
            or "unknown_video"
        ).strip()

    return "unknown_file"


def group_clip_change_movie_keyboard(order_id, include_done=False):
    keyboard = types.InlineKeyboardMarkup()

    if include_done:
        keyboard.add(types.InlineKeyboardButton(
            "✅ Done",
            callback_data=f"changer_done:{order_id}"
        ))

    keyboard.add(types.InlineKeyboardButton(
        "❌ Cancel",
        callback_data=f"changer_cancel:{order_id}"
    ))

    return keyboard


# ------------------------------------------------------------
# 1. CHANGE MOVIE BUTTON CALLBACK
# ------------------------------------------------------------

@bot.callback_query_handler(
    func=lambda call: bool(
        call.data and call.data.startswith("changer:")
    )
)
def group_clip_change_movie_callback(call):
    try:
        if not call.message or int(call.message.chat.id) != int(MOVIE_CHECKER):
            bot.answer_callback_query(
                call.id,
                "Wannan button din na MOVIE_CHECKER ne kawai.",
                show_alert=True
            )
            return

        if not call.from_user:
            bot.answer_callback_query(call.id, "Ba a gane mai aikin ba.", show_alert=True)
            return

        order_id = call.data.split(":", 1)[1].strip()
        operator_id = int(call.from_user.id)

        if not order_id:
            bot.answer_callback_query(call.id, "Order ID bai dace ba.", show_alert=True)
            return

        order_data, order_source = group_clip_fetch_order_with_back_fallback(
            order_id, required_fields=("user_id", "amount", "paid", "group_key",
                                       "selected_movie_title", "task_id",
                                       "checker_chat_id", "checker_message_id")
        )
        order = None
        if order_data:
            order = (order_data.get("paid"), order_data.get("checker_chat_id"),
                     order_data.get("checker_message_id"))

        if not order:
            bot.answer_callback_query(call.id, "Ba a samu order din ba.", show_alert=True)
            return

        paid, checker_chat_id, checker_message_id = order

        if int(paid or 0) == 1:
            bot.answer_callback_query(
                call.id,
                "An riga an biya order din. Ba za a iya canza fim ba.",
                show_alert=True
            )
            return

        if int(checker_chat_id or 0) != int(MOVIE_CHECKER):
            bot.answer_callback_query(
                call.id,
                "Wannan order ba na MOVIE_CHECKER ba ne.",
                show_alert=True
            )
            return

        with _CHANGE_MOVIE_LOCK:
            if operator_id in _CHANGE_MOVIE_SESSIONS:
                bot.answer_callback_query(
                    call.id,
                    "Kana da wani aikin Change Movie da kake yi. Ka gama ko ka yi Cancel tukuna.",
                    show_alert=True
                )
                return

            current_operator = _CHANGE_MOVIE_ORDER_LOCKS.get(order_id)
            if current_operator is not None:
                bot.answer_callback_query(
                    call.id,
                    "Wani ya riga ya fara aikin wannan order. Ka jira ya gama.",
                    show_alert=True
                )
                return

            _CHANGE_MOVIE_ORDER_LOCKS[order_id] = operator_id
            _CHANGE_MOVIE_SESSIONS[operator_id] = {
                "order_id": order_id,
                "file_id": None,
                "file_name": None,
                "file_type": None,
                "files": [],
                "stage": "awaiting_title",
                "upload_message_id": None,
                "checker_message_id": checker_message_id,
                "db_source": order_source,
            }

        group_clip_debug("CHANGE_MOVIE_SESSION_CREATED", details={
            "operator_id": operator_id, "order_id": order_id,
            "session_keys": list(_CHANGE_MOVIE_SESSIONS.get(operator_id, {}).keys())
        })
        bot.answer_callback_query(call.id, "An bude maka session.")
        bot.send_message(
            MOVIE_CHECKER,
            "🎬 <b>CHANGE MOVIE SESSION</b>\n\n"
            "Da farko ka turo sunan fim tare da shekararsa.\n"
            "Idan an samu fim guda tabbatacce, za a sauya group_key.\n"
            "Idan an samu rudani ko ba a samu ba, sai ka turo File/Video da yawa, sannan Done.\n\n"
            "Idan ka yi kuskure, danna <b>Cancel</b>.\n\n"
            f"🆔 Order: <code>{group_clip_safe(order_id)}</code>\n"
            f"👤 Mai aiki: {group_clip_safe(group_clip_user_name(call.from_user))}",
            parse_mode="HTML",
            reply_markup=group_clip_change_movie_keyboard(order_id)
        )
        logging.info(
            "CHANGE MOVIE STARTED order=%s operator=%s",
            order_id, operator_id
        )

    except Exception:
        logging.exception("CHANGE MOVIE CALLBACK FAILED")
        try:
            bot.answer_callback_query(
                call.id, "An samu matsala wajen bude session.", show_alert=True
            )
        except Exception:
            pass


# ------------------------------------------------------------
# CHANGE MOVIE TITLE LOOKUP — REUSE MOVIES_NAME / ITEMS MATCHER
# ------------------------------------------------------------
@bot.message_handler(
    content_types=["text"],
    func=lambda message: bool(message and message.chat
        and int(message.chat.id) == int(MOVIE_CHECKER)
        and message.from_user and not message.from_user.is_bot
        and int(message.from_user.id) in _CHANGE_MOVIE_SESSIONS)
)
def group_clip_change_movie_receive_title(message):
    operator_id = int(message.from_user.id)
    value = (message.text or "").strip()
    with _CHANGE_MOVIE_LOCK:
        session = _CHANGE_MOVIE_SESSIONS.get(operator_id)
        if not session or session.get("stage") != "awaiting_title":
            return
        order_id = str(session.get("order_id"))
    try:
        selected, reason = group_clip_ai_review_find_items_by_title(value)
    except Exception:
        logging.exception("CHANGE MOVIE TITLE LOOKUP FAILED order=%s", order_id)
        bot.reply_to(message, "An samu matsala wajen binciken sunan. Ka sake gwadawa ko ka turo file.")
        return
    if reason == "matched":
        with _CHANGE_MOVIE_LOCK:
            active_session = _CHANGE_MOVIE_SESSIONS.get(operator_id) or {}
        order_db_source = active_session.get("db_source") or "all_chat"
        conn = get_back_db_conn() if order_db_source == "back" else get_all_chat_db_conn()
        cur = None
        try:
            cur = conn.cursor()
            cur.execute("SELECT paid,amount FROM bot_order WHERE id=%s FOR UPDATE", (order_id,))
            order = cur.fetchone()
            if not order or int(order[0] or 0) == 1:
                raise ValueError("Order ba ya nan ko an riga an biya shi.")
            cur.execute("DELETE FROM bot_order_items WHERE order_id=%s", (order_id,))
            cur.execute("ALTER TABLE bot_order_items ADD COLUMN IF NOT EXISTS group_key TEXT")
            cur.execute("ALTER TABLE bot_order_items ADD COLUMN IF NOT EXISTS file_name TEXT")
            for item in selected["items"]:
                cur.execute("""INSERT INTO bot_order_items(order_id,item_id,file_id,price,file_name,group_key)
                    VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(order_id,item_id) DO NOTHING""",
                    (order_id,int(item["id"]),item["file_id"],int(item.get("price") or order[1] or 0),
                     item.get("file_name"),selected["group_key"]))
            cur.execute("""UPDATE bot_order SET group_key=%s,item_id=%s,selected_movie_title=%s
                WHERE id=%s""", (selected["group_key"],int(selected["items"][0]["id"]),
                                   str(selected["items"][0].get("title") or value),order_id))
            conn.commit()
        except Exception:
            conn.rollback(); logging.exception("CHANGE MOVIE DIRECT GROUP UPDATE FAILED")
            bot.reply_to(message, "Ba a iya sabunta order ba. Ba a canza tsohon order ba.")
            return
        finally:
            if cur: cur.close()
            conn.close()
        with _CHANGE_MOVIE_LOCK:
            _CHANGE_MOVIE_SESSIONS.pop(operator_id, None)
            _CHANGE_MOVIE_ORDER_LOCKS.pop(order_id, None)
        bot.reply_to(message, "✅ An samo fim ɗin a database kuma an sauya group_key na order. Farashin order bai canza ba.")
        return
    with _CHANGE_MOVIE_LOCK:
        session = _CHANGE_MOVIE_SESSIONS.get(operator_id)
        if session:
            session["stage"] = "collecting_files"
            session["requested_title"] = value
    if reason == "ambiguous":
        prompt = "⚠️ An samu zaɓuɓɓuka fiye da ɗaya. Ba zan yi hasashe ba. Ka turo file/video ɗin da ya dace, sannan Done."
    else:
        prompt = "Ba a samu tabbataccen fim ɗin a items ba. Ka turo file/video ɗin, za ka iya turo da yawa, sannan Done."
    bot.reply_to(message, prompt)


# ------------------------------------------------------------
# 2. RECEIVE FILE / VIDEO — OPERATOR SESSION ONLY
# ------------------------------------------------------------

def group_clip_change_movie_accept_upload(message):
    """Strictly accept uploads from MOVIE_CHECKER only; log all decisions."""
    try:
        if not message or not message.chat or int(message.chat.id) != int(MOVIE_CHECKER):
            return False
        if not message.from_user or getattr(message.from_user, "is_bot", False):
            group_clip_debug("UPLOAD_REJECTED_NO_HUMAN_OPERATOR", details={"chat_id": message.chat.id})
            return False
        operator_id = int(message.from_user.id)
        with _CHANGE_MOVIE_LOCK:
            has_change = operator_id in _CHANGE_MOVIE_SESSIONS
            has_ai_review = operator_id in _AI_REVIEW_SESSIONS
            session = dict(_CHANGE_MOVIE_SESSIONS.get(operator_id) or {})
        accepted = bool(has_change and not has_ai_review)
        group_clip_debug(
            "UPLOAD_FILTER_ACCEPTED" if accepted else "UPLOAD_FILTER_REJECTED",
            details={"chat_id": message.chat.id, "message_id": message.message_id,
                     "operator_id": operator_id, "content_type": getattr(message, "content_type", None),
                     "has_change_session": has_change, "has_ai_review_session": has_ai_review,
                     "order_id": session.get("order_id"), "session_has_file": bool(session.get("file_id"))}
        )
        return accepted
    except Exception:
        logging.exception("MOVIE CHECKER UPLOAD FILTER FAILED")
        return False


@bot.message_handler(
    content_types=["video", "document"],
    func=group_clip_change_movie_accept_upload
)
def group_clip_change_movie_receive_file(message):
    operator_id = int(message.from_user.id)
    try:
        group_clip_debug("CHANGE_MOVIE_UPLOAD_HANDLER_ENTERED", details={
            "chat_id": message.chat.id, "message_id": message.message_id,
            "operator_id": operator_id, "content_type": getattr(message, "content_type", None),
            "has_video": bool(getattr(message, "video", None)),
            "has_document": bool(getattr(message, "document", None))
        })
        with _CHANGE_MOVIE_LOCK:
            session = _CHANGE_MOVIE_SESSIONS.get(operator_id)
            if not session:
                group_clip_debug("CHANGE_MOVIE_UPLOAD_NO_SESSION", details={"operator_id": operator_id})
                return
            file_id = group_clip_change_movie_file_id(message)
            if not file_id:
                group_clip_debug("CHANGE_MOVIE_UPLOAD_NO_FILE_ID", details={"message_id": message.message_id})
                return
            file_name = group_clip_change_movie_file_name(message)
            file_type = "video" if message.video else "document"
            session.setdefault("files", []).append({
                "file_id": str(file_id), "file_name": str(file_name),
                "file_type": file_type, "upload_message_id": int(message.message_id)
            })
            session["file_id"] = file_id
            session["file_name"] = file_name
            session["file_type"] = file_type
            session["upload_message_id"] = int(message.message_id)
            order_id = session["order_id"]
            file_count = len(session["files"])
        group_clip_debug("CHANGE_MOVIE_FILE_STORED_IN_SESSION", details={
            "operator_id": operator_id, "order_id": order_id, "file_name": file_name,
            "file_type": session.get("file_type"), "file_id_length": len(str(file_id)),
            "upload_message_id": message.message_id
        })
        sent = bot.send_message(
            MOVIE_CHECKER,
            f"📥 <b>An karɓi file na {file_count}.</b>\n\n"
            f"📄 <b>File name:</b> <code>{group_clip_safe(file_name)}</code>\n\n"
            "Za ka iya ci gaba da turo sauran files. Danna <b>Done</b> idan ka gama.\n"
            "Idan ka yi kuskure, danna Cancel.",
            parse_mode="HTML",
            reply_markup=group_clip_change_movie_keyboard(order_id, include_done=True)
        )
        group_clip_debug("CHANGE_MOVIE_UPLOAD_ACK_SENT", details={
            "order_id": order_id, "checker_chat_id": sent.chat.id,
            "ack_message_id": sent.message_id
        })
    except Exception:
        logging.exception("CHANGE MOVIE FILE RECEIVE FAILED")
        group_clip_debug("CHANGE_MOVIE_FILE_RECEIVE_EXCEPTION", details={
            "operator_id": operator_id, "message_id": getattr(message, "message_id", None)
        }, error=traceback.format_exc())
        try:
            bot.send_message(MOVIE_CHECKER, "❌ An samu kuskure wajen karɓar file. An aika debug zuwa admin.")
        except Exception:
            logging.exception("CHANGE MOVIE RECEIVE ERROR NOTICE FAILED")



# ------------------------------------------------------------
# 3. DONE — SAVE NEW FILE_ID AND FILE_NAME TO bot_order_items
# ------------------------------------------------------------

@bot.callback_query_handler(
    func=lambda call: bool(
        call.data and call.data.startswith("changer_done:")
    )
)
def group_clip_change_movie_done_callback(call):
    """Replace the order's complete file set with all checker uploads."""
    try:
        if not call.message or int(call.message.chat.id) != int(MOVIE_CHECKER):
            bot.answer_callback_query(call.id, "A MOVIE_CHECKER kawai.", show_alert=True)
            return
        if not call.from_user:
            bot.answer_callback_query(call.id, "Ba a gane mai aikin ba.", show_alert=True)
            return

        order_id = call.data.split(":", 1)[1].strip()
        operator_id = int(call.from_user.id)
        with _CHANGE_MOVIE_LOCK:
            session = _CHANGE_MOVIE_SESSIONS.get(operator_id)
            if (not session or session.get("order_id") != order_id
                    or _CHANGE_MOVIE_ORDER_LOCKS.get(order_id) != operator_id):
                bot.answer_callback_query(call.id, "Wannan session ba naka ba ne.", show_alert=True)
                return
            files = list(session.get("files") or [])
            if not files and session.get("file_id"):
                files = [{"file_id": session["file_id"],
                          "file_name": session.get("file_name") or "unknown_file"}]
        if not files:
            bot.answer_callback_query(call.id, "Ka turo file daya ko fiye kafin Done.", show_alert=True)
            return

        group_key = "MC-CHANGE-" + uuid.uuid4().hex.upper()
        order_db_source = session.get("db_source") or "all_chat"
        conn = get_back_db_conn() if order_db_source == "back" else get_all_chat_db_conn()
        cur = None
        try:
            cur = conn.cursor()
            cur.execute("ALTER TABLE bot_order_items ADD COLUMN IF NOT EXISTS file_name TEXT")
            cur.execute("ALTER TABLE bot_order_items ADD COLUMN IF NOT EXISTS group_key TEXT")
            cur.execute("ALTER TABLE bot_order_items ALTER COLUMN item_id DROP NOT NULL")
            cur.execute("SELECT paid,checker_chat_id,amount FROM bot_order WHERE id=%s FOR UPDATE", (order_id,))
            order = cur.fetchone()
            if not order:
                raise ValueError("Ba a samu order din ba.")
            paid, checker_chat_id, amount = order
            if int(paid or 0) == 1:
                raise ValueError("An riga an biya order din; ba za a iya canza shi ba.")
            if int(checker_chat_id or 0) != int(MOVIE_CHECKER):
                raise ValueError("Order din ba na MOVIE_CHECKER ba ne.")

            # Keep the existing order/payment record and amount; replace only its files.
            cur.execute("DELETE FROM bot_order_items WHERE order_id=%s", (order_id,))
            for uploaded in files:
                cur.execute("""INSERT INTO bot_order_items
                    (order_id,item_id,file_id,price,file_name,group_key)
                    VALUES (%s,NULL,%s,%s,%s,%s)""",
                    (order_id, str(uploaded.get("file_id")), int(amount or 0),
                     str(uploaded.get("file_name") or "unknown_file"), group_key))
            cur.execute("UPDATE bot_order SET group_key=%s WHERE id=%s", (group_key, order_id))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            if cur: cur.close()
            conn.close()

        with _CHANGE_MOVIE_LOCK:
            _CHANGE_MOVIE_SESSIONS.pop(operator_id, None)
            _CHANGE_MOVIE_ORDER_LOCKS.pop(order_id, None)
        bot.answer_callback_query(call.id, "An sabunta files din order cikin nasara.")
        bot.send_message(
            MOVIE_CHECKER,
            "✅ <b>CHANGE MOVIE COMPLETED</b>\n"
            f"An adana files {len(files)} a <code>bot_order_items</code>.\n"
            f"Group key: <code>{group_clip_safe(group_key)}</code>\n"
            "Farashin order bai canza ba.",
            parse_mode="HTML"
        )
        logging.info("CHANGE MOVIE COMPLETED order=%s operator=%s files=%s group=%s",
                     order_id, operator_id, len(files), group_key)
    except Exception as exc:
        logging.exception("CHANGE MOVIE DONE FAILED")
        try:
            bot.answer_callback_query(call.id, "An samu matsala. Ba a tabbatar da canjin ba.", show_alert=True)
            bot.send_message(MOVIE_CHECKER, f"❌ Ba a kammala canjin ba: {group_clip_safe(exc)}")
        except Exception:
            pass


# ------------------------------------------------------------
# 4. CANCEL — RELEASE ONLY THIS OPERATOR'S SESSION
# ------------------------------------------------------------

@bot.callback_query_handler(
    func=lambda call: bool(
        call.data and call.data.startswith("changer_cancel:")
    )
)
def group_clip_change_movie_cancel_callback(call):
    try:
        if not call.message or int(call.message.chat.id) != int(MOVIE_CHECKER):
            bot.answer_callback_query(call.id, "A MOVIE_CHECKER kawai.", show_alert=True)
            return

        if not call.from_user:
            bot.answer_callback_query(call.id, "Ba a gane mai aikin ba.", show_alert=True)
            return

        order_id = call.data.split(":", 1)[1].strip()
        operator_id = int(call.from_user.id)

        with _CHANGE_MOVIE_LOCK:
            session = _CHANGE_MOVIE_SESSIONS.get(operator_id)
            if (
                not session
                or session.get("order_id") != order_id
                or _CHANGE_MOVIE_ORDER_LOCKS.get(order_id) != operator_id
            ):
                bot.answer_callback_query(
                    call.id,
                    "Wannan session ba naka ba ne.",
                    show_alert=True
                )
                return

            _CHANGE_MOVIE_SESSIONS.pop(operator_id, None)
            _CHANGE_MOVIE_ORDER_LOCKS.pop(order_id, None)

        bot.answer_callback_query(call.id, "An soke aikinka.")
        bot.send_message(
            MOVIE_CHECKER,
            "❌ An soke wannan Change Movie session.\n"
            "Yanzu za ka iya sake danna Change Movie daga farko."
        )
        logging.info(
            "CHANGE MOVIE CANCELLED order=%s operator=%s",
            order_id, operator_id
        )

    except Exception:
        logging.exception("CHANGE MOVIE CANCEL FAILED")
        try:
            bot.answer_callback_query(call.id, "An samu matsala.", show_alert=True)
        except Exception:
            pass


#End button block



# =============================================================
# AI PAYMENT WEBHOOK HANDLER
# FLUTTERWAVE → PAYMENT → NOTIFICATION → DELIVERY → DELETE/EDIT
# =============================================================

def handle_ai_order_payment(
    order_id,
    raw_reference,
    paid_amount,
    currency,
    payload
):

    try:

        # =====================================================
        # 1. VALIDATE PAYMENT INFORMATION
        # =====================================================

        if str(currency).upper() != "NGN":
            return False

        if int(float(paid_amount or 0)) <= 0:
            return False

        if not raw_reference or not str(raw_reference).startswith(
            str(order_id) + "_"
        ):
            return False

        # =====================================================
        # 2. LOOK FOR THE ORDER IN ALL CHAT FIRST
        # Back DB is opened only if the order/critical fields are missing.
        # =====================================================

        order, order_db_source = group_clip_fetch_order_with_back_fallback(
            order_id, required_fields=("user_id", "amount", "paid", "group_key",
                                       "selected_movie_title", "task_id",
                                       "checker_chat_id", "checker_message_id")
        )
        if not order:
            logging.error("AI PAYMENT ORDER NOT FOUND IN ALL CHAT OR BACK DB order=%s", order_id)
            return False

        checker_chat_id = order.get("checker_chat_id")
        checker_message_id = order.get("checker_message_id")
        order_message_chat_id = None
        order_message_id = None

        user_id = order.get("user_id")

        expected_amount = int(
            order.get("amount") or 0
        )

        already_paid = int(
            order.get("paid") or 0
        )

        group_key = order.get("group_key")

        movie_title = (
            order.get("selected_movie_title")
            or "AI MOVIE ORDER"
        )

        movie_year = order.get("selected_movie_year")

        task_id = order.get("task_id")

        checker_chat_id = order.get("checker_chat_id")
        checker_message_id = order.get("checker_message_id")

        # -------------------------------------------------
        # FIND CUSTOMER PAYMENT MESSAGE IDs
        # -------------------------------------------------

        if task_id:
            task_row, task_source = group_clip_fetch_task_with_back_fallback(
                task_id, required_payload_keys=["order_message_id", "order_message_chat_id"]
            )
            if task_row:
                task_payload = group_clip_json_dict(task_row.get("payload"))
                order_message_chat_id = task_payload.get("order_message_chat_id")
                order_message_id = task_payload.get("order_message_id")
                if task_source == "back":
                    logging.warning("PAYMENT MESSAGE IDS READ FROM BACK DB task=%s", task_id)

        # -------------------------------------------------
        # CHECK PAYMENT AMOUNT
        # -------------------------------------------------

        if int(float(paid_amount)) < expected_amount:
            return False

        # -------------------------------------------------
        # CHECK ALREADY PAID
        # -------------------------------------------------

        if already_paid == 1:
            return True

        # -------------------------------------------------
        # MARK PAID IN THE DATABASE WHERE THE ORDER WAS FOUND.
        # Normal case: All Chat. Exceptional recovery: Back only.
        # -------------------------------------------------

        paid_conn = get_back_db_conn() if order_db_source == "back" else get_all_chat_db_conn()
        paid_cur = None
        try:
            paid_cur = paid_conn.cursor()
            paid_cur.execute(
                "UPDATE bot_order SET paid=1,pay_ref=%s WHERE id=%s AND paid=0",
                (str(raw_reference), str(order_id))
            )
            if paid_cur.rowcount != 1:
                paid_conn.rollback()
                return False
            paid_conn.commit()
        except Exception:
            paid_conn.rollback()
            logging.exception(
                "AI HANDLER PAYMENT UPDATE FAILED source=%s order=%s",
                order_db_source, order_id
            )
            raise
        finally:
            if paid_cur:
                paid_cur.close()
            paid_conn.close()

        logging.info(
            "AI ORDER MARKED PAID order=%s database=%s",
            order_id, order_db_source
        )

        # =====================================================
        # 3. GET FULL USER NAME DIRECTLY FROM TELEGRAM
        # =====================================================

        try:

            telegram_user = bot.get_chat(
                int(user_id)
            )

            first_name = str(
                getattr(telegram_user, "first_name", "") or ""
            ).strip()

            last_name = str(
                getattr(telegram_user, "last_name", "") or ""
            ).strip()

            username = str(
                getattr(telegram_user, "username", "") or ""
            ).strip()

            full_name = " ".join(
                part for part in (first_name, last_name) if part
            ).strip()

            if not full_name:
                full_name = "Malam"

        except Exception:

            logging.exception(
                "AI TELEGRAM USER INFORMATION FAILED user=%s",
                user_id
            )

            full_name = "Malam"
            username = ""

        # =====================================================
        # 4. FETCH DELIVERY ITEMS
        # =====================================================

        if not group_key:
            return False

        delivery_items = ai_order_fetch_delivery_items(
            order_id=order_id,
            group_key=group_key
        )

        # New Movie Checker uploads are stored against this exact task/order.
        # Use them only when the normal items lookup returned no files.
        if not delivery_items:
            delivery_items = ai_order_fetch_manual_review_delivery_items(
                order_id=order_id
            )

        if not delivery_items:
            return False

        # =====================================================
        # 5. SORT DELIVERY ITEMS
        # =====================================================

        delivery_items = ai_order_sort_delivery_items(
            delivery_items
        )

        total_items = len(delivery_items)

        # =====================================================
        # 6. GET ORIGINAL ADMIN MOVIE TITLE FOR NOTIFICATION
        # USE THE TITLE ATTACHED TO THE ACTUAL FILE RECORDS
        # SAME GROUP KEY = ONE MOVIE WITH ITEM COUNT
        # =====================================================

        original_admin_title = (
            delivery_items[0].get("title")
            or movie_title
            or "AI MOVIE ORDER"
        )

        original_admin_title = smart_clean_spaces(
            str(original_admin_title)
        )

        if total_items > 1:

            notification_movie_title = (
                f"{original_admin_title} ({total_items})"
            )

        else:

            notification_movie_title = original_admin_title

        # =====================================================
        # 7. PAYMENT NOTIFICATION
        # MUST BE SENT BEFORE MOVIE DELIVERY
        # =====================================================

        notification_sent = ai_order_send_payment_notification(
            user_id=user_id,
            order_id=order_id,
            movie_title=notification_movie_title,
            amount=paid_amount
        )

        logging.info(
            "AI PAYMENT NOTIFICATION RESULT order=%s sent=%s",
            order_id,
            notification_sent
        )

        # =====================================================
        # 8. SEND CONGRATULATORY MESSAGE BEFORE MOVIE
        # =====================================================

        greeting_message = (
            "🎉🎊ALHAMDULILAH 🎈😍\n\n"
            f"Sannu da kokari {full_name} 🥰\n\n"
            "An karbi biyan ka 🥰\n"
            "Kuma ga fim din da ka turo Short video dinsa Complete 😍\n"
            "👇👇👇👇👇👇👇👇👇"
        )

        try:

            bot.send_message(
                chat_id=user_id,
                text=greeting_message
            )

        except Exception:

            logging.exception(
                "AI CUSTOMER GREETING FAILED order=%s",
                order_id
            )

        # =====================================================
        # 9. SEND FILES TO USER
        # RETRY ONCE IF DELIVERY FAILS
        # =====================================================

        delivered_count = 0
        failed_count = 0

        for index, item in enumerate(
            delivery_items,
            start=1
        ):

            file_id = item.get("file_id")

            if not file_id:

                failed_count += 1

                logging.error(
                    "AI DELIVERY FILE ID EMPTY order=%s item=%s",
                    order_id,
                    item.get("item_id")
                )

                continue

            if total_items > 1:
                caption = ai_order_multi_file_caption(
                    item=item, item_index=index - 1,
                    total_items=total_items, order_title=movie_title
                )
            else:
                caption = ai_order_build_caption(
                    item=item,
                    item_index=index,
                    total_items=total_items,
                    order_title=movie_title
                )

            file_name = str(
                item.get("file_name") or ""
            ).lower()

            video_extensions = (
                ".mp4",
                ".mkv",
                ".mov",
                ".avi",
                ".webm",
                ".m4v"
            )

            # -------------------------------------------------
            # FIRST ATTEMPT
            # -------------------------------------------------

            try:

                if file_name.endswith(video_extensions):

                    bot.send_video(
                        chat_id=user_id,
                        video=file_id,
                        caption=caption,
                        parse_mode="HTML",
                        supports_streaming=True
                    )

                else:

                    bot.send_document(
                        chat_id=user_id,
                        document=file_id,
                        caption=caption,
                        parse_mode="HTML"
                    )

                delivered_count += 1
                continue

            except Exception:

                logging.exception(
                    "AI DELIVERY FIRST ATTEMPT FAILED "
                    "order=%s item=%s",
                    order_id,
                    item.get("item_id")
                )

            # -------------------------------------------------
            # SECOND ATTEMPT — RETRY ONCE
            # -------------------------------------------------

            try:

                if file_name.endswith(video_extensions):

                    bot.send_video(
                        chat_id=user_id,
                        video=file_id,
                        caption=caption,
                        parse_mode="HTML",
                        supports_streaming=True
                    )

                else:

                    bot.send_document(
                        chat_id=user_id,
                        document=file_id,
                        caption=caption,
                        parse_mode="HTML"
                    )

                delivered_count += 1

            except Exception:

                failed_count += 1

                logging.exception(
                    "AI DELIVERY RETRY FAILED "
                    "order=%s item=%s",
                    order_id,
                    item.get("item_id")
                )

        # =====================================================
        # 10. DELIVERY FAILURE — INFORM USER AND ADMIN
        # =====================================================

        if failed_count > 0:

            admin_username = str(
                globals().get("ADMIN_USERNAME", "CEOalgaitabot")
            ).strip().lstrip("@")

            admin_help_url = (
                f"https://t.me/{admin_username}"
            )

            help_markup = telebot.types.InlineKeyboardMarkup()

            help_markup.add(
                telebot.types.InlineKeyboardButton(
                    text="ADMIN HELP",
                    url=admin_help_url,
                    style="primary"
                )
            )

            delivery_error_message = (
                "❌AN SAMU MATSALA WAJEN AIKO FIM DINKA, "
                "TANGARDAR NA'URA🥹\n"
                "Dan Allah tuntubi Admin\n"
                "👇👇"
            )

            try:

                bot.send_message(
                    chat_id=user_id,
                    text=delivery_error_message,
                    reply_markup=help_markup
                )

            except Exception:

                logging.exception(
                    "AI DELIVERY ERROR MESSAGE FAILED user=%s",
                    user_id
                )

            # -------------------------------------------------
            # SEND USER ID ONLY TO ADMIN
            # -------------------------------------------------

            admin_targets = globals().get("ADMINS") or []

            if not admin_targets:

                single_admin = globals().get("ADMIN_ID")

                if single_admin:
                    admin_targets = [single_admin]

            for admin_id in admin_targets:

                try:

                    bot.send_message(
                        chat_id=admin_id,
                        text=(
                            "❌ AI MOVIE DELIVERY FAILED\n\n"
                            f"User ID: {user_id}\n"
                            "Customer's movie delivery failed after retry."
                        )
                    )

                except Exception:

                    logging.exception(
                        "AI DELIVERY ADMIN ALERT FAILED admin=%s",
                        admin_id
                    )

        # =====================================================
        # 11. SEND THANK YOU MESSAGE AFTER MOVIE DELIVERY
        # =====================================================

        if delivered_count > 0:

            thank_you_message = (
                "Mun gode da amfani da AlgaitaBot🙏\n"
                "Fatan zaka ji dadin kallo, idan kana da korafi "
                "Tuntubi Admin🤗💚"
            )

            try:

                bot.send_message(
                    chat_id=user_id,
                    text=thank_you_message
                )

            except Exception:

                logging.exception(
                    "AI THANK YOU MESSAGE FAILED order=%s",
                    order_id
                )

        # =====================================================
        # 12. DELETE CUSTOMER PAY NOW MESSAGE
        # AFTER ALL MOVIES ARE DELIVERED
        # =====================================================

        if delivered_count == total_items and total_items > 0:

            try:
                group_clip_delete_previous_order_message(order_id, int(user_id))
            except Exception:
                logging.exception(
                    "AI CUSTOMER PAYMENT MESSAGE DELETE FAILED order=%s",
                    order_id
                )

            # =================================================
            # 13. EDIT MOVIE CHECKER MESSAGE TO PAID
            # REMOVE CHANGE MOVIE BUTTON
            # =================================================

            if checker_chat_id and checker_message_id:

                try:

                    paid_caption = (
                        "AI MOVIE ORDER — PAID\n\n"
                        f"User ID: {user_id}\n"
                        f"Movie: {movie_title}\n"
                        f"Year: {movie_year or 'N/A'}\n"
                        f"Order ID: {order_id}\n\n"
                        "STATUS: PAID"
                    )

                    bot.edit_message_caption(
                        chat_id=int(checker_chat_id),
                        message_id=int(checker_message_id),
                        caption=paid_caption,
                        reply_markup=None
                    )

                except Exception:

                    logging.exception(
                        "AI MOVIE CHECKER MESSAGE EDIT FAILED order=%s",
                        order_id
                    )

        # =====================================================
        # 14. FINAL DELIVERY REPORT
        # =====================================================

        if delivered_count == total_items:

            logging.info(
                "AI ORDER COMPLETED order=%s delivered=%s",
                order_id,
                delivered_count
            )

            return True

        logging.warning(
            "AI ORDER PARTIALLY DELIVERED order=%s delivered=%s failed=%s",
            order_id,
            delivered_count,
            failed_count
        )

        return False

    except Exception:

        logging.exception(
            "AI PAYMENT HANDLER FATAL ERROR order=%s",
            order_id
        )

        return False


# =============================================================
# AI PAYMENT HANDLER — END
# =============================================================


#Start Asister webhook block


# =============================================================
# AI GET FULL USER NAME DIRECTLY FROM TELEGRAM
# NOT FROM DATABASE
# =============================================================

def ai_order_get_telegram_user_info(user_id):

    try:

        telegram_user = bot.get_chat(
            int(user_id)
        )

        first_name = str(
            getattr(telegram_user, "first_name", "") or ""
        ).strip()

        last_name = str(
            getattr(telegram_user, "last_name", "") or ""
        ).strip()

        username = str(
            getattr(telegram_user, "username", "") or ""
        ).strip()

        full_name = " ".join(
            part for part in (first_name, last_name) if part
        ).strip()

        if not full_name:
            full_name = "Malam"

        return full_name, username

    except Exception:

        logging.exception(
            "AI TELEGRAM USER INFORMATION FAILED user=%s",
            user_id
        )

        return "Malam", ""


# =============================================================
# AI PAYMENT NOTIFICATION
# AI_NOTIFICATION IS DEFINED AT THE TOP OF YOUR MAIN FILE
# =============================================================

def ai_order_send_payment_notification(
    user_id,
    order_id,
    movie_title,
    amount
):

    notification_group = globals().get("AI_NOTIFICATION")

    if not notification_group:
        logging.error("AI_NOTIFICATION GROUP NOT CONFIGURED")
        return False

    try:

        notification_group = int(notification_group)

        full_name, username = ai_order_get_telegram_user_info(
            user_id
        )

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        message = f"""🤖 <b>AI ORDER PAYMENT SUCCESSFUL</b>

👤 <b>Name:</b> {group_clip_safe(full_name)}
🔗 <b>Username:</b> {group_clip_safe(username or "N/A")}
🆔 <b>User ID:</b> <code>{int(user_id)}</code>

🎬 <b>Items:</b> {group_clip_safe(movie_title)}

🗃 <b>Order ID:</b> <code>{group_clip_safe(order_id)}</code>

💰 <b>Amount:</b> ₦{int(float(amount))}
⏰ <b>Time:</b> {now}"""

        bot.send_message(
            notification_group,
            message,
            parse_mode="HTML"
        )

        return True

    except Exception:

        logging.exception(
            "AI PAYMENT NOTIFICATION FAILED order=%s",
            order_id
        )

        return False

#END


# =============================================================
# AI ORDER — FETCH FILE NAME AND DELIVERY FILES
# PRIORITY:
# 1. bot_order_items.file_name
# 2. items.file_name USING group_key
# =============================================================

def ai_order_fetch_delivery_items(order_id, group_key):
    """Read order-owned files first; catalogue lookup is metadata/fallback only."""
    # First read the order-owned delivery records from All Chat DB.
    order_conn = get_all_chat_db_conn()
    order_cur = None
    try:
        order_cur = order_conn.cursor(cursor_factory=RealDictCursor)
        order_cur.execute("ALTER TABLE bot_order_items ADD COLUMN IF NOT EXISTS file_name TEXT")
        order_cur.execute("ALTER TABLE bot_order_items ADD COLUMN IF NOT EXISTS group_key TEXT")
        order_conn.commit()
        order_cur.execute("""SELECT item_id,file_id,price,file_name,group_key
            FROM bot_order_items WHERE order_id=%s ORDER BY COALESCE(item_id,0),file_name""",(str(order_id),))
        purchased = order_cur.fetchall() or []
        order_cur.execute("SELECT id,user_id,task_id,selected_movie_title,group_key FROM bot_order WHERE id=%s",(str(order_id),))
        order_row = order_cur.fetchone() or {}
    finally:
        if order_cur:
            order_cur.close()
        order_conn.close()

    # Back DB is a recovery source only: consult it when All Chat has no order
    # row, no usable order_items, or is missing the key delivery metadata.
    needs_back_recovery = (
        not order_row
        or not any(x.get("file_id") for x in purchased)
        or not (order_row.get("group_key") or group_key)
        or not order_row.get("selected_movie_title")
        or str(order_row.get("group_key") or group_key or "").startswith("MC-")
    )
    if needs_back_recovery:
        back_conn = None
        back_cur = None
        try:
            back_conn = get_back_db_conn()
            back_cur = back_conn.cursor(cursor_factory=RealDictCursor)
            back_cur.execute("SELECT id,user_id,task_id,selected_movie_title,group_key FROM bot_order WHERE id=%s LIMIT 1", (str(order_id),))
            back_order_row = back_cur.fetchone() or {}
            back_cur.execute("""SELECT item_id,file_id,price,file_name,group_key
                FROM bot_order_items WHERE order_id=%s ORDER BY COALESCE(item_id,0),file_name""", (str(order_id),))
            back_purchased = back_cur.fetchall() or []

            expected_group = (order_row or {}).get("group_key") or group_key
            back_identity_ok = bool(back_order_row) and str(back_order_row.get("id") or "") == str(order_id)
            if order_row and back_order_row:
                for identity_field in ("user_id", "task_id", "group_key"):
                    av = order_row.get(identity_field)
                    bv = back_order_row.get(identity_field)
                    if av not in (None, "", 0) and bv not in (None, "", 0) and str(av) != str(bv):
                        back_identity_ok = False
                        logging.error("DELIVERY BACK ORDER REJECTED order=%s identity_field=%s", order_id, identity_field)
                        break
            if expected_group and back_order_row.get("group_key") not in (None, "", expected_group):
                back_identity_ok = False
                logging.error("DELIVERY BACK GROUP KEY MISMATCH order=%s expected=%s actual=%s",
                              order_id, expected_group, back_order_row.get("group_key"))

            if back_identity_ok:
                if not order_row:
                    order_row = back_order_row
                else:
                    for key, value in back_order_row.items():
                        if order_row.get(key) in (None, "") and value not in (None, ""):
                            order_row[key] = value
                # Merge only exact order-owned item rows. item_id is the
                # catalogue identity; NULL item_id uploads are deduped by file_id.
                merged_items = list(purchased)
                seen_items = {(str(x.get("item_id")), str(x.get("file_id"))) for x in merged_items}
                for item in back_purchased:
                    key = (str(item.get("item_id")), str(item.get("file_id")))
                    if item.get("file_id") and key not in seen_items:
                        merged_items.append(item)
                        seen_items.add(key)
                if len(merged_items) != len(purchased):
                    logging.warning("AI ORDER ITEMS SUPPLEMENTED FROM BACK DB order=%s added=%s",
                                    order_id, len(merged_items) - len(purchased))
                purchased = merged_items
            if back_identity_ok and (back_order_row or back_purchased):
                logging.warning("AI DELIVERY BACKUP IDENTITY VERIFIED order=%s", order_id)
        finally:
            if back_cur:
                back_cur.close()
            if back_conn:
                back_conn.close()

    saved_group_key = order_row.get("group_key")
    if group_key and saved_group_key and str(group_key) != str(saved_group_key):
        raise LookupError(
            f"Order group_key mismatch for exact order {order_id}: "
            f"requested={group_key!r}, stored={saved_group_key!r}"
        )
    group_key = saved_group_key or group_key

    # Prefer the catalogue group when it exists: every file under the group_key
    # belongs to this delivery. Keep order-owned file_id overrides when present.
    if group_key:
        movie_conn = get_conn()
        movie_cur = None
        try:
            movie_cur = movie_conn.cursor(cursor_factory=RealDictCursor)
            movie_cur.execute("SELECT id,title,file_id,group_key FROM items WHERE group_key=%s AND file_id IS NOT NULL ORDER BY id ASC", (str(group_key),))
            catalogue_rows = movie_cur.fetchall() or []
            if catalogue_rows:
                movie_cur.execute("SELECT EXISTS(SELECT 1 FROM information_schema.columns WHERE table_name='items' AND column_name='file_name') AS has_file_name")
                has_file_name_row = movie_cur.fetchone() or {}
                if bool(has_file_name_row.get("has_file_name")):
                    movie_cur.execute("SELECT id,file_name FROM items WHERE group_key=%s", (str(group_key),))
                    catalogue_names = {int(x['id']): x.get('file_name') for x in movie_cur.fetchall()}
                else:
                    catalogue_names = {}
                order_overrides = {int(x['item_id']): x for x in purchased if x.get('item_id') is not None}
                output = []
                for item in catalogue_rows:
                    item_id = int(item['id'])
                    override = order_overrides.get(item_id) or {}
                    output.append({
                        "item_id": item_id,
                        "file_id": override.get('file_id') or item.get('file_id'),
                        "title": item.get('title') or str(order_row.get('selected_movie_title') or ''),
                        "file_name": (override.get('file_name') or catalogue_names.get(item_id) or '').strip(),
                        "group_key": item.get('group_key')
                    })
                return [x for x in output if x.get('file_id')]
        finally:
            if movie_cur: movie_cur.close()
            movie_conn.close()

    # If the group_key is absent from items, deliver the files saved directly
    # against this order in bot_order_items.
    if not purchased and group_key:
        movie_conn = get_conn()
        movie_cur = None
        try:
            movie_cur = movie_conn.cursor(cursor_factory=RealDictCursor)
            movie_cur.execute("""SELECT id,title,file_id,group_key FROM items
                WHERE group_key=%s AND file_id IS NOT NULL ORDER BY id ASC""",(str(group_key),))
            rows = movie_cur.fetchall() or []
            movie_cur.execute("SELECT EXISTS(SELECT 1 FROM information_schema.columns WHERE table_name='items' AND column_name='file_name') AS has_file_name")
            has_file_name_row = movie_cur.fetchone() or {}
            if bool(has_file_name_row.get("has_file_name")):
                movie_cur.execute("SELECT id,file_name FROM items WHERE group_key=%s",(str(group_key),))
                names={int(x['id']):x.get('file_name') for x in movie_cur.fetchall()}
            else: names={}
            return [{"item_id":x['id'],"file_id":x['file_id'],"title":x.get('title') or '',
                     "file_name":names.get(int(x['id'])) or '',"group_key":x.get('group_key')} for x in rows]
        finally:
            if movie_cur: movie_cur.close()
            movie_conn.close()

    # For legacy rows, item_id joins to items; new manual rows have NULL item_id and
    # carry file_name/group_key directly in bot_order_items.
    ids=[int(x['item_id']) for x in purchased if x.get('item_id') is not None]
    meta={}
    if ids:
        movie_conn=get_conn(); movie_cur=None
        try:
            movie_cur=movie_conn.cursor(cursor_factory=RealDictCursor)
            movie_cur.execute("SELECT id,title,group_key FROM items WHERE id=ANY(%s)",(ids,))
            meta={int(x['id']):x for x in (movie_cur.fetchall() or [])}
            movie_cur.execute("SELECT EXISTS(SELECT 1 FROM information_schema.columns WHERE table_name='items' AND column_name='file_name') AS has_file_name")
            has_file_name_row = movie_cur.fetchone() or {}
            if bool(has_file_name_row.get("has_file_name")):
                movie_cur.execute("SELECT id,file_name FROM items WHERE id=ANY(%s)",(ids,))
                for x in movie_cur.fetchall():
                    if int(x['id']) in meta: meta[int(x['id'])]['file_name']=x.get('file_name')
        finally:
            if movie_cur: movie_cur.close()
            movie_conn.close()
    title=str(order_row.get('selected_movie_title') or '')
    result=[]
    for index,row in enumerate(purchased,1):
        if not row.get('file_id'): continue
        item_meta=meta.get(int(row['item_id'])) if row.get('item_id') is not None else None
        result.append({"item_id":row.get('item_id') or index,"file_id":row['file_id'],
            "title":(item_meta or {}).get('title') or title,
            "file_name":(row.get('file_name') or (item_meta or {}).get('file_name') or '').strip(),
            "group_key":row.get('group_key') or (item_meta or {}).get('group_key') or group_key})
    return result


def ai_order_fetch_manual_review_delivery_items(order_id):
    """
    Fallback only for files supplied through Movie Checker.
    The task payload is selected by the exact bot_order.id -> task_id relation.
    No title-wide or user-wide search is performed.
    """
    order_row, order_source = group_clip_fetch_order_with_back_fallback(order_id)
    if not order_row:
        return []

    task_id = order_row.get("task_id")
    if not task_id:
        return []

    # Task polling/status remains All Chat DB-only. Only if the manual-review
    # delivery file list itself is missing do we read its saved copy from Back.
    task_row, task_source = group_clip_fetch_task_with_back_fallback(
        task_id, required_payload_keys=["manual_review_files", "manual_review_source", "manual_review_title"]
    )
    task_payload = group_clip_json_dict(task_row.get("payload") if task_row else {})
    if task_source == "back":
        logging.warning("MANUAL REVIEW DELIVERY TASK RECOVERED FROM BACK DB order=%s task=%s", order_id, task_id)

    if not task_payload:
        return []

    row = {
        "selected_movie_title": order_row.get("selected_movie_title"),
        "task_id": task_id,
        "payload": task_payload
    }
    task_payload = group_clip_json_dict(row.get("payload"))
    if task_payload.get("manual_review_source") != "operator_files":
        return []

    saved_files = task_payload.get("manual_review_files")
    if not isinstance(saved_files, list) or not saved_files:
        return []

    title = str(
        row.get("selected_movie_title")
        or task_payload.get("manual_review_title")
        or ""
    ).strip()
    if not title:
        return []

    delivery_items = []
    for index, saved in enumerate(saved_files, start=1):
        if not isinstance(saved, dict):
            continue
        file_id = str(saved.get("file_id") or "").strip()
        if not file_id:
            continue
        file_name = str(saved.get("file_name") or "").strip()
        file_type = str(saved.get("file_type") or "").strip().lower()
        if file_type == "video" and not re.search(
            r"\.(mp4|mkv|mov|avi|webm|m4v)$", file_name, re.I
        ):
            file_name = file_name or f"movie_{index}.mp4"
            if not re.search(r"\.(mp4|mkv|mov|avi|webm|m4v)$", file_name, re.I):
                file_name += ".mp4"
        delivery_items.append({
            "item_id": index,
            "file_id": file_id,
            "title": title,
            "file_name": file_name,
            "group_key": f"manual_review:{row.get('task_id')}"
        })

    logging.info(
        "AI MANUAL REVIEW DELIVERY FALLBACK order=%s task=%s files=%s",
        order_id, row.get("task_id"), len(delivery_items)
    )
    return delivery_items


# =============================================================
# AI ORDER — SMART COMPANY DETECTION
# REUSES EXISTING AI COMPANY DETECTOR
# =============================================================

def ai_order_smart_detect_company(admin_title):

    title = str(admin_title or "")

    try:

        detector = globals().get(
            "group_clip_detect_company"
        )

        if callable(detector):

            detected = detector(title)

            if detected:
                return str(detected).strip()

    except Exception:

        logging.exception(
            "AI ORDER COMPANY DETECTOR FAILED"
        )

    priority = globals().get(
        "AI_MOVIE_COMPANY_PRIORITY",
        (
            "Algaita",
            "Sultan",
            "Mega",
            "Fikira",
            "Gwani",
            "Ysf zamani",
            "C man",
            "D love",
            "Alhussain",
            "Badawa",
            "Pk studio"
        )
    )

    try:

        normalize = globals().get(
            "group_clip_normalize_words"
        )

        if callable(normalize):

            normalized_title = normalize(title)

        else:

            normalized_title = re.sub(
                r"[^a-z0-9]+",
                " ",
                title.casefold()
            ).strip()

        parenthetical = re.findall(
            r"\(([^()]*)\)",
            title
        )

        for section in parenthetical:

            if callable(normalize):

                normalized_section = normalize(section)

            else:

                normalized_section = re.sub(
                    r"[^a-z0-9]+",
                    " ",
                    section.casefold()
                ).strip()

            for company in priority:

                if callable(normalize):

                    token = normalize(company)

                else:

                    token = re.sub(
                        r"[^a-z0-9]+",
                        " ",
                        str(company).casefold()
                    ).strip()

                if token and token in normalized_section:
                    return str(company)

        for company in priority:

            if callable(normalize):

                token = normalize(company)

            else:

                token = re.sub(
                    r"[^a-z0-9]+",
                    " ",
                    str(company).casefold()
                ).strip()

            if token and re.search(
                r"(?<!\w)" + re.escape(token) + r"(?!\w)",
                normalized_title
            ):

                return str(company)

    except Exception:

        logging.exception(
            "AI ORDER COMPANY FALLBACK FAILED"
        )

    return None


# =============================================================
# AI ORDER — SMART EPISODE NUMBER
# SUPPORTS S01E02, EPISODE 02, EP 02
# =============================================================

def ai_order_get_episode_number(file_name):

    name = str(file_name or "")

    patterns = (
        r"(?i)\bS\d{1,2}\s*E(\d{1,3})\b",
        r"(?i)\bEPISODE[\s._-]*(\d{1,3})\b",
        r"(?i)\bEP[\s._-]*(\d{1,3})\b",
        r"(?i)\bE(\d{1,3})\b"
    )

    for pattern in patterns:

        match = re.search(pattern, name)

        if match:
            return int(match.group(1))

    numbers = re.findall(
        r"(?<!\d)(\d{1,3})(?!\d)",
        name
    )

    for number in numbers:

        value = int(number)

        if not (1900 <= value <= 2100):
            return value

    return 999999


# =============================================================
# AI ORDER — SORT EPISODES 1, 2, 3, 4, 5...
# USE file_name FIRST
# =============================================================

def ai_order_sort_delivery_items(items):

    processed_items = []

    for item in items:

        file_name = (
            item.get("file_name") or ""
        )

        episode_number = ai_order_get_episode_number(
            file_name
        )

        processed_items.append(
            (episode_number, item)
        )

    processed_items.sort(
        key=lambda x: (
            x[0],
            int(x[1].get("item_id") or 0)
        )
    )

    sorted_items = [
        x[1]
        for x in processed_items
    ]

    return sorted_items


# =============================================================
# AI ORDER — MULTI-FILE DELIVERY NAME HELPERS
# =============================================================
def ai_order_original_filename_meta(file_name):
    raw = re.sub(r"\.[A-Za-z0-9]{2,8}$", "", str(file_name or ""))
    working = re.sub(r"(?<!\d)(?:\+?\d[\d\s().-]{8,}\d)(?!\d)", " ", raw)
    working = re.sub(r"@\w+", " ", working)
    episodes = [int(x) for x in re.findall(r"(?<!\d)(\d{1,3})(?!\d)", working)
                if not 1900 <= int(x) <= 2100]
    for company in sorted(AI_MOVIE_COMPANY_PRIORITY, key=len, reverse=True):
        working = re.sub(r"(?<![A-Za-z0-9])" + re.escape(company) + r"(?![A-Za-z0-9])", " ", working, flags=re.I)
    working = re.sub(r"\b(?:MASTER|EP|EPISODE|PART|HD|FHD|FULL|WEBRIP|WEB|720P|1080P|1440P|2160P|4K|UPLOADED|FROM|TELEGRAM)\b", " ", working, flags=re.I)
    working = re.sub(r"(?<!\d)\d{1,3}(?!\d)", " ", working)
    working = re.sub(r"\s+", " ", working).strip(" -_.,")
    return {"raw": raw, "core": working, "episodes": episodes}


def ai_order_multi_file_caption(item, item_index, total_items, order_title):
    """Use each original filename for multi-file deliveries; preserve episode order."""
    admin_title = str(item.get("title") or order_title or "MOVIE")
    meta = ai_order_original_filename_meta(item.get("file_name") or "")
    core = meta.get("core") or group_clip_strip_company_from_title(admin_title)[0] or admin_title
    admin_episodes = [int(x) for x in re.findall(r"(?<!\d)(\d{1,3})(?!\d)", admin_title)
                      if not 1900 <= int(x) <= 2100]
    episode = meta["episodes"][0] if meta.get("episodes") else None
    if episode is None and len(admin_episodes) == total_items and 0 <= item_index < len(admin_episodes):
        episode = admin_episodes[item_index]
    company = group_clip_detect_company(admin_title) or group_clip_detect_company(order_title)
    parts = [core]
    if episode is not None and not re.search(r"(?<!\d)" + str(episode) + r"(?!\d)", core):
        parts.append(str(episode))
    if company:
        parts.append(company)
    final_title = re.sub(r"\s+", " ", " ".join(parts)).strip().upper()
    suffix = "MASTER" if "SULTAN" in str(company or "").upper() else "DUBSTUDIO"
    return f"{final_title} {suffix}\nUploader From @Algaitabot Telegram"


# =============================================================
# AI ORDER — SMART DELIVERY CAPTION
# REUSES EXISTING DELIVER CAPTION BUILDER
# =============================================================

def ai_order_build_caption(
    item,
    item_index,
    total_items,
    order_title
):

    admin_title = (
        item.get("title")
        or order_title
        or "MOVIE"
    )

    original_file_name = (
        item.get("file_name")
        or ""
    )

    try:

        admin_title = smart_clean_spaces(
            str(admin_title)
        )

        company = ai_order_smart_detect_company(
            admin_title
        )

        if company:

            normalize = globals().get(
                "group_clip_normalize_words"
            )

            if callable(normalize):

                normalized_title = normalize(admin_title)
                normalized_company = normalize(company)

            else:

                normalized_title = re.sub(
                    r"[^a-z0-9]+",
                    " ",
                    admin_title.casefold()
                ).strip()

                normalized_company = re.sub(
                    r"[^a-z0-9]+",
                    " ",
                    company.casefold()
                ).strip()

            if normalized_company not in normalized_title:

                admin_title = (
                    f"{admin_title} ({company})"
                )

        caption = smart_build_delivery_caption(
            admin_title=admin_title,
            original_file_name=original_file_name,
            item_index=item_index,
            total_items=total_items
        )

        if caption:

            first_line, separator, remaining = (
                caption.partition("\n")
            )

            caption = (
                first_line.upper()
                + (
                    separator + remaining
                    if separator else ""
                )
            )

        return caption

    except Exception:

        logging.exception(
            "AI SMART CAPTION FAILED item=%s",
            item.get("item_id")
        )

        fallback = smart_clean_spaces(
            admin_title
        ).upper()

        return (
            f"{fallback} MASTER\n"
            "Uploader From @Algaitabot Telegram"
        )


#Asister webhook End



# ============================================================

# ============================================================
# 23. AI MOVIE CHECKER — MANUAL REVIEW (INDEPENDENT FROM CHANGE MOVIE)
# ============================================================

def group_clip_ai_review_keyboard(task_id, confirm=False):
    keyboard = types.InlineKeyboardMarkup()
    if confirm:
        keyboard.row(
            types.InlineKeyboardButton("Eh ✅", callback_data=f"aireview_confirm:{task_id}"),
            types.InlineKeyboardButton("Soke ❌", callback_data=f"aireview_cancel:{task_id}")
        )
    return keyboard


def group_clip_ai_review_release(task_id, operator_id):
    with _AI_REVIEW_LOCK:
        if _AI_REVIEW_TASK_LOCKS.get(str(task_id)) == int(operator_id):
            _AI_REVIEW_TASK_LOCKS.pop(str(task_id), None)
        session = _AI_REVIEW_SESSIONS.get(int(operator_id))
        if session and str(session.get("task_id")) == str(task_id):
            _AI_REVIEW_SESSIONS.pop(int(operator_id), None)


def group_clip_ai_review_get_task(task_id, checker_message):
    row, source = group_clip_fetch_task_with_back_fallback(
        task_id,
        required_payload_keys=["movie_not_found", "checker_chat_id", "checker_message_id", "user_id"]
    )
    if not row:
        return None, None

    payload = group_clip_json_dict(row.get("payload"))
    if not payload.get("movie_not_found"):
        return None, None
    if int(payload.get("checker_chat_id") or 0) != int(MOVIE_CHECKER):
        return None, None
    if int(payload.get("checker_message_id") or 0) != int(checker_message.message_id):
        return None, None
    if payload.get("manual_review_done") or payload.get("movie_order_created"):
        return None, None
    logging.info("AI REVIEW TASK LOADED source=%s task=%s", source, task_id)
    return row, payload


def group_clip_ai_review_update_task(task_id, values):
    updated, source = group_clip_update_task_with_back_fallback(task_id, values)
    if not updated:
        raise LookupError(f"Ba a sami task {task_id} a All Chat ko Back DB ba.")
    return source


def group_clip_ai_review_find_items_by_title(movie_title):
    """Resolve Movie Checker titles using ONLY items.title and items.group_key.

    A supplied year/company token is part of the match. If the operator omits
    information that leaves more than one distinct items group possible, do
    not guess: return ambiguous so the existing file/video + Done workflow runs.
    """
    raw = str(movie_title or "").strip()
    query_key = group_clip_normalize_words(raw)
    if not query_key:
        return None, "not_found"

    query_tokens = set(query_key.split())
    # Search the actual catalogue table. Do not consult movies_name or any alias table.
    conn = get_conn()
    cur = None
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT group_key, title
            FROM items
            WHERE group_key IS NOT NULL AND title IS NOT NULL
            GROUP BY group_key, title
            ORDER BY group_key ASC
        """)
        catalogue_rows = cur.fetchall() or []
    finally:
        if cur:
            cur.close()
        conn.close()

    # A group is a candidate when all words supplied by the checker are present
    # in its stored items.title. This deliberately treats bracketed and
    # unbracketed company names alike while retaining year/company distinctions.
    matched_groups = {}
    for row in catalogue_rows:
        group_key = str(row.get("group_key") or "").strip()
        item_title = str(row.get("title") or "").strip()
        if not group_key or not item_title:
            continue
        item_tokens = set(group_clip_normalize_words(item_title).split())
        if query_tokens.issubset(item_tokens):
            matched_groups.setdefault(group_key, item_title)

    # Conservative typo tolerance for multi-word names only. Never discard a
    # supplied year or company token to manufacture a match.
    if not matched_groups and len(query_tokens) >= 2:
        from difflib import SequenceMatcher
        scored_groups = {}
        for row in catalogue_rows:
            group_key = str(row.get("group_key") or "").strip()
            item_title = str(row.get("title") or "").strip()
            item_key = group_clip_normalize_words(item_title)
            if not group_key or not item_key:
                continue
            item_tokens = set(item_key.split())
            # Every numeric token (especially release year) must still match.
            numeric_tokens = {token for token in query_tokens if token.isdigit()}
            if not numeric_tokens.issubset(item_tokens):
                continue
            score = SequenceMatcher(None, query_key, item_key).ratio()
            if score >= 0.90:
                previous = scored_groups.get(group_key)
                if previous is None or score > previous[0]:
                    scored_groups[group_key] = (score, item_title)
        if scored_groups:
            # Even if one fuzzy score is higher, multiple distinct groups are
            # still ambiguous; never silently choose the closest-looking film.
            matched_groups = {
                key: value[1] for key, value in scored_groups.items()
            }

    if not matched_groups:
        return None, "not_found"
    if len(matched_groups) > 1:
        return None, "ambiguous"

    selected_group_key = next(iter(matched_groups))
    selected_items = group_clip_fetch_items_for_group_keys([selected_group_key])
    selected_items = sorted(
        [item for item in selected_items if item.get("file_id")],
        key=lambda item: int(item["id"])
    )
    if not selected_items:
        return None, "no_files"

    price = int(selected_items[0].get("price") or 0)
    if price <= 0:
        return None, "invalid_price"

    return {
        "group_key": selected_group_key,
        "items": selected_items,
        "price": price,
        "company": group_clip_detect_company(matched_groups[selected_group_key])
    }, "matched"


def group_clip_localized_company_key(company):
    """Canonicalize AI/company spellings that differ from items.title."""
    key = group_clip_normalize_words(company)
    aliases = {
        "yusuf zamani": "ysf zamani",
        "yusuf zaman": "ysf zamani",
        "ysf zaman": "ysf zamani",
    }
    return aliases.get(key, key)


def group_clip_localized_title_core(title, company=None):
    """Remove company and routine catalogue suffix metadata from a title."""
    core, _detected = group_clip_strip_company_from_title(str(title or ""))
    supplied_company = group_clip_localized_company_key(company)
    if supplied_company:
        variants = [supplied_company]
        if supplied_company == "ysf zamani":
            variants.extend(["yusuf zamani", "yusuf zaman", "ysf zaman"])
        for variant in sorted(set(variants), key=len, reverse=True):
            core = re.sub(
                r"(?<![A-Za-z0-9])" + re.escape(variant) + r"(?![A-Za-z0-9])",
                " ", core, flags=re.I
            )
    core = re.sub(r"\b(?:18|19|20|21)\d{2}\b", " ", core)
    core = re.sub(r"\b(?:MASTER|DUBSTUDIO|DUB\s*STUDIO|HD|FHD|FULL|WEBRIP|WEB|720P|1080P|1440P|2160P|4K)\b", " ", core, flags=re.I)
    core = re.sub(r"\b(?:EP|EPISODE|PART)\s*\d+\b", " ", core, flags=re.I)
    return group_clip_title_match_key(core)


def group_clip_find_items_by_title_and_company(movie_title, company):
    """Match localized AI title + dubbing company against items.title only.

    Company and title are both mandatory. Bracketed/unbracketed company names,
    year placement, and known company aliases are supported. Multiple distinct
    group_key values are ambiguous and must go to the existing Movie Checker.
    """
    title_key = group_clip_title_match_key(movie_title)
    company_key = group_clip_localized_company_key(company)
    if not title_key or not company_key:
        return None, "not_found"

    conn = get_conn()
    cur = None
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT id,title,price,file_id,group_key
            FROM items
            WHERE group_key IS NOT NULL AND title IS NOT NULL
            ORDER BY id ASC
        """)
        candidates = cur.fetchall() or []
    finally:
        if cur:
            cur.close()
        conn.close()

    matched_groups = {}
    matched_companies = {}
    for item in candidates:
        group_key = str(item.get("group_key") or "").strip()
        item_title = str(item.get("title") or "").strip()
        if not group_key or not item_title:
            continue

        detected_company = group_clip_detect_company(item_title)
        if not detected_company:
            continue
        if group_clip_localized_company_key(detected_company) != company_key:
            continue

        item_title_key = group_clip_localized_title_core(item_title, company)
        if not item_title_key:
            continue
        # Exact normalized title match after removing company/year/suffix.
        # This avoids confusing a different film or a different company.
        query_title_key = group_clip_localized_title_core(movie_title, company)
        if item_title_key == query_title_key:
            matched_groups.setdefault(group_key, []).append(item)
            matched_companies[group_key] = detected_company

    if not matched_groups:
        return None, "not_found"
    if len(matched_groups) > 1:
        return None, "ambiguous"

    selected_key = next(iter(matched_groups))
    selected_items = group_clip_fetch_items_for_group_keys([selected_key])
    selected_items = sorted(
        [item for item in selected_items if item.get("file_id")],
        key=lambda item: int(item["id"])
    )
    if not selected_items:
        return None, "no_files"
    price = int(selected_items[0].get("price") or 0)
    if price <= 0:
        return None, "invalid_price"
    selected_company = matched_companies.get(selected_key) or company
    for item in selected_items:
        item["_company"] = selected_company
    return {
        "group_key": selected_key,
        "items": selected_items,
        "price": price,
        "company": selected_company,
    }, "matched"



def group_clip_ai_review_create_order(
    task_id, payload, movie_title, amount, source,
    selected_items=None, uploaded_files=None
):
    """Create one order; manual uploads live only in bot_order_items, never in items."""
    task_id = str(task_id)
    user_id = int(payload["user_id"])
    amount = int(amount)
    if amount <= 0:
        raise ValueError("Farashin fim bai dace ba.")

    if source == "items_title":
        selected_items = sorted(list(selected_items or []), key=lambda x: int(x['id']))
        if not selected_items:
            raise ValueError("Ba a samu files a items ba.")
        group_key = str(selected_items[0].get('group_key') or '')
        if not group_key:
            raise ValueError("group_key na fim bai samu ba.")
        order_id, saved_amount, _ = group_clip_create_ai_order(
            task_id, user_id,
            {"group_key": group_key, "items": selected_items},
            str(movie_title).strip(), 0
        )
    elif source == "operator_files":
        uploaded_files = [x for x in (uploaded_files or []) if x.get('file_id')]
        if not uploaded_files:
            raise ValueError("Ba a samu video/file daga operator ba.")
        group_key = "MC-" + uuid.uuid4().hex.upper()
        order_id = str(uuid.uuid4())
        conn = get_all_chat_db_conn()
        cur = None
        try:
            cur = conn.cursor()
            # Additive compatibility migration. Existing item-linked rows remain valid;
            # NULL item_id rows represent checker uploads that do not exist in items.
            cur.execute("ALTER TABLE bot_order_items ADD COLUMN IF NOT EXISTS group_key TEXT")
            cur.execute("ALTER TABLE bot_order_items ADD COLUMN IF NOT EXISTS file_name TEXT")
            cur.execute("ALTER TABLE bot_order_items ALTER COLUMN item_id DROP NOT NULL")
            cur.execute("SELECT user_id FROM tasks WHERE task_id=%s FOR UPDATE", (task_id,))
            task_row = cur.fetchone()
            if not task_row:
                back_conn = None
                back_cur = None
                try:
                    back_conn = get_back_db_conn()
                    back_cur = back_conn.cursor()
                    back_cur.execute("SELECT user_id FROM tasks WHERE task_id=%s LIMIT 1", (task_id,))
                    task_row = back_cur.fetchone()
                finally:
                    if back_cur: back_cur.close()
                    if back_conn: back_conn.close()
            if not task_row or int(task_row[0] or 0) != user_id:
                raise ValueError("Task din ba na wannan user ba ne.")
            cur.execute("""INSERT INTO bot_order
                (id,user_id,movie_id,item_id,amount,paid,pay_ref,type,task_id,group_key,
                 selected_movie_title,selected_movie_year,checker_chat_id,checker_message_id)
                VALUES (%s,%s,NULL,NULL,%s,0,NULL,'AI order',%s,%s,%s,0,%s,%s)""",
                (order_id,user_id,amount,task_id,group_key,str(movie_title).strip(),
                 int(MOVIE_CHECKER),int(payload['checker_message_id'])))
            for uploaded in uploaded_files:
                cur.execute("""INSERT INTO bot_order_items
                    (order_id,item_id,file_id,price,file_name,group_key)
                    VALUES (%s,NULL,%s,%s,%s,%s)""",
                    (order_id,str(uploaded['file_id']),amount,
                     str(uploaded.get('file_name') or 'movie_file'),group_key))
            conn.commit()
            saved_amount = amount
        except Exception:
            conn.rollback()
            logging.exception("MOVIE CHECKER ORDER FILE SAVE FAILED task=%s", task_id)
            raise
        finally:
            if cur: cur.close()
            conn.close()
    else:
        raise ValueError("Manual review source bai dace ba.")

    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""UPDATE bot_order SET checker_chat_id=%s,checker_message_id=%s,
            selected_movie_title=%s,selected_movie_year=0,group_key=%s WHERE id=%s""",
            (int(MOVIE_CHECKER),int(payload['checker_message_id']),str(movie_title).strip(),group_key,str(order_id)))
        cur.execute("""UPDATE tasks SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb,
            updated_at=NOW() WHERE task_id=%s""",
            (json.dumps({"manual_review_done":True,"manual_review_source":source,
                         "manual_review_title":str(movie_title).strip(),"manual_review_price":amount,
                         "manual_review_files":uploaded_files or [],"selected_movie_title":str(movie_title).strip(),
                         "selected_group_key":group_key,"bot_order_id":str(order_id)}),task_id))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        if cur: cur.close()
        conn.close()
    return str(order_id), int(saved_amount), group_key


def group_clip_ai_review_finish_order(operator_id, session, movie_title, amount,
                                      source, selected_items=None, uploaded_files=None):
    task_id = str(session["task_id"])
    payload = dict(session["payload"])
    user_id = int(payload["user_id"])

    order_id, amount, group_key = group_clip_ai_review_create_order(
        task_id=task_id,
        payload=payload,
        movie_title=movie_title,
        amount=amount,
        source=source,
        selected_items=selected_items,
        uploaded_files=uploaded_files
    )

    payment_url = group_clip_create_payment_link(
        user_id, order_id, amount, str(movie_title)
    )

    payment_items = selected_items or [
        {"title": str(movie_title), "file_id": item.get("file_id"),
         "file_name": item.get("file_name") or ""}
        for item in (uploaded_files or [])
    ]

    # Send the replacement clip with Pay buttons before deleting the user's
    # original video and the old "we are checking" acknowledgement.
    payment_message = group_clip_send_payment_to_user(
        user_id=user_id,
        order_id=order_id,
        amount=amount,
        movie_title=movie_title,
        movie_year=0,
        payment_url=payment_url,
        payload=payload,
        selected_items=payment_items
    )

    group_clip_ai_review_update_task(task_id, {
        "bot1_delivered": True,
        "movie_order_created": True,
        "bot_order_id": order_id,
        "order_message_chat_id": int(user_id),
        "order_message_id": int(payment_message.message_id),
        "manual_review_payment_sent": True
    })

    group_clip_delete_user_submission(payload, task_id=task_id)

    try:
        bot.edit_message_caption(
            chat_id=int(MOVIE_CHECKER),
            message_id=int(payload["checker_message_id"]),
            caption=(
                "<b>🎬 AI MOVIE ORDER — PENDING PAYMENT</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"<b>User ID:</b> <code>{user_id}</code>\n"
                f"<b>Movie:</b> {group_clip_safe(movie_title)}\n"
                f"<b>Order ID:</b> <code>{group_clip_safe(order_id)}</code>\n"
                f"<b>Amount:</b> ₦{int(amount):,}\n"
                "<b>Status:</b> ⏳ PENDING PAYMENT"
            ),
            parse_mode="HTML",
            reply_markup=None
        )
    except Exception:
        logging.exception("AI MANUAL REVIEW CHECKER MESSAGE UPDATE FAILED task=%s", task_id)
        # Even if editing the caption fails, always try to remove the old
        # Akwai/Babu buttons so nobody can start the same review again.
        try:
            bot.edit_message_reply_markup(
                chat_id=int(MOVIE_CHECKER),
                message_id=int(payload["checker_message_id"]),
                reply_markup=None
            )
        except Exception:
            logging.exception("AI MANUAL REVIEW BUTTON REMOVAL FAILED task=%s", task_id)

    group_clip_ai_review_release(task_id, operator_id)
    bot.send_message(
        MOVIE_CHECKER,
        "✅ An kirkiri order kuma an aika Pay Now ga user.\n"
        f"🎬 {movie_title}\n💰 ₦{int(amount):,}\n"
        f"🆔 {order_id}"
    )
    logging.info(
        "AI MANUAL REVIEW ORDER SENT task=%s order=%s source=%s",
        task_id, order_id, source
    )


def group_clip_ai_review_start_callback(call, decision):
    if not call.message or int(call.message.chat.id) != int(MOVIE_CHECKER):
        bot.answer_callback_query(call.id, "Wannan button din na MOVIE_CHECKER ne kawai.", show_alert=True)
        return
    if not call.from_user or call.from_user.is_bot:
        bot.answer_callback_query(call.id, "Ba a gane mai aikin ba.", show_alert=True)
        return

    task_id = call.data.split(":", 1)[1].strip()
    operator_id = int(call.from_user.id)
    row, payload = group_clip_ai_review_get_task(task_id, call.message)
    if not row:
        bot.answer_callback_query(call.id, "Wannan review din ya riga ya kare ko ba daidai ba ne.", show_alert=True)
        return

    with _AI_REVIEW_LOCK:
        current_owner = _AI_REVIEW_TASK_LOCKS.get(task_id)
        if current_owner is not None:
            bot.answer_callback_query(call.id, "Wani ya riga ya fara aikin wannan bidiyon.", show_alert=True)
            return
        if operator_id in _AI_REVIEW_SESSIONS:
            bot.answer_callback_query(call.id, "Kana da wani AI Movie Review da kake yi. Ka gama ko ka soke tukuna.", show_alert=True)
            return
        _AI_REVIEW_TASK_LOCKS[task_id] = operator_id

        if decision == "yes":
            _AI_REVIEW_SESSIONS[operator_id] = {
                "task_id": task_id,
                "user_id": int(row["user_id"]),
                "payload": payload,
                "stage": "awaiting_input",
                "files": []
            }

    if decision == "no":
        try:
            sent = group_clip_send_not_found_to_user(payload, task_id=task_id)
            group_clip_ai_review_update_task(task_id, {
                "manual_review_done": True,
                "manual_review_outcome": "not_available",
                "manual_review_user_message_id": int(sent.message_id)
            })
            try:
                bot.edit_message_caption(
                    chat_id=int(MOVIE_CHECKER),
                    message_id=int(call.message.message_id),
                    caption=(
                        "<b>🔎 AI MOVIE — ADMIN REVIEW</b>\n"
                        "━━━━━━━━━━━━━━━━━━━━\n"
                        f"<b>User ID:</b> <code>{int(row['user_id'])}</code>\n"
                        f"<b>Task ID:</b> <code>{group_clip_safe(task_id)}</code>\n"
                        "<b>Status:</b> ❌ NOT AVAILABLE"
                    ),
                    parse_mode="HTML",
                    reply_markup=None
                )
            except Exception:
                logging.exception("AI REVIEW NOT-AVAILABLE CHECKER UPDATE FAILED")
                # Fallback: remove the decision buttons even if caption edit fails.
                try:
                    bot.edit_message_reply_markup(
                        chat_id=int(MOVIE_CHECKER),
                        message_id=int(call.message.message_id),
                        reply_markup=None
                    )
                except Exception:
                    logging.exception("AI REVIEW NOT-AVAILABLE BUTTON REMOVAL FAILED")
            bot.answer_callback_query(call.id, "An aika sakon rashin samuwar fim ga user.")
        except Exception:
            logging.exception("AI REVIEW NOT-AVAILABLE RESPONSE FAILED task=%s", task_id)
            group_clip_ai_review_release(task_id, operator_id)
            bot.answer_callback_query(call.id, "An kasa aika bidiyon ga user. Ka sake gwadawa.", show_alert=True)
            return

        group_clip_ai_review_release(task_id, operator_id)
        return

    bot.answer_callback_query(call.id, "An bude maka aikin.")
    bot.send_message(
        MOVIE_CHECKER,
        "🎬 <b>AI MOVIE REVIEW SESSION</b>\n\n"
        "Ka turo daya daga cikin wadannan:\n"
        "1. Sunan fim kawai, idan yana cikin items.\n"
        "2. Video/File idan ba ka same shi a items ba.\n\n"
        "Idan sunan ya rikice ko bai samu ba, zan bukaci ka turo Video/File.\n"
        f"🆔 Task: <code>{group_clip_safe(task_id)}</code>\n"
        f"👤 Mai aiki: {group_clip_safe(group_clip_user_name(call.from_user))}",
        parse_mode="HTML"
    )


@bot.callback_query_handler(
    func=lambda call: bool(call.data and call.data.startswith("aireview_yes:"))
)
def group_clip_ai_review_yes_callback(call):
    try:
        group_clip_ai_review_start_callback(call, "yes")
    except Exception:
        logging.exception("AI REVIEW YES CALLBACK FAILED")
        try:
            bot.answer_callback_query(call.id, "An samu matsala wajen bude aikin.", show_alert=True)
        except Exception:
            pass


@bot.callback_query_handler(
    func=lambda call: bool(call.data and call.data.startswith("aireview_no:"))
)
def group_clip_ai_review_no_callback(call):
    try:
        group_clip_ai_review_start_callback(call, "no")
    except Exception:
        logging.exception("AI REVIEW NO CALLBACK FAILED")
        try:
            bot.answer_callback_query(call.id, "An samu matsala wajen aiwatar da bukatar.", show_alert=True)
        except Exception:
            pass


@bot.message_handler(
    content_types=["video", "document"],
    func=lambda message: bool(
        message and message.chat
        and int(message.chat.id) == int(MOVIE_CHECKER)
        and message.from_user and not message.from_user.is_bot
        and int(message.from_user.id) in _AI_REVIEW_SESSIONS
    )
)
def group_clip_ai_review_receive_file(message):
    operator_id = int(message.from_user.id)
    with _AI_REVIEW_LOCK:
        session = _AI_REVIEW_SESSIONS.get(operator_id)
        if not session or session.get("stage") not in ("awaiting_input", "collecting_files"):
            return

        if message.video:
            file_id = message.video.file_id
            file_name = getattr(message.video, "file_name", None) or "movie_video.mp4"
            file_type = "video"
        elif message.document:
            file_id = message.document.file_id
            file_name = message.document.file_name or "movie_file"
            mime_type = (message.document.mime_type or "").lower()
            file_type = "video" if mime_type.startswith("video/") else "document"
        else:
            return

        session["files"].append({
            "file_id": str(file_id),
            "file_name": str(file_name),
            "file_type": file_type,
            "checker_message_id": int(message.message_id)
        })
        session["stage"] = "collecting_files"
        task_id = str(session["task_id"])
        file_count = len(session["files"])

    bot.send_message(
        MOVIE_CHECKER,
        f"📥 An karɓi file na {file_count}.\n"
        "Za ka iya ci gaba da turo sauran files.\n\n"
        "Idan ka gama, danna <b>Eh</b>. Idan ka fasa, danna <b>Soke</b>.",
        parse_mode="HTML",
        reply_markup=group_clip_ai_review_keyboard(task_id, confirm=True)
    )


@bot.callback_query_handler(
    func=lambda call: bool(call.data and call.data.startswith("aireview_confirm:"))
)
def group_clip_ai_review_confirm_callback(call):
    if not call.message or int(call.message.chat.id) != int(MOVIE_CHECKER) or not call.from_user:
        bot.answer_callback_query(call.id, "A MOVIE_CHECKER kawai.", show_alert=True)
        return
    task_id = call.data.split(":", 1)[1].strip()
    operator_id = int(call.from_user.id)
    with _AI_REVIEW_LOCK:
        session = _AI_REVIEW_SESSIONS.get(operator_id)
        if (
            not session
            or str(session.get("task_id")) != task_id
            or _AI_REVIEW_TASK_LOCKS.get(task_id) != operator_id
            or not session.get("files")
            or session.get("stage") != "collecting_files"
        ):
            bot.answer_callback_query(call.id, "Wannan session ba naka ba ne ko ba ka turo file ba.", show_alert=True)
            return
        session["stage"] = "awaiting_title_price"

    bot.answer_callback_query(call.id, "An tabbatar da files din.")
    bot.send_message(
        MOVIE_CHECKER,
        "📝 Yanzu ka turo sunan fim da farashi a layi biyu:\n\n"
        "<code>GARIN MATSAFA SULTAN\n200</code>\n\n"
        "Layin farko = Title\nLayin biyu = Price",
        parse_mode="HTML"
    )


@bot.callback_query_handler(
    func=lambda call: bool(call.data and call.data.startswith("aireview_cancel:"))
)
def group_clip_ai_review_cancel_callback(call):
    if not call.message or int(call.message.chat.id) != int(MOVIE_CHECKER) or not call.from_user:
        bot.answer_callback_query(call.id, "A MOVIE_CHECKER kawai.", show_alert=True)
        return
    task_id = call.data.split(":", 1)[1].strip()
    operator_id = int(call.from_user.id)
    with _AI_REVIEW_LOCK:
        session = _AI_REVIEW_SESSIONS.get(operator_id)
        if (
            not session
            or str(session.get("task_id")) != task_id
            or _AI_REVIEW_TASK_LOCKS.get(task_id) != operator_id
        ):
            bot.answer_callback_query(call.id, "Wannan session ba naka ba ne.", show_alert=True)
            return
    group_clip_ai_review_release(task_id, operator_id)
    bot.answer_callback_query(call.id, "An soke aikin.")
    bot.send_message(
        MOVIE_CHECKER,
        "❌ An soke wannan AI Movie Review.\n"
        "Ba a kirkiri order ko payment ba. Yanzu wani zai iya danna button din daga farko."
    )


@bot.message_handler(
    content_types=["text"],
    func=lambda message: bool(
        message and message.chat
        and int(message.chat.id) == int(MOVIE_CHECKER)
        and message.from_user and not message.from_user.is_bot
        and int(message.from_user.id) in _AI_REVIEW_SESSIONS
    )
)
def group_clip_ai_review_receive_text(message):
    operator_id = int(message.from_user.id)
    text_value = (message.text or "").strip()

    with _AI_REVIEW_LOCK:
        session = _AI_REVIEW_SESSIONS.get(operator_id)
        if not session:
            return
        stage = session.get("stage")
        active_task_id = str(session.get("task_id"))

    if text_value.casefold() in ("soke", "cancel", "/cancel"):
        group_clip_ai_review_release(active_task_id, operator_id)
        bot.reply_to(
            message,
            "❌ An soke aikin. Ba a kirkiri order ko payment ba; wani zai iya danna button din."
        )
        return

    with _AI_REVIEW_LOCK:
        session = _AI_REVIEW_SESSIONS.get(operator_id)
        if not session:
            return
        stage = session.get("stage")
        task_id = str(session.get("task_id"))
        session_copy = dict(session)
        session_copy["payload"] = dict(session.get("payload") or {})
        session_copy["files"] = list(session.get("files") or [])

    if stage == "awaiting_input":
        selected, reason = group_clip_ai_review_find_items_by_title(text_value)
        if reason == "matched":
            try:
                group_clip_ai_review_finish_order(
                    operator_id=operator_id,
                    session=session_copy,
                    movie_title=selected["items"][0].get("title") or text_value,
                    amount=selected["price"],
                    source="items_title",
                    selected_items=selected["items"]
                )
            except Exception:
                logging.exception("AI REVIEW ITEMS-TITLE ORDER FAILED task=%s", task_id)
                bot.reply_to(
                    message,
                    "❌ An samu matsala wajen kirkirar order ko payment. "
                    "Ba a goge tsohon bidiyon user ba. Ka sake tura sunan fim ko ka turo file."
                )
            return

        if reason == "ambiguous":
            reply = (
                "⚠️ Wannan sunan yana da fina-finai fiye da daya a items.\n"
                "Ba zan zabi daya da kaina ba. Ka turo Video/File din fim din."
            )
        elif reason == "no_files":
            reply = (
                "Ba a samu file mai aiki a wannan sunan cikin items ba.\n"
                "Ka turo Video/File din fim din."
            )
        elif reason == "invalid_price":
            reply = (
                "Farashin fim din da ke items bai dace ba.\n"
                "Ka turo Video/File din fim din."
            )
        else:
            reply = (
                "Ban samu wannan title din a items ba.\n"
                "Ka turo Video/File din fim din domin mu ci gaba."
            )
        bot.reply_to(message, reply)
        return

    if stage == "awaiting_title_price":
        parts = [part.strip() for part in text_value.splitlines() if part.strip()]
        if len(parts) != 2:
            bot.reply_to(
                message,
                "❌ Tsarin bai dace ba. Ka turo title a layin farko, price a layin biyu.\n\n"
                "<code>GARIN MATSAFA SULTAN\n200</code>",
                parse_mode="HTML"
            )
            return

        movie_title = parts[0]
        price_text = re.sub(r"[₦,\s]", "", parts[1])
        if not movie_title or not price_text.isdigit() or int(price_text) <= 0:
            bot.reply_to(
                message,
                "❌ Title ko price bai dace ba. Ka sake turo shi a layi biyu."
            )
            return

        try:
            group_clip_ai_review_finish_order(
                operator_id=operator_id,
                session=session_copy,
                movie_title=movie_title,
                amount=int(price_text),
                source="operator_files",
                uploaded_files=session_copy["files"]
            )
        except Exception:
            logging.exception("AI REVIEW UPLOADED-FILES ORDER FAILED task=%s", task_id)
            bot.reply_to(
                message,
                "❌ An samu matsala wajen kirkirar order ko payment. "
                "Ba a goge tsohon bidiyon user ba. Ka sake turo title da price a layi biyu."
            )
        return


# ============================================================
# END BOT1BLOCKS.PY
# ============================================================













# ============================================================
# ALG AITA BOT — INDEPENDENT PHOTO IDENTIFICATION SYSTEM
# Paste this complete file BELOW AllFilmsyste_modified.py content
# It reuses the existing bot, database, order, payment and items helpers.
# ============================================================

import json
import time
import logging
import threading
from datetime import datetime, timezone
from telebot import types
from psycopg2.extras import RealDictCursor

# Disabled by default. Set to 30 * 60 when the photo-to-Clip timeout
# workflow is intentionally enabled in a future release.
PHOTO_CHECK_TIMEOUT_SECONDS = 0
PHOTO_CHECK_POLL_SECONDS = 60

_PHOTO_CONFIRMATIONS = {}
_PHOTO_CONFIRM_LOCK = threading.RLock()
_PHOTO_ADMIN_SESSIONS = {}
_PHOTO_TASK_LOCKS = {}
_PHOTO_LOCK = threading.RLock()
_PHOTO_TIMEOUT_THREAD_STARTED = False


def photo_system_user_name(user):
    return group_clip_user_name(user)


def photo_system_caption(payload, status="AWAITING ADMIN CHECK"):
    full_name = " ".join(
        x for x in (
            str(payload.get("first_name") or "").strip(),
            str(payload.get("last_name") or "").strip()
        ) if x
    ) or "Unknown"
    username = "@" + str(payload.get("username")) if payload.get("username") else "Babu username"
    return (
        "<b>🖼️ PHOTO MOVIE IDENTIFICATION</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>User:</b> {group_clip_safe(full_name)}\n"
        f"<b>Username:</b> {group_clip_safe(username)}\n"
        f"<b>User ID:</b> <code>{int(payload.get('user_id') or 0)}</code>\n"
        f"<b>Task ID:</b> <code>{group_clip_safe(payload.get('task_id') or '')}</code>\n"
        f"<b>Status:</b> ⏳ {group_clip_safe(status)}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "<i>Admin: zaɓi matakin da ya dace.</i>"
    )


def photo_system_admin_keyboard(task_id):
    kb = types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        types.InlineKeyboardButton("Film 🎬", callback_data=f"photo_film:{task_id}"),
        types.InlineKeyboardButton("Babu❌", callback_data=f"photo_none:{task_id}")
    )
    kb.add(
        types.InlineKeyboardButton("Bai fito ba", callback_data=f"photo_unreleased:{task_id}"),
        types.InlineKeyboardButton("Leave🙂", callback_data=f"photo_leave:{task_id}")
    )
    kb.add(
        types.InlineKeyboardButton(
            "No Imfor", callback_data=f"photo_noimfor:{task_id}", style="danger"
        )
    )
    return kb


def photo_system_send_ai_review_to_checker(task_id, payload, reason, movie_title=None,
                                           movie_year=None, company=None):
    """Send one customer photo to Movie Checker; database claim prevents repeat sends."""
    task_id = str(task_id)

    # Reserve this task atomically BEFORE Telegram send. Multiple poller calls
    # or bot workers cannot all pass this database condition.
    claim_conn = get_all_chat_db_conn()
    claim_cur = None
    try:
        claim_cur = claim_conn.cursor()
        claim_cur.execute("""
            UPDATE tasks
            SET payload=COALESCE(payload,'{}'::jsonb) || %s::jsonb,
                updated_at=NOW()
            WHERE task_id=%s
              AND COALESCE(payload->>'photo_ai_review_sending','false') <> 'true'
              AND COALESCE(payload->>'photo_ai_review_sent','false') <> 'true'
              AND COALESCE(payload->>'photo_ai_review_send_failed','false') <> 'true'
              AND COALESCE(payload->>'bot1_delivered','false') <> 'true'
              AND COALESCE(payload->>'checker_message_id','') = ''
            RETURNING task_id
        """, (
            json.dumps({
                "photo_ai_review_sending": True,
                "bot1_delivered": True
            }),
            task_id
        ))
        claimed = claim_cur.fetchone()
        claim_conn.commit()
    except Exception:
        claim_conn.rollback()
        logging.exception("PHOTO AI REVIEW SEND CLAIM FAILED task=%s", task_id)
        raise
    finally:
        if claim_cur:
            claim_cur.close()
        claim_conn.close()

    if not claimed:
        logging.info("PHOTO AI REVIEW DUPLICATE SUPPRESSED task=%s", task_id)
        return None

    sent = None
    try:
        user_id = int(payload["user_id"])
        photo_id = str(payload.get("photo_file_id") or payload.get("file_id_bot1") or "")
        if not photo_id:
            raise ValueError("Photo task bai da photo_file_id.")

        details = [
            "<b>🔎 AI PHOTO — ADMIN REVIEW REQUIRED</b>",
            "━━━━━━━━━━━━━━━━━━━━",
            f"<b>User ID:</b> <code>{user_id}</code>",
            f"<b>Task ID:</b> <code>{group_clip_safe(task_id)}</code>",
        ]
        if movie_title:
            details.append(f"<b>AI title:</b> {group_clip_safe(movie_title)}")
        if movie_year:
            details.append(f"<b>Year:</b> {int(movie_year)}")
        if company:
            details.append(f"<b>Company:</b> {group_clip_safe(company)}")
        details.extend([
            f"<b>Reason:</b> {group_clip_safe(reason)}",
            "<b>Status:</b> ⚠️ NEEDS HUMAN REVIEW",
            "<i>Admin: yi amfani da buttons ɗin da ke ƙasa kamar yadda aka saba.</i>"
        ])

        # If Telegram rejects this send, release the claim so a later poll can retry.
        sent = bot.send_photo(
            chat_id=MOVIE_CHECKER,
            photo=photo_id,
            caption="\n".join(details)[:1024],
            parse_mode="HTML",
            reply_markup=photo_system_admin_keyboard(task_id)
        )
    except Exception as send_error:
        # Telegram may have accepted the photo even if the client received a
        # timeout/network error. NEVER release the claim automatically here:
        # doing so can make the poller send the same checker photo repeatedly.
        # Keep bot1_delivered=True and permanently suppress automatic retries.
        try:
            photo_system_update_task(task_id, {
                "photo_ai_review_sending": False,
                "photo_ai_review_sent": False,
                "photo_ai_review_send_failed": True,
                "photo_ai_review_send_error": str(send_error)[:1000],
                "bot1_delivered": True
            }, status="check")
        except Exception:
            logging.exception("PHOTO AI REVIEW FAILED-SEND STATE SAVE FAILED task=%s", task_id)
        logging.exception("PHOTO AI REVIEW CHECKER SEND FAILED; AUTO-RETRY BLOCKED task=%s", task_id)
        raise

    # IMPORTANT: Commit the successful checker send BEFORE sending the user's
    # acknowledgement. If the DM acknowledgement fails, never resend the checker
    # photo on the next AI poll.
    photo_system_update_task(task_id, {
        "bot1_delivered": True,
        "photo_ai_review_sending": False,
        "photo_ai_review_sent": True,
        "checker_chat_id": int(MOVIE_CHECKER),
        "checker_message_id": int(sent.message_id),
        "photo_admin_done": False,
        "photo_admin_touched": False,
        "photo_forwarded_to_clip": False,
        "photo_ai_review_required": True,
        "photo_ai_review_reason": str(reason),
        "photo_ai_match_type": str(payload.get("image_match_type") or ""),
        "photo_ai_title": movie_title,
        "photo_ai_year": movie_year,
        "photo_ai_company": company
    }, status="check")

    # The checker post is already marked sent. An acknowledgement failure must
    # not clear that marker or trigger another checker post.
    try:
        # Keep the original customer photo until a reviewer chooses an outcome.
        # The acknowledgement is text-only; final outcome/order will resend the
        # stored original photo with its new caption, then delete the old photo.
        ack = photo_system_send_user_photo(
            payload,
            "<b>Na duba hoton da ka turo amma Gaskiya na riga na duba fina finan da suke bangarena ban samu fim din ba.</b>\n\n"
            "<b>Amma ka dan kara jira kadan domin na aika hoton zuwa ga Admin domin ya duba maka fim din.</b>"
        )
        photo_system_update_task(task_id, {
            "ack_message_id": int(ack.message_id),
            "not_found_ack_message_id": int(ack.message_id)
        })
    except Exception:
        logging.exception(
            "PHOTO AI REVIEW USER ACK FAILED; checker post remains sent task=%s",
            task_id
        )

    return sent


def photo_system_route_payment_proof(task_id, payload):
    """Send a Bot2-identified payment receipt to its sender and Admin only."""
    payload = group_clip_json_dict(payload)
    user_id = int(payload.get("user_id") or 0)
    if not user_id:
        raise ValueError("Payment proof task ba shi da user_id.")

    first_name = str(payload.get("first_name") or "").strip()
    last_name = str(payload.get("last_name") or "").strip()
    full_name = " ".join(part for part in (first_name, last_name) if part) or "Unknown"
    username = str(payload.get("username") or "").strip()
    user_tag = "@" + username.lstrip("@") if username else "Babu username"
    photo_file_id = str(payload.get("photo_file_id") or payload.get("file_id_bot1") or "")
    if not photo_file_id:
        raise ValueError("Payment proof task ba shi da photo_file_id.")

    # Notify Admin with the exact original receipt. Save the message ID so a
    # later retry does not send duplicate copies if the user notification fails.
    if not payload.get("payment_proof_admin_notified"):
        admin_caption = (
            "<b>⚠️ AN TURO SHEDAR BIYAN KUDI</b>\n\n"
            f"<b>Sunan user:</b> {group_clip_safe(full_name)}\n"
            f"<b>User ID:</b> <code>{user_id}</code>\n"
            f"<b>User Tag:</b> {group_clip_safe(user_tag)}\n\n"
            "Wannan user ya turo shedar biyan kudi."
        )
        admin_message = bot.send_photo(
            chat_id=int(CLIP_ADMIN_ID), photo=photo_file_id,
            caption=admin_caption, parse_mode="HTML"
        )
        photo_system_update_task(task_id, {
            "payment_proof_admin_notified": True,
            "payment_proof_admin_message_id": int(admin_message.message_id),
            "payment_proof_admin_chat_id": int(CLIP_ADMIN_ID)
        })
        payload["payment_proof_admin_notified"] = True

    # Resend the same receipt to the user. This helper deletes the original
    # user photo and its old waiting/acknowledgement message after send success.
    if not payload.get("payment_proof_user_notified"):
        user_message = photo_system_send_user_photo(
            payload,
            "<b>NAGA KA TURO SHEDAR BIYAN KUDI\nSAIDAI WANNAN BA HURUMINA BANE\n\n"
            "Dan Allah ka tintubi Admin</b>"
        )
        photo_system_update_task(task_id, {
            "payment_proof_user_notified": True,
            "payment_proof_user_message_id": int(user_message.message_id),
            "payment_proof_routed": True,
            "photo_ignored_payment_proof": True,
            "bot1_delivered": True
        }, status="completed")


def photo_system_route_special_image(task_id, payload, result_json, kind):
    """Handle explicit image or multi-poster collage privately and notify Admin only."""
    payload = group_clip_json_dict(payload)
    result_json = group_clip_json_dict(result_json)
    user_id = int(payload.get("user_id") or 0)
    photo_file_id = str(payload.get("photo_file_id") or payload.get("file_id_bot1") or "")
    if not user_id or not photo_file_id:
        raise ValueError("Special photo task bai da user_id ko photo_file_id.")

    first_name = str(payload.get("first_name") or "").strip()
    last_name = str(payload.get("last_name") or "").strip()
    full_name = " ".join(x for x in (first_name, last_name) if x) or "Unknown"
    username = "@" + str(payload.get("username")).lstrip("@") if payload.get("username") else "Babu username"
    if kind == "explicit_nudity":
        admin_caption = (
            "<b>🚨 AN GANO HOTON BATSA</b>\n\n"
            f"<b>Sunan user:</b> {group_clip_safe(full_name)}\n"
            f"<b>User ID:</b> <code>{user_id}</code>\n"
            f"<b>User Tag:</b> {group_clip_safe(username)}\n"
            f"<b>Task ID:</b> <code>{group_clip_safe(task_id)}</code>\n\n"
            "User ya turo hoto da AI ta gano hoton batsa ne."
        )
        user_caption = (
            "<b>Na duba hoton daka turo naga hotone na Batsa</b>\n"
            "<b>ZAN GARGADEKA CIKIN GIRMAMAWA</b>\n"
            "<b>Karka sake turo min hoto na batsa anan</b>\n\n"
            "Idan bakaji gargadina ba zan karar Account dinka zuwa hukumar Telegram.\n"
            "Sannan zanyi Block din ka\n\n"
            "Nagode fatan za'a kiyaye gaba🙏"
        )
        flag = "explicit_image_warning_sent"
    else:
        admin_caption = (
            "<b>⚠️ AN TURO HOTO MAI POSTERS DA YAWA</b>\n\n"
            f"<b>Sunan user:</b> {group_clip_safe(full_name)}\n"
            f"<b>User ID:</b> <code>{user_id}</code>\n"
            f"<b>User Tag:</b> {group_clip_safe(username)}\n"
            f"<b>Task ID:</b> <code>{group_clip_safe(task_id)}</code>\n\n"
            "AI ta gano hoton guda yana dauke da posters na fina-finai fiye da daya."
        )
        user_caption = (
            "<b>NAGA HOTON KA KUMA NA DUBA DA KYAU😊</b>\n\n"
            "<b>SAIDAI NAGA HOTUNAN FINA FINAI ACIKI FIYE DA DAYA🙂</b>\n"
            "Ni ba mutum bane bazan iya tantance wanne zan baka ba\n\n"
            "Dan allah nan gaba ka turo hoto wanda yake nuna fim daya kawai\n"
            "Karka turo hoto da yake dauke da finai finai fiye da daya\n\n"
            "Ina gujewa rudani 😌\n\n"
            "Fatan za'ayi amfani da shawarata🙏\n"
            "Mun gode da amfani da AlgaitaBot🤗"
        )
        flag = "multiple_movie_posters_notice_sent"

    admin_flag = flag.replace("_sent", "_admin_notified")
    if not payload.get(admin_flag):
        admin_message = bot.send_photo(
            chat_id=int(CLIP_ADMIN_ID), photo=photo_file_id,
            caption=admin_caption, parse_mode="HTML"
        )
        photo_system_update_task(task_id, {
            admin_flag: True,
            admin_flag + "_message_id": int(admin_message.message_id),
            admin_flag + "_chat_id": int(CLIP_ADMIN_ID)
        })
        payload[admin_flag] = True

    user_message = photo_system_send_user_photo(payload, user_caption)
    photo_system_update_task(task_id, {
        flag: True,
        flag.replace("_sent", "_user_message_id"): int(user_message.message_id),
        "bot1_delivered": True,
        "movie_order_created": False,
        "special_image_result": kind
    }, status="completed")
    return user_message


def photo_system_process_completed_task(task_id, payload, result_json):
    """Route Bot2 image results to strict catalogue matching or the existing checker."""
    payload = group_clip_json_dict(payload)
    result_json = group_clip_json_dict(result_json)
    user_id = int(payload.get("user_id") or 0)
    if not user_id:
        raise ValueError("Photo AI task ba shi da user_id.")

    match_type = str(
        result_json.get("image_match_type")
        or result_json.get("match_type")
        or ""
    ).strip().casefold()
    payload["image_match_type"] = match_type
    result_type = str(result_json.get("result_type") or "").strip().casefold()
    if match_type == "payment_proof" or result_type == "payment_proof":
        photo_system_route_payment_proof(task_id, payload)
        return

    # Special AI outcomes are handled privately and sent to Admin as evidence.
    # They do not enter Movie Checker or any order/payment workflow.
    if result_type == "explicit_nudity":
        photo_system_route_special_image(task_id, payload, result_json, "explicit_nudity")
        return
    if result_type == "multiple_movie_posters":
        photo_system_route_special_image(task_id, payload, result_json, "multiple_movie_posters")
        return
    raw_title = (
        result_json.get("movie_title")
        or result_json.get("movie_name")
        or result_json.get("title")
        or result_json.get("film_title")
        or ""
    )
    movie_title = str(raw_title).strip()
    company = str(
        result_json.get("dubbing_company")
        or result_json.get("company")
        or result_json.get("production_company")
        or group_clip_detect_company(movie_title)
        or ""
    ).strip()
    if company:
        movie_title, _detected_company = group_clip_strip_company_from_title(movie_title)
    year_value = (
        result_json.get("movie_year")
        or result_json.get("year")
        or result_json.get("release_year")
    )
    year_match = re.search(r"\b(19\d{2}|20\d{2})\b", str(year_value or ""))
    if not year_match:
        year_match = re.search(r"\b(19\d{2}|20\d{2})\b", movie_title)
    movie_year = int(year_match.group(1)) if year_match else None
    if year_match:
        movie_title = re.sub(
            r"\s*[-(]?\b" + year_match.group(1) + r"\b[)]?\s*$",
            "",
            movie_title
        ).strip()

    # Bot2's explicit unrecognized-image response must never create an order.
    unrecognized = (
        not movie_title
        or movie_title.casefold() in {"ba a gane ba", "not identified", "unknown", "none"}
        or result_type in {"not_identified", "unrecognized", "unknown"}
    )
    if unrecognized:
        photo_system_send_ai_review_to_checker(
            task_id, payload, "AI bai gane hoton ba"
        )
        return

    if match_type == "localized_company_title" or (company and not movie_year):
        if not company:
            photo_system_send_ai_review_to_checker(
                task_id, payload, "AI ya dawo da title amma babu tabbataccen company",
                movie_title=movie_title
            )
            return
        selected, reason = group_clip_find_items_by_title_and_company(
            movie_title, company
        )
        if reason != "matched":
            photo_system_send_ai_review_to_checker(
                task_id, payload,
                "Localized title/company bai bada match guda daya ba: " + reason,
                movie_title=movie_title, company=company
            )
            return
        movie_year = 0

    elif match_type == "original_movie_title" or movie_year:
        if not movie_year:
            photo_system_send_ai_review_to_checker(
                task_id, payload, "Asalin sunan fim bai zo da shekara ba",
                movie_title=movie_title
            )
            return
        movie_groups = group_clip_find_movie_group_keys_latest(
            movie_title, movie_year
        )
        if not movie_groups:
            photo_system_send_ai_review_to_checker(
                task_id, payload, "Ba a samu exact original title/year a movies_name ba",
                movie_title=movie_title, movie_year=movie_year
            )
            return
        group_keys = [row["group_key"] for row in movie_groups]
        item_rows = group_clip_fetch_items_for_group_keys(group_keys)
        selected, reason = group_clip_select_movie_group(movie_groups, item_rows)
        if not selected:
            photo_system_send_ai_review_to_checker(
                task_id, payload, "An samu original title amma babu file mai inganci",
                movie_title=movie_title, movie_year=movie_year
            )
            return
    else:
        photo_system_send_ai_review_to_checker(
            task_id, payload, "AI result bai nuna image_match_type mai inganci ba",
            movie_title=movie_title, company=company or None, movie_year=movie_year
        )
        return

    # A unique, verified match: use the same order/payment engine as video tasks.
    order_id, amount, selected_items = group_clip_create_ai_order(
        task_id, user_id, selected, movie_title, int(movie_year or 0)
    )
    checker_message = group_clip_send_checker_pending(
        payload, order_id, movie_title, int(movie_year or 0)
    )
    payment_url = group_clip_create_payment_link(
        user_id, order_id, amount, f"{movie_title} ({int(movie_year or 0)})"
    )
    payment_message = group_clip_send_payment_to_user(
        user_id, order_id, amount, movie_title, int(movie_year or 0),
        payment_url, payload=payload, selected_items=selected_items
    )
    group_clip_delete_user_submission(payload)
    group_clip_update_payload = {
        "bot1_delivered": True,
        "movie_order_created": True,
        "bot_order_id": str(order_id),
        "checker_message_id": int(checker_message.message_id),
        "checker_chat_id": int(MOVIE_CHECKER),
        "order_message_chat_id": int(user_id),
        "order_message_id": int(payment_message.message_id),
        "photo_ai_match_type": match_type,
        "photo_ai_title": movie_title,
        "photo_ai_company": company or None,
        "photo_ai_year": int(movie_year or 0)
    }
    photo_system_update_task(task_id, group_clip_update_payload, status="completed")
    logging.info(
        "PHOTO AI ORDER CREATED task=%s order=%s match_type=%s group=%s",
        task_id, order_id, match_type, selected.get("group_key")
    )


def photo_system_create_task(
    message, photo_file_id, photo_unique_id, waiting_message,
    source_chat_id=None, source_message_id=None
):
    user = message.from_user
    # Bot2 must fetch the image from the Clip storage channel, just like videos.
    source_chat_id = int(source_chat_id or message.chat.id)
    source_message_id = int(source_message_id or message.message_id)
    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO customers (
                user_id, username, first_name, last_name,
                first_seen_at, last_interaction_at, total_messages, updated_at
            )
            VALUES (%s,%s,%s,%s,NOW(),NOW(),1,NOW())
            ON CONFLICT (user_id) DO UPDATE SET
                username=EXCLUDED.username,
                first_name=EXCLUDED.first_name,
                last_name=EXCLUDED.last_name,
                last_interaction_at=NOW(),
                total_messages=customers.total_messages+1,
                updated_at=NOW()
        """, (user.id, user.username, user.first_name, user.last_name))

        payload = {
            "source": "telegram_private_photo",
            "source_type": "photo",
            "telegram_chat_id": source_chat_id,
            "telegram_message_id": source_message_id,
            "source_chat_id": source_chat_id,
            "source_message_id": source_message_id,
            "photo_file_id": str(photo_file_id),
            "file_id_bot1": str(photo_file_id),
            "file_unique_id": str(photo_unique_id or ""),
            "file_type": "photo",
            "media_type": "image",
            "photo_ai_queued": True,
            "file_size": 0,
            "caption": message.caption or "",
            "user_id": int(user.id),
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "user_photo_chat_id": int(message.chat.id),
            "user_photo_message_id": int(message.message_id),
            "user_video_chat_id": int(message.chat.id),
            "user_video_message_id": int(message.message_id),
            "photo_clip_chat_id": source_chat_id,
            "photo_clip_message_id": source_message_id,
            "ack_chat_id": int(message.chat.id),
            "ack_message_id": int(waiting_message.message_id),
            "checker_chat_id": int(MOVIE_CHECKER),
            "photo_check_started_at": datetime.now(timezone.utc).isoformat(),
            "bot1_delivered": False,
            "movie_order_created": False
        }

        cur.execute("""
            INSERT INTO tasks (user_id, task_type, status, priority, payload)
            VALUES (%s,'movie_identification','pending',5,%s::jsonb)
            RETURNING task_id
        """, (user.id, json.dumps(payload)))
        task_id = str(cur.fetchone()[0])
        payload["task_id"] = task_id

        cur.execute("""
            UPDATE tasks
            SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb
            WHERE task_id=%s
        """, (json.dumps({"task_id": task_id}), task_id))

        cur.execute("""
            INSERT INTO chat_messages (
                user_id,task_id,telegram_chat_id,telegram_message_id,
                direction,sender_type,message_type,content,file_id,file_unique_id,
                file_name,mime_type,file_size,language_code
            )
            VALUES (%s,%s,%s,%s,'incoming','user','photo',%s,%s,%s,NULL,'image/jpeg',0,%s)
        """, (
            user.id, task_id, source_chat_id, source_message_id,
            message.caption or "", str(photo_file_id), str(photo_unique_id or ""),
            getattr(user, "language_code", None)
        ))
        conn.commit()
        _CLIP_RESULT_WAKE_EVENT.set()
        return task_id, payload
    except Exception:
        conn.rollback()
        logging.exception("PHOTO SYSTEM TASK CREATION FAILED")
        raise
    finally:
        if cur:
            cur.close()
        conn.close()


def photo_system_update_task(task_id, values, status=None):
    updated, source = group_clip_update_task_with_back_fallback(
        task_id, values, status=status
    )
    if not updated:
        raise LookupError(f"Photo task {task_id} bai kasance a All Chat ko Back DB ba.")
    logging.info("PHOTO TASK UPDATE source=%s task=%s", source, task_id)
    return source


def photo_system_get_open_task(task_id, checker_message):
    row, source = group_clip_fetch_task_with_back_fallback(
        task_id,
        required_payload_keys=[
            "source", "photo_file_id", "user_photo_message_id", "telegram_message_id",
            "ack_message_id", "checker_chat_id", "checker_message_id", "photo_admin_done"
        ]
    )
    if not row or str(row.get("status")) != "check":
        return None, None
    payload = group_clip_json_dict(row.get("payload"))
    if str(payload.get("source") or "") != "telegram_private_photo":
        return None, None
    if int(payload.get("checker_chat_id") or 0) != int(MOVIE_CHECKER):
        return None, None
    if int(payload.get("checker_message_id") or 0) != int(checker_message.message_id):
        return None, None
    if payload.get("photo_admin_done") or payload.get("movie_order_created") or payload.get("photo_admin_touched"):
        return None, None
    logging.info("PHOTO MOVIE CHECKER TASK LOADED source=%s task=%s", source, task_id)
    return row, payload


def photo_system_mark_admin_touched(task_id):
    """Atomically claim the exact photo task; use Back only if absent in All Chat.

    Database connection/query failures do not trigger a Back write. The UUID,
    source marker and Movie Checker message identity are validated before this
    function is called by the callback handlers.
    """
    task_row, task_source = group_clip_fetch_task_with_back_fallback(
        task_id,
        required_payload_keys=["source", "photo_admin_touched", "photo_admin_timeout", "photo_forwarded_to_clip"]
    )
    if not task_row or str(task_row.get("status")) != "check":
        return False
    saved_payload = group_clip_json_dict(task_row.get("payload"))
    if str(saved_payload.get("source") or "") != "telegram_private_photo":
        return False
    if (saved_payload.get("photo_admin_touched") or saved_payload.get("photo_admin_timeout")
            or saved_payload.get("photo_forwarded_to_clip")):
        return False

    update_json = json.dumps({
        "photo_admin_touched": True,
        "photo_admin_touched_at": datetime.now(timezone.utc).isoformat()
    })

    # First attempt in All Chat. If the row exists but is already claimed,
    # do not try Back and accidentally claim an older copy.
    conn = get_all_chat_db_conn()
    cur = None
    try:
        cur = conn.cursor()
        cur.execute("""UPDATE tasks
            SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb, updated_at=NOW()
            WHERE task_id=%s
              AND status='check'
              AND COALESCE(payload->>'photo_admin_touched','false') <> 'true'
              AND COALESCE(payload->>'photo_admin_timeout','false') <> 'true'
              AND COALESCE(payload->>'photo_forwarded_to_clip','false') <> 'true'
        """, (update_json, str(task_id)))
        if cur.rowcount == 1:
            conn.commit()
            logging.info("PHOTO ADMIN TASK CLAIMED source=all_chat task=%s", task_id)
            return True
        cur.execute("SELECT 1 FROM tasks WHERE task_id=%s LIMIT 1", (str(task_id),))
        exists_in_all = cur.fetchone() is not None
        conn.commit()
        if exists_in_all:
            return False
    except Exception:
        conn.rollback()
        logging.exception("PHOTO ALL CHAT CLAIM FAILED; refusing Back fallback task=%s", task_id)
        raise
    finally:
        if cur:
            cur.close()
        conn.close()

    # All Chat is healthy and confirmed the exact UUID row is absent.
    back_conn = get_back_db_conn()
    back_cur = None
    try:
        back_cur = back_conn.cursor()
        back_cur.execute("""UPDATE tasks
            SET payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb, updated_at=NOW()
            WHERE task_id=%s
              AND status='check'
              AND COALESCE(payload->>'photo_admin_touched','false') <> 'true'
              AND COALESCE(payload->>'photo_admin_timeout','false') <> 'true'
              AND COALESCE(payload->>'photo_forwarded_to_clip','false') <> 'true'
        """, (update_json, str(task_id)))
        changed = back_cur.rowcount == 1
        back_conn.commit()
        if changed:
            logging.info("PHOTO ADMIN TASK CLAIMED source=back task=%s", task_id)
        return changed
    except Exception:
        back_conn.rollback()
        logging.exception("PHOTO BACK DB ADMIN-TOUCH FAILED task=%s", task_id)
        raise
    finally:
        if back_cur:
            back_cur.close()
        back_conn.close()


def photo_system_delete_original(payload):
    # Call only after the replacement photo/message has been sent successfully.
    user_id = int(payload.get("user_id") or 0)
    original_id = payload.get("user_photo_message_id") or payload.get("telegram_message_id")
    ack_id = payload.get("ack_message_id")
    if original_id:
        try:
            bot.delete_message(user_id, int(original_id))
        except Exception:
            logging.exception("PHOTO SYSTEM ORIGINAL PHOTO DELETE FAILED")
    if ack_id:
        try:
            bot.delete_message(int(payload.get("ack_chat_id") or user_id), int(ack_id))
        except Exception:
            logging.exception("PHOTO SYSTEM WAITING MESSAGE DELETE FAILED")


def photo_system_send_user_photo(payload, caption, reply_markup=None):
    user_id = int(payload["user_id"])
    photo_id = str(payload.get("photo_file_id") or payload.get("file_id_bot1") or "")
    original_id = int(payload.get("user_photo_message_id") or payload["telegram_message_id"])
    # Do not reply to the old photo message: it may have been deleted by an
    # earlier acknowledgement in legacy tasks. The stored file_id is the source.
    sent = bot.send_photo(
        chat_id=user_id,
        photo=photo_id,
        caption=caption,
        parse_mode="HTML",
        reply_markup=reply_markup
    )
    # Delete the original photo and waiting acknowledgement only after Telegram
    # confirms the replacement photo was successfully sent.
    photo_system_delete_original(payload)
    return sent


def photo_system_complete_checker(call, task_id, status_text):
    try:
        bot.edit_message_caption(
            chat_id=MOVIE_CHECKER,
            message_id=call.message.message_id,
            caption=(
                "<b>🖼️ PHOTO MOVIE IDENTIFICATION</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"<b>Task ID:</b> <code>{group_clip_safe(task_id)}</code>\n"
                f"<b>Status:</b> {group_clip_safe(status_text)}"
            ),
            parse_mode="HTML",
            reply_markup=None
        )
    except Exception:
        logging.exception("PHOTO SYSTEM CHECKER CAPTION UPDATE FAILED")
        try:
            bot.edit_message_reply_markup(
                chat_id=MOVIE_CHECKER,
                message_id=call.message.message_id,
                reply_markup=None
            )
        except Exception:
            logging.exception("PHOTO SYSTEM CHECKER BUTTON REMOVAL FAILED")


@bot.message_handler(
    content_types=["photo"],
    func=lambda message: bool(
        message and message.chat and message.chat.type == "private"
        and message.from_user and not message.from_user.is_bot
        and int(message.from_user.id) != int(CLIP_ADMIN_ID)
        and message.chat.id not in DONT_TALK
    )
)
def photo_system_receive_photo(message):
    user = message.from_user
    access_allowed, temporary_notice = user_access_check_media(user)
    if not access_allowed:
        if temporary_notice:
            bot.reply_to(message, USER_ACCESS_WARNING_TEXT)
        return
    try:
        if group_clip_pending_count(user.id) >= 10:
            group_clip_send_pending_limit_notice(message)
            return
    except Exception:
        logging.exception("PHOTO PENDING LIMIT PRE-CHECK FAILED")
        bot.reply_to(message, "An samu matsala wajen duba pending orders. Ka sake gwadawa anjima.")
        return
    name = photo_system_user_name(user)
    keyboard = types.InlineKeyboardMarkup()
    keyboard.row(
        types.InlineKeyboardButton("EH🎬", callback_data=f"photo_yes:{message.message_id}", style="primary"),
        types.InlineKeyboardButton("Abu daban🔄", callback_data=f"photo_other:{message.message_id}", style="success")
    )
    prompt = bot.reply_to(
        message,
        f"Malam {name}, naga ka turo hoto kuma ni ba mutum bane sanar dani. "
        "Shin hoton na wani fim ne da kake son siya?",
        reply_markup=keyboard
    )
    with _PHOTO_CONFIRM_LOCK:
        _PHOTO_CONFIRMATIONS[(int(user.id), int(message.message_id))] = {
            "message": message,
            "prompt_chat_id": int(prompt.chat.id),
            "prompt_message_id": int(prompt.message_id),
            "original_message_id": int(message.message_id),
            "processing": False
        }


def photo_system_task_save_error_notice(user_id, error, attempt_count=3):
    """Notify the configured admin when photo task persistence fails all retries."""
    details = (
        "<b>❌ PHOTO TASK DATABASE SAVE FAILED</b>\n"
        f"<b>User ID:</b> <code>{int(user_id)}</code>\n"
        f"<b>Attempts:</b> {int(attempt_count)}\n"
        f"<code>{group_clip_safe(str(error)[:3000])}</code>"
    )
    try:
        bot.send_message(int(CLIP_ADMIN_ID), details, parse_mode="HTML")
    except Exception:
        logging.exception("PHOTO TASK DB FAILURE ADMIN DEBUG SEND FAILED user=%s", user_id)


@bot.callback_query_handler(func=lambda c: bool(c.data and c.data.startswith("photo_yes:")))
def photo_system_yes_callback(call):
    if not call.message or not call.from_user:
        return
    user_id = int(call.from_user.id)
    original_id = int(call.data.split(":", 1)[1])
    entry_key = (user_id, original_id)
    with _PHOTO_CONFIRM_LOCK:
        entry = _PHOTO_CONFIRMATIONS.get(entry_key)
        if not entry:
            bot.answer_callback_query(call.id, "Wannan tambayar ta ƙare ko ba taka ba.", show_alert=True)
            return
        if entry.get("processing"):
            bot.answer_callback_query(call.id, "Ana sarrafa wannan hoton yanzu.", show_alert=True)
            return
        entry["processing"] = True
    message = entry["message"]
    copied = None
    task_id = None
    try:
        # Relay to Clip first, but DO NOT tell the customer that processing
        # started until the complete task transaction is committed in the DB.
        copied = bot.copy_message(
            chat_id=int(CLIP_CHANNEL_VIDEO),
            from_chat_id=int(message.chat.id),
            message_id=int(message.message_id),
            caption=clip_build_user_media_caption(
                message.from_user, message.caption, "PHOTO"
            ),
            parse_mode="HTML"
        )

        last_db_error = None
        for attempt in range(1, 4):
            try:
                task_id, payload = photo_system_create_task(
                    message,
                    message.photo[-1].file_id,
                    getattr(message.photo[-1], "file_unique_id", ""),
                    type("WaitingMessage", (), {"message_id": int(entry["prompt_message_id"])})(),
                    source_chat_id=int(CLIP_CHANNEL_VIDEO),
                    source_message_id=int(copied.message_id)
                )
                break
            except Exception as db_error:
                last_db_error = db_error
                logging.exception(
                    "PHOTO TASK DB SAVE ATTEMPT %s/3 FAILED user=%s",
                    attempt, user_id
                )
                if attempt < 3:
                    time.sleep(0.5)
        if not task_id:
            raise RuntimeError(
                "Photo task DB insert failed after 3 attempts: " + str(last_db_error)
            ) from last_db_error

        payload["task_id"] = task_id

        # Only after DB success may the user see the normal waiting message.
        bot.edit_message_text(
            "<b>Ok Karka damu yanzu ina bincika hoton don sanin meye acikin hoton. "
            "Ka jira minti kadan ina kan aikin🙏🥰</b>",
            chat_id=entry["prompt_chat_id"],
            message_id=entry["prompt_message_id"],
            parse_mode="HTML",
            reply_markup=None
        )
        with _PHOTO_CONFIRM_LOCK:
            _PHOTO_CONFIRMATIONS.pop(entry_key, None)
        try:
            bot.edit_message_reply_markup(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                reply_markup=None
            )
        except Exception:
            logging.exception("PHOTO CONFIRM BUTTON REMOVAL FAILED")
        bot.answer_callback_query(call.id, "An karɓi hoton. AI na bincikawa.")
    except Exception as error:
        logging.exception("PHOTO SYSTEM CONFIRM FLOW FAILED")
        if copied is not None and not task_id:
            try:
                bot.delete_message(int(CLIP_CHANNEL_VIDEO), int(copied.message_id))
            except Exception:
                logging.exception("PHOTO CONFIRM FAILURE CLIP COPY CLEANUP FAILED")
        if not task_id:
            photo_system_task_save_error_notice(user_id, error, 3)
            failure_text = (
                "<b>An samu tangardar na’ura wajen karɓar hotonka. "
                "Don Allah ka sake gwadawa anjima kaɗan.</b>"
            )
            try:
                bot.edit_message_text(
                    failure_text,
                    chat_id=entry["prompt_chat_id"],
                    message_id=entry["prompt_message_id"],
                    parse_mode="HTML",
                    reply_markup=None
                )
            except Exception:
                logging.exception("PHOTO DB FAILURE USER NOTICE EDIT FAILED")
                try:
                    bot.send_message(user_id, failure_text, parse_mode="HTML")
                except Exception:
                    logging.exception("PHOTO DB FAILURE USER NOTICE SEND FAILED")
            with _PHOTO_CONFIRM_LOCK:
                _PHOTO_CONFIRMATIONS.pop(entry_key, None)
        else:
            # A task exists; do not report a DB-insert failure or delete its Clip source.
            with _PHOTO_CONFIRM_LOCK:
                _PHOTO_CONFIRMATIONS.pop(entry_key, None)
        bot.answer_callback_query(call.id, "An samu tangarda wajen karɓar hoton.", show_alert=True)


@bot.callback_query_handler(func=lambda c: bool(c.data and c.data.startswith("photo_other:")))
def photo_system_other_callback(call):
    if not call.message or not call.from_user:
        return
    user_id = int(call.from_user.id)
    original_id = int(call.data.split(":", 1)[1])
    entry_key = (user_id, original_id)
    with _PHOTO_CONFIRM_LOCK:
        entry = _PHOTO_CONFIRMATIONS.get(entry_key)
        if not entry:
            bot.answer_callback_query(call.id, "Wannan tambayar ta ƙare ko ba taka ba.", show_alert=True)
            return
    response = (
        "<b>Yi Hakuri, idan wani abu daban kakeso ka tuntubi Admin</b>\n\n"
        "<b>Ni aikina kawai kula da masu siyan fim</b>"
    )
    try:
        bot.edit_message_text(
            response,
            chat_id=entry["prompt_chat_id"],
            message_id=entry["prompt_message_id"],
            parse_mode="HTML",
            reply_markup=None
        )
        with _PHOTO_CONFIRM_LOCK:
            _PHOTO_CONFIRMATIONS.pop(entry_key, None)
        bot.answer_callback_query(call.id, "An karɓi zaɓinka.")
    except Exception:
        logging.exception("PHOTO SYSTEM OTHER RESPONSE EDIT FAILED")
        bot.answer_callback_query(call.id, "An kasa gyara sakon. Ka sake gwadawa.", show_alert=True)



@bot.callback_query_handler(func=lambda c: bool(c.data and c.data.startswith("photo_film:")))
def photo_system_film_callback(call):
    if not call.message or int(call.message.chat.id) != int(MOVIE_CHECKER) or not call.from_user:
        bot.answer_callback_query(call.id, "A MOVIE_CHECKER kawai.", show_alert=True)
        return
    task_id = call.data.split(":", 1)[1]
    row, payload = photo_system_get_open_task(task_id, call.message)
    if not row:
        bot.answer_callback_query(call.id, "Wannan aikin ya ƙare ko bai dace ba.", show_alert=True)
        return
    if not photo_system_mark_admin_touched(task_id):
        bot.answer_callback_query(call.id, "An riga an tura wannan hoton zuwa Clip ko aikin ya ƙare.", show_alert=True)
        return
    operator_id = int(call.from_user.id)
    with _PHOTO_LOCK:
        if task_id in _PHOTO_TASK_LOCKS or operator_id in _PHOTO_ADMIN_SESSIONS:
            bot.answer_callback_query(call.id, "Kana da wani aikin Photo da kake yi.", show_alert=True)
            return
        _PHOTO_TASK_LOCKS[task_id] = operator_id
        _PHOTO_ADMIN_SESSIONS[operator_id] = {
            "task_id": task_id, "payload": payload,
            "checker_message_id": int(call.message.message_id),
            "stage": "awaiting_title", "files": []
        }
    bot.answer_callback_query(call.id, "An buɗe aikin.")
    bot.send_message(
        MOVIE_CHECKER,
        "🎬 PHOTO MOVIE CHECK\n\n"
        "Ka turo sunan fim idan yana cikin items.\n"
        "Idan ba ka same shi ba, ka turo video/file ɗin fim ɗin.\n"
        f"Task: <code>{group_clip_safe(task_id)}</code>",
        parse_mode="HTML"
    )


@bot.callback_query_handler(func=lambda c: bool(c.data and c.data.startswith("photo_none:")))
def photo_system_none_callback(call):
    if not call.message or int(call.message.chat.id) != int(MOVIE_CHECKER):
        bot.answer_callback_query(call.id, "A MOVIE_CHECKER kawai.", show_alert=True)
        return
    task_id = call.data.split(":", 1)[1]
    row, payload = photo_system_get_open_task(task_id, call.message)
    if not row:
        bot.answer_callback_query(call.id, "Wannan aikin ya ƙare.", show_alert=True)
        return
    if not photo_system_mark_admin_touched(task_id):
        bot.answer_callback_query(call.id, "An riga an tura wannan hoton zuwa Clip ko aikin ya ƙare.", show_alert=True)
        return
    try:
        photo_system_send_user_photo(
            payload,
            "<b>Na duba hoton da ka turo amma Gaskiya na riga na duba fina finan da suke bangarena ban samu fim din ba.</b>\n\n"
            "<b>Amma ka dan kara jira kadan domin na aika hoton zuwa ga Admin domin ya duba maka fim din.</b>"
        )
        photo_system_update_task(task_id, {"photo_admin_done": True, "photo_admin_outcome": "not_available"}, status="completed")
        photo_system_complete_checker(call, task_id, "❌ NOT AVAILABLE")
        bot.answer_callback_query(call.id, "An aika sakon ga customer.")
    except Exception:
        logging.exception("PHOTO SYSTEM NOT-AVAILABLE RESPONSE FAILED")
        bot.answer_callback_query(call.id, "An kasa aika sakon. Ba a goge hoton customer ba.", show_alert=True)


@bot.callback_query_handler(func=lambda c: bool(c.data and c.data.startswith("photo_noimfor:")))
def photo_system_noimfor_callback(call):
    if not call.message or int(call.message.chat.id) != int(MOVIE_CHECKER):
        bot.answer_callback_query(call.id, "A MOVIE_CHECKER kawai.", show_alert=True)
        return
    task_id = call.data.split(":", 1)[1]
    row, payload = photo_system_get_open_task(task_id, call.message)
    if not row:
        bot.answer_callback_query(call.id, "Wannan aikin ya ƙare.", show_alert=True)
        return
    if not photo_system_mark_admin_touched(task_id):
        bot.answer_callback_query(call.id, "An riga an fara wannan aikin ko ya ƙare.", show_alert=True)
        return
    try:
        photo_system_send_user_photo(
            payload,
            "<b>Gaskiya Oga wannan hoton daka turo sam bashi da wata makama da zan iya gano wanne fim ne</b>\\n\\n"
            "<b>Kayi hakuri ka turo min cikakken video dinsa na duba.</b>"
        )
        photo_system_update_task(
            task_id,
            {"photo_admin_done": True, "photo_admin_outcome": "no_information"},
            status="completed"
        )
        photo_system_complete_checker(call, task_id, "NO INFORMATION")
        bot.answer_callback_query(call.id, "An aika sakon No Imfor ga customer.")
    except Exception:
        logging.exception("PHOTO SYSTEM NO-IMFOR RESPONSE FAILED")
        bot.answer_callback_query(
            call.id, "An kasa aika sakon. Ba a goge hoton customer ba.", show_alert=True
        )


@bot.callback_query_handler(func=lambda c: bool(c.data and c.data.startswith("photo_unreleased:")))
def photo_system_unreleased_callback(call):
    if not call.message or int(call.message.chat.id) != int(MOVIE_CHECKER):
        bot.answer_callback_query(call.id, "A MOVIE_CHECKER kawai.", show_alert=True)
        return
    task_id = call.data.split(":", 1)[1]
    row, payload = photo_system_get_open_task(task_id, call.message)
    if not row:
        bot.answer_callback_query(call.id, "Wannan aikin ya ƙare.", show_alert=True)
        return
    if not photo_system_mark_admin_touched(task_id):
        bot.answer_callback_query(call.id, "An riga an tura wannan hoton zuwa Clip ko aikin ya ƙare.", show_alert=True)
        return
    try:
        photo_system_send_user_photo(
            payload,
            "Wannan fim da kake nema Gaskiya ahalin yanzu bai fito ba.\n"
            "Mun gode da Kasancewa da AlgaitaBot🥰🙏"
        )
        photo_system_update_task(task_id, {"photo_admin_done": True, "photo_admin_outcome": "not_released"}, status="completed")
        photo_system_complete_checker(call, task_id, "NOT RELEASED")
        bot.answer_callback_query(call.id, "An sanar da customer.")
    except Exception:
        logging.exception("PHOTO SYSTEM UNRELEASED RESPONSE FAILED")
        bot.answer_callback_query(call.id, "An kasa aika sakon. Ba a goge hoton customer ba.", show_alert=True)


@bot.callback_query_handler(func=lambda c: bool(c.data and c.data.startswith("photo_leave:")))
def photo_system_leave_callback(call):
    if not call.message or int(call.message.chat.id) != int(MOVIE_CHECKER):
        bot.answer_callback_query(call.id, "A MOVIE_CHECKER kawai.", show_alert=True)
        return
    task_id = call.data.split(":", 1)[1]
    row, payload = photo_system_get_open_task(task_id, call.message)
    if not row:
        bot.answer_callback_query(call.id, "Wannan aikin ya ƙare.", show_alert=True)
        return
    if not photo_system_mark_admin_touched(task_id):
        bot.answer_callback_query(call.id, "An riga an tura wannan hoton zuwa Clip ko aikin ya ƙare.", show_alert=True)
        return
    full_name = " ".join(x for x in (
        str(payload.get("first_name") or "").strip(),
        str(payload.get("last_name") or "").strip()
    ) if x) or "Malam"
    try:
        photo_system_send_user_photo(
            payload,
            f"Malam {group_clip_safe(full_name)} \n"
            "Na duba hoton kuma gaskiya wannan ya fita daga hurumina\n"
            "Kasani ni ba mutum bane akwai aiyuka da aka kayyade zanyi, Don haka tintubi ADMIN"
        )
        photo_system_update_task(task_id, {"photo_admin_done": True, "photo_admin_outcome": "outside_scope"}, status="completed")
        photo_system_complete_checker(call, task_id, "OUTSIDE SCOPE")
        bot.answer_callback_query(call.id, "An sanar da customer.")
    except Exception:
        logging.exception("PHOTO SYSTEM LEAVE RESPONSE FAILED")
        bot.answer_callback_query(call.id, "An kasa aika sakon. Ba a goge hoton customer ba.", show_alert=True)


def photo_system_finish_order(operator_id, session, movie_title, amount, source, selected_items=None, uploaded_files=None):
    task_id = str(session["task_id"])
    payload = dict(session["payload"])
    payload["checker_message_id"] = int(session["checker_message_id"])
    order_id, amount, group_key = group_clip_ai_review_create_order(
        task_id=task_id,
        payload=payload,
        movie_title=movie_title,
        amount=amount,
        source=source,
        selected_items=selected_items,
        uploaded_files=uploaded_files
    )
    payment_url = group_clip_create_payment_link(
        int(payload["user_id"]), order_id, amount, str(movie_title)
    )
    keyboard = types.InlineKeyboardMarkup()
    keyboard.add(types.InlineKeyboardButton(
        "💳 Pay ₦%s" % f"{int(amount):,}", url=payment_url, style="primary"
    ))
    keyboard.add(types.InlineKeyboardButton(
        "👛 Pay with Wallet", callback_data=f"walletpay:{order_id}", style="success"
    ))
    company_items = selected_items or [
        {"title": movie_title, "file_id": x.get("file_id"), "file_name": x.get("file_name", "")}
        for x in (uploaded_files or [])
    ]
    company = group_clip_company_label(movie_title, company_items)
    caption = group_clip_payment_caption(amount, company)
    group_clip_delete_previous_order_message(order_id, int(payload["user_id"]))
    sent = photo_system_send_user_photo(payload, caption, reply_markup=keyboard)
    group_clip_save_order_message(order_id, int(payload["user_id"]), sent)

    photo_system_update_task(task_id, {
        "bot1_delivered": True,
        "movie_order_created": True,
        "bot_order_id": str(order_id),
        "order_message_chat_id": int(payload["user_id"]),
        "order_message_id": int(sent.message_id),
        "manual_review_payment_sent": True,
        "photo_admin_done": True
    }, status="completed")
    try:
        bot.edit_message_caption(
            chat_id=MOVIE_CHECKER,
            message_id=int(session["checker_message_id"]),
            caption=(
                "<b>🖼️ PHOTO MOVIE ORDER — PENDING PAYMENT</b>\n"
                "━━━━━━━━━━━━━━━━━━━━\n"
                f"<b>User ID:</b> <code>{int(payload['user_id'])}</code>\n"
                f"<b>Movie:</b> {group_clip_safe(movie_title)}\n"
                f"<b>Order ID:</b> <code>{group_clip_safe(order_id)}</code>\n"
                f"<b>Amount:</b> ₦{int(amount):,}\n"
                "<b>Status:</b> ⏳ PENDING PAYMENT"
            ),
            parse_mode="HTML",
            reply_markup=None
        )
    except Exception:
        logging.exception("PHOTO SYSTEM ORDER CHECKER UPDATE FAILED")
    with _PHOTO_LOCK:
        _PHOTO_ADMIN_SESSIONS.pop(int(operator_id), None)
        _PHOTO_TASK_LOCKS.pop(task_id, None)
    bot.send_message(MOVIE_CHECKER, f"✅ An aika Pay Now ga customer.\n🎬 {movie_title}\n💰 ₦{int(amount):,}\n🆔 {order_id}")


@bot.message_handler(
    content_types=["video", "document"],
    func=lambda m: bool(
        m and m.chat and int(m.chat.id) == int(MOVIE_CHECKER)
        and m.from_user and int(m.from_user.id) in _PHOTO_ADMIN_SESSIONS
    )
)
def photo_system_admin_receive_file(message):
    operator_id = int(message.from_user.id)
    session = _PHOTO_ADMIN_SESSIONS.get(operator_id)
    if not session:
        return
    if message.video:
        file_id = message.video.file_id
        file_name = getattr(message.video, "file_name", None) or "movie_video.mp4"
    elif message.document:
        file_id = message.document.file_id
        file_name = message.document.file_name or "movie_file"
        if not (message.document.mime_type or "").lower().startswith("video/"):
            bot.reply_to(message, "A tura video file ne kawai.")
            return
    else:
        return
    session["files"].append({"file_id": file_id, "file_name": file_name, "file_type": "video"})
    session["stage"] = "awaiting_title_price"
    bot.send_message(
        MOVIE_CHECKER,
        "An karɓi file. Yanzu ka turo sunan fim da farashi a layi biyu:\n\n"
        "<code>JARABA\n200</code>",
        parse_mode="HTML"
    )


@bot.message_handler(
    content_types=["text"],
    func=lambda m: bool(
        m and m.chat and int(m.chat.id) == int(MOVIE_CHECKER)
        and m.from_user and int(m.from_user.id) in _PHOTO_ADMIN_SESSIONS
    )
)
def photo_system_admin_receive_text(message):
    operator_id = int(message.from_user.id)
    session = _PHOTO_ADMIN_SESSIONS.get(operator_id)
    if not session:
        return
    value = (message.text or "").strip()
    if value.casefold() in ("soke", "cancel", "/cancel"):
        task_id = str(session["task_id"])
        with _PHOTO_LOCK:
            _PHOTO_ADMIN_SESSIONS.pop(operator_id, None)
            _PHOTO_TASK_LOCKS.pop(task_id, None)
        bot.reply_to(message, "An soke aikin Photo. Babu order da aka kirkira.")
        return

    if session.get("stage") == "awaiting_title":
        if str(session.get("payload", {}).get("photo_ai_match_type") or "").casefold() == "localized_company_title":
            required_company = str(session.get("payload", {}).get("photo_ai_company") or "").strip()
            selected, reason = group_clip_find_items_by_title_and_company(value, required_company)
        else:
            selected, reason = group_clip_ai_review_find_items_by_title(value)
        if selected and reason == "matched":
            try:
                photo_system_finish_order(
                    operator_id, session, value, int(selected["price"]),
                    "items_title", selected_items=selected["items"]
                )
            except Exception:
                logging.exception("PHOTO SYSTEM ITEMS ORDER FAILED")
                bot.reply_to(message, "An samu matsala wajen kirkirar order. Ba a goge hoton customer ba.")
            return
        session["movie_title"] = value
        session["stage"] = "awaiting_file"
        bot.reply_to(
            message,
            "Ban samu matching title mai inganci a items ba. Ka turo video/file ɗin fim ɗin."
        )
        return

    if session.get("stage") == "awaiting_title_price":
        parts = [x.strip() for x in value.splitlines() if x.strip()]
        if len(parts) != 2 or not parts[1].isdigit() or int(parts[1]) <= 0:
            bot.reply_to(message, "Ka turo sunan fim da farashi a layi biyu:\nJARABA\n200")
            return
        if not session.get("files"):
            bot.reply_to(message, "Sai ka fara turo video/file kafin title da price.")
            return
        try:
            photo_system_finish_order(
                operator_id, session, parts[0], int(parts[1]),
                "operator_files", uploaded_files=session["files"]
            )
        except Exception:
            logging.exception("PHOTO SYSTEM UPLOADED FILE ORDER FAILED")
            bot.reply_to(message, "An samu matsala wajen kirkirar order. Ba a goge hoton customer ba.")


def photo_system_timeout_worker():
    # Keep the timeout system available but inactive while the setting is 0.
    if int(PHOTO_CHECK_TIMEOUT_SECONDS or 0) <= 0:
        logging.info("PHOTO SYSTEM TIMEOUT WORKER DISABLED (PHOTO_CHECK_TIMEOUT_SECONDS=0)")
        return
    while True:
        try:
            conn = get_all_chat_db_conn()
            cur = None
            try:
                cur = conn.cursor(cursor_factory=RealDictCursor)
                cur.execute("""
                    SELECT task_id, payload
                    FROM tasks
                    WHERE status='check'
                      AND task_type='movie_identification'
                      AND COALESCE(payload->>'source','')='telegram_private_photo'
                      AND COALESCE(payload->>'photo_admin_done','false') <> 'true'
                      AND COALESCE(payload->>'photo_admin_touched','false') <> 'true'
                      AND COALESCE(payload->>'photo_forwarded_to_clip','false') <> 'true'
                      AND created_at <= NOW() - (%s * INTERVAL '1 second')
                    ORDER BY created_at ASC
                    LIMIT 25
                    FOR UPDATE SKIP LOCKED
                """, (int(PHOTO_CHECK_TIMEOUT_SECONDS),))
                rows = cur.fetchall() or []
                forwarded = 0

                for row in rows:
                    task_id = str(row.get("task_id"))
                    payload = group_clip_json_dict(row.get("payload"))

                    # Recheck the decision markers while holding the task row lock.
                    if (payload.get("photo_admin_done")
                            or payload.get("photo_admin_touched")
                            or payload.get("photo_forwarded_to_clip")):
                        continue

                    user_name = " ".join(
                        x for x in (
                            str(payload.get("first_name") or "").strip(),
                            str(payload.get("last_name") or "").strip()
                        ) if x
                    ) or "Unknown"
                    username = (
                        "@" + str(payload.get("username"))
                        if payload.get("username") else "Babu username"
                    )
                    original_caption = str(payload.get("caption") or "")
                    clip_caption = (
                        "<b>PHOTO DAGA USER — ADMIN BAI DUBA CIKIN MINTI 30 BA</b>\\n"
                        "━━━━━━━━━━━━━━━━━━━━\\n"
                        f"<b>Suna:</b> {group_clip_safe(user_name)}\\n"
                        f"<b>Username:</b> {group_clip_safe(username)}\\n"
                        f"<b>User ID:</b> <code>{int(payload.get('user_id') or row.get('user_id') or 0)}</code>"
                    )
                    if original_caption:
                        clip_caption += f"\\n\\n<b>Caption na user:</b> {group_clip_safe(original_caption)}"
                    clip_caption = clip_caption[:1024]

                    photo_file_id = str(
                        payload.get("photo_file_id")
                        or payload.get("file_id_bot1")
                        or ""
                    )
                    if not photo_file_id:
                        logging.error("PHOTO TIMEOUT: task %s has no photo file_id; keeping status=check", task_id)
                        continue

                    # Forward the photo first. Only a successful Telegram send permits pending.
                    sent = bot.send_photo(
                        chat_id=CLIP_CHANNEL_VIDEO,
                        photo=photo_file_id,
                        caption=clip_caption,
                        parse_mode="HTML"
                    )

                    payload_update = {
                        "photo_admin_timeout": True,
                        "photo_admin_timeout_at": datetime.now(timezone.utc).isoformat(),
                        "photo_forwarded_to_clip": True,
                        "photo_clip_chat_id": int(CLIP_CHANNEL_VIDEO),
                        "photo_clip_message_id": int(sent.message_id),
                        "telegram_chat_id": int(CLIP_CHANNEL_VIDEO),
                        "telegram_message_id": int(sent.message_id),
                        "source_chat_id": int(CLIP_CHANNEL_VIDEO),
                        "source_message_id": int(sent.message_id),
                        "file_type": "photo",
                        "file_id_bot1": photo_file_id
                    }
                    cur.execute("""
                        UPDATE tasks
                        SET status='pending',
                            updated_at=NOW(),
                            payload=COALESCE(payload,'{}'::jsonb)||%s::jsonb
                        WHERE task_id=%s
                          AND status='check'
                          AND COALESCE(payload->>'photo_admin_touched','false') <> 'true'
                    """, (json.dumps(payload_update), task_id))
                    if cur.rowcount:
                        forwarded += 1
                    else:
                        logging.warning(
                            "PHOTO TIMEOUT: task %s was no longer eligible after Clip delivery",
                            task_id
                        )

                conn.commit()
                if forwarded:
                    logging.info(
                        "PHOTO SYSTEM TIMEOUT: %s photos forwarded to Clip and tasks moved check -> pending",
                        forwarded
                    )
            except Exception:
                conn.rollback()
                raise
            finally:
                if cur:
                    cur.close()
                conn.close()
        except Exception:
            logging.exception("PHOTO SYSTEM TIMEOUT WORKER FAILED")
        time.sleep(PHOTO_CHECK_POLL_SECONDS)


def photo_system_start_timeout_worker():
    global _PHOTO_TIMEOUT_THREAD_STARTED
    # 0 means the feature remains installed but is not started.
    if int(PHOTO_CHECK_TIMEOUT_SECONDS or 0) <= 0:
        logging.info("PHOTO SYSTEM TIMEOUT NOT STARTED (disabled setting)")
        return
    if _PHOTO_TIMEOUT_THREAD_STARTED:
        return
    thread = threading.Thread(
        target=photo_system_timeout_worker,
        name="photo-system-timeout",
        daemon=True
    )
    thread.start()
    _PHOTO_TIMEOUT_THREAD_STARTED = True


photo_system_start_timeout_worker()


# ============================================================
# END PHOTO RECEIVER SYSTEM
# PRIVATE DM ONLY
# ============================================================

#END
#END




# ============================================================
# BACK DB AUTOMATIC BACKUP SCHEDULER
# Keep Backupfile.py in the same deployment directory.
# The scheduler is disabled if BACKUP_HOUR and BACKUP_MINS are both 0.
# ============================================================
try:
    from Backupfile import start_backup_scheduler

    start_backup_scheduler(
        bot,
        globals().get("ALL_CHAT_DATABASE_URL"),
        globals().get("BACK_DB_URL")
    )
except Exception:
    logging.exception(
        "BACK DB AUTOMATIC BACKUP SCHEDULER COULD NOT START. "
        "Check Backupfile.py settings and database URLs."
    )




#END

















# END BOT 1 VIDEO & PHOTO RECEIVER
# ============================================================


import time
import re
import difflib
from telebot.apihelper import ApiTelegramException


# =============================================================
# SMART DELIVERY NAME SYSTEM
# =============================================================

# Kamfanonin da bot zai gane idan sun bayyana a filename/title.
SMART_KNOWN_COMPANIES = (
    "YSF ZAMANI",
    "SS RECORD",
    "ALGAITA",
    "FIKIRA",
    "SULTAN",
    "MEGA",
)


def smart_clean_spaces(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def smart_normalize(text):
    text = str(text or "").upper()
    text = re.sub(r"[^A-Z0-9]+", " ", text)
    return smart_clean_spaces(text)


def smart_is_number_token(token):
    return bool(re.fullmatch(r"\d+(?:[.,]\d+)?", token or ""))


def smart_remove_phone_numbers(text):
    """
    Yana cire phone numbers kamar:
    08035227550
    +2348035227550
    0803 522 7550
    """
    return re.sub(
        r"(?<!\d)(?:\+?\d[\d\s().-]{8,}\d)(?!\d)",
        " ",
        str(text or "")
    )


# =============================================================
# READ ADMIN TITLE
# =============================================================

def smart_extract_admin_meta(admin_title):

    raw = smart_clean_spaces(admin_title)
    working = raw
    company = None

    # ---------------------------------------------------------
    # 1. COMPANY A CIKIN ( )
    #
    # Misali:
    # KOGIN JINI 19,20,21 (Gwani)
    # HARGITSI (Sultan)
    # ---------------------------------------------------------

    paren_matches = re.findall(r"\(([^()]*)\)", working)

    for value in reversed(paren_matches):

        value = smart_clean_spaces(value)

        if value and not re.fullmatch(r"[\d,\- ]+", value):
            company = value
            break

    # Cire parentheses daga title
    working = re.sub(
        r"\s*\([^)]*\)",
        " ",
        working
    )

    # ---------------------------------------------------------
    # 2. COMPANY TA "FROM"
    #
    # Misali:
    # Hargitsi 2026 From Fikira
    # ---------------------------------------------------------

    from_match = re.search(
        r"\bFROM\s+(.+?)\s*$",
        working,
        flags=re.IGNORECASE
    )

    if from_match:

        candidate = smart_clean_spaces(
            from_match.group(1)
        )

        if candidate:
            company = candidate

            working = working[:from_match.start()]

    # ---------------------------------------------------------
    # 3. SANANNUN COMPANY NAMES
    # ---------------------------------------------------------

    for known in sorted(
        SMART_KNOWN_COMPANIES,
        key=len,
        reverse=True
    ):

        if re.search(
            rf"\b{re.escape(known)}\b",
            working,
            flags=re.IGNORECASE
        ):

            company = known

            working = re.sub(
                rf"\b{re.escape(known)}\b",
                " ",
                working,
                flags=re.IGNORECASE
            )

            break

    # ---------------------------------------------------------
    # 4. GANO EPISODE NUMBERS DAGA ADMIN TITLE
    #
    # Misali:
    # Kogin Jini 19,20,21
    #
    # zai bada:
    # [19,20,21]
    # ---------------------------------------------------------

    episode_numbers = [
        int(x)
        for x in re.findall(
            r"(?<!\d)(\d{1,3})(?!\d)",
            raw
        )
        if not (1900 <= int(x) <= 2100)
    ]

    # ---------------------------------------------------------
    # 5. IDAN ADMIN YA BA DA EPISODES DA YAWA
    #
    # Kogin Jini 19,20,21
    #
    # muna cire lambobin daga base title.
    # ---------------------------------------------------------

    if len(episode_numbers) >= 2:

        working = re.sub(
            r"(?<!\d)"
            r"\d{1,3}"
            r"(?:\s*[,/&-]\s*\d{1,3})+"
            r"(?!\d)",
            " ",
            working
        )

    # ---------------------------------------------------------
    # 6. LAST NON-NUMERIC WORD = COMPANY
    #
    # Misali:
    # Hargitsi Sultan
    #
    # -> Hargitsi
    # -> Sultan
    #
    # Amma:
    # Hargitsi 2026
    #
    # -> babu company
    # ---------------------------------------------------------

    if not company:

        tokens = smart_clean_spaces(
            working
        ).split()

        if (
            len(tokens) >= 2
            and not smart_is_number_token(tokens[-1])
        ):

            company = tokens[-1]

            working = " ".join(
                tokens[:-1]
            )

    base_title = smart_clean_spaces(
        working
    )

    return {
        "raw": raw,
        "base_title": base_title,
        "company": company,
        "episodes": episode_numbers,
    }


# =============================================================
# READ ORIGINAL FILE NAME
# =============================================================

def smart_extract_original_meta(file_name):

    # Cire extension
    raw = re.sub(
        r"\.[A-Za-z0-9]{2,8}$",
        "",
        str(file_name or "")
    )

    working = raw

    # ---------------------------------------------------------
    # CIRE PHONE NUMBER
    # ---------------------------------------------------------

    working = smart_remove_phone_numbers(
        working
    )

    # ---------------------------------------------------------
    # CIRE TELEGRAM USERNAME
    #
    # @username
    # ---------------------------------------------------------

    working = re.sub(
        r"@\w+",
        " ",
        working
    )

    # ---------------------------------------------------------
    # GANO EPISODE NUMBER
    # ---------------------------------------------------------

    episode_numbers = [
        int(x)
        for x in re.findall(
            r"(?<!\d)(\d{1,3})(?!\d)",
            working
        )
        if not (1900 <= int(x) <= 2100)
    ]

    # ---------------------------------------------------------
    # CIRE COMPANY NAMES DAGA ORIGINAL FILE
    # ---------------------------------------------------------

    for known in sorted(
        SMART_KNOWN_COMPANIES,
        key=len,
        reverse=True
    ):

        working = re.sub(
            rf"\b{re.escape(known)}\b",
            " ",
            working,
            flags=re.IGNORECASE
        )

    # ---------------------------------------------------------
    # CIRE COMMON FILE/PROMOTIONAL WORDS
    # ---------------------------------------------------------

    working = re.sub(
        r"\b(?:"
        r"MASTER|"
        r"EP|"
        r"EPISODE|"
        r"PART|"
        r"HD|"
        r"FHD|"
        r"FULL|"
        r"WEBRIP|"
        r"WEB|"
        r"720P|"
        r"1080P|"
        r"1440P|"
        r"2160P|"
        r"4K|"
        r"UPLOADED|"
        r"FROM|"
        r"TELEGRAM"
        r")\b",
        " ",
        working,
        flags=re.IGNORECASE
    )

    # Cire episode numbers daga core text
    working = re.sub(
        r"(?<!\d)\d{1,3}(?!\d)",
        " ",
        working
    )

    core = smart_clean_spaces(
        working
    )

    return {
        "raw": raw,
        "core": core,
        "episodes": episode_numbers,
    }


# =============================================================
# MATCH ADMIN NAME DA ORIGINAL FILE NAME
# =============================================================

def smart_titles_match(admin_base, original_core):

    a = smart_normalize(admin_base)
    b = smart_normalize(original_core)

    if not a or not b:
        return False

    # Exact match
    if a == b:
        return True

    a_tokens = set(a.split())
    b_tokens = set(b.split())

    # Misali:
    # KOGIN JINI
    # KOGIN_JINI_
    if (
        len(a_tokens) >= 2
        and a_tokens.issubset(b_tokens)
    ):
        return True

    # Fuzzy matching
    ratio = difflib.SequenceMatcher(
        None,
        a,
        b
    ).ratio()

    return ratio >= 0.72


# =============================================================
# BUILD FINAL USER DELIVERY CAPTION
# =============================================================

def smart_build_delivery_caption(
    admin_title,
    original_file_name,
    item_index,
    total_items
):

    admin = smart_extract_admin_meta(
        admin_title
    )

    original = smart_extract_original_meta(
        original_file_name
    )

    base_title = (
        admin["base_title"]
        or smart_clean_spaces(admin_title)
    )

    company = admin["company"]

    episode = None

    # =========================================================
    # STEP 1
    #
    # IDAN ORIGINAL FILE NAME YA MATCH ADMIN TITLE
    # =========================================================

    if smart_titles_match(
        base_title,
        original["core"]
    ):

        if admin["episodes"]:

            for number in original["episodes"]:

                if number in admin["episodes"]:

                    episode = number
                    break

        if (
            episode is None
            and original["episodes"]
        ):

            episode = original["episodes"][0]

    # =========================================================
    # STEP 2
    #
    # IDAN ORIGINAL FILE NAME BAI MATCH ADMIN BA
    # =========================================================

    if (
        episode is None
        and admin["episodes"]
    ):

        if (
            len(admin["episodes"]) == total_items
            and 0 <= item_index < len(admin["episodes"])
        ):

            episode = admin["episodes"][
                item_index
            ]

    # =========================================================
    # BUILD FINAL NAME (IDAN FIM 1 NE KO FIYE DA HAKA)
    # =========================================================

    final_parts = [
        base_title
    ]

    if episode is not None:

        if not re.search(
            rf"(?<!\d){episode}(?!\d)",
            base_title
        ):

            final_parts.append(
                str(episode)
            )

    if company:

        final_parts.append(
            company
        )

    final_title = smart_clean_spaces(
        " ".join(final_parts)
    ).upper()

    comp_upper = str(company or "").upper()
    if "SULTAN" in comp_upper:
        suffix = "MASTER"
    else:
        suffix = "DUBSTUDIO"

    return (
        f"{final_title} {suffix}\n"
        f"Uploader From @Algaitabot Telegram"
    )


# =============================================================
# DELIVERY
# =============================================================

@bot.callback_query_handler(
    func=lambda c: c.data.startswith("deliver:")
)
def deliver_items(call):

    user_id = call.from_user.id

    try:
        _, order_id = call.data.split(":", 1)

    except:
        bot.answer_callback_query(
            call.id,
            "Invalid order information."
        )
        return

    conn = get_conn()
    cur = conn.cursor()

    # =========================================================
    # CHECK ORDER
    # =========================================================

    cur.execute(
        "SELECT paid FROM orders WHERE id=%s AND user_id=%s",
        (order_id, user_id)
    )

    row = cur.fetchone()

    if not row or row[0] != 1:

        cur.close()
        conn.close()

        bot.answer_callback_query(
            call.id,
            "Your payment has not been confirmed yet."
        )

        return

    # =========================================================
    # PREVENT RESEND
    # =========================================================

    cur.execute(
        "SELECT 1 FROM user_movies WHERE order_id=%s LIMIT 1",
        (order_id,)
    )

    if cur.fetchone():

        cur.close()
        conn.close()

        kb = InlineKeyboardMarkup()

        kb.add(
            InlineKeyboardButton(
                "PAID MOVIES",
                callback_data="my_movies"
            )
        )

        bot.send_message(
            user_id,
            "You have already received this movie.\n\n"
            "You can download it again from Paid Movies.",
            reply_markup=kb
        )

        return

    # Remove popup
    bot.answer_callback_query(call.id)

    # =========================================================
    # LOADING MESSAGE
    # =========================================================

    try:

        bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text="⏳ Loading..."
        )

        time.sleep(1.0)

    except Exception as e:

        print(
            f"Error editing loading message: {e}"
        )

    # =========================================================
    # FETCH ITEMS
    # =========================================================

    cur.execute(
        """
        SELECT
            oi.item_id,
            oi.file_id,
            i.title,
            i.file_name
        FROM order_items oi
        JOIN items i
            ON i.id = oi.item_id
        WHERE oi.order_id=%s
        """,
        (order_id,)
    )

    items = cur.fetchall()

    if not items:

        cur.close()
        conn.close()

        try:

            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="Delivery Error ❌😓\nPLEASE CONTACT ADMIN"
            )

        except:
            pass

        bot.send_message(
            user_id,
            "Order items not found."
        )

        return

    # =========================================================
    # TSARA FIM DIN IDAN SUN FI GUDA DAYA (SORTING BY EPISODE)
    # =========================================================

    processed_items = []

    for item in items:
        item_id = item[0]
        file_id = item[1]
        admin_title = item[2]
        original_file_name = item[3]

        ep_nums = [
            int(x) for x in re.findall(r"(?<!\d)(\d{1,3})(?!\d)", original_file_name or "")
            if not (1900 <= int(x) <= 2100)
        ]

        if not ep_nums and admin_title:
            ep_nums = [
                int(x) for x in re.findall(r"(?<!\d)(\d{1,3})(?!\d)", admin_title or "")
                if not (1900 <= int(x) <= 2100)
            ]

        ep_val = ep_nums[0] if ep_nums else 999999
        processed_items.append((ep_val, item))

    if len(items) > 1:
        processed_items.sort(key=lambda x: x[0])

    sorted_items = [x[1] for x in processed_items]

    # =========================================================
    # SAFE SEND (TOWAN RETRY SAU DAYA KAFIN CONTACT ADMIN)
    # =========================================================

    def safe_send(
        chat_id,
        file_id,
        caption
    ):
        attempts = 0
        while attempts < 2:
            try:
                try:
                    return bot.send_video(
                        chat_id,
                        file_id,
                        caption=caption
                    )
                except:
                    return bot.send_document(
                        chat_id,
                        file_id,
                        caption=caption
                    )

            except ApiTelegramException as e:
                if e.error_code == 429:
                    retry = int(
                        e.result_json["parameters"][
                            "retry_after"
                        ]
                    )
                    bot.send_message(
                        chat_id,
                        "Wait...\n"
                        "Please wait, delivery will continue in a few seconds."
                    )
                    time.sleep(retry)
                    continue
                else:
                    attempts += 1
                    if attempts >= 2:
                        return None
                    time.sleep(1.0)
                    continue

            except Exception as e:
                print(
                    f"Delivery send error: {e}"
                )
                attempts += 1
                if attempts >= 2:
                    return None
                time.sleep(1.0)
                continue
        return None

    # =========================================================
    # SEND LOOP
    # =========================================================

    sent = 0
    total_items = len(sorted_items)

    for item_index, item in enumerate(sorted_items):

        item_id = item[0]
        file_id = item[1]
        admin_title = item[2]
        original_file_name = item[3]

        if not file_id:
            continue

        # =====================================================
        # PREVENT DUPLICATE ITEM DELIVERY
        # =====================================================

        cur.execute(
            """
            SELECT 1
            FROM user_movies
            WHERE user_id=%s
            AND item_id=%s
            """,
            (user_id, item_id)
        )

        if cur.fetchone():
            continue

        # =====================================================
        # SMART CAPTION (TSARIN SUNA DA FILENAME GA FIM MAI FIYAMI)
        # =====================================================

        try:
            if total_items > 1 and original_file_name:
                orig_meta = smart_extract_original_meta(original_file_name)
                admin_meta = smart_extract_admin_meta(admin_title)
                
                core_name = orig_meta["core"] if orig_meta["core"] else admin_meta["base_title"]
                comp = admin_meta["company"]
                
                episodes_found = orig_meta["episodes"]
                current_ep = episodes_found[0] if episodes_found else None
                
                if current_ep is None and admin_meta["episodes"]:
                    if 0 <= item_index < len(admin_meta["episodes"]):
                        current_ep = admin_meta["episodes"][item_index]

                parts = [core_name]
                if current_ep is not None:
                    parts.append(str(current_ep))
                if comp:
                    parts.append(comp)

                final_title = smart_clean_spaces(" ".join(parts)).upper()
                
                comp_upper = str(comp or "").upper()
                if "SULTAN" in comp_upper:
                    suffix = "MASTER"
                else:
                    suffix = "DUBSTUDIO"

                delivery_caption = (
                    f"{final_title} {suffix}\n"
                    f"Uploader From @Algaitabot Telegram"
                )
            else:
                delivery_caption = (
                    smart_build_delivery_caption(
                        admin_title=admin_title,
                        original_file_name=original_file_name,
                        item_index=item_index,
                        total_items=total_items
                    )
                )

        except Exception as e:
            print(
                f"Smart delivery name error: {e}"
            )
            fallback_title = (
                smart_clean_spaces(
                    admin_title
                ).upper()
            )
            delivery_caption = (
                f"{fallback_title} MASTER\n"
                f"Uploader From @Algaitabot Telegram"
            )

        # =====================================================
        # SEND
        # =====================================================

        msg = safe_send(
            user_id,
            file_id,
            delivery_caption
        )

        if not msg:
            continue

        # =====================================================
        # SAVE USER MOVIE
        # =====================================================

        cur.execute(
            """
            INSERT INTO user_movies
            (user_id, item_id, order_id)
            VALUES (%s,%s,%s)
            """,
            (
                user_id,
                item_id,
                order_id
            )
        )

        sent += 1

        time.sleep(1.0)

    # =========================================================
    # COMMIT
    # =========================================================

    conn.commit()

    cur.close()
    conn.close()

    # =========================================================
    # RESULT
    # =========================================================

    if sent == 0:

        try:

            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="Delivery Error ❌😓\nCONTACT ADMIN"
            )

        except Exception as e:

            print(
                f"Error editing message: {e}"
            )

        bot.send_message(
            user_id,
            "Items could not be delivered. Please CONTACT ADMIN."
        )

        return

    # =========================================================
    # SUCCESS
    # =========================================================

    try:

        bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text="Delivery Successful ✅"
        )

    except Exception as e:

        print(
            f"Error editing message: {e}"
        )

    bot.send_message(
        user_id,
        f"Your movie(s) have been delivered ({sent}).\n"
        "Thank you for your purchase."
    )

    send_feedback_prompt(
        user_id,
        order_id
    )




import time
from telebot.apihelper import ApiTelegramException

# ===============================================================
# MEMORY CACHE (DON HANA DUPLICATE BA TARE DA SABON TABLE BA)
# ===============================================================
# Wannan memory din zai rike: {user_id: set(poster_file_id1, poster_file_id2, ...)}
SENT_POSTERS_MEMORY = {}

# ===============================================================
# SYSTEM NA TURA POSTERS (SERIES TABLE KAWAI)
# ===============================================================

@bot.message_handler(commands=['posters'])
def handle_send_posters_command(message):
    admin_id = message.from_user.id

    # Tsaro: Tabbatar Admin ne kawai yake amfani da wannan command
    if admin_id != ADMIN_ID:
        bot.reply_to(message, "❌ Wannan umarni na Admin ne kawai.")
        return

    # Ciro Target User ID daga umarnin (Misali: /posters 6652361839)
    command_args = message.text.split()
    if len(command_args) < 2:
        bot.reply_to(message, "⚠️ Dan Allah shigar da User ID.\n\n**Tsarawa:** `/posters USER_ID`", parse_mode="Markdown")
        return

    target_user_id_str = command_args[1].strip()
    if not target_user_id_str.isdigit():
        bot.reply_to(message, "❌ User ID dole ne ya kasance lamba kawai.")
        return

    target_user_id = int(target_user_id_str)

    # Kirkiro wurin ajiya a Memory idan babu shi a baya ga wannan User din
    if target_user_id not in SENT_POSTERS_MEMORY:
        SENT_POSTERS_MEMORY[target_user_id] = set()

    # 1. Sanarwa ta farko ga Admin
    progress_msg = bot.send_message(
        admin_id,
        f"⏳ **An fara gudanar da aiki...**\n🎯 **Target User:** `{target_user_id}`\n🔍 Ana binciko Posters na Algaita a DB...",
        parse_mode="Markdown"
    )

    # 2. Binciko Posters daga Teburin SERIES naka na asali
    try:
        conn = get_conn()
        cur = conn.cursor()

        # Neman duk fina-finan da ke dauke da Algaita a teburin series
        cur.execute(
            "SELECT DISTINCT poster_file_id, title FROM series WHERE title ILIKE %s AND poster_file_id IS NOT NULL",
            ("%Algaita%",)
        )
        algaita_series = cur.fetchall()

        cur.close()
        conn.close()

    except Exception as e:
        bot.edit_message_text(f"❌ **Kuskuren DB:** `{e}`", admin_id, progress_msg.message_id, parse_mode="Markdown")
        return

    if not algaita_series:
        bot.edit_message_text("ℹ️ Ba a samu wani Fim ko Poster mai ɗauke da sunan **Algaita** a teburin `series` ba.", admin_id, progress_msg.message_id, parse_mode="Markdown")
        return

    # 3. SAFE SEND FUNCTION (Handling Rate Limit & User Block)
    def safe_send_photo(user_id, photo_id, caption):
        while True:
            try:
                msg = bot.send_photo(user_id, photo_id, caption=caption, parse_mode="HTML")
                return {"status": "success", "msg": msg}

            except ApiTelegramException as e:
                # Idan User ya yi Blocking
                if e.error_code in [403, 400] and ("bot was blocked" in e.description.lower() or "chat not found" in e.description.lower()):
                    return {"status": "blocked", "error": e.description}

                # Idan Telegram ya sa Rate Limit (429)
                elif e.error_code == 429:
                    retry_after = int(e.result_json.get("parameters", {}).get("retry_after", 5))
                    
                    try:
                        bot.edit_message_text(
                            f"⏸ **Telegram Rate Limit Hit!**\n"
                            f"⏳ Bot din zai jira daƙiƙa `{retry_after}s` kafin ya ci gaba...\n"
                            f"🎯 Target User: `{user_id}`",
                            admin_id,
                            progress_msg.message_id,
                            parse_mode="Markdown"
                        )
                    except:
                        pass

                    time.sleep(retry_after)
                    continue

                else:
                    return {"status": "error", "error": str(e)}

            except Exception as ex:
                return {"status": "error", "error": str(ex)}

    # 4. LOOP NA TURAWA WANDA YAKE DUBA MEMORY (NO NEW TABLE)
    total_found = len(algaita_series)
    sent_count = 0
    skipped_count = 0

    for index, (poster_file_id, title) in enumerate(algaita_series, start=1):
        
        # A. DUPLICATE CHECK: Duba cikin RAM/Memory ko an taba tura wannan poster din ga user din
        if poster_file_id in SENT_POSTERS_MEMORY[target_user_id]:
            skipped_count += 1
            continue  # Yi SKIP muddin yana cikin memory

        # B. TURA POSTER KAWAI (HOTON)
        caption_text = f"🎬 <b>{title}</b>\n\n✨ <i>Poster na Algaita Dubbing</i>"
        result = safe_send_photo(target_user_id, poster_file_id, caption_text)

        # C. HANDLING RESPONSES
        if result["status"] == "blocked":
            bot.edit_message_text(
                f"❌ **Aiki Ya Tsaya!**\n\n"
                f"User ID `{target_user_id}` ya yi **BLOCKING** ɗin bot ɗin.\n"
                f"📊 **Sakamako:** An tura `{sent_count}` / Anyi Skip `{skipped_count}`.",
                admin_id,
                progress_msg.message_id,
                parse_mode="Markdown"
            )
            return

        elif result["status"] == "error":
            print(f"Failed to send poster: {result['error']}")
            continue

        elif result["status"] == "success":
            sent_count += 1

            # D. ADANA FILE_ID A MEMORY KAWAI (RAM)
            SENT_POSTERS_MEMORY[target_user_id].add(poster_file_id)

            # E. UPDATE PROGRESS MESSAGE TO ADMIN
            if sent_count % 2 == 0 or index == total_found:
                try:
                    bot.edit_message_text(
                        f"🚀 **Ana Turawa User Posters...**\n\n"
                        f"👤 **Target User:** `{target_user_id}`\n"
                        f"📸 **An Tura:** `{sent_count}`\n"
                        f"⏭ **An Yi Skip (In Memory):** `{skipped_count}`\n"
                        f"📊 **Binciken DB:** `{index}/{total_found}`",
                        admin_id,
                        progress_msg.message_id,
                        parse_mode="Markdown"
                    )
                except:
                    pass

            # Katsewa kadan saboda safe spacing
            time.sleep(1.2)

    # 5. FINAL REPORT TO ADMIN
    bot.edit_message_text(
        f"🎉 **Kammalawa LAFIYA!**\n\n"
        f"👤 **User ID:** `{target_user_id}`\n"
        f"✅ **Sabbin Posters da aka Tura:** `{sent_count}`\n"
        f"🔄 **Tsoffin Posters (Skipped In-Memory):** `{skipped_count}`\n"
        f"📁 **Jimillar Algaita Posters a DB:** `{total_found}`",
        admin_id,
        progress_msg.message_id,
        parse_mode="Markdown"
    )




@bot.callback_query_handler(func=lambda call: call.data.startswith("view_cb_bal:"))
def callback_view_wallet_balance(call):
    try:
        # 1. Tabbatar Telegram ta samu kiran button
        bot.answer_callback_query(call.id)
        
        user_id = call.from_user.id

        # 2. Bude haɗin Database na WALLET (daidai da screenshots dinki)
        wallet_conn = get_wallet_conn()
        wallet_cur = wallet_conn.cursor()

        # 3. Zako CIKAKKEN BALANCE daga wallet_balance table
        wallet_cur.execute(
            "SELECT balance FROM wallet_balance WHERE user_id = %s", 
            (user_id,)
        )
        row = wallet_cur.fetchone()

        total_balance = row[0] if row else 0

        # Rufe Database na wallet
        wallet_cur.close()
        wallet_conn.close()

        # 4. Rubutun saƙon da zai canza zuwa gare shi
        edited_text = (
            f"💳 **YOUR AVAILABLE BALANCE**\n\n"
            f"Balance: ₦{total_balance}\n\n"
            f"Buy more movie to get more reward💰😊"
        )

        # 5. Yanzu sai a yi Edit ɗin saƙon
        bot.edit_message_text(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            text=edited_text,
            parse_mode="Markdown"
        )

    except Exception as e:
        print(f"Kuskure wajen duba wallet balance: {e}")

from telebot import types

# Dictionary don riƙe fayil da state na lokaci kalilan (Memory)
user_matsala_state = {}

# 1. COMMAND: /matsala
@bot.message_handler(commands=['matsala'])
def handle_matsala_command(message):
    chat_id = message.chat.id
    # Shiga yanayin jiran fayil
    user_matsala_state[chat_id] = {'step': 'WAITING_FOR_FILE'}
    
    bot.send_message(
        chat_id,
        "⚠️ **Akin Gyara Matsala (Customer Support)**\n\n"
        "Turo fayil ko video ɗin da kake so a turawa abokin ciniki...",
        parse_mode="Markdown"
    )

# 2. HANDLER: Karɓar File ko Video
@bot.message_handler(
    content_types=['document', 'video'], 
    func=lambda msg: user_matsala_state.get(msg.chat.id, {}).get('step') == 'WAITING_FOR_FILE'
)
def handle_matsala_file(message):
    chat_id = message.chat.id
    
    # Gano nau'in fayil ɗin (Video ko Document)
    if message.content_type == 'video':
        file_id = message.video.file_id
        file_type = 'video'
    else:
        file_id = message.document.file_id
        file_type = 'document'
        
    # Adana fayil a memory sannan a sauya tsari zuwa jiran ID da Jawabi
    user_matsala_state[chat_id] = {
        'step': 'WAITING_FOR_TEXT',
        'file_id': file_id,
        'file_type': file_type
    }
    
    bot.send_message(
        chat_id,
        "✅ **An adana fayil ɗin sarai!**\n\n"
        "Yanzu turo **User ID** na abokin ciniki tare da **Jawabin da kake so a tura masa** a saƙo guda ɗaya.\n\n"
        "📝 **Misali:**\n"
        "`8537505191`\n"
        "`Matsala aka samu kayi hakuri customer video da aka baka yana da matsala amma ga wannan shine mai kyau din`",
        parse_mode="Markdown"
    )

# 3. HANDLER: Karɓar ID + Jawabi da tura saƙo zuwa ga Customer
@bot.message_handler(
    func=lambda msg: user_matsala_state.get(msg.chat.id, {}).get('step') == 'WAITING_FOR_TEXT'
)
def handle_matsala_send(message):
    chat_id = message.chat.id
    raw_text = message.text.strip()
    
    # Raba saƙon gida biyu (Rabuwar farko tsakanin ID da Rubutu)
    parts = raw_text.split(maxsplit=1)
    
    # Tabbatar da an tura ID da kuma Rubutu
    if len(parts) < 2:
        bot.send_message(
            chat_id,
            "❌ **Kuskure!** Tsarin saƙon bai cika ba.\n"
            "Tabbatar ka saka **User ID** a farko, sannan ka bada tazara (space) ka rubuta jawabin kyakkyawa.",
            parse_mode="Markdown"
        )
        return
        
    target_user_id = parts[0].strip()
    custom_message = parts[1].strip()
    
    # Tabbatar ID ɗin lambobi ne kawai
    if not target_user_id.isdigit():
        bot.send_message(
            chat_id,
            "❌ **User ID ❌ na ƙarya ne!** Tabbatar cewa lambobi ne kawai a farko.",
            parse_mode="Markdown"
        )
        return
        
    saved_data = user_matsala_state.get(chat_id)
    
    try:
        # A) Turawa abokin ciniki saƙon rubutu
        bot.send_message(int(target_user_id), custom_message)
        
        # B) Turawa abokin ciniki fayil ko video
        if saved_data['file_type'] == 'video':
            bot.send_video(int(target_user_id), saved_data['file_id'])
        else:
            bot.send_document(int(target_user_id), saved_data['file_id'])
            
        # Tabbatarwa Admin
        bot.send_message(
            chat_id,
            f"🚀 **Nasara!** An tura saƙon rubutu da fayil ɗin zuwa ga User ID: `{target_user_id}`.",
            parse_mode="Markdown"
        )
        
        # Share bayanan memory bayan an gama
        del user_matsala_state[chat_id]

    except Exception as e:
        bot.send_message(
            chat_id,
            f"❌ **Kuskure gurin tura saƙon:** {str(e)}\n"
            f"Tabbatar cewa User ID `{target_user_id}` yana amfani da bot ɗin nan kuma bai yi blocking ɗinsa ba.",
            parse_mode="Markdown"
        )


# ================= ADMIN REMOVE MONEY FROM WALLET =================
@bot.message_handler(commands=["rage"])
def admin_remove_money(msg):

    user_id = msg.from_user.id

    # ===== ADMIN CHECK =====
    if user_id != ADMIN_ID:
        bot.reply_to(msg, "❌ You are not authorized to use this command.")
        return

    try:
        parts = msg.text.split()

        if len(parts) < 2:
            bot.reply_to(msg, "Usage: /rage 500")
            return

        amount = int(parts[1])

        if amount <= 0:
            bot.reply_to(msg, "❌ Invalid amount.")
            return

    except:
        bot.reply_to(msg, "❌ Invalid format.\nUse: /rage 500")
        return

    # ===== DB =====
    wallet_conn = get_wallet_conn()
    wallet_cur = wallet_conn.cursor()

    try:

        # ===== CHECK CURRENT BALANCE =====
        wallet_cur.execute(
            "SELECT balance FROM wallet_balance WHERE user_id=%s",
            (user_id,)
        )
        row = wallet_cur.fetchone()

        current_balance = int(row[0]) if row else 0

        if current_balance < amount:
            bot.reply_to(
                msg,
                f"❌ Insufficient balance.\n\nYour Balance: ₦{current_balance}"
            )
            return

        # ===== DEDUCT BALANCE =====
        wallet_cur.execute(
            """
            UPDATE wallet_balance
            SET balance = balance - %s,
                updated_at = NOW()
            WHERE user_id=%s
            """,
            (amount, user_id)
        )

        # ===== SAVE TRANSACTION =====
        import time
        ref = f"debit_{user_id}_{int(time.time())}"

        wallet_cur.execute(
            """
            INSERT INTO wallet_transactions
            (user_id, amount, type, reference, description)
            VALUES (%s,%s,'debit',%s,'Admin Wallet Debit')
            """,
            (user_id, amount, ref)
        )

        wallet_conn.commit()

        # ===== SUCCESS MESSAGE =====
        bot.reply_to(
            msg,
            f"""💸 <b>WALLET DEBIT SUCCESSFUL</b>

➖ Amount Removed: ₦{amount}
🆔 Wallet ID: <code>{user_id}</code>

Your wallet has been reduced successfully.""",
            parse_mode="HTML"
        )

    except:
        wallet_conn.rollback()
        bot.reply_to(msg, "❌ Failed to remove money.")

    finally:
        wallet_cur.close()
        wallet_conn.close()



# ================= CUSTOMER PAGINATION SYSTEM =================
CUSTOMER_CACHE = {}

@bot.message_handler(commands=["customers", "customershide"])
def customers_handler(msg):

    if msg.from_user.id != ADMIN_ID:
        return

    text = msg.text.lower()
    hide = msg.text.startswith("/customershide") or "hide" in text

    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        SELECT 
            o.user_id,
            SUM(o.amount) as total_paid,
            COUNT(o.id) as total_orders
        FROM orders o
        WHERE o.paid = 1
        GROUP BY o.user_id
        ORDER BY total_paid DESC
    """)

    rows = cur.fetchall()

    cur.close()
    conn.close()

    if not rows:
        bot.reply_to(msg, "❌ No customers found.")
        return

    CUSTOMER_CACHE[msg.from_user.id] = {
        "data": rows,
        "hide": hide
    }

    send_customer_page(msg.chat.id, msg.from_user.id, 0)


# ================= PAGE RENDER =================
def build_customer_text(admin_id, page):

    data = CUSTOMER_CACHE.get(admin_id)
    if not data:
        return None, None

    rows = data["data"]
    hide = data["hide"]

    per_page = 15
    total_pages = (len(rows) - 1) // per_page

    start = page * per_page
    end = start + per_page
    chunk = rows[start:end]

    conn = get_conn()
    cur = conn.cursor()

    result = []
    rank = start + 1

    for user_id, total_paid, total_orders in chunk:

        # ===== NAME =====
        cur.execute("""
            SELECT first_name, last_name
            FROM visited_users
            WHERE user_id=%s
        """, (user_id,))
        u = cur.fetchone()

        if u and (u[0] or u[1]):
            name = f"{u[0] or ''} {u[1] or ''}".strip()
        else:
            try:
                chat = bot.get_chat(user_id)
                name = f"{chat.first_name or ''} {chat.last_name or ''}".strip()
            except:
                name = "Customer"

        # ===== PREFIX =====
        if rank <= 3:
            prefix = f"🏆{rank}"
        else:
            prefix = f"{rank}"

        # ===== FORMAT (SHORT AS YOU WANT) =====
        if hide:
            block = (
                f"{prefix}. 👤 {name}\n"
                f"📦 Orders: {total_orders}\n"
                f"🆔 Wallet ID: <code>{user_id}</code>"
            )
        else:
            block = (
                f"{prefix}. 👤 {name}\n"
                f"💰 ₦{int(total_paid)}\n"
                f"📦 Orders: {total_orders}\n"
                f"🆔 Wallet ID: <code>{user_id}</code>"
            )

        result.append(block)
        result.append("__________")

        rank += 1

    # remove last line
    if result and result[-1] == "__________":
        result.pop()

    cur.close()
    conn.close()

    text = "\n".join(result)

    kb = InlineKeyboardMarkup()
    kb.row(
        InlineKeyboardButton("⬅️ Back", callback_data=f"custpage:{page-1}"),
        InlineKeyboardButton("➡️ Next", callback_data=f"custpage:{page+1}")
    )

    return text, kb


# ================= SEND FIRST =================
def send_customer_page(chat_id, admin_id, page):

    text, kb = build_customer_text(admin_id, page)

    if not text:
        return

    bot.send_message(
        chat_id,
        text,
        parse_mode="HTML",
        reply_markup=kb
    )


# ================= CALLBACK =================
@bot.callback_query_handler(func=lambda c: c.data.startswith("custpage:"))
def customer_pagination(c):

    if c.from_user.id != ADMIN_ID:
        return

    try:
        page = int(c.data.split(":")[1])
    except:
        return

    data = CUSTOMER_CACHE.get(c.from_user.id)
    if not data:
        return

    rows = data["data"]

    per_page = 15
    total_pages = (len(rows) - 1) // per_page

    # ===== POPUP ALERT =====
    if page < 0:
        bot.answer_callback_query(
            c.id,
            "🚫 Babu page a baya",
            show_alert=True
        )
        return

    if page > total_pages:
        bot.answer_callback_query(
            c.id,
            "🚫 Babu wani page a gaba",
            show_alert=True
        )
        return

    # ===== NORMAL EDIT =====
    bot.answer_callback_query(c.id)

    text, kb = build_customer_text(c.from_user.id, page)

    try:
        bot.edit_message_text(
            text,
            c.message.chat.id,
            c.message.message_id,
            parse_mode="HTML",
            reply_markup=kb
        )
    except:
        pass



# ================= ADMIN SALLAH GIFT =================
@bot.message_handler(commands=["sallah"])
def send_sallah_gift(msg):

    admin_id = msg.from_user.id

    if admin_id != ADMIN_ID:
        return

    try:
        parts = msg.text.replace("/sallah", "").strip().split(",")

        if len(parts) != 2:
            bot.reply_to(msg, "Usage: /sallah user_id, amount\nExample: /sallah 123456789, 300")
            return

        user_id = int(parts[0].strip())
        amount = int(parts[1].strip())

        if amount <= 0:
            bot.reply_to(msg, "❌ Invalid amount.")
            return

    except:
        bot.reply_to(msg, "❌ Invalid format.\nUse: /sallah 123456789, 300")
        return

    wallet_conn = get_wallet_conn()
    wallet_cur = wallet_conn.cursor()

    try:
        # ================= CHECK ADMIN BALANCE =================
        wallet_cur.execute(
            "SELECT balance FROM wallet_balance WHERE user_id=%s",
            (admin_id,)
        )
        row = wallet_cur.fetchone()

        admin_balance = int(row[0]) if row else 0

        if admin_balance < amount:
            bot.reply_to(msg, f"❌ Insufficient balance.\nYour Balance: ₦{admin_balance}")
            return

        # ================= GET USER ORDERS =================
        conn = get_conn()
        cur = conn.cursor()

        cur.execute(
            "SELECT COUNT(*) FROM orders WHERE user_id=%s AND paid=1",
            (user_id,)
        )
        order_row = cur.fetchone()
        total_orders = order_row[0] if order_row else 0

        cur.close()
        conn.close()

        # ================= DEDUCT ADMIN =================
        wallet_cur.execute(
            """
            UPDATE wallet_balance
            SET balance = balance - %s,
                updated_at = NOW()
            WHERE user_id=%s
            """,
            (amount, admin_id)
        )

        # ================= CREDIT USER =================
        wallet_cur.execute(
            """
            INSERT INTO wallet_balance (user_id, balance)
            VALUES (%s,%s)
            ON CONFLICT (user_id)
            DO UPDATE SET
            balance = wallet_balance.balance + EXCLUDED.balance,
            updated_at = NOW()
            """,
            (user_id, amount)
        )

        import time
        ref = f"sallah_{admin_id}_{int(time.time())}"

        # ================= SAVE TRANSACTION =================
        wallet_cur.execute(
            """
            INSERT INTO wallet_transactions
            (user_id, amount, type, reference, description)
            VALUES (%s,%s,'sallah',%s,'Happy Sallah Gift')
            """,
            (user_id, amount, ref)
        )

        wallet_conn.commit()

        # ================= MESSAGE TO USER =================
        try:
            bot.send_message(
                user_id,
                f"""🌙✨ Barka da Sallah!

🎁 Wannan ita ce kyautarka daga Algaita Movie Store saboda goyon bayan da ka nuna wajen siyan fina-finai a wurinmu ❤️

💰 An saka maka kyauta a wallet ɗinka — gwargwadon yadda ka siya fim a wurinmu.
👉 Ka duba wallet ɗinka an tura maka kuɗinka.

📦 Your Orders: {total_orders}
💰 Kyautarka: ₦{amount}

Muna godiya sosai 🙏  
Za mu ci gaba da baka kyauta a duk lokacin da muka raba 🎬🔥

👉 Ka iya amfani da wannan kuɗin domin siyan fina-finai a bot ɗinmu.

🙏 Muna fatan duk lokacin da kake buƙatar wani fim, ba za ka manta da Algaita Movie Store ba.

— Algaita Movie Store  
🤖 @CEOalgaitabot"""
            )
        except:
            pass

        # ================= ADMIN CONFIRM =================
        bot.reply_to(
            msg,
            f"""✅ An turawa user

🆔 <code>{user_id}</code>
💰 ₦{amount}""",
            parse_mode="HTML"
        )

    except Exception:
        wallet_conn.rollback()
        bot.reply_to(msg, "❌ Failed to send gift.")

    finally:
        wallet_cur.close()
        wallet_conn.close()


# ================= EID BROADCAST SYSTEM =================
from telebot.apihelper import ApiTelegramException
import time

EID_MESSAGE = """🌙✨ *BARKA DA BABBAR SALLAH* ✨🌙
 
Assalamu Alaikum dear customer 🤍
 
A wannan lokaci na Babbar Sallah, muna mika godiya ta musamman gareku bisa goyon baya da yarda da kuka nuna mana ta hanyar siyan fina-finai a bot ɗinmu. Allah Ya saka muku da alkhairi 🤲
 
Muna yi muku fatan Sallah mai albarka, lafiya, farin ciki da tsawon rayuwa domin ganin shekarun da ke tafe. Allah Ya gafarta mana baki ɗaya, Ya karɓi ibadunmu, Ya kuma sa mu ci albarkacin wannan rana mai albarka, Ameen 🤲
 
Mun gode da kasancewa tare da mu 💖 *Eid Mubarak!* 🐐🎉
"""


@bot.message_handler(commands=["sending"])
def send_eid_broadcast(msg):

    if msg.from_user.id != ADMIN_ID:
        return

    bot.reply_to(msg, "⏳ Loading... Ana tura sakonni...")

    conn = get_conn()
    cur = conn.cursor()

    try:
        # ================= GET ALL USERS (PAID + UNPAID) =================
        cur.execute("""
            SELECT DISTINCT user_id FROM orders
        """)
        rows = cur.fetchall()

        users = [r[0] for r in rows]

    except:
        bot.send_message(msg.chat.id, "❌ Failed to fetch users.")
        return

    finally:
        cur.close()
        conn.close()

    if not users:
        bot.send_message(msg.chat.id, "❌ No users found.")
        return

    sent = 0
    failed = 0

    # ================= SAFE SEND FUNCTION =================
    def safe_send(user_id):

        while True:
            try:
                bot.send_message(user_id, EID_MESSAGE, parse_mode="Markdown")
                return True

            except ApiTelegramException as e:

                # ===== RATE LIMIT =====
                if e.error_code == 429:
                    try:
                        retry = int(e.result_json["parameters"]["retry_after"])
                    except:
                        retry = 30

                    time.sleep(retry)
                    continue

                # ===== BLOCKED / FORBIDDEN =====
                elif e.error_code == 403:
                    return False

                else:
                    time.sleep(3)
                    return False

            except:
                time.sleep(3)
                return False

    # ================= LOOP =================
    for user_id in users:

        ok = safe_send(user_id)

        if ok:
            sent += 1
        else:
            failed += 1

        time.sleep(2)  # SAFE DELAY

    # ================= FINAL REPORT =================
    bot.send_message(
        msg.chat.id,
        f"""✅ BROADCAST COMPLETED

📤 Sent: {sent}
❌ Failed: {failed}
👥 Total: {len(users)}
"""
    )



# ================= ADMIN SAVE SYSTEM =================

# -------- SAVE --------
@bot.message_handler(commands=["save"])
def save_note(msg):

    if msg.from_user.id != ADMIN_ID:
        return

    # REMOVE COMMAND ONLY (keep multi-line)
    text = msg.text.replace("/save", "", 1).strip()

    if not text:
        bot.reply_to(msg, "❌ Rubuta abin da zaka ajiye.")
        return

    conn = get_conn()
    cur = conn.cursor()

    try:
        cur.execute(
            "INSERT INTO admin_notes (admin_id, content) VALUES (%s,%s)",
            (msg.from_user.id, text)
        )
        conn.commit()

        bot.reply_to(msg, "✅ An ajiye.")

    except:
        conn.rollback()
        bot.reply_to(msg, "❌ Failed.")

    finally:
        cur.close()
        conn.close()


# -------- VIEW ALL --------
@bot.message_handler(commands=["mysave"])
def view_notes(msg):

    if msg.from_user.id != ADMIN_ID:
        return

    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        "SELECT content FROM admin_notes WHERE admin_id=%s ORDER BY id DESC",
        (msg.from_user.id,)
    )
    rows = cur.fetchall()

    cur.close()
    conn.close()

    if not rows:
        bot.reply_to(msg, "📭 Babu komai a ajiya.")
        return

    result = []

    for (content,) in rows:
        result.append(content)

    final_text = "\n__________\n".join(result)

    bot.send_message(
        msg.chat.id,
        final_text
    )

# ================= USERS COUNTER SYSTEM =================
@bot.message_handler(commands=["users"])
def count_all_users(msg):

    if msg.from_user.id != ADMIN_ID:
        return

    conn = get_conn()
    cur = conn.cursor()

    try:
        # ===== COUNT ALL UNIQUE USERS (PAID + UNPAID) =====
        cur.execute("""
            SELECT COUNT(DISTINCT user_id)
            FROM orders
        """)
        total_users = cur.fetchone()[0] or 0

        # ===== COUNT PAID USERS =====
        cur.execute("""
            SELECT COUNT(DISTINCT user_id)
            FROM orders
            WHERE paid = 1
        """)
        paid_users = cur.fetchone()[0] or 0

        # ===== COUNT PENDING USERS =====
        cur.execute("""
            SELECT COUNT(DISTINCT user_id)
            FROM orders
            WHERE paid = 0
        """)
        pending_users = cur.fetchone()[0] or 0

        # ===== MESSAGE =====
        bot.send_message(
            msg.chat.id,
            f"""🎉 <b>OUR USERS</b>

👥 Total Users: <b>{total_users}</b>

✅ Paid Users: <b>{paid_users}</b>
⏳ Pending Users: <b>{pending_users}</b>
""",
            parse_mode="HTML"
        )

    except:
        bot.reply_to(msg, "❌ Failed to fetch users.")

    finally:
        cur.close()
        conn.close()



@bot.callback_query_handler(func=lambda c: c.data == "vipgroup")
def vip_group_info(call):

    text = """💎 <b>TSARIN SHIGA VIP GROUP</b>
━━━━━━━━━━━━━━━━━━
🔹 <b>Kudin Rijista:</b> ₦2,000  
🔹 <b>Subscription:</b> Kwana 33  
🔹 Ba za a sake biyan kudi ba har sai bayan kwanaki 30
━━━━━━━━━━━━━━━━━━
🔹 Bayan ka biya, za a tura maka <b>1-Time Secure Link</b>  
🔹 A cikin VIP ana saka <b>sabbin fina-finan India duk sati</b>
📅 <b>Ranaku:</b> Lahadi & Laraba
━━━━━━━━━━━━━━━━━━
🎬 Kana da damar neman:
• Sabon fim  
• Tsohon fim  
• Fim na musamman  
Ba tare da sake biyan wani ƙarin kuɗi ba.
━━━━━━━━━━━━━━━━━━
?? <b>VIP SUBSCRIPTION</b>
👇👇👇??👇👇👇
"""

    kb = InlineKeyboardMarkup()
    kb.add(
        InlineKeyboardButton("💳 SUBSCRIBE NOW", callback_data="subvip")
    )

    bot.send_message(
        call.message.chat.id,
        text,
        parse_mode="HTML",
        reply_markup=kb
    )

    bot.answer_callback_query(call.id)


# ================= ADMIN ADD MONEY TO WALLET =================
@bot.message_handler(commands=["addmoney"])
def admin_add_money(msg):

    user_id = msg.from_user.id

    # ===== ADMIN CHECK =====
    if user_id != ADMIN_ID:
        bot.reply_to(msg, "❌ You are not authorized to use this command.")
        return

    try:
        parts = msg.text.split()

        if len(parts) < 2:
            bot.reply_to(msg, "Usage: /addmoney 500")
            return

        amount = int(parts[1])

        if amount <= 0:
            bot.reply_to(msg, "❌ Invalid amount.")
            return

    except:
        bot.reply_to(msg, "❌ Invalid format.\nUse: /addmoney 500")
        return

    # ===== DB =====
    wallet_conn = get_wallet_conn()
    wallet_cur = wallet_conn.cursor()

    try:

        # ===== UPDATE BALANCE =====
        wallet_cur.execute(
            """
            INSERT INTO wallet_balance (user_id, balance)
            VALUES (%s,%s)
            ON CONFLICT (user_id)
            DO UPDATE SET
            balance = wallet_balance.balance + EXCLUDED.balance,
            updated_at = NOW()
            """,
            (user_id, amount)
        )

        # ===== SAVE TRANSACTION =====
        ref = f"admin_{user_id}_{int(time.time())}"

        wallet_cur.execute(
            """
            INSERT INTO wallet_transactions
            (user_id, amount, type, reference, description)
            VALUES (%s,%s,'admin_credit',%s,'Admin Wallet Funding')
            """,
            (user_id, amount, ref)
        )

        wallet_conn.commit()

        # ===== SUCCESS MESSAGE =====
        bot.reply_to(
            msg,
            f"""✅ <b>WALLET FUNDED SUCCESSFULLY</b>

💰 Amount Added: ₦{amount}
🆔 Wallet ID: <code>{user_id}</code>

Your wallet has been credited successfully.""",
            parse_mode="HTML"
        )

    except Exception as e:
        wallet_conn.rollback()
        bot.reply_to(msg, "❌ Failed to add money.")
    
    finally:
        wallet_cur.close()
        wallet_conn.close()


# ======= VIP ORDER CREATOR (CALLBACK subvip) =========
import uuid
from psycopg2.extras import RealDictCursor

@bot.callback_query_handler(func=lambda c: c.data == "subvip")
def vipgroup_handler(c):

    bot.answer_callback_query(c.id)

    uid = c.from_user.id
    first_name = c.from_user.first_name or "User"

    conn = get_conn()
    if not conn:
        return

    cur = conn.cursor(cursor_factory=RealDictCursor)

    # ========= CHECK EXISTING UNPAID VIP =========
    cur.execute(
        """
        SELECT id, amount
        FROM orders
        WHERE user_id=%s
          AND type='vip'
          AND paid=0
        LIMIT 1
        """,
        (uid,)
    )
    row = cur.fetchone()

    # ========= REUSE OR CREATE =========
    if row:
        order_id = row["id"]

        if int(row["amount"]) != int(VIP_PRICE):
            cur.execute(
                "UPDATE orders SET amount=%s WHERE id=%s",
                (VIP_PRICE, order_id)
            )
            conn.commit()
    else:
        order_id = str(uuid.uuid4())
        cur.execute(
            """
            INSERT INTO orders (id, user_id, amount, paid, type)
            VALUES (%s,%s,%s,0,'vip')
            """,
            (order_id, uid, VIP_PRICE)
        )
        conn.commit()

    # ========= CREATE PAYMENT LINK (Flutterwave) =========
    # Mun sauya daga create_paystack_payment zuwa create_flutterwave_payment
    pay_url = create_flutterwave_payment(
        uid,
        order_id,
        VIP_PRICE,
        "VIP Subscription"
    )

    if not pay_url:
        bot.send_message(uid, "❌ Sorry, payment gateway is down. Try again later.")
        cur.close()
        conn.close()
        return

    # ========= FORMAT =========
    if VIP_DURATION_UNIT == "minutes":
        duration_text = f"{VIP_DURATION_VALUE} Minutes"
    else:
        duration_text = f"{VIP_DURATION_VALUE} Days"

    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton(f"💳 Pay ₦{VIP_PRICE}", url=pay_url))
    kb.add(InlineKeyboardButton("❌ Cancel", callback_data=f"cancel:{order_id}"))

    # ✅ EDIT MESSAGE INSTEAD OF SEND
    bot.edit_message_text(
        f"""🔥 <b>UNLOCK VIP ACCESS</b> 🔥

{first_name}, you are almost in our VIP group.

💎 VIP Algaita Bot(Group)
💵 ₦{VIP_PRICE} only
⏳ {duration_text} access

⚡ Access starts after payment
🔐 Secure payment

Tap below to continue👇.
""",
        chat_id=c.message.chat.id,
        message_id=c.message.message_id,
        parse_mode="HTML",
        reply_markup=kb
    )

    # ✅ STORE MESSAGE IN MEMORY
    ORDER_MESSAGES[order_id] = (
        c.message.chat.id,
        c.message.message_id
    )

    cur.close()
    conn.close()


import uuid
from psycopg2.extras import RealDictCursor

@bot.callback_query_handler(func=lambda c: c.data.startswith("ng"))
def wallet_amount_handler(c):

    bot.answer_callback_query(c.id)

    uid = c.from_user.id
    name = c.from_user.first_name or "User"

    try:
        amount = int(c.data.replace("ng",""))
    except:
        return

    conn = get_wallet_conn()
    if not conn:
        return

    cur = conn.cursor(cursor_factory=RealDictCursor)

    # ===== CHECK PENDING WALLET ORDER =====
    cur.execute(
        """
        SELECT id, amount
        FROM wallet_deposits
        WHERE user_id=%s
        AND status='pending'
        LIMIT 1
        """,
        (uid,)
    )

    row = cur.fetchone()

    # ===== REUSE ORDER =====
    if row:

        order_id = row["id"]

        if int(row["amount"]) != amount:

            cur.execute(
                """
                UPDATE wallet_deposits
                SET amount=%s
                WHERE id=%s
                """,
                (amount, order_id)
            )

            conn.commit()

    # ===== CREATE NEW ORDER =====
    else:

        order_id = str(uuid.uuid4())

        cur.execute(
            """
            INSERT INTO wallet_deposits
            (id, user_id, amount, type, status)
            VALUES (%s,%s,%s,'wallet','pending')
            """,
            (order_id, uid, amount)
        )

        conn.commit()

    cur.close()
    conn.close()

    # ===== CREATE FLUTTERWAVE LINK =====
    pay_url = create_flutterwave_payment(
        uid,
        order_id,
        amount,
        "Wallet Top-up"
    )

    if not pay_url:
        return

    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton(f"💳 Top-up ₦{amount}", url=pay_url))
    kb.add(InlineKeyboardButton("❌ Cancel", callback_data="wallet_back"))

    bot.edit_message_text(
        f"""💰 *Wallet Deposit*

👤 Name: {name}

💳 Amount: ₦{amount}

🆔 Order ID:
`{order_id}`

Danna button da ke kasa domin biyan kudin.
""",
        chat_id=c.message.chat.id,
        message_id=c.message.message_id,
        parse_mode="Markdown",
        reply_markup=kb
    )

    # ===== STORE MESSAGE FOR WEBHOOK DELETE =====
    ORDER_MESSAGES[order_id] = (
        c.message.chat.id,
        c.message.message_id
    )


import threading  
import time  
from datetime import datetime, timedelta  
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton  



# ==========================================
# HELPER: SAMO FULL NAME DAGA TELEGRAM
# ==========================================
def get_user_fullname(user_id):
    """
    Yana samo cikakken sunan mutum (Full Name) kai tsaye daga Telegram API
    """
    try:
        chat = bot.get_chat(user_id)
        first_name = chat.first_name or ""
        last_name = chat.last_name or ""
        full_name = f"{first_name} {last_name}".strip()
        return full_name if full_name else "Mutumina"
    except Exception:
        return "Mutumina"


# ==========================================
# HELPER: TURA RAHOTO ZUWA WARNING GROUP
# ==========================================
def log_to_warning_group(user_id, action_type):
    """
    Sana'ar samo sunan mutum da username kai tsaye daga Telegram 
    sannan a tura rahoto zuwa WARNING_GROUP
    """
    try:
        chat = bot.get_chat(user_id)
        first_name = chat.first_name or ""
        last_name = chat.last_name or ""
        full_name = f"{first_name} {last_name}".strip() or "User"
        username = f"@{chat.username}" if chat.username else "Babu Username"

        log_text = (
            f"🔔 <b>VAULT / WARNING LOG</b>\n\n"
            f"👤 <b>User Full Name:</b> {full_name}\n"
            f"🏷 <b>Usertag:</b> {username}\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            f"📌 <b>Aiki:</b> {action_type}\n"
            f"⏰ <b>Lokaci:</b> {datetime.now().strftime('%Y-%m-%d %I:%M %p')} (WAT)"
        )
        bot.send_message(WARNING_GROUP_ID, log_text, parse_mode="HTML")
    except Exception:
        pass


# ==========================================
# VIP JOIN CALLBACK HANDLER
# ==========================================
@bot.callback_query_handler(func=lambda c: c.data.startswith("vipnow:"))  
def handle_vip_join(c):  
    try:  
        bot.answer_callback_query(c.id)  

        user_id = c.from_user.id  
        first_name = c.from_user.first_name or "User"  

        sent_chat_id = c.message.chat.id  
        sent_message_id = c.message.message_id  

        # ===== JOIN BUTTON =====  
        kb = InlineKeyboardMarkup()  
        kb.add(  
            InlineKeyboardButton(  
                "🔐 Join VIP Now",  
                url=VIP_LINK  
            )  
        )  

        bot.edit_message_text(  
            f"🔐 <b>VIP ACCESS READY</b>\n\n"  
            f"⏳ Link expires in {COUNTDOWN_SECONDS} seconds...\n\n"  
            f"Tap below to join 👇",  
            chat_id=sent_chat_id,  
            message_id=sent_message_id,  
            parse_mode="HTML",  
            reply_markup=kb  
        )  

        # ===== COUNTDOWN =====  
        def countdown():  
            for remaining in range(COUNTDOWN_SECONDS - 1, -1, -1):  
                time.sleep(1)  

                # ===== CHECK DIRECT FROM GROUP =====  
                try:  
                    member = bot.get_chat_member(VIP_GROUP_ID, user_id)  

                    if member.status in ["member", "administrator", "creator"]:  
                        # ================= DB UPDATE ACTIVE =================  
                        try:  
                            conn = get_conn()  
                            cur = conn.cursor()  

                            join_date = datetime.now()  

                            if VIP_DURATION_UNIT == "minutes":  
                                expire_at = join_date + timedelta(minutes=VIP_DURATION_VALUE)  
                            else:  
                                expire_at = join_date + timedelta(days=VIP_DURATION_VALUE)  

                            # CHECK IF USER EXISTS
                            cur.execute(
                                "SELECT 1 FROM vip_members WHERE user_id=%s",
                                (user_id,)
                            )
                            exists = cur.fetchone()

                            if exists:
                                cur.execute(  
                                    """  
                                    UPDATE vip_members  
                                    SET status='active',  
                                        join_date=%s,  
                                        expire_at=%s,  
                                        warn1_sent=FALSE,  
                                        warn2_sent=FALSE  
                                    WHERE user_id=%s  
                                    """,  
                                    (join_date, expire_at, user_id)  
                                )  
                            else:
                                cur.execute(
                                    """
                                    INSERT INTO vip_members
                                    (user_id, status, join_date, expire_at, warn1_sent, warn2_sent)
                                    VALUES (%s, 'active', %s, %s, FALSE, FALSE)
                                    """,
                                    (user_id, join_date, expire_at)
                                )

                            conn.commit()  
                            cur.close()  
                            conn.close()  
                        except Exception:  
                            pass  

                        # EDIT MESSAGE TO USER JOINED  
                        try:  
                            bot.edit_message_text(  
                                f"{first_name} Joined ✅",  
                                chat_id=sent_chat_id,  
                                message_id=sent_message_id  
                            )  
                        except Exception:  
                            pass  

                        # SEND THANK YOU PRIVATE MESSAGE  
                        try:  
                            bot.send_message(  
                                user_id,  
                                "🙏 Thank you our valued customer.\n"  
                                "Fatanmu zakaji dadin wannan group."  
                            )  
                        except Exception:  
                            pass  

                        return  
                except Exception:  
                    pass  

                # ===== UPDATE COUNTDOWN =====  
                try:  
                    bot.edit_message_text(  
                        f"🔐 <b>VIP ACCESS READY</b>\n\n"  
                        f"⏳ Link expires in {remaining} seconds...\n\n"  
                        f"Tap below to join 👇",  
                        chat_id=sent_chat_id,  
                        message_id=sent_message_id,  
                        parse_mode="HTML",  
                        reply_markup=kb  
                    )  
                except Exception:  
                    pass  

            # ===== TIME OUT =====  
            admin_kb = InlineKeyboardMarkup()  
            admin_kb.add(  
                InlineKeyboardButton(  
                    "👤ADMIN HELP",  
                    url=f"https://t.me/{ADMIN_USERNAME}"  
                )  
            )  

            try:  
                bot.edit_message_text(  
                    "❌ TIME OUT\n\n"  
                    "This link has expired.",  
                    chat_id=sent_chat_id,  
                    message_id=sent_message_id,  
                    reply_markup=admin_kb  
                )  
            except Exception:  
                pass  

            try:  
                time.sleep(2)  
                bot.send_message(  
                    user_id,  
                    "An turama maka link amma link din har yayi expire\n"  
                    "baka shiga ba don haka tintini admin."  
                )  
            except Exception:  
                pass  

        threading.Thread(target=countdown).start()  

    except Exception:  
        pass  


# ==========================================
# SAKON HAKURI DA CIRE MUTUM (EXPIRED MESSAGE)
# ==========================================
def send_expired_message(user_id):
    try:
        full_name = get_user_fullname(user_id)
        kb = InlineKeyboardMarkup()
        kb.add(InlineKeyboardButton("💳 SABUNTA YANZU", callback_data="subvip"))

        msg_text = (
            f"<b>MALAM {full_name}</b> 😔\n\n"
            f"Ina mai tayaka bakin ciki na rashin samun damar sabunta rejistarka na <b>ALGAITA VIP GROUP</b> 🎬\n"
            f"Don haka naga an cire ka a group din ❌\n\n"
            f"Amma har yanzu kana da damar sake komawa idan kana bukata 🔄\n\n"
            f"Saka biya ta hanyar taba nan 👇👇👇👇👇👇"
        )
        bot.send_message(user_id, msg_text, parse_mode="HTML", reply_markup=kb)
    except Exception:
        pass


# ==========================================
# EXPIRY & WARNING ENGINE (OPTIMIZED FOR NEON DB)
# Runs 2 times a day (Every 12 hours)
# ==========================================
def vip_cron_engine():
    """
    Injin da ke duba Expiry da Warnings sau 2 a rana.
    """
    while True:
        try:
            conn = get_conn()
            cur = conn.cursor()
            now = datetime.now()

            # -------------------------------------------------------------
            # 1. DUBI MASU EXPIRE (EXPIRED CHECKER)
            # -------------------------------------------------------------
            cur.execute("""
                SELECT user_id FROM vip_members
                WHERE status='active' AND expire_at IS NOT NULL AND expire_at <= NOW()
            """)
            expired_users = cur.fetchall()

            for row in expired_users:
                u_id = row[0]
                try:
                    bot.ban_chat_member(VIP_GROUP_ID, u_id)
                    bot.unban_chat_member(VIP_GROUP_ID, u_id)
                except Exception:
                    pass

                cur.execute("UPDATE vip_members SET status='expired' WHERE user_id=%s", (u_id,))
                conn.commit()

                # Tura sakon cirewa ga user
                send_expired_message(u_id)
                # Tura rahoto zuwa Warning Group
                log_to_warning_group(u_id, "❌ An Cire Daga VIP (Subscription Expired)")

            # -------------------------------------------------------------
            # 2. DUBI MASU BUKATAR WARNING 1 & WARNING 2
            # -------------------------------------------------------------
            cur.execute("""
                SELECT user_id, expire_at, warn1_sent, warn2_sent
                FROM vip_members
                WHERE status='active' AND expire_at IS NOT NULL AND expire_at > NOW()
            """)
            active_users = cur.fetchall()

            warn1_target_time = now + timedelta(days=WARNING_1_VALUE)
            warn2_target_time = now + timedelta(days=WARNING_2_VALUE)

            for user_id, expire_at, warn1_sent, warn2_sent in active_users:
                full_name = get_user_fullname(user_id)

                # Lissafin kwanakin da suka rage a DB
                diff = expire_at - now
                remaining_days = max(1, diff.days)

                # ---------------------------------------------------------
                # SAKO NA FARKHO (WARNING 1)
                # ---------------------------------------------------------
                if expire_at <= warn1_target_time and not warn1_sent:
                    try:
                        kb = InlineKeyboardMarkup()
                        kb.add(InlineKeyboardButton("💳 SABUNTA YANZU", callback_data="subvip"))
                        
                        warn1_msg = (
                            f"<b>BARKA DA WANNAN LOKACI MALAM {full_name}</b> 🌟\n\n"
                            f"Nasan kana jin dadin samun fina finan india a VIP group din <b>ALGAITA VIP GROUP</b> 🎬🍿\n\n"
                            f"<b>Kwanakin Group:</b> 30 Days 📅\n\n"
                            f"Yakamata ka sabunta nan kusa don cigaba da samun fina finai 🎬🤝✅\n"
                            f"Taba nan don sabuntawa 👇👇👇👇👇👇"
                        )
                        
                        bot.send_message(user_id, warn1_msg, parse_mode="HTML", reply_markup=kb)
                        
                        cur.execute("UPDATE vip_members SET warn1_sent=TRUE WHERE user_id=%s", (user_id,))
                        conn.commit()

                        # Tura rahoto zuwa Warning Group
                        log_to_warning_group(user_id, f"⚠️ Gargadi Na 1 (Saura Kwana {remaining_days})")
                    except Exception:
                        pass

                # ---------------------------------------------------------
                # SAKO NA BIYU (WARNING 2)
                # ---------------------------------------------------------
                elif expire_at <= warn2_target_time and not warn2_sent:
                    try:
                        kb = InlineKeyboardMarkup()
                        kb.add(InlineKeyboardButton("💳 SABUNTA YANZU", callback_data="subvip"))
                        
                        warn2_msg = (
                            f"<b>MALAM {full_name}</b> ⚠️\n\n"
                            f"Har yanzu baka sabunta Register dinka ta VIP din <b>ALGAITA VIP GROUP</b> ba ⏳\n\n"
                            f"<b>Saura kwana:</b> {remaining_days} 📅\n"
                            f"Za'a cire ka a group din idan baka sabunta ba ❌\n\n"
                            f"Taba nan don sabuntawa 👇👇👇👇👇👇"
                        )
                        
                        bot.send_message(user_id, warn2_msg, parse_mode="HTML", reply_markup=kb)
                        
                        cur.execute("UPDATE vip_members SET warn2_sent=TRUE WHERE user_id=%s", (user_id,))
                        conn.commit()

                        # Tura rahoto zuwa Warning Group
                        log_to_warning_group(user_id, f"⚠️ Gargadi Na 2 (Saura Kwana {remaining_days})")
                    except Exception:
                        pass

            cur.close()
            conn.close()

        except Exception:
            pass

        # Gudanarwa sau 2 a rana (43200 Seconds = Sa'o'i 12)
        time.sleep(43200)

# Kunna tsarin a gefe (Background Thread)
threading.Thread(target=vip_cron_engine, daemon=True).start()


# ==========================================
# ADMIN MANUAL VIP ADD SYSTEM (/vip)
# ==========================================

from datetime import datetime, timedelta

vip_waiting_admin = set()


# ===============================
# /vip COMMAND (ADMIN ONLY)
# ===============================
@bot.message_handler(commands=['vip'])
def vip_command(message):

    if message.from_user.id != ADMIN_ID:
        return

    vip_waiting_admin.add(message.from_user.id)

    bot.send_message(
        message.chat.id,
        "Turo min user ID ɗin wanda kake son saka a VIP."
    )


# ===============================
# RECEIVE USER ID
# ===============================
@bot.message_handler(func=lambda m: m.from_user.id in vip_waiting_admin)
def receive_vip_user_id(message):

    if message.from_user.id != ADMIN_ID:
        return

    try:
        user_id = int(message.text.strip())
    except:
        bot.send_message(message.chat.id, "ID bai inganta ba. Tura lambar user ID kawai.")
        return

    vip_waiting_admin.remove(message.from_user.id)

    # ===============================
    # CHECK IF USER IS IN GROUP
    # ===============================
    try:
        member = bot.get_chat_member(VIP_GROUP_ID, user_id)

        if member.status not in ["member", "administrator", "creator"]:
            bot.send_message(
                message.chat.id,
                "Wannan user baya cikin group ɗin."
            )
            return

    except:
        bot.send_message(
            message.chat.id,
            "Wannan user baya cikin group ɗin."
        )
        return

    # ===============================
    # CREATE JOIN + EXPIRE DATE
    # ===============================
    join_date = datetime.now()

    if VIP_DURATION_UNIT == "minutes":
        expire_at = join_date + timedelta(minutes=VIP_DURATION_VALUE)
    else:
        expire_at = join_date + timedelta(days=VIP_DURATION_VALUE)

    # ===============================
    # INSERT OR UPDATE USER
    # ===============================
    try:
        conn = get_conn()
        cur = conn.cursor()

        cur.execute("""
            INSERT INTO vip_members (user_id, join_date, expire_at, status, warn1_sent, warn2_sent)
            VALUES (%s, %s, %s, 'active', FALSE, FALSE)
            ON CONFLICT (user_id)
            DO UPDATE SET
                join_date = EXCLUDED.join_date,
                expire_at = EXCLUDED.expire_at,
                status = 'active',
                warn1_sent = FALSE,
                warn2_sent = FALSE
        """, (user_id, join_date, expire_at))

        conn.commit()
        cur.close()
        conn.close()

    except:
        bot.send_message(message.chat.id, "An samu matsala wajen saka user a DB.")
        return

    # ===============================
    # SUCCESS MESSAGE TO ADMIN
    # ===============================
    
    # ✅ DISPLAY FIX (Nigeria Time +1 hour)
    expire_local = expire_at + timedelta(hours=1)
    expire_text = expire_local.strftime("%d %B %Y %H:%M:%S")

    bot.send_message(
        message.chat.id,
        f"An saka user {user_id} a VIP.\n\n"
        f"Za a cire shi ranar:\n{expire_text}"
    )


# MY WALLET SYSTEM
# ==========================================

@bot.callback_query_handler(func=lambda c: c.data == "wallet")
def open_wallet(c):

    # Kare error idan ba callback query ba
    try:
        bot.answer_callback_query(c.id)
    except:
        pass

    uid = c.from_user.id
    name = c.from_user.first_name or "User"

    conn = get_wallet_conn()
    if not conn:
        return

    cur = conn.cursor()

    # ===== CHECK WALLET =====
    cur.execute(
        "SELECT balance FROM wallet_balance WHERE user_id=%s",
        (uid,)
    )
    row = cur.fetchone()

    if row:
        balance = int(row[0])
        text = f"""Malam {name}
Ragowar kudin ka ya rage

💰 {name} Wallet
🆔 Wallet ID: <code>{uid}</code>

Balance: ₦{balance}
"""
    else:
        balance = 0
        text = f"""Malam {name}
Yi hakuri baka da kudi a wallet din ka

?? {name} Wallet
🆔 Wallet ID: <code>{uid}</code>

Balance: ₦0
"""

    # ===== BUTTONS =====
    kb = InlineKeyboardMarkup()

    # Row 1
    kb.row(
        InlineKeyboardButton("➕ Add Money", callback_data="add_money"),
        InlineKeyboardButton("📜 Transactions", callback_data="wallet_history")
    )

    # Row 2
    kb.row(
        InlineKeyboardButton("💸 Transfer Money", callback_data="transfer_money")
    )

    # ===== SEND MESSAGE =====
    bot.send_message(
        uid,
        text,
        parse_mode="HTML",
        reply_markup=kb
    )

    cur.close()
    conn.close()

# ==========================================
# ==========================================
# BACK TO WALLET (EDIT MESSAGE)
# ==========================================

@bot.callback_query_handler(func=lambda c: c.data == "wallet_back")
def wallet_back(c):

    # 🔒 Kare error idan ba callback query ba
    try:
        bot.answer_callback_query(c.id)
    except:
        pass

    uid = c.from_user.id
    name = c.from_user.first_name or "User"

    conn = get_wallet_conn()
    if not conn:
        return

    cur = conn.cursor()

    cur.execute(
        "SELECT balance FROM wallet_balance WHERE user_id=%s",
        (uid,)
    )

    row = cur.fetchone()

    if row:
        balance = int(row[0])
        text = f"""Malam {name}
Ragowar kudin ka ya rage

💰 {name} Wallet
🆔 Wallet ID: <code>{uid}</code>

Balance: ₦{balance}
"""
    else:
        text = f"""Malam {name}
Yi hakuri baka da kudi a wallet din ka

💰 {name} Wallet
🆔 Wallet ID: <code>{uid}</code>

Balance: ₦0
"""

    kb = InlineKeyboardMarkup()

    kb.row(
        InlineKeyboardButton("➕ Add Money", callback_data="add_money"),
        InlineKeyboardButton("📜 Transactions", callback_data="wallet_history")
    )

    kb.row(
        InlineKeyboardButton("💸 Transfer Money", callback_data="transfer_money")
    )

    bot.edit_message_text(
        text,
        chat_id=uid,
        message_id=c.message.message_id,
        reply_markup=kb,
        parse_mode="HTML"
    )

    cur.close()
    conn.close()



# ==========================================
# WALLET LAST 5 TRANSACTIONS
# ==========================================

@bot.callback_query_handler(func=lambda c: c.data == "wallet_history")
def wallet_history(c):

    bot.answer_callback_query(c.id)

    uid = c.from_user.id

    conn = get_wallet_conn()
    if not conn:
        return

    cur = conn.cursor()

    # ===== GET LAST 5 =====
    cur.execute(
        """
        SELECT amount, type, description, created_at
        FROM wallet_transactions
        WHERE user_id=%s
        ORDER BY created_at DESC
        LIMIT 5
        """,
        (uid,)
    )

    rows = cur.fetchall()

    if not rows:

        text = """📜 WALLET TRANSACTIONS

Babu wani transaction a wallet ɗinka tukuna."""

    else:

        # ===== FORMAT MESSAGE =====
        lines = []

        for amount, ttype, desc, time in rows:

            if ttype == "deposit":
                sign = "➕"
            elif ttype == "purchase":
                sign = "➖"
            else:
                sign = "•"

            lines.append(
                f"{sign} ₦{amount} — {desc}\n🕒 {time}"
            )

        text = "📜 LAST 5 WALLET TRANSACTIONS\n\n"
        text += "\n\n".join(lines)

    # ===== BUTTON =====
    kb = InlineKeyboardMarkup()

    kb.row(
        InlineKeyboardButton("⬅️ Back to Wallet", callback_data="wallet_back")
    )

    bot.edit_message_text(
        text,
        chat_id=uid,
        message_id=c.message.message_id,
        reply_markup=kb
    )

    cur.close()
    conn.close()

# ==========================================


@bot.callback_query_handler(func=lambda c: c.data == "add_money")
def add_money_menu(c):

    bot.answer_callback_query(c.id)

    text = """💰 *Add Money*

Zabi adadin da zaka deposit zuwa wallet din ka👇👇
"""

    kb = InlineKeyboardMarkup()

    kb.row(
        InlineKeyboardButton("₦200", callback_data="ng200"),
        InlineKeyboardButton("₦500", callback_data="ng500")
    )

    kb.row(
        InlineKeyboardButton("₦1000", callback_data="ng1000"),
        InlineKeyboardButton("₦1500", callback_data="ng1500")
    )

    kb.row(
        InlineKeyboardButton("₦2000", callback_data="ng2000")
    )

    bot.send_message(
        c.message.chat.id,
        text,
        parse_mode="Markdown",
        reply_markup=kb
    )





from datetime import datetime, timedelta
import html
import json
import logging


def clean_html(text):
    if not text:
        return ""
    return html.escape(str(text))


@bot.callback_query_handler(func=lambda c: c.data.startswith("walletpay:"))
def wallet_pay_handler(call):

    user_id = call.from_user.id

    try:
        _, order_id = call.data.split(":", 1)
    except Exception:
        bot.answer_callback_query(call.id, "Invalid order.")
        return

    # =========================================================
    # 1. CHECK OLD ORDERS TABLE FIRST
    # =========================================================

    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT user_id, amount, paid, type
        FROM orders
        WHERE id=%s
        """,
        (order_id,)
    )

    row = cur.fetchone()

    # =========================================================
    # 2. IF NOT FOUND IN OLD ORDERS, CHECK NEW AI BOT_ORDER
    # USE get_all_chat_db_conn(), NOT get_conn()
    # =========================================================

    if not row:

        cur.close()
        conn.close()

        ai_conn = get_all_chat_db_conn()
        ai_cur = ai_conn.cursor(
            cursor_factory=RealDictCursor
        )

        wallet_conn = None
        wallet_cur = None

        try:

            ai_cur.execute(
                """
                SELECT
                    id,
                    user_id,
                    amount,
                    paid,
                    type,
                    group_key,
                    selected_movie_title,
                    selected_movie_year,
                    task_id,
                    checker_chat_id,
                    checker_message_id
                FROM bot_order
                WHERE id=%s
                LIMIT 1
                """,
                (str(order_id),)
            )

            ai_order = ai_cur.fetchone()

            if not ai_order:

                bot.answer_callback_query(
                    call.id,
                    "Order not found.",
                    show_alert=True
                )
                return

            ai_user_id = int(ai_order.get("user_id") or 0)
            ai_amount = int(ai_order.get("amount") or 0)
            ai_paid = int(ai_order.get("paid") or 0)

            group_key = ai_order.get("group_key")
            movie_title = (
                ai_order.get("selected_movie_title")
                or "AI SHORT VIDEO"
            )
            movie_year = ai_order.get("selected_movie_year")
            task_id = ai_order.get("task_id")

            checker_chat_id = ai_order.get("checker_chat_id")
            checker_message_id = ai_order.get("checker_message_id")

            if ai_user_id != user_id:

                bot.answer_callback_query(
                    call.id,
                    "This order does not belong to you.",
                    show_alert=True
                )
                return

            if ai_paid == 1:

                bot.answer_callback_query(
                    call.id,
                    "Order already paid.",
                    show_alert=True
                )
                return

            if ai_amount <= 0:

                bot.answer_callback_query(
                    call.id,
                    "Invalid order amount.",
                    show_alert=True
                )
                return

            # -------------------------------------------------
            # GET CUSTOMER PAYMENT MESSAGE IDS FROM TASKS
            # -------------------------------------------------

            order_message_chat_id = None
            order_message_id = None

            if task_id:

                ai_cur.execute(
                    """
                    SELECT payload
                    FROM tasks
                    WHERE task_id=%s
                    LIMIT 1
                    """,
                    (str(task_id),)
                )

                task_row = ai_cur.fetchone()

                if task_row:

                    task_payload = task_row.get("payload")

                    if isinstance(task_payload, str):

                        try:
                            task_payload = json.loads(task_payload)
                        except Exception:
                            task_payload = {}

                    if isinstance(task_payload, dict):

                        order_message_chat_id = task_payload.get(
                            "order_message_chat_id"
                        )

                        order_message_id = task_payload.get(
                            "order_message_id"
                        )

            # -------------------------------------------------
            # CHECK DELIVERY ITEMS BEFORE TAKING WALLET MONEY
            # -------------------------------------------------

            if not group_key:

                bot.answer_callback_query(
                    call.id,
                    "AI order group key is missing.",
                    show_alert=True
                )
                return

            delivery_items = ai_order_fetch_delivery_items(
                order_id=order_id,
                group_key=group_key
            )

            if not delivery_items:

                bot.answer_callback_query(
                    call.id,
                    "Ba a samu fim din da za a tura ba.",
                    show_alert=True
                )
                return

            delivery_items = ai_order_sort_delivery_items(
                delivery_items
            )

            total_items = len(delivery_items)

            # -------------------------------------------------
            # GET TELEGRAM USER INFORMATION
            # -------------------------------------------------

            try:

                telegram_user = bot.get_chat(
                    int(user_id)
                )

                first_name = str(
                    getattr(telegram_user, "first_name", "") or ""
                ).strip()

                last_name = str(
                    getattr(telegram_user, "last_name", "") or ""
                ).strip()

                tg_username = str(
                    getattr(telegram_user, "username", "") or ""
                ).strip()

                full_name = " ".join(
                    part for part in (first_name, last_name) if part
                ).strip()

                if not full_name:
                    full_name = "Malam"

            except Exception:

                logging.exception(
                    "AI WALLET TELEGRAM USER LOOKUP FAILED user=%s",
                    user_id
                )

                full_name = "Malam"
                tg_username = ""

            safe_full_name = clean_html(full_name)
            safe_tg_username = clean_html(
                "@" + tg_username if tg_username else "unknown"
            )

            # -------------------------------------------------
            # CHECK WALLET BALANCE
            # -------------------------------------------------

            wallet_conn = get_wallet_conn()
            wallet_cur = wallet_conn.cursor()

            wallet_cur.execute(
                """
                SELECT balance
                FROM wallet_balance
                WHERE user_id=%s
                FOR UPDATE
                """,
                (user_id,)
            )

            wallet_row = wallet_cur.fetchone()
            balance = int(wallet_row[0]) if wallet_row else 0

            if balance < ai_amount:

                bot.answer_callback_query(
                    call.id,
                    (
                        f"❌ Insufficient wallet balance\n\n"
                        f"Your balance: ₦{balance}\n"
                        f"Movie price: ₦{ai_amount}\n\n"
                        f"Please click PAY NOW to complete payment."
                    ),
                    show_alert=True
                )
                return

            # -------------------------------------------------
            # DEDUCT WALLET BALANCE
            # -------------------------------------------------

            wallet_cur.execute(
                """
                UPDATE wallet_balance
                SET balance = balance - %s,
                    updated_at = NOW()
                WHERE user_id=%s
                  AND balance >= %s
                """,
                (ai_amount, user_id, ai_amount)
            )

            if wallet_cur.rowcount != 1:

                wallet_conn.rollback()

                bot.answer_callback_query(
                    call.id,
                    "Wallet balance could not be deducted.",
                    show_alert=True
                )
                return

            wallet_cur.execute(
                """
                INSERT INTO wallet_transactions
                (user_id, amount, type, reference, description)
                VALUES (%s,%s,'purchase',%s,'AI Short Video Movie Purchase')
                """,
                (user_id, ai_amount, str(order_id))
            )

            wallet_conn.commit()

            # -------------------------------------------------
            # MARK AI ORDER AS PAID
            # -------------------------------------------------

            ai_cur.execute(
                """
                UPDATE bot_order
                SET paid=1,
                    pay_ref=%s
                WHERE id=%s
                  AND user_id=%s
                  AND paid=0
                """,
                (
                    "WALLET_" + str(order_id),
                    str(order_id),
                    user_id
                )
            )

            if ai_cur.rowcount != 1:

                ai_conn.rollback()

                # Refund wallet if the order could not be marked paid.
                wallet_cur.execute(
                    """
                    UPDATE wallet_balance
                    SET balance = balance + %s,
                        updated_at = NOW()
                    WHERE user_id=%s
                    """,
                    (ai_amount, user_id)
                )

                wallet_cur.execute(
                    """
                    INSERT INTO wallet_transactions
                    (user_id, amount, type, reference, description)
                    VALUES (%s,%s,'refund',%s,'AI Wallet Payment Refund')
                    """,
                    (
                        user_id,
                        ai_amount,
                        "AI_REFUND_" + str(order_id)
                    )
                )

                wallet_conn.commit()

                bot.answer_callback_query(
                    call.id,
                    "Order payment update failed. Wallet refunded.",
                    show_alert=True
                )
                return

            ai_conn.commit()

            bot.answer_callback_query(
                call.id,
                "Payment successful! Sending your movie.",
                show_alert=False
            )

            # -------------------------------------------------
            # DELETE CUSTOMER ORDER / PAY NOW MESSAGE
            # -------------------------------------------------

            if order_message_chat_id and order_message_id:

                try:

                    bot.delete_message(
                        chat_id=int(order_message_chat_id),
                        message_id=int(order_message_id)
                    )

                except Exception:

                    logging.exception(
                        "AI WALLET CUSTOMER ORDER MESSAGE DELETE FAILED order=%s",
                        order_id
                    )

            # -------------------------------------------------
            # EDIT MOVIE CHECKER MESSAGE TO PAID
            # REMOVE CHANGE MOVIE BUTTON
            # -------------------------------------------------

            if checker_chat_id and checker_message_id:

                try:

                    paid_caption = (
                        "AI MOVIE ORDER — PAID\n\n"
                        f"User ID: {user_id}\n"
                        f"Movie: {movie_title}\n"
                        f"Year: {movie_year or 'N/A'}\n"
                        f"Order ID: {order_id}\n\n"
                        "PAYMENT METHOD: WALLET\n"
                        "STATUS: PAID"
                    )

                    bot.edit_message_caption(
                        chat_id=int(checker_chat_id),
                        message_id=int(checker_message_id),
                        caption=paid_caption,
                        reply_markup=None
                    )

                except Exception:

                    logging.exception(
                        "AI WALLET CHECKER MESSAGE EDIT FAILED order=%s",
                        order_id
                    )

            # -------------------------------------------------
            # SEND AI WALLET NOTIFICATION
            # -------------------------------------------------

            now = (
                datetime.now() + timedelta(hours=1)
            ).strftime("%Y-%m-%d %H:%M:%S")

            grouped_titles = {}

            for item in delivery_items:

                title = str(
                    item.get("title")
                    or movie_title
                    or "AI SHORT VIDEO"
                ).strip()

                item_group_key = (
                    item.get("group_key")
                    or f"single_{item.get('item_id')}"
                )

                if item_group_key not in grouped_titles:

                    grouped_titles[item_group_key] = {
                        "title": title,
                        "count": 0
                    }

                grouped_titles[item_group_key]["count"] += 1

            title_lines = []

            for group in grouped_titles.values():

                if group["count"] > 1:

                    title_lines.append(
                        f"{group['title']} ({group['count']})"
                    )

                else:

                    title_lines.append(
                        group["title"]
                    )

            ai_titles_text = ", ".join(title_lines)
            safe_ai_titles = clean_html(ai_titles_text)

            if PAYMENT_NOTIFY_GROUP_WALLET:

                try:

                    bot.send_message(
                        PAYMENT_NOTIFY_GROUP_WALLET,
                        f"""🎊✅ <b>AI SHORT VIDEO PAYMENT</b>

👤 <b>Name:</b> {safe_full_name}
🔗 <b>Username:</b> {safe_tg_username}
🆔 <b>User ID:</b> <code>{user_id}</code>

🎬 <b>Items:</b> {safe_ai_titles}
📦 <b>Items Count:</b> {total_items}

🗃 <b>Order ID:</b> <code>{clean_html(order_id)}</code>

💳 <b>Payment Method:</b> Wallet
💰 <b>Amount:</b> ₦{ai_amount}
⏰ <b>Time:</b> {now}
""",
                        parse_mode="HTML"
                    )

                except Exception:

                    logging.exception(
                        "AI WALLET PAYMENT NOTIFICATION FAILED order=%s",
                        order_id
                    )

            # -------------------------------------------------
            # SEND PAYMENT SUCCESS MESSAGE TO USER
            # -------------------------------------------------

            greeting_message = (
                "🎉🎊ALHAMDULILAH 🎈😍\n\n"
                f"Sannu da kokari {full_name} 🥰\n\n"
                "An karbi biyan ka 🥰\n"
                "Kuma ga fim din da ka turo Short video dinsa Complete 😍\n"
                "👇👇👇👇👇👇👇👇👇"
            )

            try:

                bot.send_message(
                    chat_id=user_id,
                    text=greeting_message
                )

            except Exception:

                logging.exception(
                    "AI WALLET CUSTOMER GREETING FAILED order=%s",
                    order_id
                )

            # -------------------------------------------------
            # AUTOMATICALLY DELIVER AI MOVIE FILES
            # NO DOWNLOAD BUTTON
            # -------------------------------------------------

            delivered_count = 0
            failed_count = 0

            for index, item in enumerate(
                delivery_items,
                start=1
            ):

                try:

                    file_id = item.get("file_id")

                    if not file_id:

                        failed_count += 1
                        continue

                    caption = ai_order_build_caption(
                        item=item,
                        item_index=index,
                        total_items=total_items,
                        order_title=movie_title
                    )

                    file_name = str(
                        item.get("file_name") or ""
                    ).lower()

                    video_extensions = (
                        ".mp4",
                        ".mkv",
                        ".mov",
                        ".avi",
                        ".webm",
                        ".m4v"
                    )

                    if file_name.endswith(video_extensions):

                        bot.send_video(
                            chat_id=user_id,
                            video=file_id,
                            caption=caption,
                            parse_mode="HTML",
                            supports_streaming=True
                        )

                    else:

                        bot.send_document(
                            chat_id=user_id,
                            document=file_id,
                            caption=caption,
                            parse_mode="HTML"
                        )

                    delivered_count += 1

                except Exception:

                    logging.exception(
                        "AI WALLET DELIVERY FIRST ATTEMPT FAILED order=%s item=%s",
                        order_id,
                        item.get("item_id")
                    )

                    # Retry once.
                    try:

                        file_id = item.get("file_id")

                        if not file_id:
                            raise ValueError("AI delivery file_id is empty")

                        caption = ai_order_build_caption(
                            item=item,
                            item_index=index,
                            total_items=total_items,
                            order_title=movie_title
                        )

                        file_name = str(
                            item.get("file_name") or ""
                        ).lower()

                        video_extensions = (
                            ".mp4",
                            ".mkv",
                            ".mov",
                            ".avi",
                            ".webm",
                            ".m4v"
                        )

                        if file_name.endswith(video_extensions):

                            bot.send_video(
                                chat_id=user_id,
                                video=file_id,
                                caption=caption,
                                parse_mode="HTML",
                                supports_streaming=True
                            )

                        else:

                            bot.send_document(
                                chat_id=user_id,
                                document=file_id,
                                caption=caption,
                                parse_mode="HTML"
                            )

                        delivered_count += 1

                    except Exception:

                        failed_count += 1

                        logging.exception(
                            "AI WALLET DELIVERY RETRY FAILED order=%s item=%s",
                            order_id,
                            item.get("item_id")
                        )

            # -------------------------------------------------
            # DELIVERY FAILURE MESSAGE AND ADMIN ALERT
            # -------------------------------------------------

            if failed_count > 0:

                admin_username = str(
                    globals().get(
                        "ADMIN_USERNAME",
                        "CEOalgaitabot"
                    )
                ).strip().lstrip("@")

                help_markup = InlineKeyboardMarkup()

                help_markup.add(
                    InlineKeyboardButton(
                        text="ADMIN HELP",
                        url=f"https://t.me/{admin_username}"
                    )
                )

                try:

                    bot.send_message(
                        chat_id=user_id,
                        text=(
                            "❌AN SAMU MATSALA WAJEN AIKO FIM DINKA, "
                            "TANGARDAR NA'URA🥹\n"
                            "Dan Allah tuntubi Admin\n"
                            "👇👇"
                        ),
                        reply_markup=help_markup
                    )

                except Exception:

                    logging.exception(
                        "AI WALLET DELIVERY FAILURE MESSAGE FAILED user=%s",
                        user_id
                    )

                admin_targets = globals().get("ADMINS") or []

                if not admin_targets:

                    single_admin = globals().get("ADMIN_ID")

                    if single_admin:
                        admin_targets = [single_admin]

                for admin_id in admin_targets:

                    try:

                        bot.send_message(
                            chat_id=admin_id,
                            text=(
                                "❌ AI WALLET MOVIE DELIVERY FAILED\n\n"
                                f"User ID: {user_id}\n"
                                f"Order ID: {order_id}\n"
                                "Customer's movie delivery failed after retry."
                            )
                        )

                    except Exception:

                        logging.exception(
                            "AI WALLET DELIVERY ADMIN ALERT FAILED admin=%s",
                            admin_id
                        )

            # -------------------------------------------------
            # SEND THANK YOU MESSAGE
            # -------------------------------------------------

            if delivered_count > 0:

                try:

                    bot.send_message(
                        chat_id=user_id,
                        text=(
                            "Mun gode da amfani da AlgaitaBot🙏\n"
                            "Fatan zaka ji dadin kallo, idan kana da korafi "
                            "Tuntubi Admin🤗💚"
                        )
                    )

                except Exception:

                    logging.exception(
                        "AI WALLET THANK YOU MESSAGE FAILED order=%s",
                        order_id
                    )

            logging.info(
                "AI WALLET ORDER FINISHED order=%s delivered=%s failed=%s",
                order_id,
                delivered_count,
                failed_count
            )

            return

        except Exception:

            if wallet_conn:
                try:
                    wallet_conn.rollback()
                except Exception:
                    pass

            if ai_conn:
                try:
                    ai_conn.rollback()
                except Exception:
                    pass

            logging.exception(
                "AI WALLET PAYMENT HANDLER FAILED order=%s",
                order_id
            )

            bot.answer_callback_query(
                call.id,
                "An samu matsala wajen biyan wannan order.",
                show_alert=True
            )

            return

        finally:

            if wallet_cur:
                wallet_cur.close()

            if wallet_conn:
                wallet_conn.close()

            if ai_cur:
                ai_cur.close()

            if ai_conn:
                ai_conn.close()

    # =========================================================
    # 3. OLD ORDER NOT FOUND — KEEP OLD SYSTEM RESPONSE
    # =========================================================

    # If an order was not found in either table, this is an
    # invalid order. The AI branch above already handles this.
    # This line is reached only for a valid old order.
    # =========================================================

    order_user, amount, paid, order_type = row

    if order_user != user_id:
        cur.close()
        conn.close()
        bot.answer_callback_query(call.id, "This order does not belong to you.")
        return

    if paid == 1:
        cur.close()
        conn.close()
        bot.answer_callback_query(call.id, "Order already paid.")
        return

    # ================= WALLET DB =================
    wallet_conn = get_wallet_conn()
    wallet_cur = wallet_conn.cursor()

    wallet_cur.execute(
        "SELECT balance FROM wallet_balance WHERE user_id=%s",
        (user_id,)
    )

    w = wallet_cur.fetchone()

    balance = int(w[0]) if w else 0

    # ================= INSUFFICIENT BALANCE =================
    if balance < amount:

        bot.answer_callback_query(
            call.id,
            f"❌ Insufficient wallet balance\n\n"
            f"Your balance: ₦{balance}\n"
            f"Movie price: ₦{amount}\n\n"
            f"Please click PAY NOW to complete payment.",
            show_alert=True
        )

        wallet_cur.close()
        wallet_conn.close()
        cur.close()
        conn.close()
        return

    # ================= DEDUCT WALLET =================
    wallet_cur.execute(
        """
        UPDATE wallet_balance
        SET balance = balance - %s,
            updated_at = NOW()
        WHERE user_id=%s
        """,
        (amount, user_id)
    )

    wallet_cur.execute(
        """
        INSERT INTO wallet_transactions
        (user_id, amount, type, reference, description)
        VALUES (%s,%s,'purchase',%s,'Movie Purchase')
        """,
        (user_id, amount, order_id)
    )

    wallet_conn.commit()

    wallet_cur.close()
    wallet_conn.close()

    # ================= MARK ORDER PAID =================
    cur.execute(
        "UPDATE orders SET paid=1 WHERE id=%s",
        (order_id,)
    )

    # ================= DELETE ORDER MESSAGE =================
    if order_id in ORDER_MESSAGES:

        chat_id, message_id = ORDER_MESSAGES[order_id]

        try:
            bot.delete_message(chat_id, message_id)
        except:
            pass

        del ORDER_MESSAGES[order_id]

    # ================= USER INFO =================
    cur.execute(
        """
        SELECT first_name, last_name
        FROM visited_users
        WHERE user_id=%s
        """,
        (user_id,)
    )

    u = cur.fetchone()

    if u and (u[0] or u[1]):
        full_name = f"{u[0] or ''} {u[1] or ''}".strip()
    else:
        try:
            chat = bot.get_chat(user_id)
            full_name = f"{chat.first_name or ''} {chat.last_name or ''}".strip()
        except:
            full_name = "User"

    try:
        chat = bot.get_chat(user_id)
        tg_username = f"@{chat.username}" if chat.username else "unknown"
    except:
        tg_username = "unknown"

    safe_full_name = clean_html(full_name)
    safe_tg_username = clean_html(tg_username)

    # ================= FETCH ITEMS =================
    cur.execute(
        """
        SELECT i.title, i.group_key
        FROM order_items oi
        JOIN items i ON i.id = oi.item_id
        WHERE oi.order_id=%s
        """,
        (order_id,)
    )

    rows = cur.fetchall()

    groups = {}

    for title, group_key in rows:

        key = group_key or f"single_{title}"

        if key not in groups:
            groups[key] = {"title": title, "count": 0}

        groups[key]["count"] += 1

    lines = []
    for g in groups.values():
        if g["count"] > 1:
            lines.append(f"{g['title']} ({g['count']})")
        else:
            lines.append(f"{g['title']}")

    titles_text = ", ".join(lines) if lines else "N/A"
    safe_titles_text = clean_html(titles_text)

    item_count = sum(g["count"] for g in groups.values())

    # ================= TIME =================
    now = (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")

    conn.commit()
    cur.close()
    conn.close()

    # ================= USER MESSAGE =================
    kb = InlineKeyboardMarkup()
    kb.add(
        InlineKeyboardButton(
            "⬇️ DOWNLOAD NOW",
            callback_data=f"deliver:{order_id}",
            style="success"
        )
    )

    success_text = (
        f"🎉 <b>PAYMENT SUCCESSFUL!</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"Mun Gode {safe_full_name}\n\n"
        f"💳 <b>Payment Method:</b> Wallet Balance\n"
        f"🎬 <b>Film:</b> {safe_titles_text}\n"
        f"📦 <b>Items Count:</b> {item_count}\n"
        f"💵 <b>Amount Paid:</b> ₦{amount}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"✅ Biyan ya kammala ta wallet! 😊\n"
        f"Danna DOWNLOAD domin sauke fim din\n"
        f"👇👇👇"
    )

    bot.send_message(
        user_id,
        success_text,
        parse_mode="HTML",
        reply_markup=kb
    )

    # ================= NOTIFY GROUP =================
    if PAYMENT_NOTIFY_GROUP_WALLET:

        bot.send_message(
            PAYMENT_NOTIFY_GROUP_WALLET,
            f"""✅ <b>NEW PAYMENT RECEIVED (WALLET)</b>

👤 <b>Name:</b> {safe_full_name}
🔗 <b>Username:</b> {safe_tg_username}
🆔 <b>User ID:</b> <code>{user_id}</code>

🎬 <b>Items:</b> {safe_titles_text}
🗃 <b>Order ID:</b> <code>{order_id}</code>

💳 <b>Payment Method:</b> Wallet
💰 <b>Amount:</b> ₦{amount}
⏰ <b>Time:</b> {now}
""",
            parse_mode="HTML"
        )

# ==========================================
# TRANSFER MONEY START
# ==========================================

@bot.callback_query_handler(func=lambda c: c.data == "transfer_money")
def transfer_money_start(c):

    uid = c.from_user.id
    name = c.from_user.first_name or "User"

    # ===== CHECK WALLET BALANCE =====
    conn = get_wallet_conn()
    if not conn:
        bot.answer_callback_query(
            c.id,
            "Wallet error",
            show_alert=True
        )
        return

    cur = conn.cursor()

    cur.execute(
        "SELECT balance FROM wallet_balance WHERE user_id=%s",
        (uid,)
    )

    row = cur.fetchone()

    if row:
        balance = float(row[0])
    else:
        balance = 0.0

    cur.close()
    conn.close()

    # ===== IF BALANCE LESS THAN 100 =====
    if balance < 100:

        bot.answer_callback_query(
            c.id,
            f"""Malam {name}

Baka da isasshen kudi a wallet din ka.

Your balance: ₦{balance:.2f}

Domin turawa wani dole sai kana da akalla ₦100.""",
            show_alert=True
        )

        return

    # ===== CONTINUE NORMAL SYSTEM =====
    bot.answer_callback_query(c.id)

    text = """💸 TRANSFER MONEY

You can send money to your friend here.

A nan zaka iya tura kudi zuwa ga abokinka.

🆔 In ka taba Transfer Now za'a bukaci Wallet ID na abokin ka.
"""

    kb = InlineKeyboardMarkup()

    kb.row(
        InlineKeyboardButton("⬅️ Back to Wallet", callback_data="wallet_back"),
        InlineKeyboardButton("💸 Transfer Now", callback_data="start_transfer")
    )

    bot.edit_message_text(
        text,
        chat_id=uid,
        message_id=c.message.message_id,
        reply_markup=kb
    )

# ==========================================
        
# ==========================================
# TRANSFER ENTER FRIEND ID
# ==========================================

import time
import threading

TRANSFER_STAGE = {}

@bot.callback_query_handler(func=lambda c: c.data == "start_transfer")
def ask_friend_id(c):

    bot.answer_callback_query(c.id)

    uid = c.from_user.id
    chat_id = c.message.chat.id
    msg_id = c.message.message_id

    # ===== START TIMER =====
    timeout = 120  # 2 minutes

    TRANSFER_STAGE[uid] = {
        "stage": "waiting_friend_id",
        "expire": time.time() + timeout,
        "msg_id": msg_id,
        "chat_id": chat_id
    }

    def countdown():

        remaining = timeout

        while remaining > 0:

            if uid not in TRANSFER_STAGE:
                return

            minutes = remaining // 60
            seconds = remaining % 60

            text = f"""💸 TRANSFER MONEY

Aiko ID na abokinka wanda kake son aikawa kudin.

Turo ID yanzu.

⏳ Time remaining: {minutes}:{seconds:02d}
"""

            try:
                bot.edit_message_text(
                    text,
                    chat_id=chat_id,
                    message_id=msg_id
                )
            except:
                pass

            time.sleep(1)
            remaining -= 1

        # ===== TIMEOUT =====
        if uid in TRANSFER_STAGE:

            del TRANSFER_STAGE[uid]

            try:
                bot.edit_message_text(
"""⌛ Transfer cancelled

Ina tsammanin ka fasa tura kudin.

⚠️ An yanke hanyar sadarwa.
Ka sake gwadawa idan kana son tura kudi.""",
                    chat_id=chat_id,
                    message_id=msg_id
                )
            except:
                pass

    threading.Thread(target=countdown, daemon=True).start()


# ==========================================
# RECEIVE FRIEND ID
# ==========================================

@bot.message_handler(func=lambda m: m.from_user.id in TRANSFER_STAGE and TRANSFER_STAGE[m.from_user.id]["stage"] == "waiting_friend_id")
def receive_friend_id(message):

    uid = message.from_user.id
    chat_id = message.chat.id
    friend_id = message.text.strip()

    # ===== CHECK NUMBER =====
    if not friend_id.isdigit():
        bot.send_message(
            chat_id,
            "❌ Wannan ba ID ba ne.\n\nTuro ID mai lamba kawai."
        )
        return

    friend_id = int(friend_id)

    # ===== PREVENT SELF TRANSFER =====
    if friend_id == uid:
        bot.send_message(
            chat_id,
            "❌ Ba zaka iya tura kudi zuwa kanka ba."
        )
        return

    # ===== GET FULL SENDER NAME =====
    sender_first = message.from_user.first_name or ""
    sender_last = message.from_user.last_name or ""
    sender_name = (sender_first + " " + sender_last).strip()

    # ===== TRY GET RECEIVER NAME =====
    try:
        user = bot.get_chat(friend_id)
        r_first = user.first_name or ""
        r_last = user.last_name or ""
        receiver_name = (r_first + " " + r_last).strip()
        if receiver_name == "":
            receiver_name = "User"
    except:
        receiver_name = "User"

    # ===== DELETE COUNTDOWN MESSAGE =====
    try:
        bot.delete_message(
            TRANSFER_STAGE[uid]["chat_id"],
            TRANSFER_STAGE[uid]["msg_id"]
        )
    except:
        pass

    # ===== SAVE FRIEND ID =====
    TRANSFER_STAGE[uid]["friend_id"] = friend_id
    TRANSFER_STAGE[uid]["stage"] = "choose_amount"

    # ===== BUTTONS =====
    kb = InlineKeyboardMarkup(row_width=2)

    kb.add(
        InlineKeyboardButton("₦100", callback_data="tr100"),
        InlineKeyboardButton("₦200", callback_data="tr200"),
        InlineKeyboardButton("₦500", callback_data="tr500"),
        InlineKeyboardButton("₦1000", callback_data="tr1000")
    )

    # ===== SEND MESSAGE =====
    bot.send_message(
        chat_id,
f"""✅ An karbi ID

👤 Sender Name: {sender_name}
🆔 Sender ID: {uid}

👤 Receiver Name: {receiver_name}
🆔 Receiver ID: {friend_id}

Zabi adadin kudin da zaka tura masa.
""",
        reply_markup=kb
    )

# ==========================================
# TRANSFER AMOUNT SELECTED
# ==========================================

from psycopg2.extras import RealDictCursor

@bot.callback_query_handler(func=lambda c: c.data.startswith("tr"))
def transfer_amount_handler(c):

    bot.answer_callback_query(c.id)

    uid = c.from_user.id
    chat_id = c.message.chat.id
    msg_id = c.message.message_id

    if uid not in TRANSFER_STAGE:
        return

    try:
        amount = int(c.data.replace("tr", ""))
    except:
        return

    friend_id = TRANSFER_STAGE[uid].get("friend_id")
    friend_name = TRANSFER_STAGE[uid].get("friend_name", "User")

    # ===== CHECK BALANCE =====
    conn = get_wallet_conn()
    if not conn:
        return

    cur = conn.cursor(cursor_factory=RealDictCursor)

    cur.execute(
        "SELECT balance FROM wallet_balance WHERE user_id=%s",
        (uid,)
    )

    row = cur.fetchone()

    balance = int(row["balance"]) if row else 0

    # ===== INSUFFICIENT BALANCE =====
    if balance < amount:

        text = f"""❌ Insufficient wallet balance

Your balance: ₦{balance}
Transfer amount: ₦{amount}

Please add money to your wallet."""

        try:
            bot.edit_message_text(
                text,
                chat_id=chat_id,
                message_id=msg_id
            )
        except:
            pass

        cur.close()
        conn.close()
        return

    # ===== SAVE AMOUNT =====
    TRANSFER_STAGE[uid]["amount"] = amount

    # ===== CONFIRM MESSAGE =====
    text = f"""💸 Confirm Transfer

Are you sure you want to send money?

👤 Receiver: {friend_name}
🆔 User ID: {friend_id}

💰 Amount: ₦{amount}

Please confirm to continue."""

    kb = InlineKeyboardMarkup()

    kb.add(
        InlineKeyboardButton(
            "✅ Confirm Transfer",
            callback_data="confirm_transfer"
        )
    )

    try:
        bot.edit_message_text(
            text,
            chat_id=chat_id,
            message_id=msg_id,
            reply_markup=kb
        )
    except:
        pass

    cur.close()
    conn.close()
    
# ==========================================
# CONFIRM TRANSFER
# ==========================================

from psycopg2.extras import RealDictCursor
from datetime import datetime


TRANSFER_LOCK = set()

@bot.callback_query_handler(func=lambda c: c.data == "confirm_transfer")
def confirm_transfer(c):

    bot.answer_callback_query(c.id)

    uid = c.from_user.id
    chat_id = c.message.chat.id
    msg_id = c.message.message_id
    sender_name = c.from_user.first_name or "User"
    sender_username = c.from_user.username or "None"

    # ===== PREVENT DOUBLE CLICK =====
    if uid in TRANSFER_LOCK:
        return

    TRANSFER_LOCK.add(uid)

    if uid not in TRANSFER_STAGE:
        TRANSFER_LOCK.discard(uid)
        return

    friend_id = TRANSFER_STAGE[uid].get("friend_id")
    friend_name = TRANSFER_STAGE[uid].get("friend_name","User")
    amount = int(TRANSFER_STAGE[uid].get("amount",0))

    if not friend_id or amount <= 0:
        TRANSFER_LOCK.discard(uid)
        return

    conn = get_wallet_conn()
    if not conn:
        TRANSFER_LOCK.discard(uid)
        return

    cur = conn.cursor(cursor_factory=RealDictCursor)

    try:

        conn.autocommit = False

        # ===== LOCK BALANCE =====
        cur.execute(
            "SELECT balance FROM wallet_balance WHERE user_id=%s FOR UPDATE",
            (uid,)
        )

        row = cur.fetchone()
        sender_balance = int(row["balance"]) if row else 0

        if sender_balance < amount:

            conn.rollback()

            bot.edit_message_text(
f"""❌ Transfer failed

Your balance is not enough.

Balance: ₦{sender_balance}
Amount: ₦{amount}""",
                chat_id=chat_id,
                message_id=msg_id
            )

            TRANSFER_LOCK.discard(uid)
            return

        # ===== DEDUCT SENDER =====
        cur.execute(
            """
            UPDATE wallet_balance
            SET balance = balance - %s
            WHERE user_id=%s
            """,
            (amount, uid)
        )

        # ===== ADD RECEIVER =====
        cur.execute(
            """
            INSERT INTO wallet_balance (user_id, balance)
            VALUES (%s,%s)
            ON CONFLICT (user_id)
            DO UPDATE SET balance = wallet_balance.balance + %s
            """,
            (friend_id, amount, amount)
        )

        # ===== TRANSACTION LOG =====
        cur.execute(
            """
            INSERT INTO wallet_transactions
            (user_id, amount, type, description)
            VALUES (%s,%s,'transfer_out','Money sent')
            """,
            (uid, amount)
        )

        cur.execute(
            """
            INSERT INTO wallet_transactions
            (user_id, amount, type, description)
            VALUES (%s,%s,'transfer_in','Money received')
            """,
            (friend_id, amount)
        )

        conn.commit()

    except Exception:

        conn.rollback()

        bot.edit_message_text(
"""❌ Transfer failed

Network error occurred.
Please try again.""",
            chat_id=chat_id,
            message_id=msg_id
        )

        cur.close()
        conn.close()

        TRANSFER_LOCK.discard(uid)
        return

    cur.close()
    conn.close()

    # ===== REMOVE SESSION =====
    if uid in TRANSFER_STAGE:
        del TRANSFER_STAGE[uid]

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # ===== RECEIVER MESSAGE =====
    try:
        bot.send_message(
            friend_id,
f"""💰 You received money from your friend

👤 Sender: {sender_name}
🆔 User ID: {uid}

?? Amount: ₦{amount}

⏰ Time: {now}"""
        )
    except:
        pass

    # ===== EDIT MESSAGE (SENDER) =====
    bot.edit_message_text(
f"""🎉 Great!

You sent ₦{amount} to your friend.

👤 Name: {friend_name}
🆔 User ID: {friend_id}

💵 Amount: ₦{amount}

⏰ Time: {now}""",
        chat_id=chat_id,
        message_id=msg_id
    )

    # ===== ADMIN NOTIFY =====
    try:
        bot.send_message(
            ADMIN_ID,
f"""💸 New Wallet Transfer

User {sender_name} sent ₦{amount} to his friend.

Sender:
Name: {sender_name}
Username: @{sender_username}
ID: {uid}

Receiver:
Name: {friend_name}
ID: {friend_id}

Time: {now}

Status: SUCCESS"""
        )
    except:
        pass

    
# ========= BUYD (ITEM ONLY | DEEP LINK → DM) =========
from psycopg2.extras import RealDictCursor
import uuid
import time
import re

@bot.message_handler(func=lambda m: m.text and m.text.startswith("/start groupitem_"))
def groupitem_deeplink_handler(msg):
    uid = msg.from_user.id
    user_name = msg.from_user.first_name or "Customer"

    # ========= PARSE ITEM IDS + GROUP KEYS =========
    try:
        raw = msg.text.split("groupitem_", 1)[1]
        tokens = [x.strip() for x in re.split(r"[_,\s]+", raw) if x.strip()]
    except Exception:
        return

    if not tokens:
        return

    # ✅ SAFE CONNECTION (Wannan yana nan daram)
    conn = get_conn()
    if not conn:
        return
    cur = conn.cursor(cursor_factory=RealDictCursor)

    item_ids = []

    try:
        for token in tokens:
            # ==== IF ID ====
            if token.isdigit():
                item_ids.append(int(token))

            # ==== IF GROUP KEY ====
            else:
                cur.execute(
                    "SELECT id FROM items WHERE group_key=%s",
                    (token,)
                )
                rows = cur.fetchall()
                item_ids.extend([r["id"] for r in rows])

    except Exception:
        cur.close()
        conn.close()
        return

    if not item_ids:
        cur.close()
        conn.close()
        return

    # ========= FETCH ITEMS =========
    try:
        placeholders = ",".join(["%s"] * len(item_ids))
        cur.execute(
            f"""
            SELECT id, title, price, file_id, group_key
            FROM items
            WHERE id IN ({placeholders})
            """,
            tuple(item_ids)
        )
        items = cur.fetchall()
    except Exception:
        cur.close()
        conn.close()
        return

    if not items:
        cur.close()
        conn.close()
        return

    # ========= FILE_ID REQUIRED =========
    items = [i for i in items if i.get("file_id")]
    if not items:
        cur.close()
        conn.close()
        return

    item_ids_clean = [i["id"] for i in items]

    # ========= OWNERSHIP CHECK (Tsararren Tsaro) =========
    try:
        cur.execute(
            f"""
            SELECT 1 FROM user_movies
            WHERE user_id=%s
              AND item_id IN ({",".join(["%s"] * len(item_ids_clean))})
            LIMIT 1
            """,
            (uid, *item_ids_clean)
        )
        owned = cur.fetchone()
    except Exception:
        cur.close()
        conn.close()
        return

    if owned:
        kb = InlineKeyboardMarkup()
        kb.add(InlineKeyboardButton("📽 PAID MOVIES", callback_data="my_movies"))
        bot.send_message(
            uid,
            "✅ You have already purchased this movie.\n\n"
            "Please check your *Paid Movies* to download it again.",
            parse_mode="Markdown",
            reply_markup=kb
        )
        cur.close()
        conn.close()
        return

    # ========= GROUP_KEY PRICING =========
    groups = {}
    for i in items:
        key = i["group_key"] or f"single_{i['id']}"
        if key not in groups:
            groups[key] = int(i["price"] or 0)

    total = sum(groups.values())
    item_count = len(items)

    if total <= 0:
        cur.close()
        conn.close()
        return

    # ========= REUSE / CREATE ORDER (Maimaita ko Kera Order) =========
    try:
        cur.execute(
            f"""
            SELECT o.id
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            WHERE o.user_id=%s
              AND o.paid=0
              AND oi.item_id IN ({",".join(["%s"] * len(item_ids_clean))})
            GROUP BY o.id
            HAVING COUNT(DISTINCT oi.item_id)=%s
            LIMIT 1
            """,
            (uid, *item_ids_clean, len(item_ids_clean))
        )
        row = cur.fetchone()
    except Exception:
        cur.close()
        conn.close()
        return

    if row:
        order_id = row["id"]
    else:
        order_id = str(uuid.uuid4())
        try:
            cur.execute(
                "INSERT INTO orders (id, user_id, amount, paid, type) VALUES (%s,%s,%s,0,'film')",
                (order_id, uid, total)
            )
            for i in items:
                cur.execute(
                    """
                    INSERT INTO order_items (order_id, item_id, file_id, price)
                    VALUES (%s,%s,%s,%s)
                    """,
                    (order_id, i["id"], i["file_id"], int(i["price"] or 0))
                )
            conn.commit()
        except Exception:
            conn.rollback()
            cur.close()
            conn.close()
            return

    # ========= FLUTTERWAVE GATEWAY =========
    display_title = f"{item_count} film(s)"
    pay_url = create_flutterwave_payment(uid, order_id, total, display_title)

    if not pay_url:
        bot.send_message(uid, "❌ Sorry, payment gateway is down. Try again later.")
        cur.close()
        conn.close()
        return

    # ========= FIXED TITLE DISPLAY =========
    unique_titles = [
        i["title"]
        for _, i in {
            (i["group_key"] or f"single_{i['id']}"): i
            for i in items
        }.items()
    ]

    # ========= GET FULL TELEGRAM NAME =========
    t_first = msg.from_user.first_name or ""
    t_last = msg.from_user.last_name or ""
    full_telegram_name = f"{t_first} {t_last}".strip() or "Customer"

    # ========= FINAL UI (WITH BUTTON COLORS) =========
    kb = InlineKeyboardMarkup()

    # (PAY NOW) 💳 -> BLUE (PRIMARY)
    kb.add(
        InlineKeyboardButton("(PAY NOW) 💳", url=pay_url, style="primary")
    )

    # SECOND ROW -> WALLET (GREEN / SUCCESS) & CANCEL (RED / DANGER)
    kb.row(
        InlineKeyboardButton("💰 Pay with Wallet", callback_data=f"walletpay:{order_id}", style="success"),
        InlineKeyboardButton("❌ Cancel order", callback_data=f"cancel:{order_id}", style="danger")
    )

    sent = bot.send_message(
        uid,
        f"""💳⚡FLUTTERWAVE SIMPLE PAYMENT
━━━━━━━━━━━━━━━━━━
Barka {full_telegram_name}
You want buy this movie
🎬{", ".join(unique_titles)}

📦 FILMS: {item_count}
💵PRICE: ₦{total}
━━━━━━━━━━━━━━━━━━
 Danna Pay now da ke ƙasa don biya nan take.
Click pay now👇""",
        reply_markup=kb
    )

    # ===== STORE MESSAGE FOR AUTO DELETE AFTER PAYMENT =====
    ORDER_MESSAGES[order_id] = (sent.chat.id, sent.message_id)

    cur.close()
    conn.close()




# ===== RELEASE LOCK =====
    TRANSFER_LOCK.discard(uid)    
#=========================================================
@bot.message_handler(
    func=lambda m: (
        m.text
        and m.text.startswith("/start ")
        and len(m.text.split(" ", 1)) > 1
        and m.text.split(" ", 1)[1].startswith("howto_")
    )
)
def __hard_start_howto(msg):
    """
    Wannan handler:
    - Yana rike howto_ deeplink
    - Yana hana komawa main /start
    - Yana kira howto_start_handler kai tsaye
    """
    return howto_start_handler(msg)
# ================= HOW TO BUY STATE =================
HOWTO_STATE = {}


# ======================================================
# /update  (ADMIN ONLY)
# ======================================================
@bot.message_handler(commands=["update"])
def update_howto_cmd(m):
    if m.from_user.id != ADMIN_ID:
        return

    HOWTO_STATE[m.from_user.id] = {"stage": "hausa"}

    bot.send_message(
        m.chat.id,
        "✍️ <b>Rubuta HAUSA version cikakke:</b>",
        parse_mode="HTML"
    )


# ======================================================
# UPDATE FLOW (HAUSA → ENGLISH → MEDIA)
# ======================================================
@bot.message_handler(
    func=lambda m: m.from_user.id == ADMIN_ID and m.from_user.id in HOWTO_STATE,
    content_types=["text", "video", "document", "photo"]
)
def howto_update_flow(m):
    state = HOWTO_STATE.get(m.from_user.id)
    if not state:
        return

    stage = state["stage"]

    # ---------- HAUSA ----------
    if stage == "hausa":
        if m.content_type != "text":
            bot.send_message(m.chat.id, "❌ Hausa text kawai ake bukata.")
            return
        state["hausa_text"] = m.text
        state["stage"] = "english"
        bot.send_message(
            m.chat.id,
            "✍️ <b>Rubuta ENGLISH version:</b>",
            parse_mode="HTML"
        )
        return

    # ---------- ENGLISH ----------
    if stage == "english":
        if m.content_type != "text":
            bot.send_message(m.chat.id, "❌ English text kawai ake bukata.")
            return
        state["english_text"] = m.text
        state["stage"] = "media"
        bot.send_message(
            m.chat.id,
            "?? Turo <b>VIDEO / DOCUMENT / PHOTO</b>:",
            parse_mode="HTML"
        )
        return

    # ---------- MEDIA ----------
    if stage == "media":
        file_id = None
        media_type = None

        if m.content_type == "video":
            file_id = m.video.file_id
            media_type = "video"
        elif m.content_type == "document":
            file_id = m.document.file_id
            media_type = "document"
        elif m.content_type == "photo":
            file_id = m.photo[-1].file_id
            media_type = "photo"
        else:
            bot.send_message(m.chat.id, "❌ Media bai dace ba.")
            return

        try:
            conn = get_conn()
            cur = conn.cursor()

            cur.execute("SELECT MAX(version) FROM how_to_buy")
            last_version = cur.fetchone()[0] or 0

            cur.execute(
                """
                INSERT INTO how_to_buy
                (hausa_text, english_text, media_file_id, media_type, version)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    state["hausa_text"],
                    state["english_text"],
                    file_id,
                    media_type,
                    last_version + 1
                )
            )

            conn.commit()
            cur.close()
            conn.close()

        except Exception as e:
            try:
                conn.rollback()
            except:
                pass
            print("HOWTO UPDATE ERROR:", e)
            return

        HOWTO_STATE.pop(m.from_user.id, None)

        bot.send_message(
            m.chat.id,
            "✅ <b>HOW TO BUY an sabunta successfully</b>",
            parse_mode="HTML"
        )


# ======================================================
@bot.message_handler(content_types=['new_chat_members'])
def get_group_id(message):

    try:
        chat_id = message.chat.id
        chat_title = message.chat.title or "Unknown"

        bot.send_message(
            ADMIN_ID,
            f"""✅ GROUP DETECTED

📛 Name: {chat_title}
🆔 ID:
<code>{chat_id}</code>
""",
            parse_mode="HTML"
        )

    except:
        pass


# /post  (ADMIN ONLY)



# ======================================================
@bot.message_handler(commands=["post"])
def post_to_channel(m):
    if m.from_user.id != ADMIN_ID:
        return

    cur.execute(
        """
        SELECT version
        FROM how_to_buy
        ORDER BY version DESC
        LIMIT 1
        """
    )
    row = cur.fetchone()

    if not row:
        bot.send_message(m.chat.id, "❌ Babu HOW TO BUY da aka saita tukuna.")
        return

    version = row[0]
    deeplink = f"https://t.me/{BOT_USERNAME}?start=howto_{version}"

    kb = types.InlineKeyboardMarkup()
    kb.add(
        types.InlineKeyboardButton(
            "👉 Click here",
            url=deeplink
        )
    )

    bot.send_message(
        CHANNEL,
        " <b>👀🤝\n\n 🤩Kada ka bari a baka labari! Koyi yadda zaka siya 🎬 fim a  cikin sauri, sauƙi kuma babu wahala\n\n Cikin aminci 100% ba tare da jira ko damuwa ba 🥰\n\n\n 🤖@Algaitabot\n\nDANNA (Click here) 🔥\n\n🔰🔰??🔰🔰</b>",
        parse_mode="HTML",
        reply_markup=kb
    )

    bot.send_message(m.chat.id, "✅ An tura post zuwa channel.")




# ======================================================
# HOW TO START (HOWTO ONLY)
# ======================================================

@bot.message_handler(func=lambda m: m.text and m.text.startswith("/start howto_"))
def howto_start_handler(m):

    args = m.text.split()

    # kariya
    if len(args) < 2 or not args[1].startswith("howto_"):
        return

    try:
        version = int(args[1].split("_")[1])
    except Exception:
        return

    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT hausa_text, english_text, media_file_id, media_type
            FROM how_to_buy
            WHERE version=%s
            """,
            (version,)
        )
        row = cur.fetchone()
        cur.close()
    except Exception:
        return

    if not row:
        bot.send_message(m.chat.id, "❌ Wannan version bai wanzu ba.")
        return

    hausa_text, english_text, file_id, media_type = row

    kb = types.InlineKeyboardMarkup()
    kb.row(
        types.InlineKeyboardButton("🇬🇧 English", callback_data=f"howto_en:{version}"),
        types.InlineKeyboardButton("🇳🇬 Hausa", callback_data=f"howto_ha:{version}")
    )

    caption = hausa_text

    try:
        if media_type == "video":
            bot.send_video(m.chat.id, file_id, caption=caption, reply_markup=kb)
        elif media_type == "document":
            bot.send_document(m.chat.id, file_id, caption=caption, reply_markup=kb)
        else:
            bot.send_photo(m.chat.id, file_id, caption=caption, reply_markup=kb)
    except Exception:
        return


# ===== NEW WORLD CALLBACK HANDLER =====
@bot.callback_query_handler(func=lambda call: call.data == "newworld")
def handle_new_world(call):
    # Sanar da Telegram cewa an danna button (domin cire tambarin loading)
    bot.answer_callback_query(call.id)

    # Gina maɓallan (Buttons)
    kb = InlineKeyboardMarkup()
    kb.row(
        InlineKeyboardButton("Film Updater", callback_data="F_updater"),
        InlineKeyboardButton("Repost 🔃", callback_data="repost")
    )

    text = "Nan shine Duniyar Sabunta fina final harda Repost.🤝😊"

    # Turo sabon saƙo zuwa chat
    bot.send_message(call.message.chat.id, text, reply_markup=kb)


import time
from datetime import datetime
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

# Dictionary don adana matakan Admin a Repost
repost_sessions = {}

# ==========================================
# HELPER: GOGE TSOFFIN SAKONNIN REPOST
# ==========================================
def cleanup_repost_sent_messages(uid):
    sess = repost_sessions.get(uid)
    if not sess:
        return
    
    sent_ids = sess.get("sent_msg_ids", [])
    for m_id in sent_ids:
        try:
            bot.delete_message(uid, m_id)
        except Exception:
            pass
    
    # Tsaftace list din bayan an goge
    sess["sent_msg_ids"] = []


# ==========================================
# HELPER: NUNA MATCH NA FIM (PAGINATION SHOW)
# ==========================================
def show_repost_match(uid):
    sess = repost_sessions.get(uid)
    if not sess or "matches" not in sess:
        return

    # 1. Goge duk tsoffin sakonnin shafin baya
    cleanup_repost_sent_messages(uid)

    idx = sess["current_index"]
    matches = sess["matches"]
    current_match = matches[idx]  # Fim/Series na yanzu

    s_id = current_match.get("series_id")
    title = current_match.get("title")
    price = current_match.get("price", 0)
    poster_id = current_match.get("poster_file_id")
    group_key = current_match.get("group_key")
    items_rows = current_match.get("items_rows", [])

    total_files = len(items_rows)

    # Gina Maɓallai (Yes, Next, No)
    kb = InlineKeyboardMarkup()
    kb.row(
        InlineKeyboardButton("✅ Yes", callback_data="repost_confirm_yes"),
        InlineKeyboardButton("Next ➡️", callback_data="repost_confirm_next")
    )
    kb.add(InlineKeyboardButton("❌ No", callback_data="repost_confirm_no"))

    # IDAN FINA-FINAN BASU FI 3 BA (<= 3): Turo kowani video/file sample
    if total_files <= 3:
        m_head = bot.send_message(uid, f"📦 An samu faya-faye guda ({total_files}) a karkashin <b>{title}</b> ({idx + 1}/{len(matches)}):", parse_mode="HTML")
        sess["sent_msg_ids"].append(m_head.message_id)

        for file_id, file_name, _ in items_rows:
            if file_id:
                try:
                    m_doc = bot.send_document(uid, file_id, caption=f"📄 {file_name}")
                    sess["sent_msg_ids"].append(m_doc.message_id)
                except Exception:
                    pass
            time.sleep(0.3)

        caption_text = (
            f"🎬 <b>{title}</b> ({idx + 1}/{len(matches)})\n"
            f"💵 Price: ₦{price:,}\n"
            f"📁 Total Files: {total_files}\n\n"
            f"Wannan ne shine?"
        )
    else:
        caption_text = (
            f"🔍 <b>An samu sakamako ({idx + 1}/{len(matches)}):</b>\n\n"
            f"🎬 <b>{title}</b>\n"
            f"💵 Price: ₦{price:,}\n"
            f"📁 <b>An samu fina-finai guda ({total_files}) a karkashinsa.</b>\n\n"
            f"Wannan ne shine?"
        )

    # Tura Poster idan akwai, ko Message idan babu
    if poster_id:
        m_main = bot.send_photo(uid, poster_id, caption=caption_text, parse_mode="HTML", reply_markup=kb)
    else:
        m_main = bot.send_message(uid, caption_text, parse_mode="HTML", reply_markup=kb)

    sess["sent_msg_ids"].append(m_main.message_id)


# ================= 1. START REPOST CALLBACK =================
@bot.callback_query_handler(func=lambda c: c.data == "repost")
def start_repost_callback(call):
    uid = call.from_user.id

    repost_sessions[uid] = {
        "stage": "awaiting_name",
        "sent_msg_ids": []
    }

    m = bot.send_message(uid, "Oga gaya min wanne fim zamuyi Reposting?😊")
    repost_sessions[uid]["sent_msg_ids"].append(m.message_id)
    bot.answer_callback_query(call.id)


# ================= 2. SEARCH MOVIE BY NAME (SMART MULTI-MATCH SEARCH) =================
@bot.message_handler(
    func=lambda m: m.from_user.id in repost_sessions and repost_sessions[m.from_user.id].get("stage") == "awaiting_name",
    content_types=["text"]
)
def search_repost_movie(m):
    uid = m.from_user.id
    movie_query = m.text.strip()
    sess = repost_sessions[uid]

    progress_msg = bot.send_message(uid, "⏳ Ana bincika DB...")

    conn = get_conn()
    cur = conn.cursor()

    matches = []

    # 1. Bincika duk abubuwan da suka dace a 'series' table
    cur.execute(
        """
        SELECT id, title, price, poster_file_id 
        FROM series 
        WHERE LOWER(title) LIKE LOWER(%s) 
        ORDER BY id DESC
        """,
        (f"%{movie_query}%",)
    )
    series_rows = cur.fetchall()

    found_series_titles = set()

    for s_row in series_rows:
        s_id, title, price, poster_id = s_row
        found_series_titles.add(title.lower())

        cur.execute(
            "SELECT file_id, file_name, group_key FROM items WHERE LOWER(title)=LOWER(%s)",
            (title,)
        )
        items_rows = cur.fetchall()
        group_key = items_rows[0][2] if items_rows else None

        matches.append({
            "series_id": s_id,
            "title": title,
            "price": price or 0,
            "poster_file_id": poster_id,
            "group_key": group_key,
            "items_rows": items_rows
        })

    # 2. FALLBACK / EXTRA SEARCH A ITEMS TABLE
    cur.execute(
        """
        SELECT file_id, file_name, group_key, title, price 
        FROM items 
        WHERE LOWER(title) LIKE LOWER(%s)
        """,
        (f"%{movie_query}%",)
    )
    fallback_items = cur.fetchall()

    cur.close()
    conn.close()

    # Grouping din items
    grouped_items = {}
    for row in fallback_items:
        f_id, f_name, g_key, item_title, item_price = row
        if item_title.lower() not in found_series_titles:
            key = g_key if g_key else f"single_{item_title}"
            if key not in grouped_items:
                grouped_items[key] = {
                    "title": item_title,
                    "price": item_price or 0,
                    "items": []
                }
            grouped_items[key]["items"].append((f_id, f_name, g_key))

    for g_key, data in grouped_items.items():
        matches.append({
            "series_id": None,
            "title": data["title"],
            "price": data["price"],
            "poster_file_id": None,
            "group_key": g_key,
            "items_rows": data["items"]
        })

    bot.delete_message(uid, progress_msg.message_id)

    # Idan gaba daya babu shi
    if not matches:
        bot.send_message(uid, f"❌ Ban samu fim mai sunan '{movie_query}' a 'Series' ko 'Items' table ba. Dan Allah sake gwada wani sunan.")
        del repost_sessions[uid]
        return

    # Adana duk sakamakon bincike a Session
    sess["matches"] = matches
    sess["current_index"] = 0
    sess["stage"] = "confirm_film"

    # Nuna Match na farko
    show_repost_match(uid)


# ================= 3. CONFIRMATION CALLBACKS (YES / NEXT / NO) =================
@bot.callback_query_handler(func=lambda c: c.data in ["repost_confirm_yes", "repost_confirm_next", "repost_confirm_no"])
def handle_repost_confirmation(call):
    uid = call.from_user.id
    sess = repost_sessions.get(uid)

    if not sess or sess.get("stage") != "confirm_film":
        bot.answer_callback_query(call.id, "Session expired.")
        return

    # --- IDAN AKA DANNA NO ---
    if call.data == "repost_confirm_no":
        bot.answer_callback_query(call.id)
        cleanup_repost_sent_messages(uid)
        bot.send_message(uid, "❌ An soke aikin Reposting.")
        del repost_sessions[uid]
        return

    # --- IDAN AKA DANNA NEXT ➡️ ---
    if call.data == "repost_confirm_next":
        idx = sess["current_index"]
        total_matches = len(sess["matches"])

        if idx + 1 < total_matches:
            bot.answer_callback_query(call.id)
            sess["current_index"] += 1
            show_repost_match(uid)
        else:
            # POP SCREEN ALERT IDAN BABU SAURAN SHAFUKAN FIM A GABA
            bot.answer_callback_query(
                call.id,
                text="❌ Babu wani fim a page din gaba!",
                show_alert=True
            )
        return

    # --- IDAN AKA DANNA YES ✅ ---
    if call.data == "repost_confirm_yes":
        bot.answer_callback_query(call.id)

        # Goge sakonnin shafin sakamako
        cleanup_repost_sent_messages(uid)

        # Adana ainihin fim din da aka zaba
        selected = sess["matches"][sess["current_index"]]
        sess["series_id"] = selected["series_id"]
        sess["old_title"] = selected["title"]
        sess["old_price"] = selected["price"]
        sess["poster_file_id"] = selected["poster_file_id"]
        sess["group_key"] = selected["group_key"]

        sess["stage"] = "choose_update_type"

        kb = InlineKeyboardMarkup()
        kb.add(
            InlineKeyboardButton("✅ Yes (Sauya Suna & Poster)", callback_data="repost_change_yes"),
            InlineKeyboardButton("❌ No (Sauya Poster Kawai)", callback_data="repost_change_no")
        )

        m_choose = bot.send_message(
            uid,
            "Za a chanja sabon Poster da Suna/Farashi ne?",
            reply_markup=kb
        )
        sess["sent_msg_ids"].append(m_choose.message_id)


# ================= 4. UPDATE CHOICE CALLBACKS =================
@bot.callback_query_handler(func=lambda c: c.data in ["repost_change_yes", "repost_change_no"])
def handle_update_choice(call):
    uid = call.from_user.id
    sess = repost_sessions.get(uid)

    if not sess or sess.get("stage") != "choose_update_type":
        bot.answer_callback_query(call.id, "Session expired.")
        return

    cleanup_repost_sent_messages(uid)

    if call.data == "repost_change_yes":
        sess["stage"] = "awaiting_full_update"
        m = bot.send_message(
            uid,
            "Aiko min da sabon Hoto tare da Caption (Suna, Farashi, da Cashback idan akwai) kamar sabon fim."
        )
        sess["sent_msg_ids"].append(m.message_id)
    else:
        sess["stage"] = "awaiting_poster_only"
        m = bot.send_message(
            uid,
            "Aiko min da Sabon Poster (Hoto kawai) ba tare da ka rubuta Suna ko Farashi ba."
        )
        sess["sent_msg_ids"].append(m.message_id)

    bot.answer_callback_query(call.id)


# ================= 5. RECEIVE PHOTO & EXECUTE REPOST =================
@bot.message_handler(
    content_types=["photo"],
    func=lambda m: m.from_user.id in repost_sessions and repost_sessions[m.from_user.id].get("stage") in ["awaiting_full_update", "awaiting_poster_only"]
)
def execute_repost_finalize(m):
    uid = m.from_user.id
    sess = repost_sessions.get(uid)
    stage = sess.get("stage")

    poster_file_id = m.photo[-1].file_id
    old_title = sess["old_title"]
    group_key = sess["group_key"]
    series_id = sess.get("series_id")

    cashback_amount = 0

    if stage == "awaiting_full_update":
        raw_caption = m.caption or ""

        all_lines = [line.strip() for line in raw_caption.strip().split("\n")]
        valid_lines = [l for l in all_lines if l]

        if len(valid_lines) < 2:
            bot.send_message(uid, "❌ Caption bai dace ba. Akalla ana bukatar Suna da Farashi.")
            return

        new_title = valid_lines[0]

        last_valid = valid_lines[-1]
        if last_valid.lower().startswith('c') and last_valid[1:].replace(",", "").strip().isdigit():
            cashback_amount = int(last_valid[1:].replace(",", "").strip())
            valid_lines.pop()
            for i in range(len(all_lines) - 1, -1, -1):
                if all_lines[i] == last_valid:
                    all_lines.pop(i)
                    break

        if len(valid_lines) < 2:
            bot.send_message(uid, "❌ Caption bai dace ba. Muna buƙatar Suna da Farashi.")
            return

        raw_price = valid_lines[-1]
        has_comma = "," in raw_price

        try:
            new_price = int(raw_price.replace(",", "").strip())
        except ValueError:
            bot.send_message(uid, f"❌ An samu matsala gane farashi daga: '{raw_price}'. Tabbatar lambobi me kawai.")
            return

        last_line_raw = all_lines[-1] if all_lines else ""
        if last_line_raw == raw_price:
            channel_display_title = "\n".join(all_lines[:-1]).strip()
        else:
            joined_text = "\n".join(all_lines)
            idx = joined_text.rfind(raw_price)
            channel_display_title = joined_text[:idx].strip() if idx != -1 else joined_text.strip()

    else:
        new_title = old_title
        new_price = sess["old_price"]
        channel_display_title = old_title
        has_comma = True

    # ================= DATABASE UPDATES =================
    conn = get_conn()
    cur = conn.cursor()

    try:
        if series_id:
            cur.execute(
                "UPDATE series SET title=%s, price=%s, poster_file_id=%s WHERE id=%s",
                (new_title, new_price, poster_file_id, series_id)
            )

        cur.execute(
            "UPDATE items SET title=%s, price=%s, cashback_amount=%s WHERE group_key=%s",
            (new_title, new_price, cashback_amount, group_key)
        )

        try:
            cur.execute(
                "UPDATE user_movies SET title=%s WHERE title=%s",
                (new_title, old_title)
            )
        except Exception:
            pass

        conn.commit()

    except Exception as e:
        conn.rollback()
        cur.close()
        conn.close()
        bot.send_message(uid, f"❌ An sami matsalar gyara DB: {e}")
        return

    cur.close()
    conn.close()

    # Goge saƙonnin matakan baya kafin aikawa zuwa Channel
    cleanup_repost_sent_messages(uid)

    # ================= PUBLIC POST TO CHANNEL =================
    try:
        display_price = f"{new_price:,}" if has_comma else str(new_price)

        kb = InlineKeyboardMarkup()
        kb.add(
            InlineKeyboardButton(
                "🛒 Add to cart",
                callback_data=f"addcartdm:{group_key}"
            ),
            InlineKeyboardButton(
                "💳 Buy now",
                url=f"https://t.me/{BOT_USERNAME}?start=groupitem_{group_key}"
            )
        )

        bot.send_photo(
            CHANNEL,
            poster_file_id,
            caption=f"🎬 <b>{channel_display_title}</b>\n💵Price: ₦{display_price}",
            parse_mode="HTML",
            reply_markup=kb
        )

        # Sanar da Admin sakamakon aiki
        bot.send_message(
            uid,
            f"🎉 <b>An kammala Aikin Reposting ba wata matsala!</b>\n\n"
            f"📢 An aika post zuwa Channel.\n"
            f"🔹 Series DB: {'YES' if series_id else 'SKIPPED (Not in Series)'}\n"
            f"🔹 Items DB: YES\n"
            f"🔹 User Movies DB: YES",
            parse_mode="HTML"
        )

    except Exception as e:
        bot.send_message(uid, f"⚠️ An gyara DB amma an sami matsalar aika post zuwa Channel: {e}")

    del repost_sessions[uid]



# ======================================================
# LANGUAGE SWITCH (EDIT ONLY)
# ======================================================
@bot.callback_query_handler(func=lambda c: c.data.startswith("howto_"))
def howto_language_switch(c):

    try:
        lang, version = c.data.split(":")
        version = int(version)
    except Exception:
        return

    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT hausa_text, english_text
            FROM how_to_buy
            WHERE version=%s
            """,
            (version,)
        )
        row = cur.fetchone()
        cur.close()
    except Exception:
        return

    if not row:
        bot.answer_callback_query(c.id, "❌ Version bai wanzu ba.")
        return

    hausa_text, english_text = row
    text = english_text if lang == "howto_en" else hausa_text

    kb = types.InlineKeyboardMarkup()
    kb.row(
        types.InlineKeyboardButton("🇬🇧 English", callback_data=f"howto_en:{version}"),
        types.InlineKeyboardButton("🇳🇬 Hausa", callback_data=f"howto_ha:{version}")
    )

    try:
        bot.edit_message_caption(
            chat_id=c.message.chat.id,
            message_id=c.message.message_id,
            caption=text,
            reply_markup=kb
        )
    except Exception:
        pass

    bot.answer_callback_query(c.id)


@bot.message_handler(commands=["sales"])
def admin_sales_command(msg):
    if msg.from_user.id != ADMIN_ID:
        return

    now = _ng_now()
    since = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    send_sales_report(
        since,
        f"📊 MONTHLY SALES REPORT ({now.strftime('%B %Y')})",
        ADMIN_ID,
        silent_if_empty=False
    )

# --- Added callback handler for in-bot "View All Movies" buttons ---
@bot.callback_query_handler(func=lambda c: c.data in ("view_all_movies","viewall"))
def _callback_view_all(call):
    uid = call.from_user.id
    # Build a small message-like object expected by send_weekly_list
    class _Msg:
        def __init__(self, uid):
            self.chat = type('X', (), {'id': uid})
            self.text = ""
    try:
        send_weekly_list(_Msg(uid))
        bot.answer_callback_query(call.id)
    except Exception as e:
        bot.answer_callback_query(call.id, "An samu matsala wajen nuna jerin.")

 #======================================================

# ========= HARD START BUYD =========
@bot.message_handler(
    func=lambda m: m.text
    and m.text.startswith("/start ")
    and m.text.split(" ", 1)[1].startswith("buyd_")
)
def __hard_start_buyd(msg):
    return buyd_deeplink_handler(msg)


# ========= HARD START GROUPITEM =========
@bot.message_handler(
    func=lambda m: m.text
    and m.text.startswith("/start ")
    and m.text.split(" ", 1)[1].startswith("groupitem_")
)
def __hard_start_groupitem(msg):
    return groupitem_deeplink_handler(msg)

# --- Added deep-link start handler for viewall/weakupdate (runs before other start handlers) ---  
@bot.message_handler(func=lambda m: (m.text or "").strip().split(" ")[0]=="/start" and len((m.text or "").strip().split(" "))>1 and (m.text or "").strip().split(" ")[1] in ("viewall","weakupdate"))  
def _start_deeplink_handler(msg):  
    """  
    Catch /start viewall or /start weakupdate deep-links from channel posts.  
    This handler tries to send the weekly list directly and then returns without invoking the normal start flow.  
    Placed early to take precedence over other start handlers.  
    """  
    try:  
        send_weekly_list(msg)  
    except Exception as e:  
        try:  
            bot.send_message(msg.chat.id, "An samu matsala wajen nuna weekly list.")  
        except:  
            pass  
    return




# ================== END RUKUNI B ==================



# --- Added callback handler for in-bot "View All Movies" buttons ---
@bot.callback_query_handler(func=lambda c: c.data in ("view_all_movies","viewall"))
def _callback_view_all(call):
    uid = call.from_user.id
    # Build a small message-like object expected by send_weekly_list
    class _Msg:
        def __init__(self, uid):
            self.chat = type('X', (), {'id': uid})
            self.text = ""
    try:
        send_weekly_list(_Msg(uid))
        bot.answer_callback_query(call.id)
    except Exception as e:
        bot.answer_callback_query(call.id, "An samu matsala wajen nuna jerin.")





# ========== HELPERS ==========
def check_join(uid):
    try:
        member = bot.get_chat_member(CHANNEL, uid)
        return member.status in ("member", "administrator", "creator", "restricted")
    except Exception:
        return False

# name anonymization
def mask_name(fullname):
    """Mask parts of the name as requested: Muhmad, Khid, Sa*i style."""
    if not fullname:
        return "User"
    s = re.sub(r"\s+", " ", fullname.strip())
    # split on non-alphanumeric to preserve parts
    parts = re.split(r'(\W+)', s)
    out = []
    for p in parts:
        if not p or re.match(r'\W+', p):
            out.append(p)
            continue
        # p is a word
        n = len(p)
        if n <= 2:
            out.append(p[0] + "*"*(n-1))
            continue
        # keep first 2 and last 1, hide middle with **
        if n <= 4:
            keep = p[0] + "*"*(n-2) + p[-1]
            out.append(keep)
        else:
            # first two, two stars, last one
            out.append(p[:2] + "**" + p[-1])
    return "".join(out)

def tr_user(uid, key, default=""):
    return default

# ===== farko =====
def reply_menu(uid=None):
    kb = InlineKeyboardMarkup()

    # ===== WALLET (TOP BUTTON) =====
    kb.add(
        InlineKeyboardButton("🏦MY WALLET💵", callback_data="wallet")
    )

    # ===== Labels =====
    paid_orders_label = "🗂Paid Orders"
    my_orders_label   = "Pending order"

    cart_label    = tr_user(uid, "btn_cart", default="Check cart")
    films_label   = "🎬Check Films"
    support_label = tr_user(uid, "btn_support", default="📞Help Center")
    channel_label = tr_user(uid, "btn_channel", default="🏘Our Channel")

    # ===== ROW 1 (PAID + MY ORDERS) =====
    kb.row(
        InlineKeyboardButton(paid_orders_label, callback_data="paid_orders"),
        InlineKeyboardButton(my_orders_label, callback_data="myorders_new")
    )

    # ===== ROW 2 (CHECK FILMS + SUPPORT) =====
    kb.row(
        InlineKeyboardButton(
            films_label,
            url=f"https://t.me/{CHANNEL.lstrip('@')}"
        ),
        InlineKeyboardButton(
            support_label,
            url=f"https://t.me/{ADMIN_USERNAME}"
        )
    )

    # ===== ROW 3 (OUR CHANNEL + CHECK CART) =====
    kb.row(
        InlineKeyboardButton(
            channel_label,
            url=f"https://t.me/{CHANNEL.lstrip('@')}"
        ),
        InlineKeyboardButton(
            cart_label,
            callback_data="viewcart"
        )
    )

    # ===== ROW 4 (VIP GROUP) =====
    kb.add(
        InlineKeyboardButton("💎 VIP GROUP", callback_data="vipgroup")
    )

    # ===== ADMIN ONLY BUTTONS =====
    if uid in ADMINS:
        kb.row(
            InlineKeyboardButton("🏛SERIES&MOV🌐", callback_data="groupitems"),
            InlineKeyboardButton("NEW WORLD 🌎", callback_data="newworld")
        )

    return kb
# ===== end =====



def user_main_menu(uid=None):
    kb = ReplyKeyboardMarkup(resize_keyboard=True)

    cart_label = tr_user(uid, "btn_cart", default="Check cart")
    help_label = tr_user(uid, "btn_help", default="HELP")
    vip_label = "🔐VIP GROUP"
    done_label = "Done"
    wallet_label = "🏦My wallet💰"

    # ===== MY WALLET a sama =====
    kb.row(
        KeyboardButton(wallet_label)
    )

    # ===== VIP GROUP a kasa kadan =====
    kb.row(
        KeyboardButton(vip_label)
    )

    # ===== HELP da CART a layi daya =====
    if str(uid) == str(ADMIN_ID):   # 🔐 Admin only check
        kb.row(
            KeyboardButton(help_label),
            KeyboardButton(cart_label),
            KeyboardButton(done_label)   # Admin kaɗai zai gani
        )
    else:
        kb.row(
            KeyboardButton(help_label),
            KeyboardButton(cart_label)
        )

    return kb



#Start
def movie_buttons_inline(mid, user_id=None):
    kb = InlineKeyboardMarkup()

    add_cart = tr_user(user_id, "btn_add_cart", default="➕ Add to Cart")
    buy_now  = tr_user(user_id, "btn_buy_now", default="💳 Buy Now")
    channel  = tr_user(user_id, "btn_channel", default="🏘Our Channel")

    kb.add(
        InlineKeyboardButton(add_cart, callback_data=f"addcartdm:{mid}"),
        InlineKeyboardButton(
            buy_now,
            url=f"https://t.me/{BOT_USERNAME}?start=buyd_{mid}"
        )
    )
#end
    # 🛑 Idan user_id == None → channel ne → kada a ƙara sauran buttons
    if user_id is None:
        return kb

    # 🔰 Idan private chat ne → saka sauran buttons
    kb.row(
        
        InlineKeyboardButton(channel, url=f"https://t.me/{CHANNEL.lstrip('@')}")
    )

  

    return kb
#END

# ========== START ==========
@bot.message_handler(commands=["start"])
def start(message):
    uid = message.from_user.id
    fname = message.from_user.first_name or ""
    uname = f"@{message.from_user.username}" if message.from_user.username else "Babu username"
    text = (message.text or "").strip()

    # ========= REF =========
    param = None
    if text.startswith("/start "):
        param = text.split(" ", 1)[1].strip()
    elif text.startswith("/start"):
        parts = text.split(" ", 1)
        if len(parts) > 1:
            param = parts[1].strip()

    if param and param.startswith("ref"):
        try:
            ref_id = int(param[3:])
            add_referral(ref_id, uid)
            try:
                bot.send_message(
                    ref_id,
                    f"Someone used your invite link! ID: <code>{uid}</code>",
                    parse_mode="HTML"
                )
            except Exception as e:
                pass
        except Exception as e:
            pass

    # ========= ADMIN NOTIFY =========
    try:
        bot.send_message(
            ADMIN_ID,
            f"🟢 SABON VISITOR!\n\n"
            f"👤 Sunan: <b>{fname}</b>\n"
            f"🔗 Username: {uname}\n"
            f"🆔 ID: <code>{uid}</code>",
            parse_mode="HTML"
        )
    except Exception as e:
        print("Failed to notify admin about visitor:", e)

    # ========= JOIN CHECK =========
    try:
        joined = check_join(uid)
    except Exception as e:
        joined = False


    # ❌ IDAN BAI SHIGA BA
    if not joined:
        kb = InlineKeyboardMarkup()
        kb.add(
            InlineKeyboardButton(
                "Join Channel",
                url=f"https://t.me/{CHANNEL.lstrip('@')}"
            )
        )
        kb.add(
            InlineKeyboardButton(
                "I've Joined✅",
                callback_data="checkjoin"
            )
        )
        bot.send_message(
            uid,
            "⚠️ Kafin ka ci gaba, dole ne ka shiga channel ɗinmu.",
            reply_markup=kb
        )
        return

    # ========= MENUS =========
    bot.send_message(
        uid,
        "Abokin hulɗa, muna farin cikin maraba da kai na zuwa shagon fina-finanmu.",
        reply_markup=user_main_menu(uid)
    )
    bot.send_message(
        uid,
        "Shagon Algaita Movie Store na kawo maka zaɓaɓɓun fina-finai masu inganci. Mun tace su tsaf daga ɗanyen kaya, mun ware mafi kyau kawai. Duk fim ɗin da ka siya a nan, tabbas ba za mu ba ka kunya ba.\n\n Muna kawo fina-finan kowanne kamfanin fassara anan.",
        reply_markup=reply_menu(uid)
    )


# ========= CHECK JOIN CALLBACK =========
@bot.callback_query_handler(func=lambda call: call.data == "checkjoin")
def checkjoin_callback(call):
    uid = call.from_user.id
    fname = call.from_user.first_name or ""

    try:
        joined = check_join(uid)
    except Exception as e:
        joined = False

    if not joined:
        bot.answer_callback_query(
            call.id,
            f"Malam {fname}\n\nHar yanzu baka shiga channel ɗinmu ba.\nDa fatan za ka shiga kafin ka ci gaba.",
            show_alert=True
        )
        return

    bot.answer_callback_query(call.id)

    # 👇 NAN NE GYARAN DA YA HANA BOT YA KIRA KANSA
    class FakeMessage:
        def __init__(self, user):
            self.from_user = user
            self.text = "/start"

    fake_message = FakeMessage(call.from_user)

    try:
        start(fake_message)
    except Exception as e:
        bot.send_message(ADMIN_ID, f"ERROR calling start():\n{e}")


# ======================================
# ======================================
# TEXT BUTTON HANDLER (GLOBAL SAFE)
# ======================================
@bot.message_handler(
    func=lambda msg: (
        isinstance(getattr(msg, "text", None), str)
        and msg.text.strip() in ["HELP", "Check cart", "🔐VIP GROUP", "🏦My wallet💰"]
    )
)
def user_buttons(message):

    txt = message.text.strip()
    uid = str(message.from_user.id)   # 🔐 STRING FOR POSTGRES


    # ======= HELP =======
    if txt == "HELP":

        kb = InlineKeyboardMarkup()

        if ADMIN_USERNAME:
            kb.add(
                InlineKeyboardButton(
                    "Contact Admin",
                    url=f"https://t.me/{ADMIN_USERNAME}"
                )
            )

        try:
            bot.send_message(
                message.chat.id,
                "Need help? Contact the admin.",
                reply_markup=kb
            )

        except Exception as e:
            bot.send_message(
                message.chat.id,
                f"❌ HELP ERROR:\nType: {type(e).__name__}\nMsg: {str(e)}"
            )

        return


    # ======= CHECK CART =======
    if txt == "Check cart":

        try:
            show_cart(message.chat.id, uid)

        except Exception as e:

            import traceback
            error_details = traceback.format_exc()

            bot.send_message(
                message.chat.id,
                f"❌ CHECK CART ERROR\n\n"
                f"Type: {type(e).__name__}\n"
                f"Message: {str(e)}\n\n"
                f"Full Trace:\n{error_details[:3000]}"
            )

            bot.send_message(
                message.chat.id,
                "⚠️ An samu matsala wajen bude cart."
            )

        return


    # ======= VIP GROUP =======
    if txt == "🔐VIP GROUP":

        class CallMock:
            def __init__(self, msg):
                self.id = "vip_text_button"
                self.from_user = msg.from_user
                self.message = msg

        vip_group_info(CallMock(message))
        return


    # ======= MY WALLET =======
    if txt == "🏦My wallet💰":

        class CallMock:
            def __init__(self, msg):
                self.id = "wallet_text_button"
                self.from_user = msg.from_user
                self.message = msg

        try:
            # kira asalin wallet block
            open_wallet(CallMock(message))

        except Exception as e:

            import traceback
            error_details = traceback.format_exc()

            bot.send_message(
                message.chat.id,
                f"❌ WALLET ERROR\n\n"
                f"Type: {type(e).__name__}\n"
                f"Message: {str(e)}\n\n"
                f"Trace:\n{error_details[:3000]}"
            )

        return




# ======================================
# ======================================

# ======================================
# CLEAR CART
# ======================================
def clear_cart(uid):
    uid = str(uid)
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM cart WHERE user_id = %s",
            (uid,)
        )
        conn.commit()
        cur.close()
    except Exception as e:
        conn.rollback()
        print("CLEAR CART ERROR:", e)

# ======================================
# GET CART (POSTGRES SAFE)
# ======================================
def get_cart(uid):
    uid = str(uid)
    conn = None
    cur = None

    try:
        conn = get_conn()
        cur = conn.cursor()

        cur.execute("""
            SELECT
                c.item_id,
                i.title,
                i.price,
                i.file_id
            FROM cart c
            JOIN items i ON i.id = c.item_id
            WHERE c.user_id = %s
            ORDER BY c.id DESC
        """, (uid,))

        rows = cur.fetchall()
        return rows

    except Exception as e:
        print("GET_CART ERROR:", e)
        return []

    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()
# ======================================
def get_credits_for_user(user_id):
    return 0, []


# ======================================
# PARSE CAPTION (TITLE + PRICE)
# ======================================
def parse_caption_for_title_price(text):
    if not text:
        return None, None

    text = text.replace("₦", "").strip()

    m = re.match(r"^(.*?)[\s\-]+(\d+)$", text)
    if m:
        return m.group(1).strip(), int(m.group(2))

    parts = text.splitlines()
    if len(parts) >= 2 and parts[1].strip().isdigit():
        return parts[0].strip(), int(parts[1].strip())

    return None, None

@bot.message_handler(
    func=lambda m: m.from_user.id == ADMIN_ID and m.from_user.id in admin_states
)
def admin_inputs(message):
    try:
        state_entry = admin_states.get(message.from_user.id)
        if not state_entry:
            return

        state = state_entry.get("state")

        # ⚠️ NOTE:
        # An cire ADD MOVIE logic, amma sauran admin states
        # (weak_update, update_week, da sauransu)
        # suna nan a sauran code ɗinka

        return

    except Exception as e:
        print("ADMIN INPUT ERROR:", e)
        return




    # ========== CANCEL ==========
@bot.message_handler(commands=["cancel"])
def cancel_cmd(message):
    if message.from_user.id == ADMIN_ID and admin_states.get(ADMIN_ID) and admin_states[ADMIN_ID].get("state") in ("weak_update", "update_week"):
        inst = admin_states[ADMIN_ID]
        inst_msg_id = inst.get("inst_msg_id")
        if inst_msg_id:
            try:
                bot.delete_message(chat_id=ADMIN_ID, message_id=inst_msg_id)
            except Exception as e:
                print("Failed to delete instruction message on cancel:", e)
        admin_states.pop(ADMIN_ID, None)
        bot.reply_to(message, "An soke Update/Weak update kuma an goge sakon instruction.")
        return

    if message.from_user.id == ADMIN_ID and admin_states.get(ADMIN_ID):
        admin_states.pop(ADMIN_ID, None)
        bot.reply_to(message, "An soke aikin admin na yanzu.")
        return



# ==================================================
# ==================================================
def get_cart(uid):
    uid = str(uid)  # 🔐 MUHIMMI

    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                c.item_id,
                i.title,
                i.price,
                i.file_id,
                i.group_key
            FROM cart c
            JOIN items i ON i.id = c.item_id
            WHERE c.user_id = %s
            """,
            (uid,)
        )
        rows = cur.fetchall()
        cur.close()
        return rows

    except Exception as e:
        # 🔥 DEBUG MAI KARFI
        print("GET_CART ERROR:", e)
        return []
# End


# # ========== BUILD CART VIEW (GROUP-AWARE - FIXED & SAFE) ==========
def build_cart_view(uid):
    uid = str(uid)  # 🔐 MUHIMMI
    rows = get_cart(uid)

    kb = InlineKeyboardMarkup()

    # ===== IDAN CART BABU KOMAI =====
    if not rows:
        text = (
            "<b>You haven’t added any items to your cart yet.\n\n"
            "Check our channel to buy movie.</b>"
        )

        kb.row(
            InlineKeyboardButton(
                "🏘 Our Channel",
                url=f"https://t.me/{CHANNEL.lstrip('@')}"
            )
        )
        return text, kb

    total = 0
    lines = []

    # ===============================
    # GROUP ITEMS BY GROUP_KEY
    # ===============================
    grouped = {}

    for movie_id, title, price, file_id, group_key in rows:
        key = group_key or f"single_{movie_id}"

        if key not in grouped:
            grouped[key] = {
                "ids": [],
                "title": title or "🧺 Group / Series Item",
                "price": int(price or 0),
                "group_key": group_key
            }

        grouped[key]["ids"].append(movie_id)

    # ===============================
    # DISPLAY ITEMS
    # ===============================
    for key, g in grouped.items():
        ids = g["ids"]
        title = g["title"]
        price = g["price"]
        group_key = g["group_key"]

        total += price
        lines.append(f"🎬 {title} — ₦{price}")

        # ===== SAFE CALLBACK DATA =====
        if group_key:
            # use group_key only (SHORT & SAFE)
            callback_value = group_key
        else:
            # single item → use id
            callback_value = ids[0]

        kb.add(
            InlineKeyboardButton(
                f"❌ Remove: {title}",
                callback_data=f"removecart:{callback_value}"
            )
        )

    # ===== TOTAL =====
    lines.append("")
    lines.append(f"<b>Total:</b> ₦{total}")

    text = (
        "🛒 <b>Your cart list.</b>\n\n"
        + "\n".join(lines)
    )

    # ===== ACTION BUTTONS =====
    kb.row(
        InlineKeyboardButton("🧹 Clear Cart", callback_data="clearcart"),
        InlineKeyboardButton("💵 CHECKOUT", callback_data="checkout")
    )

    # ===== OUR CHANNEL BUTTON =====
    kb.row(
        InlineKeyboardButton(
            "🏘 Our Channel",
            url=f"https://t.me/{CHANNEL.lstrip('@')}"
        )
    )

    return text, kb
    # ================= USER RESEND SEARCH (USING user_movies) =================

@bot.message_handler(
    func=lambda m: m.from_user.id in admin_states
    and admin_states.get(m.from_user.id, {}).get("state") in (
        "search_menu",
        "browse_menu",
        "series_menu",
        "search_trending",
    )
)
def ignore_unexpected_text(m):
    uid = m.from_user.id
    bot.send_message(
        uid,
        "ℹ️ Don Allah ka yi amfani da *buttons* da ke ƙasa.",
        parse_mode="Markdown"
    )
# ======================================================
# ACTIVE BUYERS (ADMIN ONLY | PAGINATION | EDIT MODE)

from psycopg2.extras import RealDictCursor

# ================== CANCEL ORDER (POSTGRES | SAFE | EDIT MESSAGE) ==================
@bot.callback_query_handler(func=lambda c: c.data and c.data.startswith("cancel:"))
def cancel_order_handler(c):
    uid = c.from_user.id
    bot.answer_callback_query(c.id)

    try:
        order_id = c.data.split("cancel:", 1)[1]
    except Exception:
        return

    conn = get_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    # 🔎 Tabbatar order na wannan user ne kuma unpaid
    try:
        cur.execute(
            """
            SELECT id
            FROM orders
            WHERE id=%s
              AND user_id=%s
              AND paid=0
            """,
            (order_id, uid)
        )
        order = cur.fetchone()
    except Exception:
        cur.close()
        conn.close()
        return

    if not order:
        try:
            bot.edit_message_text(
                "❌ <b>Ba a sami order ba ko kuma an riga an biya shi.</b>",
                chat_id=uid,
                message_id=c.message.message_id,
                parse_mode="HTML"
            )
        except:
            pass

        cur.close()
        conn.close()
        return

    # 🧹 Goge order_items gaba ɗaya
    try:
        cur.execute(
            "DELETE FROM order_items WHERE order_id=%s",
            (order_id,)
        )

        # 🧹 Goge order
        cur.execute(
            "DELETE FROM orders WHERE id=%s",
            (order_id,)
        )

        conn.commit()
    except Exception:
        conn.rollback()
        cur.close()
        conn.close()
        return

    # ✏️ EDIT ORIGINAL MESSAGE INSTEAD OF SENDING NEW ONE
    try:
        bot.edit_message_text(
            "❌ <b>An soke wannan order ɗin.</b>",
            chat_id=uid,
            message_id=c.message.message_id,
            parse_mode="HTML"
        )
    except:
        pass

    cur.close()
    conn.close()




# ================== END RUKUNI B ==================
@bot.message_handler(commands=["sales"])
def admin_sales_command(msg):
    if msg.from_user.id != ADMIN_ID:
        return

    now = _ng_now()
    since = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    send_sales_report(
        since,
        f"📊 MONTHLY SALES REPORT ({now.strftime('%B %Y')})",
        ADMIN_ID,
        silent_if_empty=False
    )

# --- Added callback handler for in-bot "View All Movies" buttons ---
@bot.callback_query_handler(func=lambda c: c.data in ("view_all_movies","viewall"))
def _callback_view_all(call):
    uid = call.from_user.id
    # Build a small message-like object expected by send_weekly_list
    class _Msg:
        def __init__(self, uid):
            self.chat = type('X', (), {'id': uid})
            self.text = ""
    try:
        send_weekly_list(_Msg(uid))
        bot.answer_callback_query(call.id)
    except Exception as e:
        bot.answer_callback_query(call.id, "An samu matsala wajen nuna jerin.")





# ========== HELPERS =======
# ========== detect forwarded channel post ==========
@bot.message_handler(
    func=lambda m: getattr(m, "forward_from_chat", None) is not None
    or getattr(m, "forward_from_message_id", None) is not None
)
def handle_forwarded_post(m):
    fc = getattr(m, "forward_from_chat", None)
    fid = getattr(m, "forward_from_message_id", None)

    if not fc and not fid:
        return

    try:
        chat_info = ""

        if fc:
            if getattr(fc, "username", None):
                chat_info = f"@{fc.username}"
            else:
                chat_info = f"chat_id:{fc.id}"
        else:
            chat_info = "Unknown channel"

        if fid:
            bot.reply_to(
                m,
                f"Original channel: {chat_info}\nOriginal message id: {fid}"
            )
        else:
            bot.reply_to(
                m,
                f"Original channel: {chat_info}\nMessage id not found."
            )

    except Exception as e:
        print("forward handler error:", e)


# ========== show_cart ==========
# ========== show_cart ==========
def show_cart(chat_id, user_id):

    user_id = str(user_id)   # 🔐 MUHIMMI

    rows = get_cart(user_id)

    kb = InlineKeyboardMarkup()

    # ===== IDAN CART EMPTY =====
    if not rows:
        kb.row(
            InlineKeyboardButton(
                "🏘Our Channel",
                url=f"https://t.me/{CHANNEL.lstrip('@')}"
            )
        )

        s = tr_user(
            user_id,
            "cart_empty",
            default="You haven’t added any items to your cart yet,\n\nCheck our channel to buy movie."
        )

        msg = bot.send_message(chat_id, s, reply_markup=kb)
        cart_sessions[str(user_id)] = msg.message_id
        return

    text_lines = ["🛒 <b>Your cart list.</b>"]
    total = 0

    # ===============================
    # GROUP ITEMS BY group_key
    # ===============================
    grouped = {}

    for row in rows:

        # 🔥 SAFE UNPACK
        if len(row) == 5:
            movie_id, title, price, file_id, group_key = row
        else:
            # idan group_key babu
            movie_id, title, price, file_id = row
            group_key = None

        key = group_key if group_key else f"single_{movie_id}"

        if key not in grouped:
            grouped[key] = {
                "ids": [],
                "title": title or "📦 Group / Series Item",
                "price": int(price or 0)
            }

        grouped[key]["ids"].append(movie_id)

    # ===============================
    # DISPLAY ITEMS
    # ===============================
    for key, g in grouped.items():
        ids = g["ids"]
        title = g["title"]
        price = int(g["price"] or 0)

        total += price

        if price > 0:
            text_lines.append(f"• {title} — ₦{price}")
        else:
            text_lines.append(f"• {title} — 📦 Series")

        # 🔥 VERY IMPORTANT (Telegram limit 64 chars)
        ids_str = "_".join(str(i) for i in ids)

        if len(ids_str) > 40:
            # idan yayi tsawo, amfani da key maimakon ids
            ids_str = str(key)[:40]

        kb.add(
            InlineKeyboardButton(
                f"❌ Remove: {title[:18]}",
                callback_data=f"removecart:{ids_str}"
            )
        )

    text_lines.append(f"\n<b>Total:</b> ₦{total}")

    # ===============================
    # ACTION BUTTONS
    # ===============================
    kb.row(
        InlineKeyboardButton("🧹 Clear Cart", callback_data="clearcart"),
        InlineKeyboardButton("💵 CHECKOUT", callback_data="checkout")
    )

    kb.row(
        InlineKeyboardButton(
            "🏘Our Channel",
            url=f"https://t.me/{CHANNEL.lstrip('@')}"
        )
    )

    msg = bot.send_message(
        chat_id,
        "\n".join(text_lines),
        reply_markup=kb,
        parse_mode="HTML"
    )

    cart_sessions[str(user_id)] = msg.message_id
# ---------- weekly button ----------
@bot.callback_query_handler(func=lambda c: c.data == "weekly_films")
def send_weekly_films(call):
    return send_weekly_list(call.message)


# ---------- My Orders (UNPAID with per-item REMOVE | OWNERSHIP SAFE) ----------
ORDERS_PER_PAGE = 5

def build_unpaid_orders_view(uid, page):
    offset = page * ORDERS_PER_PAGE

    conn = get_conn()
    cur = conn.cursor()

    # ===== COUNT ORDERS (IGNORE EMPTY + OWNED ITEMS) =====
    cur.execute(
        """
        SELECT COUNT(DISTINCT o.id)
        FROM orders o
        WHERE o.user_id=%s
          AND o.paid=0
          AND EXISTS (
              SELECT 1 FROM order_items oi
              WHERE oi.order_id = o.id
                AND NOT EXISTS (
                    SELECT 1 FROM user_movies um
                    WHERE um.user_id=%s
                      AND um.item_id=oi.item_id
                )
          )
        """,
        (uid, uid)
    )
    total = cur.fetchone()[0]

    # ===== IF NO UNPAID LEFT =====
    if total == 0:

        cur.close()
        conn.close()

        kb = InlineKeyboardMarkup()
        kb.add(
            InlineKeyboardButton(
                "🏘 Our Channel",
                url=f"https://t.me/{CHANNEL.lstrip('@')}"
            )
        )

        return (
            "📩<b>There are no unpaid orders.\n\nGo to our channel to buy Films</b>",
            kb
        )

    # ===== TOTAL BALANCE (IGNORE OWNED ITEMS) =====
    cur.execute(
        """
        SELECT COALESCE(SUM(o.amount), 0)
        FROM orders o
        WHERE o.user_id=%s
          AND o.paid=0
          AND EXISTS (
              SELECT 1 FROM order_items oi
              WHERE oi.order_id=o.id
                AND NOT EXISTS (
                    SELECT 1 FROM user_movies um
                    WHERE um.user_id=%s
                      AND um.item_id=oi.item_id
                )
          )
        """,
        (uid, uid)
    )
    total_amount = cur.fetchone()[0]

    # ===== FETCH ORDERS (OWNERSHIP SAFE) =====
    cur.execute(
        """
        SELECT
            o.id,
            COUNT(oi.item_id) AS items_count,
            o.amount AS amount,
            MAX(i.title) AS title,
            COUNT(DISTINCT i.group_key) AS gk_count,
            MIN(oi.price) AS base_price,
            MIN(i.group_key) AS group_key
        FROM orders o
        JOIN order_items oi ON oi.order_id = o.id
        LEFT JOIN items i ON i.id = oi.item_id
        WHERE o.user_id=%s
          AND o.paid=0
          AND NOT EXISTS (
              SELECT 1 FROM user_movies um
              WHERE um.user_id=%s
                AND um.item_id=oi.item_id
          )
        GROUP BY o.id
        ORDER BY o.created_at DESC
        LIMIT %s OFFSET %s
        """,
        (uid, uid, ORDERS_PER_PAGE, offset)
    )
    rows = cur.fetchall()

    text = f"📩<b>Your unpaid orders ({total})</b>\n\n"
    kb = InlineKeyboardMarkup()

    for oid, count, amount, title, gk_count, base_price, group_key in rows:

        if count > 1 and gk_count == 1:
            name = f"{title} (EP {count})"
            show_amount = base_price
        else:
            if count == 1:
                name = title or "Single item"
            else:
                name = f"Group order ({count} items)"
            show_amount = amount

        short = name[:27] + "…" if len(name) > 27 else name
        text += f"• {short} — ₦{int(show_amount)}\n"

        kb.row(
            InlineKeyboardButton(
                f"❌ Remove {short}",
                callback_data=f"remove_unpaid:{oid}"
            )
        )

    text += f"\n<b>Total balance:</b> ₦{int(total_amount)}"

    nav = []
    if page > 0:
        nav.append(
            InlineKeyboardButton(
                "◀️ Back",
                callback_data=f"unpaid_prev:{page-1}"
            )
        )
    if offset + ORDERS_PER_PAGE < total:
        nav.append(
            InlineKeyboardButton(
                "Next ▶️",
                callback_data=f"unpaid_next:{page+1}"
            )
        )
    if nav:
        kb.row(*nav)

    kb.row(
        InlineKeyboardButton("💳 Pay all", callback_data="payall:"),
        InlineKeyboardButton("📩 Paid orders", callback_data="paid_orders")
    )

    kb.row(
        InlineKeyboardButton("🗑 Delete unpaid", callback_data="delete_unpaid")
    )

    kb.row(
        InlineKeyboardButton(
            "🏘 Our Channel",
            url=f"https://t.me/{CHANNEL.lstrip('@')}"
        )
    )

    cur.close()
    conn.close()
    return text, kb

def build_paid_orders_view(uid, page):
    offset = page * ORDERS_PER_PAGE

    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        "SELECT COUNT(*) FROM orders WHERE user_id=%s AND paid=1",
        (uid,)
    )
    total = cur.fetchone()[0]

    if total == 0:
        cur.close()
        conn.close()
        kb = InlineKeyboardMarkup()
        kb.add(InlineKeyboardButton("🎥 PAID MOVIES", callback_data="my_movies"))
        kb.add(
            InlineKeyboardButton(
                "🏘 Our Channel",
                url=f"https://t.me/{CHANNEL.lstrip('@')}"
            )
        )
        return "📩 <b>There are no paid orders.\n\n Go to our Channel to buy films</b>", kb

    cur.execute(
        """
        SELECT
            o.id,
            COUNT(oi.item_id) AS items_count,
            MAX(i.title) AS title,
            COUNT(DISTINCT i.group_key) AS gk_count
        FROM orders o
        JOIN order_items oi ON oi.order_id = o.id
        LEFT JOIN items i ON i.id = oi.item_id
        WHERE o.user_id=%s AND o.paid=1
        GROUP BY o.id
        ORDER BY o.created_at DESC
        LIMIT %s OFFSET %s
        """,
        (uid, ORDERS_PER_PAGE, offset)
    )
    rows = cur.fetchall()

    text = f"📩 <b>Your paid orders ({total})</b>\n\n"
    kb = InlineKeyboardMarkup()

    for oid, count, title, gk_count in rows:
        cur.execute(
            "SELECT COUNT(*) FROM user_movies WHERE order_id=%s AND user_id=%s",
            (oid, uid)
        )
        delivered = cur.fetchone()[0]

        remain = count - delivered

        if count > 1 and gk_count == 1:
            name = f"{title} (EP {count})"
        else:
            name = title or f"Group order ({count} items)"

        short = name[:27] + "…" if len(name) > 27 else name

        if remain > 0:
            text += f"• {short} — ✅ Paid (Remaining: {remain})\n"
        else:
            text += f"• {short} — ✅ Arrived\n"

    nav = []
    if page > 0:
        nav.append(
            InlineKeyboardButton(
                "◀️ Back",
                callback_data=f"paid_prev:{page-1}"
            )
        )
    if offset + ORDERS_PER_PAGE < total:
        nav.append(
            InlineKeyboardButton(
                "Next ▶️",
                callback_data=f"paid_next:{page+1}"
            )
        )
    if nav:
        kb.row(*nav)

    kb.add(InlineKeyboardButton("🎥PAID MOVIES", callback_data="my_movies"))
    kb.add(
        InlineKeyboardButton(
            "🏘Our Channel",
            url=f"https://t.me/{CHANNEL.lstrip('@')}"
        )
    )

    cur.close()
    conn.close()
    return text, kb



# ---------- START handler (VIEW) ----------
@bot.message_handler(commands=['start'])
def start_handler(msg):

    track_visited_user(msg)

    # 🛑 BAR BUYD DA GROUPITEM SU WUCE
    if msg.text.startswith("/start buyd_"):
        return
    if msg.text.startswith("/start groupitem_"):
        return
    # ===== ASALIN VIEW DINKA (BA A TABA SHI BA) =====
    args = msg.text.split()
    if len(args) > 1 and args[1] == "weakupdate":
        return send_weekly_list(msg)
    if len(args) > 1 and args[1] == "viewall":
        return send_weekly_list(msg)

    bot.send_message(msg.chat.id, "Welcome!")


   


# ========= BUYD (ITEM ONLY | DEEP LINK → DM) =========

# ================= ADMIN MANUAL SUPPORT SYSTEM ===========

ADMIN_SUPPORT = {}

# ---------- /problem ----------
@bot.message_handler(commands=["problem"])
def admin_problem_cmd(m):
    if m.from_user.id != ADMIN_ID:
        return

    ADMIN_SUPPORT[m.from_user.id] = {"stage": "menu"}

    kb = InlineKeyboardMarkup()
    kb.row(
        InlineKeyboardButton("🔁 RESEND ORDER", callback_data="admin_resend"),
        InlineKeyboardButton("🎁 GIFT", callback_data="admin_gift")
    )

    bot.send_message(
        m.chat.id,
        "🧩 <b>ADMIN SUPPORT PANEL</b>\n\nZabi abin da kake so:",
        parse_mode="HTML",
        reply_markup=kb
    )


# ---------- RESEND ----------
@bot.callback_query_handler(func=lambda c: c.data == "admin_resend")
def admin_resend_start(c):
    if c.from_user.id != ADMIN_ID:
        return

    ADMIN_SUPPORT[c.from_user.id] = {"stage": "wait_order_id"}
    bot.answer_callback_query(c.id)
    bot.send_message(
        c.from_user.id,
        "🧾 Turo <b>ORDER ID</b>:",
        parse_mode="HTML"
    )


# ---------- GIFT ----------
@bot.callback_query_handler(func=lambda c: c.data == "admin_gift")
def admin_gift_start(c):
    if c.from_user.id != ADMIN_ID:
        return

    ADMIN_SUPPORT[c.from_user.id] = {"stage": "gift_user"}
    bot.answer_callback_query(c.id)
    bot.send_message(
        c.from_user.id,
        "👤 Turo <b>USER ID</b> wanda za a bawa kyauta:",
        parse_mode="HTML"
    )


# ---------- ADMIN FLOW ----------
@bot.message_handler(func=lambda m: m.from_user.id == ADMIN_ID and m.from_user.id in ADMIN_SUPPORT)
def admin_support_flow(m):
    data = ADMIN_SUPPORT.get(m.from_user.id)
    if not data:
        return

    stage = data.get("stage")
    text = (m.text or "").strip()

    conn = None
    cur = None

    try:
        conn = get_conn()
        cur = conn.cursor()

        # ===== RESEND ORDER =====
        if stage == "wait_order_id":

            cur.execute(
                "SELECT user_id, amount, paid FROM orders WHERE id=%s",
                (text,)
            )
            row = cur.fetchone()

            if not row:
                ADMIN_SUPPORT.pop(m.from_user.id, None)
                bot.send_message(
                    m.chat.id,
                    "❌ <b>Order ID bai dace ba.</b>\nBabu wannan order a system.",
                    parse_mode="HTML"
                )
                return

            user_id, amount, paid = row

            if paid != 1:
                ADMIN_SUPPORT.pop(m.from_user.id, None)
                bot.send_message(
                    m.chat.id,
                    "⚠️ <b>ORDER BAI BIYA BA</b>\nFaɗa wa user ya kammala biya.",
                    parse_mode="HTML"
                )
                return

            cur.execute(
                "SELECT item_id FROM order_items WHERE order_id=%s",
                (text,)
            )
            items = cur.fetchall()

            if not items:
                ADMIN_SUPPORT.pop(m.from_user.id, None)
                bot.send_message(
                    m.chat.id,
                    "⚠️ Wannan order ɗin babu items a cikinsa.\nDuba order_items table."
                )
                return

            item_ids = [i[0] for i in items]

            ADMIN_SUPPORT[m.from_user.id] = {
                "stage": "resend_confirm",
                "user_id": user_id,
                "items": item_ids
            }

            bot.send_message(
                m.chat.id,
                f"""✅ <b>ORDER VERIFIED</b>

🆔 Order ID: <code>{text}</code>
👤 User ID: <code>{user_id}</code>
💰 Amount: ₦{amount}
🎬 Items: {len(item_ids)}

Tura <b>/sendall</b> domin a sake tura items.""",
                parse_mode="HTML"
            )
            return

        # ===== GIFT FLOW =====
        if stage == "gift_user":
            if not text.isdigit():
                bot.send_message(m.chat.id, "❌ Rubuta USER ID mai inganci.")
                return

            data["gift_user"] = int(text)
            data["stage"] = "gift_message"

            bot.send_message(
                m.chat.id,
                "✍️ Rubuta <b>MESSAGE</b> da user zai gani:",
                parse_mode="HTML"
            )
            return

        if stage == "gift_message":
            data["gift_message"] = text
            data["stage"] = "gift_item"

            bot.send_message(
                m.chat.id,
                "🎬 Rubuta <b>SUNAN ITEM</b> (title ko file name):",
                parse_mode="HTML"
            )
            return

        if stage == "gift_item":
            q = text.lower()

            cur.execute(
                """
                SELECT file_id, title
                FROM items
                WHERE LOWER(title) LIKE %s
                   OR LOWER(file_name) LIKE %s
                ORDER BY id DESC
                LIMIT 1
                """,
                (f"%{q}%", f"%{q}%")
            )
            row = cur.fetchone()

            if not row:
                ADMIN_SUPPORT.pop(m.from_user.id, None)
                bot.send_message(
                    m.chat.id,
                    "❌ Ba a samu item a ITEMS table ba.",
                    parse_mode="HTML"
                )
                return

            file_id, title = row

            try:
                bot.send_video(
                    data["gift_user"],
                    file_id,
                    caption=data["gift_message"]
                )
            except:
                bot.send_document(
                    data["gift_user"],
                    file_id,
                    caption=data["gift_message"]
                )

            bot.send_message(
                m.chat.id,
                f"""🎁 <b>An kammala</b>

👤 User ID: <code>{data['gift_user']}</code>
🎬 Item: <b>{title}</b>""",
                parse_mode="HTML"
            )

            ADMIN_SUPPORT.pop(m.from_user.id, None)

    except Exception as e:
        print("ADMIN_SUPPORT_FLOW DB ERROR:", e)

    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


import uuid
import traceback
from psycopg2.extras import RealDictCursor

# ========= PAY ALL UNPAID (SAFE | GROUP-AWARE | MODERN EDIT FORMAT) =========
@bot.callback_query_handler(func=lambda c: c.data == "payall:")
def pay_all_unpaid(call):
    uid = call.from_user.id
    user_name = call.from_user.first_name or "Customer"
    bot.answer_callback_query(call.id)

    try:
        conn = get_conn()
        cur = conn.cursor(cursor_factory=RealDictCursor)

        # ==================================================
        # 1️⃣ FETCH ALL UNPAID ORDER ITEMS
        # ==================================================
        cur.execute(
            """
            SELECT
                o.id        AS old_order_id,
                i.id        AS item_id,
                i.title,
                i.price,
                i.file_id,
                i.group_key
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            JOIN items i ON i.id = oi.item_id
            WHERE o.user_id=%s
              AND o.paid=0
            """,
            (uid,)
        )
        rows = cur.fetchall()

        if not rows:
            bot.send_message(uid, "❌ No unpaid orders found.")
            return

        # ==================================================
        # 2️⃣ REMOVE OWNED ITEMS
        # ==================================================
        all_item_ids = list({r["item_id"] for r in rows})

        if all_item_ids:
            cur.execute(
                f"""
                SELECT item_id
                FROM user_movies
                WHERE user_id=%s
                  AND item_id IN ({",".join(["%s"] * len(all_item_ids))})
                """,
                (uid, *all_item_ids)
            )
            owned_ids = {r["item_id"] for r in cur.fetchall()}
        else:
            owned_ids = set()

        if owned_ids:
            kb_owned = InlineKeyboardMarkup()
            kb_owned.add(
                InlineKeyboardButton("📽 PAID MOVIES", callback_data="my_movies", style="primary")
            )

            bot.send_message(
                uid,
                "You have already purchased some of these movies.\n"
                "You can access them anytime from your paid movies section below.",
                reply_markup=kb_owned
            )

        items = [
            r for r in rows
            if r["file_id"]
            and int(r["price"] or 0) > 0
            and r["item_id"] not in owned_ids
        ]

        if not items:
            bot.send_message(uid, "❌ No payable items.")
            return

        item_ids = list({i["item_id"] for i in items})
        old_order_ids = list({i["old_order_id"] for i in items})

        # ==================================================
        # 3️⃣ GROUP KEY LOGIC
        # ==================================================
        groups = {}

        for i in items:
            key = i["group_key"] or f"single_{i['item_id']}"
            if key not in groups:
                groups[key] = {
                    "price": int(i["price"]),
                    "items": []
                }
            groups[key]["items"].append(i)

        total_amount = sum(g["price"] for g in groups.values())

        if total_amount <= 0:
            bot.send_message(uid, "❌ Invalid total amount.")
            return

        # ==================================================
        # 4️⃣ CREATE COLLECTOR ORDER
        # ==================================================
        order_id = str(uuid.uuid4())

        cur.execute(
            """
            INSERT INTO orders (id, user_id, amount, paid, type)
            VALUES (%s, %s, %s, 0, 'film')
            """,
            (order_id, uid, total_amount)
        )

        for g in groups.values():
            for i in g["items"]:
                cur.execute(
                    """
                    INSERT INTO order_items
                    (order_id, item_id, file_id, price)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (order_id, i["item_id"], i["file_id"], g["price"])
                )

        conn.commit()

        # ==================================================
        # 5️⃣ DELETE OLD ORDERS
        # ==================================================
        if old_order_ids:
            cur.execute(
                f"""
                DELETE FROM order_items
                WHERE order_id IN ({",".join(["%s"] * len(old_order_ids))})
                """,
                tuple(old_order_ids)
            )

            cur.execute(
                f"""
                DELETE FROM orders
                WHERE id IN ({",".join(["%s"] * len(old_order_ids))})
                """,
                tuple(old_order_ids)
            )

            conn.commit()

        # ==================================================
        # 6️⃣ FLUTTERWAVE PAYMENT LINK
        # ==================================================
        pay_url = create_flutterwave_payment(
            uid,
            order_id,
            total_amount,
            "Pay All Unpaid Orders"
        )

        if not pay_url:
            bot.send_message(uid, "❌ Error generating payment link. Please try again.")
            return

        # ==================================================
        # 7️⃣ DISPLAY (MODERN STYLE WITH EDIT MESSAGE)
        # ==================================================
        unique_titles = []
        seen = set()

        for key, g in groups.items():
            first_item = g["items"][0]
            title = first_item["title"]
            if key not in seen:
                unique_titles.append(title)
                seen.add(key)

        safe_user_name = clean_html(user_name)
        safe_titles_text = clean_html(", ".join(unique_titles) if unique_titles else "N/A")

        kb = InlineKeyboardMarkup()

        # PAY NOW (CREDIT CARD / FLUTTERWAVE)
        kb.add(
            InlineKeyboardButton("💳 PAY NOW 💳", url=pay_url, style="success")
        )

        # WALLET & CANCEL BUTTONS (WITH COLOR STYLES)
        kb.row(
            InlineKeyboardButton("💰 Pay with Wallet", callback_data=f"walletpay:{order_id}", style="primary"),
            InlineKeyboardButton("❌ Cancel Order", callback_data=f"cancel:{order_id}", style="danger")
        )

        payment_text = (
            "💳⚡ <b>FLUTTERWAVE SIMPLE PAYMENT</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"Barka {safe_user_name}\n"
            "You want buy these movies\n\n"
            f"🎬 <b>Films:</b> {safe_titles_text}\n\n"
            f"📦 <b>TOTAL FILMS:</b> {len(item_ids)}\n"
            f"🗃 <b>GROUPS:</b> {len(groups)}\n"
            f"💵 <b>TOTAL PRICE:</b> ₦{total_amount}\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Danna Pay now da ke kasa don biya nan take.\n"
            "Click pay now 👇"
        )

        try:
            # Yi edit na tsohon saƙo maimakon tura sabo
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text=payment_text,
                parse_mode="HTML",
                reply_markup=kb
            )
            ORDER_MESSAGES[order_id] = (call.message.chat.id, call.message.message_id)
        except:
            # Idan edit ɗin bai yiwu ba, zai tura sabon saƙo a matsayin madadi
            sent = bot.send_message(
                uid,
                payment_text,
                parse_mode="HTML",
                reply_markup=kb
            )
            ORDER_MESSAGES[order_id] = (sent.chat.id, sent.message_id)

    except Exception:
        print(traceback.format_exc())
        pass

    finally:
        try:
            cur.close()
            conn.close()
        except:
            pass



# ==================================================
# CHECKOUT HANDLER (INDEPENDENT FUNCTION)
# ==================================================
@bot.callback_query_handler(func=lambda c: c.data == "checkout")
def handle_checkout_callback(c):
    try:
        uid = c.from_user.id
        user_name = c.from_user.first_name or "Customer"
    except:
        return

    try:
        rows = get_cart(uid)

        if not rows:
            bot.answer_callback_query(c.id, "❌ Cart ɗinka babu komai.")
            return

        groups = {}
        total = 0

        for item_id, title, price, file_id, group_key in rows:

            if not file_id:
                continue

            p = int(price or 0)
            if p <= 0:
                continue

            key = group_key if group_key else f"single_{item_id}"

            if key not in groups:
                groups[key] = {
                    "price": p,
                    "items": []
                }

            groups[key]["items"].append((item_id, title, file_id))

        if not groups:
            bot.answer_callback_query(c.id, "❌ Babu item mai delivery a cart.")
            return

        # ==================================================
        # REMOVE OWNED MOVIES
        # ==================================================
        conn = None
        cur = None

        try:
            conn = get_conn()
            cur = conn.cursor(cursor_factory=RealDictCursor)

            all_ids = []
            for g in groups.values():
                for item_id, _, _ in g["items"]:
                    all_ids.append(item_id)

            if all_ids:
                cur.execute(
                    f"""
                    SELECT item_id FROM user_movies
                    WHERE user_id=%s
                    AND item_id IN ({",".join(["%s"]*len(all_ids))})
                    """,
                    (uid, *all_ids)
                )

                owned_ids = {r["item_id"] for r in cur.fetchall()}
            else:
                owned_ids = set()

            if owned_ids:
                kb_owned = InlineKeyboardMarkup()
                kb_owned.add(
                    InlineKeyboardButton(
                        "📽 PAID MOVIES",
                        callback_data="my_movies",
                        style="primary"
                    )
                )

                bot.send_message(
                    uid,
                    "You have already purchased this movie.\n\nYou can view or download it again below 👇",
                    reply_markup=kb_owned
                )
                bot.answer_callback_query(c.id)
                return

        except:
            return

        finally:
            try:
                if cur:
                    cur.close()
                if conn:
                    conn.close()
            except:
                pass

        # ==================================================
        # CALCULATE TOTAL
        # ==================================================
        for g in groups.values():
            total += g["price"]

        if total <= 0:
            bot.answer_callback_query(c.id, "❌ Farashi bai dace ba.")
            return

        order_id = str(uuid.uuid4())

        # ==================================================
        # CREATE ORDER
        # ==================================================
        conn = None
        cur = None

        try:
            conn = get_conn()
            cur = conn.cursor(cursor_factory=RealDictCursor)

            cur.execute(
                "INSERT INTO orders (id,user_id,amount,paid,type) VALUES (%s,%s,%s,0,'film')",
                (order_id, uid, total)
            )

            for g in groups.values():
                for item_id, title, file_id in g["items"]:
                    cur.execute(
                        """
                        INSERT INTO order_items
                        (order_id,item_id,file_id,price)
                        VALUES (%s,%s,%s,%s)
                        """,
                        (order_id, item_id, file_id, g["price"])
                    )

            conn.commit()

        except:
            if conn:
                conn.rollback()
            return

        finally:
            try:
                if cur:
                    cur.close()
                if conn:
                    conn.close()
            except:
                pass

        # ==================================================
        # CLEAR CART
        # ==================================================
        try:
            clear_cart(uid)
        except:
            pass

        # ==================================================
        # FLUTTERWAVE PAYMENT
        # ==================================================
        try:
            pay_url = create_flutterwave_payment(
                uid,
                order_id,
                total,
                "Cart Order"
            )
        except:
            return

        if not pay_url:
            return

        # ==================================================
        # FORMAT DISPLAY (MODERN STYLE WITH EDIT MESSAGE)
        # ==================================================
        unique_titles = []
        seen = set()

        for key, g in groups.items():
            first_item = g["items"][0]
            title = first_item[1]
            if key not in seen:
                unique_titles.append(title)
                seen.add(key)

        item_count = sum(len(g["items"]) for g in groups.values())

        safe_user_name = clean_html(user_name)
        safe_titles_text = clean_html(", ".join(unique_titles) if unique_titles else "N/A")

        kb = InlineKeyboardMarkup()

        # PAY NOW (CREDIT CARD / FLUTTERWAVE)
        kb.add(
            InlineKeyboardButton("💳 PAY NOW 💳", url=pay_url, style="success")
        )

        # WALLET & CANCEL BUTTONS (WITH COLOR STYLES)
        kb.row(
            InlineKeyboardButton("💰 Pay with Wallet", callback_data=f"walletpay:{order_id}", style="primary"),
            InlineKeyboardButton("❌ Cancel Order", callback_data=f"cancel:{order_id}", style="danger")
        )

        payment_text = (
            "💳⚡ <b>FLUTTERWAVE SIMPLE PAYMENT</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"Barka {safe_user_name}\n"
            "You want buy these movies\n\n"
            f"🎬 <b>Films:</b> {safe_titles_text}\n\n"
            f"📦 <b>TOTAL FILMS:</b> {item_count}\n"
            f"🗃 <b>GROUPS:</b> {len(groups)}\n"
            f"💵 <b>TOTAL PRICE:</b> ₦{total}\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Danna Pay now da ke kasa don biya nan take.\n"
            "Click pay now 👇"
        )

        try:
            bot.edit_message_text(
                chat_id=c.message.chat.id,
                message_id=c.message.message_id,
                text=payment_text,
                parse_mode="HTML",
                reply_markup=kb
            )
            ORDER_MESSAGES[order_id] = (c.message.chat.id, c.message.message_id)
        except:
            sent = bot.send_message(
                uid,
                payment_text,
                parse_mode="HTML",
                reply_markup=kb
            )
            ORDER_MESSAGES[order_id] = (sent.chat.id, sent.message_id)

        bot.answer_callback_query(c.id)

    except Exception:
        print(traceback.format_exc())
        pass




import time
from datetime import datetime
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from telebot.apihelper import ApiTelegramException

# Adana session din sabuntawa
updater_sessions = {}

# ==========================================
# HELPER: GOGE TSOFFIN SAKONNIN PENDING
# ==========================================
def cleanup_updater_sent_messages(uid):
    sess = updater_sessions.get(uid)
    if not sess:
        return
    
    sent_ids = sess.get("sent_msg_ids", [])
    for m_id in sent_ids:
        try:
            bot.delete_message(uid, m_id)
        except Exception:
            pass
    
    # Sake share list din
    sess["sent_msg_ids"] = []

# ==========================================
# HELPER: NUNA FIM GUDA ƊAYA DAGA SAKAMAKO
# ==========================================
def show_updater_match(uid):
    sess = updater_sessions.get(uid)
    if not sess or "matches" not in sess:
        return

    # Fara goge tsoffin sakonnin da aka tura a shafin baya
    cleanup_updater_sent_messages(uid)

    idx = sess["current_index"]
    matches = sess["matches"]
    current_match = matches[idx]  # Fim/Series na yanzu

    first_item = current_match[0]
    title = first_item[1]
    total_files = len(current_match)

    # Gina Maɓallai
    kb = InlineKeyboardMarkup()
    kb.row(
        InlineKeyboardButton("Yes ✅", callback_data="update_confirm_yes"),
        InlineKeyboardButton("Next ➡️", callback_data="update_confirm_next")
    )
    kb.add(InlineKeyboardButton("No ❌", callback_data="update_confirm_no"))

    m1 = bot.send_message(
        uid,
        f"🔍 **An samo Fim ({idx + 1}/{len(matches)}):**\n"
        f"🎬 **Suna:** `{title}`\n"
        f"📦 **Adadin Fayiloli:** {total_files}\n\n"
        f"Shin wannan ne fim ɗin da kake son sabuntawa?",
        parse_mode="Markdown"
    )
    sess["sent_msg_ids"].append(m1.message_id)

    # Idan fayilolin basu fi 3 ba, turo samfurinsu
    if total_files <= 3:
        for item in current_match:
            f_id = item[2]
            f_name = item[3]
            try:
                doc_m = bot.send_document(uid, f_id, caption=f"📄 {f_name}")
                sess["sent_msg_ids"].append(doc_m.message_id)
            except Exception:
                pass

    m2 = bot.send_message(uid, "Zaɓa ɗaya daga cikin maɓallan ƙasa 👇", reply_markup=kb)
    sess["sent_msg_ids"].append(m2.message_id)


# ==========================================
# 1. HANDLER NA DANNA "Film Updater" BUTTON
# ==========================================
@bot.callback_query_handler(func=lambda call: call.data == "F_updater")
def handle_film_updater_click(call):
    bot.answer_callback_query(call.id)
    uid = call.from_user.id

    updater_sessions[uid] = {
        "stage": "awaiting_title", 
        "files": [],
        "sent_msg_ids": [],
        "status_msg_id": None
    }

    text = "🎬 Gayamin sunan fim din da zamu sabunta:"
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id)


# ==========================================
# 2. KARBITAR SUNAN FIM DA BINCIKE A DATABASE
# ==========================================
@bot.message_handler(
    func=lambda m: m.from_user.id in updater_sessions and updater_sessions[m.from_user.id].get("stage") == "awaiting_title"
)
def search_film_for_update(m):
    uid = m.from_user.id
    search_title = m.text.strip()

    progress_msg = bot.send_message(uid, "⏳ Loading...")

    try:
        conn = get_conn()
        cur = conn.cursor()

        # Binciko fina-finai masu kama da sunan (LIKE Search)
        cur.execute(
            """
            SELECT id, title, file_id, file_name, group_key 
            FROM items 
            WHERE LOWER(title) LIKE LOWER(%s) 
            ORDER BY id ASC
            """,
            (f"%{search_title}%",)
        )
        found_rows = cur.fetchall()
        cur.close()
        conn.close()

        if not found_rows:
            bot.edit_message_text("❌ Abun takaici, ba a sami fim mai wannan sunan a Database ba. Sake gwadawa.", uid, progress_msg.message_id)
            del updater_sessions[uid]
            return

        # Rarraba sakamakon zuwa Rukunai (Grouping by group_key or title)
        grouped = {}
        for r in found_rows:
            g_key = r[4] if r[4] else f"single_{r[0]}"
            if g_key not in grouped:
                grouped[g_key] = []
            grouped[g_key].append(r)

        matches_list = list(grouped.values())

        # Adana sakamako
        updater_sessions[uid]["matches"] = matches_list
        updater_sessions[uid]["current_index"] = 0
        updater_sessions[uid]["stage"] = "confirm_film"

        bot.delete_message(uid, progress_msg.message_id)

        # Nuna fim na farko
        show_updater_match(uid)

    except Exception as e:
        bot.send_message(uid, f"❌ An samu kuskure wajen bincike: {e}")
        if uid in updater_sessions:
            del updater_sessions[uid]


# ==========================================
# 3. HANDLER NA YES / NEXT / NO (CONFIRMATION)
# ==========================================
@bot.callback_query_handler(func=lambda call: call.data in ["update_confirm_yes", "update_confirm_next", "update_confirm_no"])
def handle_update_confirmation(call):
    uid = call.from_user.id
    sess = updater_sessions.get(uid)

    if not sess or sess.get("stage") != "confirm_film":
        bot.answer_callback_query(call.id, text="❌ Session ɗinka ya mutu. Sake farawa da Film Updater.", show_alert=True)
        return

    # --- IDAN AKA DANNA NO (CANCEL) ---
    if call.data == "update_confirm_no":
        bot.answer_callback_query(call.id)
        cleanup_updater_sent_messages(uid)
        bot.send_message(uid, "❌ An fasa sabunta fim ɗin.")
        del updater_sessions[uid]
        return

    # --- IDAN AKA DANNA NEXT ➡️ ---
    if call.data == "update_confirm_next":
        idx = sess["current_index"]
        total_matches = len(sess["matches"])

        # Duba ko akwai sauran fim a gaba
        if idx + 1 < total_matches:
            bot.answer_callback_query(call.id)
            sess["current_index"] += 1
            show_updater_match(uid)
        else:
            # POP ALERT SCREEN idan babu fim a gaba!
            bot.answer_callback_query(
                call.id, 
                text="❌ Babu wani fim a page din gaba!", 
                show_alert=True
            )
        return

    # --- IDAN AKA DANNA YES ✅ ---
    if call.data == "update_confirm_yes":
        bot.answer_callback_query(call.id)
        
        # Goge sakonnin sakamako da buttons na baya
        cleanup_updater_sent_messages(uid)

        idx = sess["current_index"]
        selected_match = sess["matches"][idx]

        # Adana zabadden fim ɗin da za a sabunta
        sess["old_items"] = selected_match
        sess["stage"] = "awaiting_new_files"

        msg = bot.send_message(
            uid, 
            "📥 Madalla! Turo min sabon fim / fayiloli (Video ko Document) da za a sauya dasu.\n\n"
            "👉 Idan ka gama turo fayilolin duka, kawai ka rubuta **Yes** ka tura.",
            parse_mode="Markdown"
        )
        sess["status_msg_id"] = msg.message_id


# ==========================================
# 4. TARA SABBIN FAYILOLI (VIDEOS / DOCUMENTS)
# ==========================================
@bot.message_handler(
    content_types=["document", "video"],
    func=lambda m: m.from_user.id in updater_sessions and updater_sessions[m.from_user.id].get("stage") == "awaiting_new_files"
)
def collect_new_update_files(m):
    uid = m.from_user.id
    sess = updater_sessions[uid]
    doc = m.document or m.video

    if not doc:
        return

    file_name = getattr(doc, 'file_name', 'video.mp4') or 'video.mp4'

    # Ajiye fayil a session
    sess["files"].append({
        "dm_file_id": doc.file_id,
        "file_name": file_name
    })

    count = len(sess["files"])
    text_content = f"📥 An karɓi fayiloli ({count}). Idan ka gama sai ka rubuta **Yes**."

    # Maimakon sake aikawa da sabon message, zai yi EDIT ne kawai
    status_msg_id = sess.get("status_msg_id")
    if status_msg_id:
        try:
            bot.edit_message_text(text_content, uid, status_msg_id, parse_mode="Markdown")
        except Exception:
            pass
    else:
        new_msg = bot.send_message(uid, text_content, parse_mode="Markdown")
        sess["status_msg_id"] = new_msg.message_id


# ==========================================
# 5. FINALIZE UPDATE (STORAGE & DB UPDATE FOR ITEMS, ORDERS, SERIES)
# ==========================================
@bot.message_handler(
    func=lambda m: m.from_user.id in updater_sessions 
    and updater_sessions[m.from_user.id].get("stage") == "awaiting_new_files"
    and m.text.strip().lower() == "yes"
)
def process_final_film_update(m):
    uid = m.from_user.id
    sess = updater_sessions.get(uid)

    if not sess:
        return

    new_files = sess.get("files", [])
    old_items = sess.get("old_items", [])

    if not new_files:
        bot.send_message(uid, "❌ Baka turo kowane sabon fayil ba tukunna. Turo fayil sannan ka rubuta Yes.")
        return

    total_files = len(new_files)
    progress_msg = bot.send_message(uid, f"⏳ Ana sabunta fina-finai a Storage da Database... (0/{total_files})")

    # ================= 1. HAƊIN DATABASE =================
    try:
        conn = get_conn()
        cur = conn.cursor()
    except Exception as e:
        bot.send_message(uid, f"❌ DB Connection error: {e}")
        return

    ref_item = old_items[0] if old_items else None
    if not ref_item:
        bot.send_message(uid, "❌ Kuskure: Tsoffin bayanan fim ɗin ba su samamu ba.")
        return

    try:
        cur.execute("SELECT title, price, group_key, cashback_amount FROM items WHERE id = %s", (ref_item[0],))
        ref_data = cur.fetchone()
        orig_title, orig_price, orig_group_key, orig_cashback = ref_data[0], ref_data[1], ref_data[2], ref_data[3]
    except Exception as e:
        cur.close()
        conn.close()
        return

    # ================= 2. SAFE SEND DOCUMENT FUNCTION =================
    def local_safe_send_document(chat_id, file_id, caption):
        while True:
            try:
                return bot.send_document(chat_id, file_id, caption=caption)
            except ApiTelegramException as e:
                if e.error_code == 429:
                    retry = int(e.result_json.get("parameters", {}).get("retry_after", 5))
                    time.sleep(retry)
                    continue
                else:
                    return None
            except Exception:
                return None

    updated_count = 0

    # Indicators don Tables Status
    items_updated = False
    order_items_updated = False
    series_updated = False

    created_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    min_len = min(len(new_files), len(old_items))

    # ================= 3A. UPDATE NA WADANDA SUKA DAIDACE (1 TO 1) =================
    for idx in range(min_len):
        f = new_files[idx]
        target_item = old_items[idx]
        target_item_id = target_item[0]
        old_file_id = target_item[2]

        msg = local_safe_send_document(STORAGE_CHANNEL, f["dm_file_id"], f["file_name"])
        if not msg:
            continue

        new_doc = msg.document or msg.video
        if not new_doc:
            continue

        new_file_id = new_doc.file_id

        try:
            # 1. Update Items Table
            cur.execute(
                "UPDATE items SET file_id = %s, file_name = %s WHERE id = %s",
                (new_file_id, f["file_name"], target_item_id)
            )
            if cur.rowcount > 0:
                items_updated = True

            # 2. Update Order Items Table
            cur.execute(
                "UPDATE order_items SET file_id = %s WHERE item_id = %s",
                (new_file_id, target_item_id)
            )
            if cur.rowcount > 0:
                order_items_updated = True

            # 3. Update Series Table (Duba ta item_id ko tsohon file_id)
            cur.execute(
                "UPDATE series SET file_id = %s, file_name = %s WHERE item_id = %s OR file_id = %s",
                (new_file_id, f["file_name"], target_item_id, old_file_id)
            )
            if cur.rowcount > 0:
                series_updated = True

            updated_count += 1
        except Exception:
            continue

        try:
            bot.edit_message_text(f"⏳ Ana sabuntawa... ({updated_count}/{total_files})", uid, progress_msg.message_id)
        except Exception:
            pass

        time.sleep(1.1)

    # ================= 3B. IDAN SABABBI SUN FI TSOFFI YAWA (INSERT NEW ITEMS) =================
    if len(new_files) > len(old_items):
        extra_files = new_files[len(old_items):]

        for idx_extra, f in enumerate(extra_files):
            msg = local_safe_send_document(STORAGE_CHANNEL, f["dm_file_id"], f["file_name"])
            if not msg:
                continue

            new_doc = msg.document or msg.video
            if not new_doc:
                continue

            new_file_id = new_doc.file_id

            try:
                cur.execute(
                    """
                    INSERT INTO items
                    (title, price, file_id, file_name, group_key, created_at, channel_msg_id, channel_username, cashback_amount)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        orig_title,
                        orig_price,
                        new_file_id,
                        f["file_name"],
                        orig_group_key,
                        created_at,
                        msg.message_id,
                        STORAGE_CHANNEL,
                        orig_cashback
                    )
                )
                items_updated = True
                updated_count += 1
            except Exception:
                continue

            try:
                bot.edit_message_text(f"⏳ Ana sabuntawa... ({updated_count}/{total_files})", uid, progress_msg.message_id)
            except Exception:
                pass

            time.sleep(1.1)

    # ================= 3C. IDAN TSOFFI SUN FI SABABBI YAWA (DELETE EXCESS OLD ITEMS) =================
    elif len(old_items) > len(new_files):
        excess_items = old_items[len(new_files):]

        for item in excess_items:
            excess_id = item[0]
            try:
                cur.execute("DELETE FROM order_items WHERE item_id = %s", (excess_id,))
                cur.execute("DELETE FROM series WHERE item_id = %s", (excess_id,))
                cur.execute("DELETE FROM items WHERE id = %s", (excess_id,))
            except Exception:
                pass

    # ================= 4. COMMIT & CLOSE =================
    try:
        conn.commit()
    except Exception:
        pass

    cur.close()
    conn.close()

    # Sakamakon Tables guda 3 (Yes / No)
    status_items = "Yes" if items_updated else "No"
    status_orders = "Yes" if order_items_updated else "No"
    status_series = "Yes" if series_updated else "No"

    # Sanarwa ta ƙarshe zuwa ga Admin
    bot.edit_message_text(
        f"✅ An sabunta fim din lafiya! 🎉\n\n"
        f"📊 Adadin tsoffin fina-finai: {len(old_items)}\n"
        f"📁 Adadin sabbin fina-finai: {len(new_files)}\n"
        f"✨ Sakamako: Yanzu jerin fim ɗin yana ɗauke da ainihin fayiloli {len(new_files)} a Database.\n\n"
        f"📌 Items Table: {status_items}\n"
        f"🛒 Orders Movies Table: {status_orders}\n"
        f"🎬 Series Table: {status_series}",
        uid,
        progress_msg.message_id
    )

    del updater_sessions[uid]



import uuid
from datetime import datetime
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from telebot.apihelper import ApiTelegramException

series_sessions = {}

# ===============================
# COLLECT SERIES FILES (PRO EDIT VERSION)
# ===============================
@bot.message_handler(
    content_types=["video", "document"],
    func=lambda m: m.from_user.id in series_sessions
)
def series_collect_files(m):

    uid = m.from_user.id
    sess = series_sessions.get(uid)

    if not sess or sess.get("stage") != "collect":
        return

    try:
        # ================= GET FILE =================
        if m.video:
            dm_file_id = m.video.file_id
            file_name = m.video.file_name or "video.mp4"
        else:
            dm_file_id = m.document.file_id
            file_name = m.document.file_name or "file"

        # ================= SAVE =================
        sess["files"].append({
            "dm_file_id": dm_file_id,
            "file_name": file_name
        })

        total = len(sess["files"])

        # ================= CREATE OR EDIT MESSAGE =================
        if not sess.get("progress_msg_id"):

            msg = bot.send_message(
                uid,
                f"✅ An karɓi (1)\n📂 {file_name}"
            )
            sess["progress_msg_id"] = msg.message_id

        else:
            bot.edit_message_text(
                f"✅ An karɓi ({total})\n📂 {file_name}",
                uid,
                sess["progress_msg_id"]
            )

    except ApiTelegramException as e:
        bot.send_message(
            uid,
            f"❌ Telegram error:\n{str(e)}"
        )

    except Exception as e:
        bot.send_message(
            uid,
            f"❌ System error:\n{str(e)}"
        )


# ===============================
# OPTIONAL: CALL THIS WHEN DONE BUTTON IS PRESSED
# ===============================
def finish_series_collection(uid):

    sess = series_sessions.get(uid)
    if not sess:
        return

    total = len(sess.get("files", []))

    if total == 0:
        bot.send_message(uid, "⚠️ Babu file da aka karɓa.")
        return

    try:
        bot.edit_message_text(
            f"✅ An karɓi ({total})\n\n🎉 An karɓi dukkan files lafiya.",
            uid,
            sess.get("progress_msg_id")
        )
    except:
        bot.send_message(
            uid,
            f"✅ An karɓi ({total})\n🎉 An karɓi dukka lafiya."
        )


# ===============================
# DONE (CLEAN VERSION - NO LIST)
# ===============================
@bot.message_handler(
    func=lambda m: m.text and m.text.lower().strip() == "done" and m.from_user.id in series_sessions
)
def series_done(m):

    uid = m.from_user.id
    sess = series_sessions.get(uid)

    if not sess or sess.get("stage") != "collect":
        return

    files = sess.get("files", [])

    if not files:
        bot.send_message(uid, "❌ Babu fim da aka turo.")
        return

    total = len(files)

    # sunan fim na ƙarshe da aka karɓa
    last_name = files[-1]["file_name"]

    # ================= MESSAGE =================
    text = (
        f"✅ <b>An karɓi:</b> {last_name}\n"
        f"📦 <b>Adadi:</b> ({total})\n\n"
        f"❓ <b>Akwai Hausa series a ciki?</b>"
    )

    sess["stage"] = "ask_hausa"

    kb = InlineKeyboardMarkup()
    kb.add(
        InlineKeyboardButton("✅ EH", callback_data="hausa_yes"),
        InlineKeyboardButton("❌ A'A", callback_data="hausa_no")
    )

    bot.send_message(uid, text, parse_mode="HTML", reply_markup=kb)
# ===============================
# HAUSA CHOICE
# ===============================
@bot.callback_query_handler(
    func=lambda c: c.data in ["hausa_yes", "hausa_no"] and c.from_user.id in series_sessions
)
def handle_hausa_choice(c):
    uid = c.from_user.id
    sess = series_sessions.get(uid)
    bot.answer_callback_query(c.id)

    if c.data == "hausa_no":
        sess["hausa_matches"] = []
        sess["stage"] = "meta"
        bot.send_message(uid, "📸 Turo poster + caption (suna da farashi)")
        return

    sess["stage"] = "hausa_names"
    bot.send_message(uid, "✍️ Rubuta sunayen Hausa series (layi-layi)")

# ===============================
# RECEIVE HAUSA TITLES
# ===============================
@bot.message_handler(
    func=lambda m: m.text and m.from_user.id in series_sessions
    and series_sessions[m.from_user.id].get("stage") == "hausa_names"
)
def receive_hausa_titles(m):
    uid = m.from_user.id
    sess = series_sessions.get(uid)

    titles = [t.strip().lower() for t in m.text.split("\n") if t.strip()]
    matches = []

    for f in sess["files"]:
        fname = f["file_name"].lower()
        for t in titles:
            if t in fname:
                matches.append(f["file_name"])
                break

    sess["hausa_matches"] = matches
    sess["stage"] = "meta"

    bot.send_message(uid, "📸 Yanzu turo poster + caption (suna da farashi)")




# ===============================
# FINALIZE (UPLOAD + DB) WITH PREFIX CASHBACK (C200) - PRESERVE SPACES
# + AUTOMATIC ORIGINAL MOVIE NAME REGISTRATION
# ===============================

from telebot.apihelper import ApiTelegramException
import time
import uuid
import re
from datetime import datetime

# ============================================================
# ORIGINAL MOVIE TITLE DETECTION
# ============================================================

def series_find_original_movie_name(caption):

    lines = [
        line.strip()
        for line in (caption or "").splitlines()
        if line.strip()
    ]

    if len(lines) < 2:
        return None

    year_pattern = re.compile(
        r"^(.+?)\s*-\s*((?:18|19|20|21)\d{2})$"
    )

    for line in lines[1:]:

        if re.fullmatch(
            r"[cC]\s*\d[\d,]*",
            line
        ):
            continue

        if re.fullmatch(
            r"\d[\d,]*",
            line
        ):
            continue

        match = year_pattern.fullmatch(line)

        if not match:
            continue

        original_title = match.group(1).strip()
        release_year = int(match.group(2))

        if not original_title:
            continue

        return {
            "original_title": original_title,
            "release_year": release_year
        }

    return None


# ============================================================
# SAVE ORIGINAL MOVIE NAME
# ============================================================

def series_save_original_movie_name(group_key, caption):

    movie_data = series_find_original_movie_name(caption)

    if not movie_data:
        print(
            "ℹ️ ORIGINAL MOVIE TITLE NOT FOUND. "
            "MOVIES_NAME WAS NOT CHANGED."
        )
        return {
            "status": "not_found"
        }

    conn = None
    cur = None

    try:

        # BACK DATABASE ONLY
        conn = get_back_db_conn()
        cur = conn.cursor()

        cur.execute(
            """
            INSERT INTO movies_name (
                group_key,
                original_title,
                release_year
            )
            VALUES (%s, %s, %s)
            ON CONFLICT (group_key) DO NOTHING
            RETURNING group_key
            """,
            (
                str(group_key),
                movie_data["original_title"],
                movie_data["release_year"]
            )
        )

        inserted = cur.fetchone()

        if inserted:
            conn.commit()

            print(
                "✅ ORIGINAL MOVIE NAME SAVED:",
                movie_data["original_title"],
                movie_data["release_year"],
                group_key
            )

            return {
                "status": "inserted",
                "original_title": movie_data["original_title"],
                "release_year": movie_data["release_year"]
            }

        conn.rollback()

        print(
            "ℹ️ MOVIE GROUP KEY ALREADY EXISTS. "
            "EXISTING MOVIES_NAME RECORD PRESERVED:",
            group_key
        )

        return {
            "status": "already_exists"
        }

    except Exception as e:

        if conn:
            conn.rollback()

        print(
            "❌ ORIGINAL MOVIE NAME SAVE ERROR:",
            repr(e)
        )

        return {
            "status": "database_error",
            "error": str(e)
        }

    finally:

        if cur:
            cur.close()

        if conn:
            conn.close()


# ===============================
# FINALIZE (UPLOAD + DB) WITH PREFIX CASHBACK (C200) - PRESERVE SPACES
# ===============================

@bot.message_handler(
    content_types=["photo"],
    func=lambda m: m.from_user.id in series_sessions
)
def series_finalize(m):

    try:
        uid = m.from_user.id
        data = m.caption or ""
    except:
        return

    sess = series_sessions.get(uid)

    if not sess or sess.get("stage") != "meta":
        return

    # ================= PARSE CAPTION (SUPPORT FOR 'C200' + PRESERVE SPACES) =================
    try:
        # 1. Muna raba rubutun layi-layi duka ba tare da mun goge layukan da babu komai ba (spaces)
        all_lines = data.strip().split("\n")

        # 2. Muna tace ainihin layukan da ke da rubutu kawai don gano values
        valid_lines = [l.strip() for l in all_lines if l.strip()]

        if len(valid_lines) < 2:
            bot.send_message(uid, "❌ Caption bai dace ba. Akalla ana bukatar Suna da Farashi.")
            return

        # Layin farko na ainihin rubutun shi ne title na DB
        title = valid_lines[0]
        cashback_amount = 0

        # Duba idan layin ƙarshe na rubutu yana ɗauke da Cashback (misali C200 ko c200)
        last_valid = valid_lines[-1]
        if last_valid.lower().startswith('c') and last_valid[1:].replace(",", "").isdigit():
            cashback_amount = int(last_valid[1:].replace(",", ""))
            valid_lines.pop()  # Cire cashback daga jerin valid lines

            # Cire layin cashback ɗin daga asalin all_lines ɗinmu
            for i in range(len(all_lines) - 1, -1, -1):
                if all_lines[i].strip() == last_valid:
                    all_lines.pop(i)
                    break

        if len(valid_lines) < 2:
            bot.send_message(uid, "❌ Caption bai dace ba. Muna buƙatar Suna da Farashi.")
            return

        # Yanzu layin ƙarshe na rubutu shi ne Farashi (Price)
        raw_price = valid_lines[-1]
        has_comma = "," in raw_price
        price = int(raw_price.replace(",", "").strip())

        # 3. Gano inda farashin yake a asalin all_lines don yanke shi da barin duk sararin da ke sama
        last_line_raw = all_lines[-1] if all_lines else ""

        if last_line_raw.strip() == raw_price:
            channel_display_title = "\n".join(all_lines[:-1]).strip()
        else:
            joined_text = "\n".join(all_lines)
            idx = joined_text.rfind(raw_price)
            channel_display_title = joined_text[:idx].strip()

    except Exception as e:
        bot.send_message(uid, f"❌ Caption bai dace ba: {e}")
        return

    poster_file_id = m.photo[-1].file_id

    # ================= DB CONNECT =================
    try:
        conn = get_conn()
        cur = conn.cursor()
    except:
        return

    # ================= CREATE SERIES =================
    try:
        cur.execute(
            "INSERT INTO series (title, price, poster_file_id) VALUES (%s,%s,%s) RETURNING id",
            (title, price, poster_file_id)
        )
        series_id = cur.fetchone()[0]
    except Exception as e:
        print(f"Series DB Error: {e}")
        return

    item_ids = []
    created_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    group_key = str(uuid.uuid4())
    total_files = len(sess["files"])

    # 🔥 ONE CLEAN MESSAGE
    progress_msg = bot.send_message(
        ADMIN_ID,
        f"⏳ Loading... (0/{total_files})"
    )

    # ================= SAFE SEND =================
    def safe_send_document(chat_id, file_id, caption):

        while True:
            try:
                return bot.send_document(chat_id, file_id, caption=caption)

            except ApiTelegramException as e:

                if e.error_code == 429:
                    retry = int(e.result_json["parameters"]["retry_after"])

                    bot.edit_message_text(
                        f"⏸ Rate limit hit.\nWaiting {retry}s...\n"
                        f"{len(item_ids)}/{total_files} saved",
                        ADMIN_ID,
                        progress_msg.message_id
                    )

                    time.sleep(retry)

                    bot.edit_message_text(
                        f"⏳ Loading... ({len(item_ids)}/{total_files})",
                        ADMIN_ID,
                        progress_msg.message_id
                    )

                    continue
                else:
                    return None

            except:
                return None

    # ================= UPLOAD LOOP =================
    for f in sess["files"]:

        msg = safe_send_document(
            STORAGE_CHANNEL,
            f["dm_file_id"],
            f["file_name"]
        )

        if not msg:
            continue

        doc = msg.document or msg.video
        if not doc:
            continue

        try:
            cur.execute(
                """
                INSERT INTO items
                (title, price, file_id, file_name, group_key,
                 created_at, channel_msg_id, channel_username, cashback_amount)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                RETURNING id
                """,
                (
                    title,
                    price,
                    doc.file_id,
                    f["file_name"],
                    group_key,
                    created_at,
                    msg.message_id,
                    STORAGE_CHANNEL,
                    cashback_amount  # Adana cashback na fim ɗin
                )
            )
            new_id = cur.fetchone()[0]
            item_ids.append(new_id)

        except Exception as e:
            print(f"Item Save Error: {e}")
            continue

        # Update progress cleanly
        bot.edit_message_text(
            f"⏳ Loading... ({len(item_ids)}/{total_files})",
            ADMIN_ID,
            progress_msg.message_id
        )

        time.sleep(1.1)

    # ================= COMMIT =================
    try:
        conn.commit()
    except:
        pass

    cur.close()
    conn.close()

    # ============================================================
    # AUTOMATIC ORIGINAL MOVIE NAME REGISTRATION
    # ============================================================

    movie_name_status = "error"

    if item_ids:

        original_name_result = series_save_original_movie_name(
            group_key,
            data
        )

        if original_name_result["status"] == "inserted":

            movie_name_status = "done"

            print(
                "✅ MOVIES_NAME REGISTRATION COMPLETED:",
                group_key
            )

        elif original_name_result["status"] == "not_found":

            movie_name_status = "error"

            print(
                "❌ ORIGINAL TITLE - YEAR NOT FOUND."
            )

        elif original_name_result["status"] == "already_exists":

            movie_name_status = "error"

            print(
                "❌ MOVIES_NAME RECORD ALREADY EXISTS:",
                group_key
            )

        else:

            movie_name_status = "error"

            print(
                "❌ MOVIES_NAME REGISTRATION FAILED:",
                original_name_result.get("error", "Unknown error")
            )

    # ================= PUBLIC POST =================
    try:
        display_price = f"{price:,}" if has_comma else str(price)

        kb = InlineKeyboardMarkup()
        kb.add(
            InlineKeyboardButton(
                "🛒 Add to cart",
                callback_data=f"addcartdm:{group_key}"
            ),
            InlineKeyboardButton(
                "💳 Buy now",
                url=f"https://t.me/{BOT_USERNAME}?start=groupitem_{group_key}"
            )
        )

        # Turawa zuwa channel tare da adana asalin spaces ɗin
        bot.send_photo(
            CHANNEL,
            poster_file_id,
            caption=f"🎬 <b>{channel_display_title}</b>\n💵Price: ₦{display_price}",
            parse_mode="HTML",
            reply_markup=kb
        )

    except Exception as e:
        print(f"Public Post Error: {e}")

    # ================= FINAL MESSAGE =================

    movie_name_message = (
        "📽Movie name:Done✅"
        if movie_name_status == "done"
        else "📽Movie name:Error ❌"
    )

    bot.edit_message_text(
        f"✅ Completed.\n{len(item_ids)}/{total_files} saved successfully.",
        ADMIN_ID,
        progress_msg.message_id
    )

    bot.send_message(
        uid,
        f"🎉 Series an adana dukka lafiya.\n"
        f"💰 Cashback: ₦{cashback_amount}\n"
        f"{movie_name_message}"
    )

    del series_sessions[uid]



@bot.callback_query_handler(func=lambda c: True)
def handle_callback(c):
    try:
        uid = c.from_user.id
        data = c.data or ""
        user_name = c.from_user.first_name or "Customer"
    except:
        return

    


    

# =====================
    # VIEW CART
    # =====================
    if data == "viewcart":

        try:
            text, kb = build_cart_view(uid)

        except Exception as e:
            bot.send_message(
                uid,
                f"❌ ERROR inside build_cart_view:\n<code>{str(e)}</code>",
                parse_mode="HTML"
            )
            bot.answer_callback_query(c.id, "❌ build_cart_view error")
            return

        try:
            msg = bot.send_message(
                uid,
                text,
                reply_markup=kb,
                parse_mode="HTML"
            )

            cart_sessions[uid] = msg.message_id

        except Exception as e:
            bot.send_message(
                uid,
                f"❌ ERROR sending cart message:\n<code>{str(e)}</code>",
                parse_mode="HTML"
            )
            bot.answer_callback_query(c.id, "❌ Send message failed")
            return

        bot.answer_callback_query(c.id)
        return

    # ================= FEEDBACK =================
    if data.startswith("feedback:"):

        try:
            bot.answer_callback_query(c.id)
            parts = data.split(":", 2)
            if len(parts) != 3:
                bot.answer_callback_query(
                    c.id,
                    "⚠️ Invalid feedback data",
                    show_alert=True
                )
                return

            mood, order_id = parts[1], parts[2]

            conn = get_conn()              # ✅ GYARA KADAI
            cur = conn.cursor()

            cur.execute(
                """
                SELECT paid
                FROM orders
                WHERE id=%s AND user_id=%s
                """,
                (order_id, uid)
            )
            row = cur.fetchone()

            if not row or row[0] != 1:
                cur.close()
                conn.close()               # ✅ GYARA KADAI
                bot.answer_callback_query(
                    c.id,
                    "⚠️ Wannan order ba naka bane ko ba'a biya ba.",
                    show_alert=True
                )
                return

            cur.execute(
                "SELECT 1 FROM feedbacks WHERE order_id=%s",
                (order_id,)
            )
            if cur.fetchone():
                cur.close()
                conn.close()               # ✅ GYARA KADAI
                bot.answer_callback_query(
                    c.id,
                    "Ka riga ka bada ra'ayi.",
                    show_alert=True
                )
                return

            cur.execute(
                """
                INSERT INTO feedbacks (order_id, user_id, mood)
                VALUES (%s, %s, %s)
                """,
                (order_id, uid, mood)
            )
            conn.commit()
            cur.close()
            conn.close()                   # ✅ GYARA KADAI

        except Exception:
            try:
                cur.close()
                conn.close()               # ✅ GYARA KADAI
            except:
                pass
            bot.answer_callback_query(
                c.id,
                "⚠️ Ba a iya adana ra'ayi ba",
                show_alert=True
            )
            return

        try:
            chat = bot.get_chat(uid)
            fname = chat.first_name or "User"
        except:
            fname = "User"

        admin_messages = {
            "very": "😘 Gaskiya na ji daɗin siyayya da bot ɗinku, yana da sauki kuma wannan babban cigabane",
            "good": "🙂 Na ji daɗin siyayya kuma gaskiya wannan bot ba karimin sauki yakawo manaba",
            "neutral": "😓 Ban gama fahimta sosai ba, ku karayin vidoe don wayar mana da kai",
            "angry": "🤬 Wannan bot naku bai kyauta min ba, yakamata ku gyara tsarin kasuwancinku domin akwai matsala"
        }

        admin_text = (
            "📣 FEEDBACK RECEIVED\n\n"
            f"👤 User: {fname}\n"
            f"🆔 ID: {uid}\n"
            f"📦 Order: {order_id}\n"
            f"💬 Mood: {mood}\n\n"
            f"{admin_messages.get(mood, mood)}"
        )

        try:
            bot.send_message(ADMIN_ID, admin_text)
        except:
            pass

        try:
            bot.edit_message_reply_markup(
                chat_id=c.message.chat.id,
                message_id=c.message.message_id,
                reply_markup=None
            )
        except:
            pass

        bot.send_message(
            uid,
            "🙏 Mun gode da ra'ayinka! Za mu yi aiki da shi Insha Allah."
        )
        return



    # =====================
    # GROUPITEM START
    # =====================
    if data == "groupitems":
        if uid != ADMIN_ID:
            bot.answer_callback_query(c.id, "Ba izini.")
            return

        series_sessions[uid] = {
            "files": [],
            "stage": "collect"
        }

        bot.send_message(
            uid,
            "📺 <b>Series Mode ya fara</b>\n\n"
            "Ka fara turo videos/documents.\n"
            "Idan ka gama rubuta <b>Done</b>.",
            parse_mode="HTML"
        )
        return

 

    # =====================
    # ADD TO CART (PRO | IDS + GROUP KEYS)
    # =====================
    if data.startswith("addcartdm:"):
        try:
            raw = data.split(":", 1)[1]
            parts = raw.replace("|", "_").split("_")
        except:
            bot.answer_callback_query(c.id, "❌ Invalid item")
            return

        if not parts:
            bot.answer_callback_query(c.id, "❌ Invalid item")
            return

        added = 0
        skipped = 0
        owned = 0   # ✅ NEW

        try:
            conn = get_conn()
            cur = conn.cursor()

            for part in parts:

                # =====================
                # IF NUMERIC → ITEM ID
                # =====================
                if part.isdigit():

                    cur.execute(
                        "SELECT id FROM items WHERE id=%s",
                        (part,)
                    )
                    if not cur.fetchone():
                        skipped += 1
                        continue

                    # ✅ CHECK IF USER ALREADY OWNS ITEM
                    cur.execute(
                        """
                        SELECT 1 FROM order_items oi
                        JOIN orders o ON o.id = oi.order_id
                        WHERE o.user_id=%s AND oi.item_id=%s AND o.paid=1
                        """,
                        (uid, part)
                    )
                    if cur.fetchone():
                        owned += 1
                        continue

                    cur.execute(
                        "SELECT 1 FROM cart WHERE user_id=%s AND item_id=%s",
                        (uid, part)
                    )
                    if cur.fetchone():
                        skipped += 1
                        continue

                    cur.execute(
                        "INSERT INTO cart (user_id, item_id) VALUES (%s, %s)",
                        (uid, part)
                    )
                    added += 1

                # =====================
                # OTHERWISE → GROUP KEY
                # =====================
                else:

                    cur.execute(
                        "SELECT id FROM items WHERE group_key=%s",
                        (part,)
                    )
                    group_items = cur.fetchall()

                    if not group_items:
                        skipped += 1
                        continue

                    for row in group_items:
                        item_id = row[0]

                        # ✅ CHECK IF USER ALREADY OWNS ITEM
                        cur.execute(
                            """
                            SELECT 1 FROM order_items oi
                            JOIN orders o ON o.id = oi.order_id
                            WHERE o.user_id=%s AND oi.item_id=%s AND o.paid=1
                            """,
                            (uid, item_id)
                        )
                        if cur.fetchone():
                            owned += 1
                            continue

                        cur.execute(
                            "SELECT 1 FROM cart WHERE user_id=%s AND item_id=%s",
                            (uid, item_id)
                        )
                        if cur.fetchone():
                            skipped += 1
                            continue

                        cur.execute(
                            "INSERT INTO cart (user_id, item_id) VALUES (%s, %s)",
                            (uid, item_id)
                        )
                        added += 1

            conn.commit()

        except Exception:
            conn.rollback()
            bot.answer_callback_query(c.id, "❌ Add to cart failed")
            return

        # ===== USER FEEDBACK =====
        if owned:
            bot.answer_callback_query(
                c.id,
                "🎬 You already purchased this film."
            )
        elif added and skipped:
            bot.answer_callback_query(
                c.id,
                f"✅ Added {added} | ⚠️ Skipped {skipped}"
            )
        elif added:
            bot.answer_callback_query(
                c.id,
                "✅ Item(s) added to cart"
            )
        else:
            bot.answer_callback_query(
                c.id,
                "⚠️ Already in cart"
            )

        return


    
    
       

    # =====================
    # REMOVE FROM CART
    # =====================
    if data.startswith("removecart:"):
        raw = data.split(":", 1)[1]

        removed = 0

        try:
            conn = get_conn()
            cur = conn.cursor()

            parts = [p.strip() for p in raw.split("_") if p.strip()]
            ids = set()

            for part in parts:

                # ===== ID =====
                if part.isdigit():
                    ids.add(int(part))

                # ===== GROUP KEY =====
                else:
                    cur.execute(
                        "SELECT id FROM items WHERE group_key=%s",
                        (part,)
                    )
                    rows = cur.fetchall()
                    for r in rows:
                        ids.add(r[0])

            if not ids:
                bot.answer_callback_query(c.id, "❌ No item selected")
                return

            for item_id in ids:
                cur.execute(
                    "DELETE FROM cart WHERE user_id=%s AND item_id=%s",
                    (uid, item_id)
                )
                removed += cur.rowcount

            conn.commit()
            cur.close()
            conn.close()

        except Exception:
            try:
                conn.rollback()
                cur.close()
                conn.close()
            except:
                pass

            bot.answer_callback_query(c.id, "❌ Remove failed")
            return

        # 🚫 idan babu abin da aka goge
        if removed == 0:
            bot.answer_callback_query(
                c.id,
                "⚠️ Wannan item din baya cikin cart"
            )
            return

        # 🔁 EDIT CART MESSAGE (FIXED)
        text, kb = build_cart_view(uid)
        try:
            bot.edit_message_text(
                chat_id=c.message.chat.id,
                message_id=c.message.message_id,
                text=text,
                reply_markup=kb,
                parse_mode="HTML"
            )
        except Exception as e:
            print("EDIT FAILED:", e)

        bot.answer_callback_query(c.id, "🗑 Item removed")
        return

    # =====================
    # CLEAR CART
    # =====================
    if data == "clearcart":
        try:
            conn = get_conn()
            cur = conn.cursor()
            cur.execute(
                "DELETE FROM cart WHERE user_id=%s",
                (uid,)
            )
            removed = cur.rowcount
            conn.commit()
            cur.close()
            conn.close()
        except Exception:
            try:
                conn.rollback()
                cur.close()
                conn.close()
            except:
                pass

            bot.answer_callback_query(c.id, "❌ Clear failed")
            return

        if removed == 0:
            bot.answer_callback_query(
                c.id,
                "⚠️ Cart dinka tuni babu komai"
            )
            return

        # 🔁 EDIT CART MESSAGE (FIXED)
        text, kb = build_cart_view(uid)
        try:
            bot.edit_message_text(
                chat_id=c.message.chat.id,
                message_id=c.message.message_id,
                text=text,
                reply_markup=kb,
                parse_mode="HTML"
            )
        except Exception as e:
            print("EDIT FAILED:", e)

        bot.answer_callback_query(c.id, "🧹 Cart cleared")
        return

    # =====================
    # PENDING / UNPAID ORDERS
    # =====================
    if data == "myorders_new":
        text, kb = build_unpaid_orders_view(uid, page=0)

        bot.send_message(
            chat_id=uid,
            text=text,
            reply_markup=kb,
            parse_mode="HTML"
        )
        bot.answer_callback_query(c.id)
        return


    # ================= MY MOVIES =================
    if data == "my_movies":
        kb = InlineKeyboardMarkup()
        kb.add(
            InlineKeyboardButton(
                "🔍 Check movie",
                callback_data="_resend_search_"
            )
        )

        bot.edit_message_text(
            chat_id=c.message.chat.id,
            message_id=c.message.message_id,
            text=(
                "🎥 <b>PAID MOVIES</b>\n"
                "Your previously purchased movies will be resent to you.\n\n"
                "🔍 Tap the button below to search your purchased movies."
            ),
            parse_mode="HTML",
            reply_markup=kb
        )

        bot.answer_callback_query(c.id)
        return


    # ================= 🔍 RESEND SEARCH (STATE SETTER) =================
    if data == "_resend_search_":
        user_states[uid] = {"action": "_resend_search_"}

        bot.send_message(
            uid,
            "🔍 <b>Checking Mode</b>\n"
            "Type the movie name or first letter(s).\n"
            "Example: <b>Dan</b> = Dan Tawaye",
            parse_mode="HTML"
        )

        bot.answer_callback_query(c.id)
        return



# ================= RESEND BY DAYS =================
    if data.startswith("resend:"):
        try:
            days = int(data.split(":", 1)[1])
        except:
            bot.answer_callback_query(c.id, "❌ Invalid time.")
            return

        try:
            conn = get_conn()
            used = conn.execute(
                "SELECT COUNT(*) FROM resend_logs WHERE user_id=%s",
                (uid,)
            ).fetchone()[0]
        except:
            bot.answer_callback_query(c.id, "❌ Database error.")
            return

        if used >= 10:
            bot.send_message(
                uid,
                "⚠️ You’ve reached the maximum resend limit (10 times).\n"
                "Please purchase the movie again."
            )
            bot.answer_callback_query(c.id)
            return

        try:
            conn = get_conn()
            rows = conn.execute(
                """
                SELECT DISTINCT ui.item_id, i.file_id, i.title
                FROM user_movies ui
                JOIN items i ON i.id = ui.item_id
                WHERE ui.user_id=%s
                  AND ui.created_at >= NOW() - INTERVAL '%s days'
                ORDER BY ui.created_at ASC
                """,
                (uid, days)
            ).fetchall()
        except:
            bot.answer_callback_query(c.id, "❌ Database error.")
            return

        if not rows:
            bot.send_message(uid, "❌ Babu fim a wannan lokacin.")
            bot.answer_callback_query(c.id)
            return

        for _, file_id, title in rows:
            try:
                bot.send_video(uid, file_id, caption=f"🎬 {title}")
            except:
                bot.send_document(uid, file_id, caption=f"🎬 {title}")

        try:
            conn = get_conn()
            conn.execute(
                "INSERT INTO resend_logs (user_id, used_at) VALUES (%s, NOW())",
                (uid,)
            )
            conn.commit()
        except:
            pass

        bot.send_message(
            uid,
            f"✅ Movies resent successfully ({len(rows)}).\n"
            "⚠️ Limit: 10 times only."
        )
        bot.answer_callback_query(c.id)
        return


    # ================= RESEND ONE ITEM =================
    if data.startswith("resend_one:"):
        try:
            item_id = int(data.split(":", 1)[1])
        except:
            bot.answer_callback_query(c.id, "❌ Invalid movie.")
            return

        try:
            conn = get_conn()
            used = conn.execute(
                "SELECT COUNT(*) FROM resend_logs WHERE user_id=%s",
                (uid,)
            ).fetchone()[0]
        except:
            bot.answer_callback_query(c.id, "❌ Database error.")
            return

        if used >= 10:
            bot.send_message(
                uid,
                "⚠️ You’ve reached the maximum resend limit (10 times)."
            )
            bot.answer_callback_query(c.id)
            return

        try:
            conn = get_conn()
            row = conn.execute(
                """
                SELECT i.file_id, i.title
                FROM user_movies ui
                JOIN items i ON i.id = ui.item_id
                WHERE ui.user_id=%s AND ui.item_id=%s
                LIMIT 1
                """,
                (uid, item_id)
            ).fetchone()
        except:
            bot.answer_callback_query(c.id, "❌ Database error.")
            return

        if not row:
            bot.answer_callback_query(c.id, "❌ Movie not found.")
            return

        file_id, title = row

        try:
            bot.send_video(uid, file_id, caption=f"🎬 {title}")
        except:
            bot.send_document(uid, file_id, caption=f"🎬 {title}")

        try:
            conn = get_conn()
            conn.execute(
                "INSERT INTO resend_logs (user_id, used_at) VALUES (%s, NOW())",
                (uid,)
            )
            conn.commit()
        except:
            pass

        bot.answer_callback_query(
            c.id,
            "✅ Movie resent successfully.\n⚠️ Limit: 10 times."
        )
        return



   

     # ================= START SERIES MODE =================
    if data == "start_series":
        series_sessions[uid] = {
            "stage": "collect",
            "files": [],
            "hausa_titles": [],
            "hausa_matches": []
        }

        bot.answer_callback_query(c.id)
        bot.send_message(
            uid,
            "📦 <b>Series mode ya fara</b>\n\n"
            "➡️ Turo dukkan fina-finai (video ko document)\n"
            "➡️ Idan ka gama, rubuta <b>done</b>",
            parse_mode="HTML"
        )
        return



   

    # =====================
    # UNPAID PAGINATION
    # =====================
    if data.startswith("unpaid_next:") or data.startswith("unpaid_prev:"):
        page = int(data.split(":")[1])
        text, kb = build_unpaid_orders_view(uid, page)
        bot.edit_message_text(
            chat_id=uid,
            message_id=c.message.message_id,
            text=text,
            reply_markup=kb,
            parse_mode="HTML"
        )
        return



# =====================
    # REMOVE SINGLE UNPAID
    # =====================
    if data.startswith("remove_unpaid:"):
        oid = data.split(":", 1)[1]

        try:
            conn = get_conn()
            cur = conn.cursor()

            cur.execute(
                """
                SELECT 1 FROM orders
                WHERE id=%s AND user_id=%s AND paid=0
                """,
                (oid, uid)
            )
            if not cur.fetchone():
                bot.answer_callback_query(c.id, "❌ Order not found")
                cur.close()
                return

            cur.execute(
                "DELETE FROM order_items WHERE order_id=%s",
                (oid,)
            )

            cur.execute(
                "DELETE FROM orders WHERE id=%s",
                (oid,)
            )

            conn.commit()
            cur.close()

        except Exception:
            try:
                conn.rollback()
            except:
                pass
            bot.answer_callback_query(c.id, "❌ Failed to remove")
            return

        text, kb = build_unpaid_orders_view(uid, page=0)
        bot.edit_message_text(
            chat_id=uid,
            message_id=c.message.message_id,
            text=text,
            reply_markup=kb,
            parse_mode="HTML"
        )
        bot.answer_callback_query(c.id, "❌ Order removed")
        return

    # =====================
    # DELETE ALL UNPAID
    # =====================
    if data == "delete_unpaid":
        try:
            conn = get_conn()
            cur = conn.cursor()

            cur.execute(
                """
                DELETE FROM order_items
                WHERE order_id IN (
                    SELECT id FROM orders
                    WHERE user_id=%s AND paid=0
                )
                """,
                (uid,)
            )

            cur.execute(
                """
                DELETE FROM orders
                WHERE user_id=%s AND paid=0
                """,
                (uid,)
            )

            conn.commit()
            cur.close()

        except Exception:
            try:
                conn.rollback()
            except:
                pass
            bot.answer_callback_query(c.id, "❌ Failed to delete")
            return

        text, kb = build_unpaid_orders_view(uid, page=0)
        bot.edit_message_text(
            chat_id=uid,
            message_id=c.message.message_id,
            text=text,
            reply_markup=kb,
            parse_mode="HTML"
        )
        bot.answer_callback_query(c.id, "🗑 All unpaid orders deleted")
        return    
    

  
    # =====================
    # OPEN PAID ORDERS
    # =====================
    if data == "paid_orders":
        text, kb = build_paid_orders_view(uid, page=0)

        bot.send_message(
            chat_id=uid,
            text=text,
            reply_markup=kb,
            parse_mode="HTML"
        )

        bot.answer_callback_query(c.id)
        return




    # =====================
    # ALL FILMS PAGINATION
    # =====================
    if data == "allfilms_prev":
        sess = allfilms_sessions.get(uid)
        if not sess:
            return

        idx = sess["index"] - 1
        if idx >= 0:
            send_allfilms_page(uid, idx)
        return



    # ================= FEEDBACK =================
    if not data.startswith("feedback:"):
        return   # ❗️MUHIMMI: kada a answer a nan

    parts = data.split(":", 2)
    if len(parts) != 3:
        print("❌ INVALID CALLBACK FORMAT:", data)
        bot.answer_callback_query(
            c.id,
            "⚠️ Invalid feedback data",
            show_alert=True
        )
        return

    mood, order_id = parts[1], parts[2]

    print("🧠 FEEDBACK MOOD:", mood)
    print("📦 FEEDBACK ORDER_ID:", order_id)

    # ================= CHECK ORDER =================
    try:
        row = conn.execute(
            """
            SELECT id FROM orders
            WHERE id=%s AND user_id=%s AND paid=1
            """,
            (order_id, uid)
        ).fetchone()
    except Exception as e:
        print("❌ DB ERROR (ORDER CHECK):", e)
        bot.answer_callback_query(
            c.id,
            "⚠️ Database error",
            show_alert=True
        )
        return

    print("📄 ORDER ROW:", row)

    if not row:
        bot.answer_callback_query(
            c.id,
            "⚠️ Wannan order ba naka bane ko ba'a biya ba.",
            show_alert=True
        )
        return

    # ================= CHECK DUPLICATE =================
    exists = conn.execute(
        "SELECT 1 FROM feedbacks WHERE order_id=%s",
        (order_id,)
    ).fetchone()

    print("🧾 FEEDBACK EXISTS:", exists)

    if exists:
        bot.answer_callback_query(
            c.id,
            "Ka riga ka bada ra'ayi.",
            show_alert=True
        )
        return

    # ================= INSERT FEEDBACK =================
    try:
        conn.execute(
            """
            INSERT INTO feedbacks (order_id, user_id, mood)
            VALUES (%s, %s, %s)
            """,
            (order_id, uid, mood)
        )
        conn.commit()
    except Exception as e:
        print("❌ INSERT FEEDBACK ERROR:", e)
        bot.answer_callback_query(
            c.id,
            "⚠️ Ba a iya adana ra'ayi ba",
            show_alert=True
        )
        return

    print("✅ FEEDBACK SAVED SUCCESSFULLY")

    # ================= USER INFO =================
    try:
        chat = bot.get_chat(uid)
        fname = chat.first_name or "User"
    except Exception as e:
        print("⚠️ GET_CHAT ERROR:", e)
        fname = "User"

    admin_messages = {
        "very": "😘 Gaskiya na ji daɗin siyayya da bot ɗinku",
        "good": "🙂 Na ji daɗin siyayya",
        "neutral": "😓 Ban gama fahimta sosai ba",
        "angry": "🤬 Wannan bot yana bani ciwon kai"
    }

    admin_text = (
        "📣 FEEDBACK RECEIVED\n\n"
        f"👤 User: {fname}\n"
        f"🆔 ID: {uid}\n"
        f"📦 Order: {order_id}\n"
        f"💬 Mood: {mood}\n\n"
        f"{admin_messages.get(mood, mood)}"
    )

    # ================= SEND TO ADMIN =================
    try:
        bot.send_message(ADMIN_ID, admin_text)
    except Exception as e:
        print("⚠️ ADMIN SEND ERROR:", e)

    # ================= REMOVE BUTTONS =================
    try:
        bot.edit_message_reply_markup(
            chat_id=c.message.chat.id,
            message_id=c.message.message_id,
            reply_markup=None
        )
    except Exception as e:
        print("⚠️ REMOVE BUTTON ERROR:", e)

    # ================= USER CONFIRM =================
    bot.answer_callback_query(c.id)
    bot.send_message(
        uid,
        "🙏 Mun gode da ra'ayinka! Za mu yi aiki da shi Insha Allah."
    )    
    # =====================
    # ADD MOVIE (ADMIN)
    # =====================
    if data == "addmovie":
        if uid != ADMIN_ID:
            bot.answer_callback_query(c.id, "Only admin.")
            return
        admin_states[uid] = {"state": "add_movie_wait_file"}
        bot.send_message(uid, "Turo film.")
        bot.answer_callback_query(c.id)
        return

    # =====================
    # WEEKLY BUY
    # =====================
    if data.startswith("weekly_buy:"):
        try:
            idx = int(data.split(":", 1)[1])
        except:
            bot.answer_callback_query(c.id, "Invalid.")
            return

        row = conn.execute(
            "SELECT items FROM weekly ORDER BY id DESC LIMIT 1"
        ).fetchone()

        if not row:
            bot.answer_callback_query(c.id, "No weekly items.")
            return

        items = json.loads(row[0] or "[]")

        if idx < 0 or idx >= len(items):
            bot.answer_callback_query(c.id, "Invalid item.")
            return

        item = items[idx]

        title = item["title"]
        price = int(item["price"])

        remaining_price, applied_sum, applied_ids = apply_credits_to_amount(
            uid,
            price
        )

        order_id = create_single_order_for_weekly(
            uid,
            title,
            remaining_price
        )

        bot.send_message(
            uid,
            f"Oda {order_id} – ₦{remaining_price}"
        )
        bot.answer_callback_query(c.id)
        return    
    # ======================================================
    # ================= ALL FILMS OPEN =====================
    # ======================================================
    if data == "all_films":
        rows = build_allfilms_rows()
        if not rows:
            bot.answer_callback_query(c.id, "❌ Babu fim a DB")
            return

        pages = paginate(rows, PER_PAGE)

        allfilms_sessions[uid] = {
            "pages": pages,
            "index": 0,
            "last_msg": c.message.message_id
        }

        send_allfilms_page(uid, 0)
        bot.answer_callback_query(c.id)
        return

    # ======================================================
    # ================= ALL FILMS NEXT =====================
    # ======================================================
    if data == "allfilms_next":
        sess = allfilms_sessions.get(uid)
        if not sess:
            bot.answer_callback_query(c.id)
            return

        send_allfilms_page(uid, sess["index"] + 1)
        bot.answer_callback_query(c.id)
        return

    # ======================================================
    # ================= ALL FILMS PREV =====================
    # ======================================================
    if data == "allfilms_prev":
        sess = allfilms_sessions.get(uid)
        if not sess:
            bot.answer_callback_query(c.id)
            return

        send_allfilms_page(uid, sess["index"] - 1)
        bot.answer_callback_query(c.id)
        return


 # Map new erase_all_data callback to existing erase_data handler (compat shim)
    if data == "erase_all_data":
        data = "erase_data"



    # NEW WEAK UPDATE SYSTEM
    if data == "weak_update":
        start_weak_update(msg=c.message)
        return

    # checkjoin: after user clicks I've Joined
    if data == "checkjoin":
        try:
            if check_join(uid):
                bot.answer_callback_query(
                    callback_query_id=c.id,
                    text=tr_user(uid, "joined_ok", default="✔ Channel joined!")
                )

                bot.send_message(
                    uid,
                    "Shagon Algaita Movie Store na kawo maka zaɓaɓɓun fina-finai masu inganci. "
                    "Mun tace su tsaf daga ɗanyen kaya, mun ware mafi kyau kawai. "
                    "Duk fim ɗin da ka siya a nan, tabbas ba za mu ba ka kunya ba.",
                    reply_markup=user_main_menu(uid)
                )

                bot.send_message(
                    uid,
                    "Sannu da zuwa!\n Duk fim din da kakeso ka shiga channel dinmu ka duba shi?:",
                    reply_markup=reply_menu(uid)
                )

            else:
                bot.answer_callback_query(
                    callback_query_id=c.id,
                    text=tr_user(uid, "not_joined", default="❌ You are not logged in.")
                )

        except Exception as e:
            print("checkjoin callback error:", e)

        return

 
  

    

# go home
    if data == "go_home":
        try:
            bot.answer_callback_query(callback_query_id=c.id)
            bot.send_message(
                uid,
                "Sannu! Ga zabuka, domin fara wa:",
                reply_markup=reply_menu(uid)
            )
        except Exception as e:
            print("go_home error:", e)
        return
    



    # Support Help -> Open admin DM directly (NO messages to admin, NO notifications)
    if data == "support_help":
        try:
            bot.answer_callback_query(callback_query_id=c.id)
        except:
            pass

        if ADMIN_USERNAME:
            # Open admin DM directly
            bot.send_message(uid, f"👉 Tuntuɓi admin kai tsaye: https://t.me/{ADMIN_USERNAME}")
        else:
            bot.send_message(uid, "Admin username bai sa ba. Tuntubi support.")
        return


    # fallback
    try:
        bot.answer_callback_query(callback_query_id=c.id)
    except:
        pass


# ========== /myorders command (SAFE – ITEMS BASED | POSTGRES) ==========
@bot.message_handler(commands=["myorders"])
def myorders(message):
    uid = message.from_user.id

    conn = None
    cur = None

    try:
        conn = get_conn()
        cur = conn.cursor()

        cur.execute(
            """
            SELECT id, amount, paid
            FROM orders
            WHERE user_id=%s
            ORDER BY created_at DESC
            """,
            (uid,)
        )
        rows = cur.fetchall()

        if not rows:
            bot.reply_to(
                message,
                "❌ You don’t have any orders yet.",
                reply_markup=reply_menu(uid)
            )
            return

        txt = "🛒 <b>Your Orders</b>\n\n"

        for oid, amount, paid in rows:
            amount = int(amount or 0)

            # 🔒 SAFE COUNT (order_items ONLY)
            cur.execute(
                """
                SELECT COUNT(*)
                FROM order_items
                WHERE order_id=%s
                """,
                (oid,)
            )
            info = cur.fetchone()
            items_count = info[0] if info else 0

            # 🛡 KARIYA: idan babu item kwata-kwata, tsallake
            if items_count <= 0:
                continue

            # 🏷 LABEL
            label = "1 item" if items_count == 1 else f"Group items ({items_count})"

            txt += (
                f"🆔 <code>{oid}</code>\n"
                f"📦 {label}\n"
                f"💰 Amount: ₦{amount}\n"
                f"💳 Status: {'✅ Paid' if paid else '❌ Unpaid'}\n\n"
            )

        bot.send_message(
            uid,
            txt,
            parse_mode="HTML",
            reply_markup=reply_menu(uid)
        )

    except Exception as e:
        print("MYORDERS DB ERROR:", e)
        bot.reply_to(
            message,
            "⚠️ An samu matsala. Sake gwadawa daga baya.",
            reply_markup=reply_menu(uid)
        )

    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()
#s ========== ADMIN FILE UPLOAD (ITEMS ONLY

# ================== SALES REPORT SYSTEM (ITEMS BASED – POSTGRES FIXED) ==================

import threading
import time
from datetime import datetime, timedelta
from psycopg2.extras import RealDictCursor


# ================= TIME =================
def _ng_now():
    return datetime.utcnow() + timedelta(hours=1)

def _last_day_of_month(dt):
    nxt = dt.replace(day=28) + timedelta(days=4)
    return (nxt - timedelta(days=nxt.day)).day


# ================= ONE REPORT ENGINE =================
def send_sales_report(since_dt, title, target_chat_id, silent_if_empty=False):

    conn = get_conn()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    try:
        cur.execute(
            """
            WITH grouped_orders AS (
                SELECT
                    o.id AS order_id,
                    COALESCE(i.group_key, 'single_' || i.id) AS grp,
                    MIN(i.title) AS title,
                    MAX(oi.price) AS group_price
                FROM orders o
                JOIN order_items oi ON oi.order_id = o.id
                JOIN items i ON i.id = oi.item_id
                WHERE o.paid = 1
                  AND o.created_at >= %s
                GROUP BY o.id, grp
            )
            SELECT
                grp,
                MIN(title) AS title,
                COUNT(order_id) AS orders,
                SUM(group_price) AS total
            FROM grouped_orders
            GROUP BY grp
            ORDER BY total DESC
            """,
            (since_dt,)
        )

        rows = cur.fetchall()

    except Exception as e:
        bot.send_message(
            target_chat_id,
            f"❌ Sales report DB error:\n{e}"
        )
        return

    finally:
        cur.close()
        conn.close()

    # ===== NO SALES =====
    if not rows:
        if not silent_if_empty:
            bot.send_message(
                target_chat_id,
                f"{title}\n\n❌ No sales yet."
            )
        return

    msg = f"{title}\n\n"
    total_orders = 0
    grand_total = 0

    for r in rows:
        qty = r["orders"]
        amount = int(r["total"] or 0)

        total_orders += qty
        grand_total += amount

        msg += f"• {r['title']} ({qty} sales) — ₦{amount:,}\n"

    msg += (
        "\n──────────────────\n"
        f"🧾 Total Orders: {total_orders}\n"
        f"💰 Total Revenue: ₦{grand_total:,}\n"
        f"🕒 {_ng_now().strftime('%d %b %Y, %H:%M (NG)')}"
    )

    bot.send_message(target_chat_id, msg)


# ================= AUTOMATIC WEEKLY (GROUP) =================
def weekly_sales():
    since = _ng_now() - timedelta(days=7)
    send_sales_report(
        since,
        "📊 WEEKLY SALES REPORT",
        PAYMENT_NOTIFY_GROUP,
        silent_if_empty=True
    )


# ================= AUTOMATIC MONTHLY (GROUP) =================
def monthly_sales():
    now = _ng_now()
    since = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    send_sales_report(
        since,
        f"📊 MONTHLY SALES REPORT ({now.strftime('%B %Y')})",
        PAYMENT_NOTIFY_GROUP,
        silent_if_empty=True
    )


# ================= SCHEDULER =================
def sales_report_scheduler():
    weekly_sent = False
    monthly_sent = False

    while True:
        now = _ng_now()

        # Friday 23:50
        if now.weekday() == 4 and now.hour == 23 and now.minute == 50:
            if not weekly_sent:
                weekly_sales()
                weekly_sent = True
        else:
            weekly_sent = False

        # Last day of month 23:50
        if now.day == _last_day_of_month(now) and now.hour == 23 and now.minute == 50:
            if not monthly_sent:
                monthly_sales()
                monthly_sent = True
        else:
            monthly_sent = False

        time.sleep(20)


## ================== START SERVER ==================
if __name__ == "__main__":

    if BOT_MODE == "webhook":
        print("🌐 Running in WEBHOOK mode")

        import time

        MAX_RETRIES = 5
        RETRY_DELAY = 10  # seconds

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                print(f"🔄 Setting webhook... (Attempt {attempt}/{MAX_RETRIES})")

                bot.remove_webhook()

                time.sleep(2)

                bot.set_webhook(
                    url=f"{WEBHOOK_URL}/telegram",
                    drop_pending_updates=False
                )

                print("✅ Telegram webhook set successfully")
                break

            except Exception as e:
                print(f"❌ Webhook attempt {attempt} failed: {e}")

                if attempt < MAX_RETRIES:
                    print(f"⏳ Retrying in {RETRY_DELAY} seconds...")
                    time.sleep(RETRY_DELAY)
                else:
                    print("⚠️ Could not set webhook after all retries.")
                    print("⚠️ Flask will continue running.")

        port = int(os.environ.get("PORT", 10000))
        print(f"🚀 Flask server running on port {port}")

        app.run(
            host="0.0.0.0",
            port=port,
            threaded=True
        )

    else:
        print("🤖 Running in POLLING mode")
        bot.infinity_polling(skip_pending=True)
