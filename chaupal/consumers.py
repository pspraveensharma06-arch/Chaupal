import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from . import services


class ChaupalConsumer(AsyncWebsocketConsumer):
    """Live chaupal: new messages, haath/chai updates, and who is sitting here.
    Anyone can listen; only logged-in users count as 'baithe hain'."""

    async def connect(self):
        self.room_id = int(self.scope["url_route"]["kwargs"]["room_id"])
        self.group = f"chaupal_{self.room_id}"
        self.user = self.scope["user"]
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()
        if self.user.is_authenticated:
            await self._presence("join")

    async def disconnect(self, code):
        await self.channel_layer.group_discard(self.group, self.channel_name)
        if getattr(self, "user", None) and self.user.is_authenticated:
            await self._presence("leave")

    async def receive(self, text_data=None, bytes_data=None):
        # heartbeat keeps the person in the presence list
        if self.user.is_authenticated:
            await database_sync_to_async(services.join)(self.room_id, self.user.id)

    async def chaupal_event(self, event):
        await self.send(text_data=json.dumps(event["data"]))

    @database_sync_to_async
    def _presence(self, action):
        (services.join if action == "join" else services.leave)(self.room_id, self.user.id)
        services.broadcast_presence(self.room_id)
