import os

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError
from dotenv import load_dotenv

from src.constants import ROOT_PATH

load_dotenv(ROOT_PATH / ".env")

BUCKETS_ENDPOINT = os.environ.get("BUCKETS_ENDPOINT")


def get_client():
    user = os.environ.get("BUCKETS_ROOT_USER")
    password = os.environ.get("BUCKETS_ROOT_PASSWORD")
    if not user or not password:
        raise RuntimeError(
            "BUCKETS_ROOT_USER / BUCKETS_ROOT_PASSWORD not set. "
            "Create .env and fill in real values."
        )

    return boto3.client(
        "s3",
        endpoint_url=BUCKETS_ENDPOINT,
        aws_access_key_id=user,
        aws_secret_access_key=password,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        region_name="us-east-1",
    )


def object_exists(client, bucket: str, key: str) -> bool:
    """True if `key` already exists in `bucket`. Used to skip re-uploading."""
    try:
        client.head_object(Bucket=bucket, Key=key)
        return True
    except ClientError as e:
        error_code = e.response.get("Error", {}).get("Code", "")
        if error_code in ("404", "NoSuchKey", "NotFound"):
            return False
        raise
