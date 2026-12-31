"""
Database Connection and Utilities
MongoDB async connection management

Author: Vignesh (Backend Developer)
"""

from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ServerSelectionTimeoutError
from app.config import settings

# Global database client
db_client: AsyncIOMotorClient = None


indexes_ok = False  # False until one full pass has run (main.py retries until it is True)


async def create_indexes() -> bool:
    """Create MongoDB indexes for performance and constraints. False if the database could
    not be reached: the caller must try again, or the unique constraints never exist."""
    global indexes_ok
    try:
        db = get_database()
        # users: unique index on username
        await db["users"].create_index("username", unique=True)
        # sessions: index on session_id (unique), and user_id
        await db["sessions"].create_index("session_id", unique=True)
        await db["sessions"].create_index("user_id")
        # messages: index on session_id
        await db["messages"].create_index("session_id")
        # profiles: unique index on user_id
        await db["profiles"].create_index("user_id", unique=True)
        # consents: index on owner_user_id and professional_id
        await db["consents"].create_index([("owner_user_id", 1), ("professional_id", 1)])
        # share_tokens: unique index on token
        await db["share_tokens"].create_index("token", unique=True)
        # escalations: index on session_id and status
        await db["escalations"].create_index([("session_id", 1), ("status", 1)])
        # handoff sweeper: open items whose next alert is due
        await db["escalations"].create_index([("status", 1), ("next_alert_at", 1)])
        # appointments: index on user_id and professional_id
        await db["appointments"].create_index("user_id")
        await db["appointments"].create_index("professional_id")
        # skill_practices: history reads filter by user_id and sort by completed_at
        await db["skill_practices"].create_index([("user_id", 1), ("completed_at", -1)])
        print("✅ Database indexes verified/created successfully.")
    except ServerSelectionTimeoutError:
        print("⚠️ MongoDB unreachable — skipping index setup")
        return False  # one selection timeout at boot, not one per index block
    except Exception as e:
        print(f"⚠️ Failed to create database indexes: {e}")
    # Hot per-user reads/sorts and the account-deletion filters. One try each, so a
    # single failure (e.g. a conflicting legacy index) can't skip the rest.
    for coll, keys in (
        ("messages", [("session_id", 1), ("created_at", -1)]),   # history: newest N
        ("sessions", [("user_id", 1), ("created_at", -1)]),      # my sessions, newest first
        ("sessions", [("user_id", 1), ("updated_at", -1)]),      # "Your chats": most recent activity
        ("card_pending", [("user_id", 1)]),                       # queued turns for the card
        ("credentials", [("user_id", 1)]),                        # a clinician's uploaded proof
        ("escalations", [("user_id", 1), ("status", 1)]),        # handoff-status, claimed-by
        ("risk_evidence", [("session_id", 1)]),                  # quotes behind a flag
        ("consents", [("professional_id", 1), ("revoked", 1)]),  # a pro's client list
        ("access_logs", [("owner_user_id", 1), ("at", -1)]),
        ("mood_logs", [("user_id", 1), ("at", -1)]),
        ("screener_results", [("user_id", 1), ("created_at", -1)]),
        ("safety_plans", [("user_id", 1), ("is_active", 1)]),
        ("push_subscriptions", [("endpoint", 1)]),
        ("push_subscriptions", [("user_id", 1)]),
        ("safety_violations", [("created_at", -1)]),
        ("ctrs_scores", [("session_id", 1)]),
        ("audit_logs", [("session_id", 1)]),
        ("care_notes", [("user_id", 1), ("at", -1)]),            # read on every chat turn
        ("care_notes", [("session_id", 1)]),
        ("escalations", [("status", 1), ("member_waiting_since", 1)]),  # abandoned-claim sweep
        ("production_traces", [("session_id", 1)]),
    ):
        try:
            await db[coll].create_index(keys)
        except ServerSelectionTimeoutError:
            print("⚠️ MongoDB unreachable — skipping remaining index setup")
            return False  # don't pay the selection timeout once per index at boot
        except Exception as e:
            print(f"⚠️ Index on {coll} skipped: {e}")
    try:
        # One open/claimed escalation per session, enforced by the DB: concurrent turns
        # otherwise both insert and split a crisis takeover between two clinicians.
        # Separate try: pre-existing duplicates must not block the indexes above.
        await db["escalations"].create_index(
            "session_id", unique=True, name="one_active_escalation_per_session",
            partialFilterExpression={"status": {"$in": ["open", "claimed"]}})
    except Exception as e:
        print(f"⚠️ Could not create unique active-escalation index (close duplicates first): {e}")
    try:
        # Deployments that seeded an admin before the bootstrap marker existed: close
        # the one-shot route now, or it reopens if that admin later deletes themselves.
        if (await db["users"].find_one({"role": "admin"}, {"_id": 1})
                and not await db["meta"].find_one({"_id": "admin_bootstrap"})):
            await db["meta"].update_one({"_id": "admin_bootstrap"},
                                        {"$setOnInsert": {"backfilled": True}}, upsert=True)
    except Exception as e:
        print(f"⚠️ Admin bootstrap marker backfill skipped: {e}")
    try:
        # Model-call audit rows are diagnostics, not records: keep 30 days.
        await db["audit_logs"].create_index("at", expireAfterSeconds=30 * 24 * 3600, name="audit_ttl_30d")
    except Exception as e:
        print(f"⚠️ Audit-log expiry index skipped: {e}")
    indexes_ok = True
    return True


async def connect_to_mongo():
    """Connect to MongoDB"""
    global db_client
    # Half the 30s default, so an Atlas outage doesn't pile up requests on a 512 MB
    # instance — but above a replica-set election (~12s), so a routine failover never
    # fails an escalation write.
    db_client = AsyncIOMotorClient(settings.DATABASE_URL, serverSelectionTimeoutMS=15000)
    # Never log DATABASE_URL: it carries the DB password (and logs ship to the host).
    await create_indexes()


async def close_mongo_connection():
    """Close MongoDB connection"""
    global db_client
    if db_client:
        db_client.close()
        print("✅ Closed MongoDB connection")


def get_database():
    """Get database instance"""
    return db_client[settings.DATABASE_NAME]


def get_collection(collection_name: str):
    """Get collection from database"""
    db = get_database()
    return db[collection_name]


