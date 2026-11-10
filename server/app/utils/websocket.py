"""
WebSocket Manager
Manages WebSocket connections for real-time chat

Author: Vignesh (Backend Developer)
"""

from typing import Dict, List, Set
from fastapi import WebSocket
from fastapi.encoders import jsonable_encoder

from app.utils.utc_json import mark_utc


class ConnectionManager:
    """Manages WebSocket connections"""

    def __init__(self):
        # Map user_id to list of WebSocket connections
        self.active_connections: Dict[str, List[WebSocket]] = {}
        # user_ids of professionals subscribed to the escalation feed
        self.professional_ids: Set[str] = set()
    
    async def connect(self, websocket: WebSocket, user_id: str):
        """Accept and store WebSocket connection"""
        await websocket.accept()
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        self.active_connections[user_id].append(websocket)
        print(f"✅ WebSocket connected for user: {user_id}")
    
    def disconnect(self, websocket: WebSocket, user_id: str):
        """Remove WebSocket connection"""
        if user_id in self.active_connections:
            if websocket in self.active_connections[user_id]:
                self.active_connections[user_id].remove(websocket)
            
            # Remove user entry if no more connections
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]
        
        print(f"❌ WebSocket disconnected for user: {user_id}")
    
    async def send_personal_message(self, message: dict, user_id: str):
        """Send message to specific user's all connections"""
        if user_id in self.active_connections:
            payload = mark_utc(jsonable_encoder(message))
            # Iterate over a copy so a failing send can disconnect without
            # mutating the list mid-loop.
            for connection in list(self.active_connections[user_id]):
                try:
                    await connection.send_json(payload)
                except Exception as e:  # noqa: BLE001 - one dead socket must not abort the rest
                    print(f"⚠ send failed for user {user_id}: {e}")
                    self.disconnect(connection, user_id)

    async def broadcast(self, message: dict):
        """Broadcast message to all connected clients"""
        payload = mark_utc(jsonable_encoder(message))
        for user_id, user_connections in list(self.active_connections.items()):
            for connection in list(user_connections):
                try:
                    await connection.send_json(payload)
                except Exception as e:  # noqa: BLE001 - skip dead sockets, keep broadcasting
                    print(f"⚠ broadcast failed for user {user_id}: {e}")
                    self.disconnect(connection, user_id)

    # --- professional escalation feed -------------------------------------
    def register_professional(self, user_id: str):
        """Subscribe a professional to the escalation/notification feed."""
        self.professional_ids.add(user_id)

    def unregister_professional(self, user_id: str):
        self.professional_ids.discard(user_id)

    async def notify_professionals(self, message: dict):
        """Push a message to every currently-connected professional."""
        for pid in list(self.professional_ids):
            await self.send_personal_message(message, pid)

    async def drop_user(self, user_id: str, code: int = 1008):
        """Close every socket of a user and leave the professional feed. Auth is only
        checked at connect, so a deleted / unverified account must be cut off here."""
        self.unregister_professional(user_id)
        for ws in self.active_connections.pop(user_id, []):
            try:
                await ws.close(code=code)
            except Exception:  # noqa: BLE001 - already gone
                pass

    def get_active_users_count(self) -> int:
        """Get number of active users"""
        return len(self.active_connections)


# Global connection manager instance
manager = ConnectionManager()


