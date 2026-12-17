import hashlib
from pathlib import Path

import anyio
from fastapi import HTTPException, Request
from starlette.requests import ClientDisconnect

MAX_UPLOAD_BYTES = 256 * 1024 * 1024


async def receive_mp4(request: Request, destination: Path) -> str:
    if request.headers.get("content-type", "").split(";", 1)[0] != "video/mp4":
        raise HTTPException(415, "Upload an MP4 video")
    content_length = request.headers.get("content-length", "")
    if not content_length.isascii() or not content_length.isdecimal() or len(content_length) > 10:
        raise HTTPException(411, "Upload length is required")
    declared_size = int(content_length)
    if not 16 <= declared_size <= MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Upload must be between 16 bytes and 256 MiB")
    digest = hashlib.sha256()
    size = 0
    header = b""
    try:
        with anyio.fail_after(180):
            async with await anyio.open_file(destination, "xb") as uploaded:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > declared_size:
                        raise HTTPException(413, "Upload exceeded its declared length")
                    if len(header) < 12:
                        header += chunk[:12 - len(header)]
                        if len(header) == 12 and header[4:8] != b"ftyp":
                            raise HTTPException(415, "Upload does not have an MP4 header")
                    digest.update(chunk)
                    await uploaded.write(chunk)
    except TimeoutError as error:
        raise HTTPException(408, "Video upload timed out") from error
    except ClientDisconnect as error:
        raise HTTPException(400, "Video upload was interrupted") from error
    if size != declared_size:
        raise HTTPException(400, "Upload did not match its declared length")
    return digest.hexdigest()
