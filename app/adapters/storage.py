from contextlib import asynccontextmanager

import aioboto3
from aiohttp import ClientError as NetworkError
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.config import Settings
from app.errors import IntegrationError


class S3Storage:
    def __init__(self, config: Settings):
        self.config = config
        self.bucket = config.s3_bucket

    @asynccontextmanager
    async def client(self):
        try:
            async with aioboto3.Session().client(
                "s3",
                endpoint_url=self.config.s3_endpoint,
                aws_access_key_id=self.config.s3_access_key,
                aws_secret_access_key=self.config.s3_secret_key.get_secret_value(),
                region_name=self.config.s3_region,
                config=Config(
                    connect_timeout=3,
                    read_timeout=10,
                    retries={"max_attempts": 1},
                    s3={"addressing_style": "path"},
                ),
            ) as client:
                yield client
        except (BotoCoreError, ClientError, NetworkError, TimeoutError) as exc:
            raise IntegrationError("S3") from exc

    async def prepare(self):
        async with self.client() as client:
            try:
                await client.head_bucket(Bucket=self.bucket)
            except ClientError as exc:
                if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
                    raise
                options = {}
                if self.config.s3_region != "us-east-1":
                    options["CreateBucketConfiguration"] = {
                        "LocationConstraint": self.config.s3_region
                    }
                await client.create_bucket(Bucket=self.bucket, **options)

    async def put(self, key: str, data: bytes):
        async with self.client() as client:
            await client.put_object(
                Bucket=self.bucket, Key=key, Body=data, ContentType="application/pdf"
            )

    async def read(self, key: str):
        async with self.client() as client:
            obj = await client.get_object(Bucket=self.bucket, Key=key)
            async with obj["Body"] as stream:
                return await stream.read()

    async def remove(self, key: str):
        async with self.client() as client:
            await client.delete_object(Bucket=self.bucket, Key=key)
