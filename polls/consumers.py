import json

from channels.generic.websocket import AsyncWebsocketConsumer

MAX_SUBSCRIPTIONS = 50


class PollResultsConsumer(AsyncWebsocketConsumer):
    """One socket per page. Client sends {"subscribe": [poll ids]}; server pushes results
    whenever someone votes. Only logged-in users get live results."""

    async def connect(self):
        if not self.scope["user"].is_authenticated:
            await self.close()
            return
        self.groups_joined = set()
        await self.accept()

    async def disconnect(self, code):
        for g in getattr(self, "groups_joined", ()):
            await self.channel_layer.group_discard(g, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        try:
            ids = json.loads(text_data or "{}").get("subscribe", [])
        except ValueError:
            return
        for pid in ids:
            if len(self.groups_joined) >= MAX_SUBSCRIPTIONS:
                break
            try:
                group = f"poll_{int(pid)}"
            except (TypeError, ValueError):
                continue
            if group not in self.groups_joined:
                await self.channel_layer.group_add(group, self.channel_name)
                self.groups_joined.add(group)

    async def poll_results(self, event):
        await self.send(text_data=json.dumps(event["data"]))
