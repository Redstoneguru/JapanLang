"""Live collaborative editing over WebSockets.

Built on pycrdt-websocket's Django Channels consumer (MIT, maintained by the
Jupyter team). The browser runs Tiptap + Yjs; this consumer relays Yjs sync and
awareness (cursor) messages between everyone in the same document "room" and
saves the merged document to the database.

Saving is merge-based (load stored state -> apply our state -> store), and Yjs
merges are order-independent, so several connections or worker processes can
save the same document without overwriting each other's edits.
"""

import asyncio
import logging
import re
import time
from importlib import import_module
from types import SimpleNamespace

from asgiref.sync import sync_to_async
from django.conf import settings
from django.contrib import auth
from django.db import transaction
from pycrdt import Doc, XmlFragment, YMessageType, YSyncMessageType, handle_sync_message
from pycrdt.websocket.django_channels_consumer import YjsConsumer, _WebsocketShim

from .models import Document

logger = logging.getLogger(__name__)

SAVE_DEBOUNCE_SECONDS = 1.5
# How often an open connection checks it may still edit: logged out, deactivated, or the
# document given to another student, and it's closed within this many seconds of its next message.
ACCESS_CHECK_SECONDS = 5
REVOKED = 4403
# Tiptap / y-prosemirror stores the editor content in this XML fragment.
FRAGMENT_NAME = "default"
BLOCK_TAGS = re.compile(r"</?(paragraph|heading|listItem|blockquote|codeBlock|hardBreak|tableRow)[^>]*>")
ANY_TAG = re.compile(r"<[^>]+>")


def ydoc_to_text(ydoc: Doc) -> str:
    """Plain-text version of the document for search/previews."""
    try:
        xml = str(ydoc.get(FRAGMENT_NAME, type=XmlFragment))
    except Exception:  # pragma: no cover - defensive, never block saving
        return ""
    xml = BLOCK_TAGS.sub("\n", xml)
    text = ANY_TAG.sub("", xml)
    for entity, char in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&#39;", "'"), ("&amp;", "&")):
        text = text.replace(entity, char)
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def merge_and_save(doc_id: int, update: bytes) -> None:
    with transaction.atomic():
        document = Document.objects.select_for_update().get(pk=doc_id)
        merged = Doc()
        stored = bytes(document.yjs_state or b"")
        if stored:
            merged.apply_update(stored)
        merged.apply_update(update)
        document.yjs_state = merged.get_update()
        document.text_snapshot = ydoc_to_text(merged)
        document.save(update_fields=["yjs_state", "text_snapshot", "updated_at"])


class DocumentConsumer(YjsConsumer):
    def __init__(self):
        super().__init__()
        self.document_id = None
        self._save_task = None
        self._dirty = False
        self._checked_at = 0.0
        self._revoked = False

    # --- room + auth -----------------------------------------------------
    def make_room_name(self) -> str:
        return f"doc-{self.document_id}"

    async def connect(self):
        user = self.scope.get("user")
        try:
            self.document_id = int(self.scope["url_route"]["kwargs"]["doc_id"])
        except (KeyError, ValueError):
            await self.close()
            return
        if user is None or not user.is_authenticated:
            await self.close(code=4401)
            return
        allowed = await sync_to_async(self._user_can_access)(user)
        if not allowed:
            await self.close(code=REVOKED)
            return
        self._checked_at = time.monotonic()
        await super().connect()

    def _user_can_access(self, user) -> bool:
        doc = Document.objects.filter(pk=self.document_id).first()
        return bool(doc and doc.can_access(user))

    async def _still_allowed(self) -> bool:
        """Access is checked again every ACCESS_CHECK_SECONDS, not only on connecting: a tab left
        open mustn't keep editing (or watching) a document its user has lost."""
        if self._revoked:
            return False
        if time.monotonic() - self._checked_at < ACCESS_CHECK_SECONDS:
            return True
        self._checked_at = time.monotonic()
        if await sync_to_async(self._session_user_can_access)():
            return True
        await self._revoke()
        return False

    async def _revoke(self) -> None:
        self._revoked = True
        logger.info("Closed a live connection to document %s: access was removed", self.document_id)
        await self.close(code=REVOKED)

    def _session_user_can_access(self) -> bool:
        """Reads the session afresh from the store (the one in scope was loaded on connecting),
        so logging out or a deactivated account counts at once."""
        return self._user_can_access(auth.get_user(SimpleNamespace(session=self._fresh_session())))

    def _fresh_session(self):
        store = import_module(settings.SESSION_ENGINE).SessionStore
        return store(session_key=self.scope["session"].session_key)

    async def make_ydoc(self) -> Doc:
        state = await sync_to_async(self._load_state)()
        ydoc = Doc()
        if state:
            ydoc.apply_update(state)
        return ydoc

    def _load_state(self) -> bytes:
        return bytes(Document.objects.values_list("yjs_state", flat=True).get(pk=self.document_id) or b"")

    def _make_websocket_shim(self, path: str) -> _WebsocketShim:
        # Sync replies from the server go only to the client that asked,
        # not to the whole room.
        async def send_to_self(message: bytes):
            await self.send(bytes_data=message)

        return _WebsocketShim(path, send_to_self)

    # --- messages ----------------------------------------------------------
    async def receive(self, text_data=None, bytes_data=None):
        if not await self._still_allowed():
            return
        await super().receive(text_data=text_data, bytes_data=bytes_data)
        if bytes_data and self._is_content_update(bytes_data):
            self._schedule_save()

    async def send_message(self, message_wrapper):
        """Called for every message broadcast in the room (including other users' edits).
        Keep our server-side copy current so what we save is complete."""
        if not await self._still_allowed():
            return
        message = message_wrapper["message"]
        if self.ydoc is not None and self._is_content_update(message):
            handle_sync_message(message[1:], self.ydoc)
        await super().send_message(message_wrapper)

    @staticmethod
    def _is_content_update(message: bytes) -> bool:
        return (
            len(message) > 1
            and message[0] == YMessageType.SYNC
            and message[1] in (YSyncMessageType.SYNC_STEP2, YSyncMessageType.SYNC_UPDATE)
        )

    # --- persistence ---------------------------------------------------------
    def _schedule_save(self):
        self._dirty = True
        if self._save_task is None or self._save_task.done():
            self._save_task = asyncio.create_task(self._debounced_save())

    async def _debounced_save(self):
        await asyncio.sleep(SAVE_DEBOUNCE_SECONDS)
        await self._save_now()

    async def _save_now(self):
        if not self._dirty or self.ydoc is None:
            return
        self._dirty = False
        try:
            await sync_to_async(merge_and_save)(self.document_id, self.ydoc.get_update())
        except Exception:
            logger.exception("Failed to save document %s", self.document_id)
            self._dirty = True

    async def disconnect(self, code):
        if self.room_name:
            if self._save_task and not self._save_task.done():
                self._save_task.cancel()
            await self._save_now()
            await super().disconnect(code)
