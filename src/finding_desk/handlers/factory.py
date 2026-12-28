import os
from functools import lru_cache

import boto3
from botocore.config import Config

from ..adapters.dynamodb import Dynamo
from ..adapters.s3 import S3
from ..services.desk import Desk
from ..services.notifications import Notifier


@lru_cache(maxsize=2)
def service(importer):
    config = Config(connect_timeout=2, read_timeout=4, retries={"total_max_attempts": 1})
    db = Dynamo(boto3.client("dynamodb", config=config), os.environ["FD_TABLE"])
    objects = S3(boto3.client("s3", config=config), os.environ["FD_BUCKET"])
    topic = os.getenv("FD_TOPIC_ARN")
    notifier = None
    if importer and os.getenv("FD_NOTIFY") == "true" and topic:
        notifier = Notifier(db, boto3.client("sns", config=config), topic)
    return Desk(db, objects, notifier=notifier)
