"""Field types and the share format used by several schemas."""

from base64 import b64encode
from typing import Annotated, Literal

from pydantic import BaseModel, Field, PlainSerializer

Sha256Hex = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
HexInt = Annotated[str, Field(pattern=r"^[0-9a-f]{1,64}$")]
# Responses are built from raw database bytes, which Base64Bytes would try to decode.
Base64Out = Annotated[
    bytes,
    PlainSerializer(lambda value: b64encode(value).decode(), return_type=str, when_used="json"),
]


class SharePayload(BaseModel):
    format: Literal["sss-share"]
    version: Literal[1]
    curve: Literal["secp256r1"]
    x: HexInt
    y: HexInt
    threshold: int = Field(ge=1)
    field: HexInt
    key_id: Sha256Hex
