"""Acquire a single publish attempt. Never retry an uncertain result."""

import json
from collections import Counter

from botocore.exceptions import BotoCoreError, ClientError

from ..domain.schema import utc
from .desk import LOG


class Notifier:
    def __init__(self, store, sns, topic, clock=utc):
        self.store, self.sns, self.topic, self.clock = store, sns, topic, clock

    def deliver(self, iid, levels):
        if not self.store.mark(iid, "READY", "SENDING", self.clock()):
            return
        message = json.dumps(
            {"import_id": iid, "counts": Counter(levels.values()), "ids": sorted(levels)}
        )
        try:
            reply = self.sns.publish(TopicArn=self.topic, Message=message)
            state = "SENT" if reply.get("MessageId") else "UNKNOWN"
        except ClientError as exc:
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
            state = "FAILED" if 400 <= status < 500 else "UNKNOWN"
        except (BotoCoreError, OSError, TimeoutError):
            state = "UNKNOWN"
        self.store.mark(iid, "SENDING", state, self.clock())
        LOG.info('{"action":"notify","import_id":"%s","code":"%s"}', iid, state)
