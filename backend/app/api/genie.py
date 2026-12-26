"""FastAPI endpoints for Genie AI conversations and SSE streaming."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.food import GenieConversation, GenieMessage, User
from app.services.genie_orchestrator import stream_genie_turn
from app.services.mcp_bridge import MCPToolBridge

router = APIRouter(prefix="/genie", tags=["genie"])


class GenieMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    tool_events: list[dict[str, Any]]
    created_at: datetime


class GenieConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    memory_state: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class GenieConversationDetail(GenieConversationSummary):
    messages: list[GenieMessageOut]


class GenieChatRequest(BaseModel):
    conversation_id: int | None = None
    message: str = Field(..., min_length=1, max_length=2000)


class GenieChatResponse(BaseModel):
    conversation_id: int
    message_id: int | None
    reply: str
    tool_events: list[dict[str, Any]]
    memory_state: dict[str, Any]


def _extract_raw_bearer(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def _get_or_create_conversation(
    db: Session,
    user: User,
    conversation_id: int | None,
) -> GenieConversation:
    if conversation_id is not None:
        conv = (
            db.query(GenieConversation)
            .filter(
                GenieConversation.id == conversation_id,
                GenieConversation.user_id == user.id,
            )
            .first()
        )
        if conv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found",
            )
        return conv

    conv = GenieConversation(user_id=user.id, title="New Genie Chat", memory_state={})
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


@router.get("/conversations", response_model=list[GenieConversationSummary])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GenieConversationSummary]:
    """List conversations belonging to the authenticated user."""
    rows = (
        db.query(GenieConversation)
        .filter(GenieConversation.user_id == current_user.id)
        .order_by(GenieConversation.updated_at.desc(), GenieConversation.id.desc())
        .all()
    )
    return [GenieConversationSummary.model_validate(r) for r in rows]


@router.post("/conversations", response_model=GenieConversationSummary, status_code=status.HTTP_201_CREATED)
def create_conversation(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GenieConversationSummary:
    """Create a fresh Genie conversation for the authenticated user."""
    conv = GenieConversation(user_id=current_user.id, title="New Genie Chat", memory_state={})
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return GenieConversationSummary.model_validate(conv)


@router.get("/conversations/{conversation_id}", response_model=GenieConversationDetail)
def get_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GenieConversationDetail:
    """Fetch a conversation and its messages (isolated to current_user)."""
    conv = (
        db.query(GenieConversation)
        .filter(
            GenieConversation.id == conversation_id,
            GenieConversation.user_id == current_user.id,
        )
        .first()
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    return GenieConversationDetail.model_validate(conv)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a conversation belonging to the authenticated user."""
    conv = (
        db.query(GenieConversation)
        .filter(
            GenieConversation.id == conversation_id,
            GenieConversation.user_id == current_user.id,
        )
        .first()
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    db.delete(conv)
    db.commit()


@router.post("/chat/stream")
async def chat_stream(
    payload: GenieChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Stream Genie AI responses and MCP tool events over Server-Sent Events."""
    conv = _get_or_create_conversation(db, current_user, payload.conversation_id)
    bridge = MCPToolBridge(bearer_token=_extract_raw_bearer(request))

    async def event_generator():
        async for event in stream_genie_turn(
            db=db,
            user=current_user,
            conversation=conv,
            user_message=payload.message,
            mcp_bridge=bridge,
        ):
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@router.post("/chat", response_model=GenieChatResponse)
async def chat_sync(
    payload: GenieChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GenieChatResponse:
    """Non-streaming chat endpoint returning the complete Genie turn."""
    conv = _get_or_create_conversation(db, current_user, payload.conversation_id)
    bridge = MCPToolBridge(bearer_token=_extract_raw_bearer(request))

    tokens: list[str] = []
    tool_events: list[dict[str, Any]] = []
    done_event: dict[str, Any] = {}

    async for event in stream_genie_turn(
        db=db,
        user=current_user,
        conversation=conv,
        user_message=payload.message,
        mcp_bridge=bridge,
    ):
        etype = event.get("type")
        if etype == "token":
            tokens.append(event.get("text", ""))
        elif etype == "tool_result":
            tool_events.append(event)
        elif etype == "done":
            done_event = event
        elif etype == "error":
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=event.get("message", "Genie error"),
            )

    return GenieChatResponse(
        conversation_id=done_event.get("conversation_id", conv.id),
        message_id=done_event.get("message_id"),
        reply="".join(tokens).strip(),
        tool_events=tool_events,
        memory_state=done_event.get("memory_state", conv.memory_state or {}),
    )
