import asyncio
import secrets
import time
from collections import deque
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.accounts.models import ViewerProfile, utcnow
from app.accounts.profiles import accessible_profile
from app.accounts.security import Principal, current_principal, trusted_origin
from app.administration.routes import ensure_open
from app.catalog import repository
from app.catalog.models import Movie
from app.db import SessionLocal, get_db
from app.parties.models import PartyMember, PartyMessage, WatchParty

router = APIRouter(prefix="/parties", tags=["watch parties"])
mutation = [Depends(trusted_origin), Depends(ensure_open)]
ROOM_SIZE = 16
ROOM_LIFETIME = timedelta(hours=4)


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class JoinParty(Command):
    profile_id: str = Field(min_length=1, max_length=36)


class CreateParty(JoinParty):
    movie_id: str = Field(min_length=1, max_length=36)


class PlaybackCommand(Command):
    type: Literal["play", "pause", "seek"]
    position: float | None = Field(default=None, ge=0, le=86400, allow_inf_nan=False)


class ChatCommand(Command):
    type: Literal["chat"]
    text: str = Field(min_length=1, max_length=400)


class ModerationCommand(Command):
    type: Literal["kick", "mute", "unmute"]
    member_id: str = Field(min_length=1, max_length=36)


class ExitCommand(Command):
    type: Literal["leave", "end"]


PartyCommand = Annotated[
    PlaybackCommand | ChatCommand | ModerationCommand | ExitCommand, Field(discriminator="type")
]
parser = TypeAdapter(PartyCommand)


def aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def get_room(db: Session, code: str, *, lock: bool = False) -> WatchParty:
    room = db.get(WatchParty, code, with_for_update=lock) if len(code) == 16 else None
    if not room or room.ended_at or aware(room.expires_at) <= utcnow():
        raise HTTPException(404, "Watch party not found or expired")
    return room


def get_member(db: Session, code: str, user_id: str) -> PartyMember | None:
    return db.scalar(select(PartyMember).where(PartyMember.party_code == code, PartyMember.user_id == user_id))


def playable(db: Session, movie_id: str, profile: ViewerProfile) -> Movie:
    movie = repository.get_verified_movie(db, movie_id, profile.age_limit)
    if not movie or not movie.duration_seconds:
        raise HTTPException(404, "This title is unavailable to this profile")
    return movie


def media_time(room: WatchParty, duration: float, now: datetime) -> float:
    elapsed = max(0, (now - aware(room.changed_at)).total_seconds()) if room.playing else 0
    return min(duration, room.position + elapsed)


def room_view(db: Session, room: WatchParty, member: PartyMember, movie: Movie) -> dict:
    now = utcnow()
    duration = movie.duration_seconds
    position = media_time(room, duration, now)
    joined = db.execute(
        select(PartyMember, ViewerProfile.display_name)
        .join(ViewerProfile, ViewerProfile.id == PartyMember.profile_id)
        .where(PartyMember.party_code == room.code, PartyMember.status == "joined")
        .order_by(PartyMember.joined_at, PartyMember.id)
    )
    recent = db.scalars(select(PartyMessage).where(PartyMessage.party_code == room.code)
                        .order_by(PartyMessage.created_at.desc(), PartyMessage.id.desc()).limit(40)).all()
    return {
        "type": "state", "code": room.code, "movie_id": movie.id, "title": movie.title,
        "playback_url": movie.playback_url, "attribution": movie.attribution, "license_url": movie.license_url,
        "license_type": movie.license_type, "duration": duration,
        "revision": room.revision, "playing": room.playing and position < duration, "position": position,
        "member_id": member.id, "host": room.host_id == member.user_id, "muted": member.muted,
        "members": [{"id": m.id, "name": name, "host": m.user_id == room.host_id, "muted": m.muted}
                    for m, name in joined],
        "chat": [{"id": m.id, "name": m.author, "text": m.text} for m in reversed(recent)],
    }


@router.post("", status_code=201, dependencies=mutation)
def create_party(data: CreateParty, db: Session = Depends(get_db), actor: Principal = Depends(current_principal)):
    profile = accessible_profile(data.profile_id, actor, db)
    movie = playable(db, data.movie_id, profile)
    now = utcnow()
    count = db.scalar(select(func.count()).select_from(WatchParty).where(
        WatchParty.host_id == actor.user.id, WatchParty.expires_at > now, WatchParty.ended_at.is_(None),
    ))
    if (count or 0) >= 3:
        raise HTTPException(409, "End a current room before creating another")
    db.execute(delete(WatchParty).where(WatchParty.expires_at < now - timedelta(days=1)))
    room = WatchParty(code=secrets.token_urlsafe(12), host_id=actor.user.id,
                      movie_id=movie.id, expires_at=now + ROOM_LIFETIME)
    db.add(room)
    db.flush()
    db.add(PartyMember(party_code=room.code, user_id=actor.user.id, profile_id=profile.id))
    db.commit()
    return {"code": room.code}


@router.post("/{code}/join", dependencies=mutation)
def join_party(code: str, data: JoinParty, db: Session = Depends(get_db),
               actor: Principal = Depends(current_principal)):
    profile = accessible_profile(data.profile_id, actor, db)
    room = get_room(db, code, lock=True)
    playable(db, room.movie_id, profile)
    member = get_member(db, code, actor.user.id)
    if member and member.status == "removed":
        raise HTTPException(403, "The host removed you from this room")
    if not member or member.status != "joined":
        size = db.scalar(select(func.count()).select_from(PartyMember)
                         .where(PartyMember.party_code == code, PartyMember.status == "joined"))
        if (size or 0) >= ROOM_SIZE:
            raise HTTPException(409, "This room is full")
    if not member:
        member = PartyMember(party_code=code, user_id=actor.user.id, profile_id=profile.id)
        db.add(member)
    else:
        member.profile_id, member.status = profile.id, "joined"
    try:
        db.commit()
    except IntegrityError as error:
        raise HTTPException(409, "Membership changed. Try joining again.") from error
    return {"code": code}


def authorized(db: Session, code: str, actor: Principal, *, lock: bool = False):
    room = get_room(db, code, lock=lock)
    member = get_member(db, code, actor.user.id)
    if not member or member.status != "joined":
        raise HTTPException(403, "Join this watch party before connecting")
    profile = accessible_profile(member.profile_id, actor, db)
    movie = playable(db, room.movie_id, profile)
    return room, member, movie, profile


@router.get("/{code}", dependencies=[Depends(ensure_open)])
def room_status(code: str, response: Response, db: Session = Depends(get_db),
                actor: Principal = Depends(current_principal)):
    room, member, movie, _profile = authorized(db, code, actor)
    response.headers["Cache-Control"] = "no-store"
    return room_view(db, room, member, movie)


def apply_command(db: Session, room: WatchParty, member: PartyMember, movie: Movie,
                  profile: ViewerProfile, command: PartyCommand) -> bool:
    now = utcnow()
    host = member.user_id == room.host_id
    if isinstance(command, ChatCommand):
        if member.muted:
            raise HTTPException(403, "The host muted your chat")
        if member.last_chat_at and now - aware(member.last_chat_at) < timedelta(seconds=1):
            raise HTTPException(429, "Wait a second before sending another message")
        db.add(PartyMessage(party_code=room.code, member_id=member.id, author=profile.display_name, text=command.text))
        member.last_chat_at = now
        return True
    if command.type == "leave" and not host:
        member.status = "left"
        return False
    if not host:
        raise HTTPException(403, "Only the host can control this room")
    if isinstance(command, ModerationCommand):
        target = db.get(PartyMember, command.member_id)
        if not target or target.party_code != room.code or target.user_id == room.host_id or target.status != "joined":
            raise HTTPException(404, "Participant not found")
        if command.type == "kick":
            target.status = "removed"
        else:
            target.muted = command.type == "mute"
        return True

    values = {"revision": room.revision + 1}
    if isinstance(command, ExitCommand):
        values.update(ended_at=now, playing=False)
    else:
        current = media_time(room, movie.duration_seconds, now)
        if command.type == "seek":
            if command.position is None:
                raise HTTPException(422, "A seek position is required")
            position, playing = min(command.position, movie.duration_seconds), room.playing
        elif command.type == "play":
            position, playing = (0 if current >= movie.duration_seconds else current), True
        else:
            position, playing = current, False
        values.update(position=position, playing=playing, changed_at=now)
    changed = db.execute(update(WatchParty).where(WatchParty.code == room.code, WatchParty.revision == room.revision)
                         .values(**values)).rowcount
    if not changed:
        raise HTTPException(409, "Playback changed. Try again.")
    return not isinstance(command, ExitCommand)


def snapshot(socket: WebSocket, code: str, command: PartyCommand | None = None):
    with SessionLocal() as db:
        ensure_open(db)
        actor = current_principal(socket, db)
        room, member, movie, profile = authorized(db, code, actor, lock=command is not None)
        if command is not None:
            if not apply_command(db, room, member, movie, profile, command):
                db.commit()
                return None
            db.commit()
        return room_view(db, room, member, movie)


@router.websocket("/{code}/socket")
async def play_together(socket: WebSocket, code: str):
    try:
        trusted_origin(socket)
        state = await run_in_threadpool(snapshot, socket, code)
    except HTTPException:
        await socket.close(code=1008)
        return
    await socket.accept()
    recent: deque[float] = deque()
    try:
        await socket.send_json(state)
        while True:
            try:
                event = await asyncio.wait_for(socket.receive(), timeout=1.5)
            except TimeoutError:
                try:
                    await socket.send_json(await run_in_threadpool(snapshot, socket, code))
                except HTTPException as error:
                    await socket.close(code=4401 if error.status_code == 401 else 4403, reason=str(error.detail))
                    return
                continue
            if event["type"] == "websocket.disconnect":
                return
            message = event.get("text")
            if message is None or len(message.encode()) > 2048:
                await socket.close(code=1009)
                return
            now = time.monotonic()
            while recent and now - recent[0] >= 1:
                recent.popleft()
            if len(recent) >= 10:
                await socket.close(code=1008, reason="Too many room commands")
                return
            recent.append(now)
            try:
                command = parser.validate_json(message)
                state = await run_in_threadpool(snapshot, socket, code, command)
            except ValidationError:
                await socket.send_json({"type": "error", "message": "Invalid room command"})
                continue
            except HTTPException as error:
                await socket.send_json({"type": "error", "message": str(error.detail)})
                continue
            if state is None:
                await socket.close(code=1000)
                return
            await socket.send_json(state)
    except WebSocketDisconnect:
        return
