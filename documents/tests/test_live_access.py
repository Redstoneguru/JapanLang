"""An open editor connection is closed once its user loses the document (documents/consumers.py)."""

import pytest
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
from django.contrib.sessions.backends.db import SessionStore
from pycrdt import Doc, Text, create_update_message

import documents.consumers as consumers
from accounts.models import User
from documents.models import Document

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.asyncio]


@pytest.fixture(autouse=True)
def check_every_message(monkeypatch):
    monkeypatch.setattr(consumers, "ACCESS_CHECK_SECONDS", 0)


@database_sync_to_async
def setup():
    tutor = User.objects.create_user("sensei", role=User.Role.TUTOR)
    aiko = User.objects.create_user("aiko", role=User.Role.STUDENT)
    ben = User.objects.create_user("ben", role=User.Role.STUDENT)
    return tutor, aiko, ben, Document.objects.create(title="Lesson", student=aiko, created_by=tutor)


@database_sync_to_async
def logged_in(user) -> str:
    session = SessionStore()
    session.update({SESSION_KEY: str(user.pk), BACKEND_SESSION_KEY: "django.contrib.auth.backends.ModelBackend",
                    HASH_SESSION_KEY: user.get_session_auth_hash()})
    session.save()
    return session.session_key


async def connect(session_key, doc):
    from config.asgi import application

    headers = [(b"cookie", f"sessionid={session_key}".encode()), (b"origin", b"http://localhost"), (b"host", b"localhost")]
    comm = WebsocketCommunicator(application, f"/ws/docs/{doc.pk}", headers=headers)
    assert (await comm.connect())[0]
    await comm.receive_from()  # the server's first sync message
    return comm


def an_edit() -> bytes:
    doc, updates = Doc(), []
    doc.observe(lambda event: updates.append(event.update))
    doc.get("t", type=Text).insert(0, "hello")
    return create_update_message(updates[-1])


async def closed_with(comm) -> int | None:
    await comm.send_to(bytes_data=an_edit())
    output = await comm.receive_output(timeout=2)
    return output.get("code") if output["type"] == "websocket.close" else None


async def test_a_document_given_to_another_student_closes_the_old_connection():
    _, aiko, ben, doc = await setup()
    comm = await connect(await logged_in(aiko), doc)
    doc.student = ben
    await database_sync_to_async(doc.save)()
    assert await closed_with(comm) == consumers.REVOKED


async def test_logging_out_elsewhere_closes_the_connection():
    _, aiko, _, doc = await setup()
    key = await logged_in(aiko)
    comm = await connect(key, doc)
    await database_sync_to_async(SessionStore(session_key=key).delete)()
    assert await closed_with(comm) == consumers.REVOKED


async def test_a_deactivated_account_is_closed():
    _, aiko, _, doc = await setup()
    comm = await connect(await logged_in(aiko), doc)
    await database_sync_to_async(User.objects.filter(pk=aiko.pk).update)(is_active=False)
    assert await closed_with(comm) == consumers.REVOKED


async def test_people_who_still_have_access_keep_editing():
    tutor, aiko, _, doc = await setup()
    a = await connect(await logged_in(tutor), doc)
    b = await connect(await logged_in(aiko), doc)
    await a.send_to(bytes_data=an_edit())
    assert await b.receive_from(timeout=2)
    await a.disconnect()
    await b.disconnect()
