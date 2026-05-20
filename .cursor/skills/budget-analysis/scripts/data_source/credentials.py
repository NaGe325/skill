"""Credential providers for data sources.

Goal: business code never sees raw access keys; never hardcoded; never logged.

Currently supports env-var only. Hooks for KMS / STS are stubbed for future
extension—they're explicit `raise NotImplementedError` so when teams need
them, they discover the seam fast.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class OdpsCredentials:
    access_id: str
    access_key: str
    project: str
    endpoint: str = "http://service.odps.aliyun.com/api"


class CredentialsProvider(Protocol):
    def get_odps(self) -> OdpsCredentials: ...


class EnvCredentialsProvider:
    """Read from environment variables (default)."""

    REQUIRED = ("ODPS_ACCESS_ID", "ODPS_ACCESS_KEY", "ODPS_PROJECT")

    def get_odps(self) -> OdpsCredentials:
        missing = [k for k in self.REQUIRED if not os.getenv(k)]
        if missing:
            from .base import CredentialsMissingError
            raise CredentialsMissingError(
                f"Missing ODPS env vars: {missing}. "
                f"Set them or switch to a different credentials provider."
            )
        return OdpsCredentials(
            access_id=os.environ["ODPS_ACCESS_ID"],
            access_key=os.environ["ODPS_ACCESS_KEY"],
            project=os.environ["ODPS_PROJECT"],
            endpoint=os.getenv("ODPS_ENDPOINT", "http://service.odps.aliyun.com/api"),
        )


class KmsCredentialsProvider:
    """Stub. Implement when a team needs Alibaba Cloud KMS-managed credentials."""

    def get_odps(self) -> OdpsCredentials:
        raise NotImplementedError(
            "KMS provider not implemented yet. "
            "Implement using aliyun-python-sdk-kms when needed."
        )


class StsCredentialsProvider:
    """Stub. Implement for short-lived STS tokens (recommended for CI/CD)."""

    def get_odps(self) -> OdpsCredentials:
        raise NotImplementedError(
            "STS provider not implemented yet. "
            "Implement via STS AssumeRole when needed."
        )


_DEFAULT: CredentialsProvider = EnvCredentialsProvider()


def get_default_provider() -> CredentialsProvider:
    return _DEFAULT


def set_default_provider(provider: CredentialsProvider) -> None:
    """Useful for tests / KMS migration without touching every call site."""
    global _DEFAULT
    _DEFAULT = provider
