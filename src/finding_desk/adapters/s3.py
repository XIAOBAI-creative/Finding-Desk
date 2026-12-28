import time
from contextlib import closing

from botocore.exceptions import ClientError

from ..domain.schema import MAX, check_digest, reject_size, unavailable


def object_key(iid):
    return "incoming/" + check_digest(iid) + ".json"


class S3:
    def __init__(self, client, bucket):
        self.client, self.bucket = client, bucket

    def put(self, iid, raw):
        for i in range(3):
            try:
                self.client.put_object(
                    Bucket=self.bucket,
                    Key=object_key(iid),
                    Body=raw,
                    IfNoneMatch="*",
                    ContentType="application/json",
                    ServerSideEncryption="AES256",
                )
                return True
            except ClientError as exc:
                status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
                if status == 412:
                    return False
                if status != 409:
                    raise
                if i < 2:
                    time.sleep(0.05 * 2**i)
        raise unavailable()

    def exists(self, iid):
        key = object_key(iid)
        response = self.client.list_objects_v2(Bucket=self.bucket, Prefix=key, MaxKeys=1)
        return any(o["Key"] == key for o in response.get("Contents", []))

    def read(self, iid):
        obj = self.client.get_object(Bucket=self.bucket, Key=object_key(iid))
        with closing(obj["Body"]) as stream:
            if obj["ContentLength"] > MAX:
                reject_size()
            raw = stream.read(MAX + 1)
            if len(raw) != obj["ContentLength"]:
                raise unavailable()  # interrupted transport is retryable
            return raw
