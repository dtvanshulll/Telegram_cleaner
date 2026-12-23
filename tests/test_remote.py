from types import SimpleNamespace

import pytest
from fakes import FakeClient, channel, message

from telegramcleaner.cleaner import TelegramCleaner
from telegramcleaner.remote import CONFIRM_SECONDS, RemoteControl

HERE, SAVED_MESSAGES = -100100, 555


class Phone:
    """Sends messages the way your own Telegram app would."""

    def __init__(self, count=10):
        self.client = FakeClient(message(i) for i in range(1, count + 1))
        self.remote = RemoteControl(TelegramCleaner(self.client))
        self.remote.saved_messages_id = SAVED_MESSAGES

    async def send(self, text, chat_id=HERE, chat=None):
        sent = message(max(self.client.ids, default=0) + 1)
        self.client.messages.append(sent)

        async def get_chat():
            return chat or channel()

        await self.remote.on_message(
            SimpleNamespace(id=sent.id, chat_id=chat_id, raw_text=text, get_chat=get_chat)
        )

    async def finish(self):
        await self.remote.task

    @property
    def last_reply(self):
        return self.client.sent[-1].text


@pytest.fixture
def phone():
    return Phone()


@pytest.mark.parametrize("text", ["h", "/d 5", "/da", "deleteall", "/", "yes", "/start", "/help", "/stop"])
async def test_normal_chatting_is_left_alone(phone, text):
    await phone.send(text)
    assert phone.client.sent == []
    assert phone.client.batches == []


async def test_commands_meant_for_a_bot_are_left_alone(phone):
    bot = SimpleNamespace(bot=True)
    for text in ("/deleteall", "/delete 5", "/help", "/stop"):
        await phone.send(text, chat_id=777, chat=bot)
    assert phone.client.sent == []


async def test_deleteall_needs_yes_and_leaves_only_the_result(phone):
    await phone.send("/deleteall")
    assert "10 messages will be deleted" in phone.last_reply
    assert phone.client.batches == []
    await phone.send("yes")
    await phone.finish()
    assert [m.text for m in phone.client.messages] == ["Done. 10 deleted."]


async def test_sending_the_command_twice_is_not_a_yes(phone):
    await phone.send("/deleteall")
    await phone.send("/deleteall")
    assert phone.client.batches == []


async def test_delete_n_does_not_count_the_command_itself(phone):
    await phone.send("/delete 3")
    assert phone.client.batches == []
    await phone.send("Yes")
    await phone.finish()
    assert phone.client.batches[0] == [10, 9, 8]
    assert set(range(1, 8)) <= set(phone.client.ids)


async def test_no_and_late_answers_delete_nothing(phone):
    await phone.send("/deleteall")
    await phone.send("no")
    assert "Cancelled" in phone.last_reply

    await phone.send("/deleteall")
    phone.remote.pending.asked_at -= CONFIRM_SECONDS + 1
    await phone.send("yes")
    assert "expired" in phone.last_reply
    assert phone.client.batches == []


async def test_yes_in_another_chat_does_not_count(phone):
    await phone.send("/deleteall")
    await phone.send("yes", chat_id=SAVED_MESSAGES)
    assert phone.remote.task is None


async def test_another_channel_by_name(phone):
    await phone.send("/deleteall @typo", chat_id=SAVED_MESSAGES)
    assert "Can't find '@typo'" in phone.last_reply
    await phone.send("/deleteall @mychannel", chat_id=SAVED_MESSAGES)
    assert "will be deleted from My Channel" in phone.last_reply


async def test_pause_status_resume_stop(no_sleep):
    phone = Phone(count=250)
    await phone.send("/pause", chat_id=SAVED_MESSAGES)
    assert phone.last_reply == "Nothing is running."
    await phone.send("/deleteall")
    await phone.send("yes")
    await phone.send("/pause")
    await phone.send("/status")
    assert phone.last_reply.startswith("Paused")
    await phone.send("/deleteall")
    assert "Already busy" in phone.last_reply
    await phone.send("/resume")
    assert not phone.remote.cleaner.paused
    await phone.send("/stop")
    await phone.finish()
    assert [m.text for m in phone.client.messages[-1:]] == ["Stopped. 0 deleted."]
    assert "Stopping." not in [getattr(m, "text", "") for m in phone.client.messages]
    assert phone.client.ids[:250] == list(range(1, 251))

    await phone.send("/deleteall")
    await phone.send("yes")
    await phone.finish()
    assert [m.text.split()[0] for m in phone.client.messages] == ["Done."]


async def test_help_and_bad_numbers(phone):
    await phone.send("/help", chat_id=SAVED_MESSAGES)
    assert "/delete 500" in phone.last_reply
    await phone.send("/delete everything")
    assert "Say how many" in phone.last_reply
