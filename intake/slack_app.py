"""Thin Slack layer: turns Slack events into engine messages and posts the reply in the thread."""
import html
import logging
import os
import re
from functools import lru_cache

from .engine import Engine, Message

log = logging.getLogger(__name__)


def from_slack(text: str) -> str:
    """Drop the leading @bot mention and undo Slack's escaping."""
    return html.unescape(re.sub(r"^\s*<@[A-Z0-9]+>\s*", "", text or ""))


def to_slack(text: str) -> str:
    """Escape, so quoting a message that contains <!channel> does not notify everyone."""
    return html.escape(text, quote=False)


class SlackAdapter:
    def __init__(self, engine: Engine, client):
        self.engine, self.client = engine, client
        self.user_name = lru_cache(maxsize=500)(self._user_name)

    def _user_name(self, user: str) -> str:
        try:
            profile = self.client.users_info(user=user)["user"]
            return profile.get("real_name") or user
        except Exception:
            return user  # a missing name must not stop a ticket

    def on_event(self, event: dict) -> None:
        if event.get("bot_id") or event.get("subtype") or not event.get("user"):
            return
        channel, thread = event["channel"], event.get("thread_ts") or event["ts"]
        conversation = f"{channel}:{thread}"
        is_direct = event.get("channel_type") == "im"
        if event["type"] == "message" and not is_direct and not self.engine.knows(conversation):
            return  # ordinary channel talk; we only join threads that started by mentioning us
        try:
            reply = self.engine.handle(Message(
                conversation=conversation,
                # Channel + timestamp names the message itself, so a retry, or the same message
                # arriving as both "app_mention" and "message", is handled once.
                source_id=f"slack:{channel}:{event['ts']}",
                user=event["user"], text=from_slack(event.get("text", "")),
                user_name=self.user_name(event["user"])))
            text = reply.text
        except Exception:
            log.exception("Could not handle message in %s", channel)
            text = "Sorry, I could not save that. Please send it again in a minute."
        if text:
            self.client.chat_postMessage(channel=channel, thread_ts=thread, text=to_slack(text))


def run(engine: Engine) -> None:
    from slack_bolt import App
    from slack_bolt.adapter.socket_mode import SocketModeHandler

    missing = [k for k in ("SLACK_BOT_TOKEN", "SLACK_APP_TOKEN") if not os.environ.get(k)]
    if missing:
        raise SystemExit(f"Missing {', '.join(missing)}. See .env.example.")
    app = App(token=os.environ["SLACK_BOT_TOKEN"])
    adapter = SlackAdapter(engine, app.client)

    @app.event("app_mention")
    def mention(event):
        adapter.on_event(event)

    @app.event("message")
    def message(event):
        adapter.on_event(event)

    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()
