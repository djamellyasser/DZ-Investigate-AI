"""Private regulatory chats with immutable research scope and cancellable SSE."""
import json
from datetime import date
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.portal.auth import Principal, current_user, origin
from app.portal.storage import database, one, payload, query
from app.rag.config import settings
from app.rag.generation import extract_relevant, greeting, stream_research
from app.rag.service import ResearchContext, search, verify
from app.repositories.toolkit import ToolkitRepository, connect
from app.services.llm.base import LLMError

router = APIRouter(prefix="/regulatory-chats")
User = Annotated[Principal, Depends(current_user)]


class ChatCreate(BaseModel):
    mode: Literal["historical", "contemporary"] = "historical"
    as_of: date | None = None
    language: Literal["auto", "ar", "fr", "en"] = "auto"


class Rename(BaseModel):
    title: str = Field(max_length=100, pattern=r"\S")


class Ask(BaseModel):
    question: str | None = Field(default=None, max_length=1200, pattern=r"\S")
    regenerate: bool = False


def chat_row(conn, identifier, user, lock=False):
    row = one(conn, "SELECT * FROM portal.regulatory_chats WHERE id=:id AND owner=:owner"
              + (" FOR UPDATE" if lock else ""), id=identifier, owner=user.username)
    if not row:
        raise HTTPException(404, "Regulatory conversation unavailable.")
    return row


@router.get("")
def chats(request: Request, user: User):
    with database(request) as conn:
        return query(conn, "SELECT * FROM portal.regulatory_chats WHERE owner=:owner ORDER BY updated_at DESC LIMIT 100",
                     owner=user.username)


@router.post("")
def create(request: Request, user: User, body: ChatCreate):
    origin(request)
    if body.as_of and body.as_of > date.today() or body.mode == "historical" and not body.as_of:
        raise HTTPException(422, "Choose a historical cutoff on or before today.")
    day = date.today() if body.mode == "contemporary" else body.as_of
    with database(request) as conn:
        return one(conn, """INSERT INTO portal.regulatory_chats(id,owner,title,mode,as_of,language)
                   VALUES (:id,:owner,'New chat',:mode,:day,:lang) RETURNING *""",
                   id=uuid4(), owner=user.username, mode=body.mode, day=day, lang=body.language)


@router.get("/{identifier}")
def detail(request: Request, identifier: UUID, user: User):
    with database(request) as conn:
        chat = chat_row(conn, identifier, user)
        turns = query(conn, "SELECT * FROM portal.regulatory_turns WHERE chat_id=:id ORDER BY created_at,id", id=identifier)
    return chat | {"turns": turns}


@router.post("/{identifier}/rename")
def rename(request: Request, identifier: UUID, user: User, body: Rename):
    origin(request)
    with database(request) as conn:
        chat_row(conn, identifier, user, lock=True)
        return one(conn, "UPDATE portal.regulatory_chats SET title=:title,updated_at=now() WHERE id=:id RETURNING *",
                   id=identifier, title=body.title.strip())


@router.post("/{identifier}/delete")
def delete(request: Request, identifier: UUID, user: User):
    origin(request)
    with database(request) as conn:
        chat_row(conn, identifier, user, lock=True)
        conn.execute(text("DELETE FROM portal.regulatory_chats WHERE id=:id"), {"id": identifier})
    return {"deleted": True}


@router.post("/{identifier}/stop")
def stop(request: Request, identifier: UUID, user: User):
    origin(request)
    with database(request) as conn:
        chat_row(conn, identifier, user, lock=True)
        conn.execute(text("UPDATE portal.regulatory_turns SET status='stopped' WHERE chat_id=:id AND status='generating'"),
                     {"id": identifier})
    return {"stopped": True}


@router.post("/{identifier}/answer")
def answer(request: Request, identifier: UUID, user: User, body: Ask,
           background: BackgroundTasks, poll: bool = False):
    origin(request)
    generation = uuid4()
    with database(request) as conn:
        chat = chat_row(conn, identifier, user, lock=True)
        conn.execute(text("""UPDATE portal.regulatory_turns SET status='failed',error='The request expired.'
                         WHERE chat_id=:id AND status='generating' AND started_at < now()-interval '90 seconds'"""),
                     {"id": identifier})
        turns = query(conn, "SELECT * FROM portal.regulatory_turns WHERE chat_id=:id ORDER BY created_at DESC,id DESC LIMIT 100",
                      id=identifier)
        if turns and turns[0]["status"] == "generating":
            raise HTTPException(409, "Stop the current response before starting another.")
        if body.regenerate and turns:
            turn, *turns = turns
            conn.execute(text("""UPDATE portal.regulatory_turns SET generation=:gen,status='generating',answer='[]',
                              sources='[]',limitations='[]',error=NULL,started_at=now() WHERE id=:id"""),
                         {"gen": generation, "id": turn["id"]})
        elif body.question and not body.regenerate:
            if len(turns) >= 100:
                raise HTTPException(409, "Start a new conversation to continue.")
            turn = one(conn, """INSERT INTO portal.regulatory_turns(id,chat_id,generation,question,status)
                       VALUES (:id,:chat,:gen,:question,'generating') RETURNING *""",
                       id=uuid4(), chat=identifier, gen=generation, question=body.question.strip())
        else:
            raise HTTPException(422, "Enter a question before starting the response.")
        conn.execute(text("""UPDATE portal.regulatory_chats SET updated_at=now(),
            title=CASE WHEN title='New chat' THEN :title ELSE title END WHERE id=:id"""),
            {"id": identifier, "title": turn["question"][:75]})

    def update(**fields):
        # Names are internal constants supplied by the generator below.
        assignments = ",".join(f"{key}=:{key}" for key in fields)
        values = {key: payload(val) if isinstance(val, list) else val for key, val in fields.items()}
        with database(request) as conn:
            return conn.execute(text(f"""UPDATE portal.regulatory_turns SET {assignments}
                WHERE id=:id AND generation=:gen AND status='generating' RETURNING id"""),
                values | {"id": turn["id"], "gen": generation}).scalar() is not None

    def event(kind, value):
        return f"event: {kind}\ndata: {json.dumps(jsonable_encoder(value), ensure_ascii=False)}\n\n"

    def events():
        blocks = []
        yield event("turn", {"id": turn["id"], "question": turn["question"]})
        try:
            day = chat["as_of"]
            research = ResearchContext(day, user.username) if chat["mode"] == "contemporary" else None
            history = [{"question": previous["question"][:280],
                        "answer": [item["text"][:220] for item in previous["answer"][:2]]}
                       for previous in reversed(turns[:4]) if previous["status"] == "completed"]
            question = turn["question"]
            if greeting(question):
                block = {"text": "Hello! I can help research Algerian banking regulations in the indexed official sources. Ask a question about a provision, obligation, or article.", "citations": [], "kind": "greeting"}
                if update(answer=[block], status="completed", limitations=[]):
                    yield event("block", block)
                    yield event("done", {"limitations": []})
                return
            retrieval_query = question
            # Preserve explicit article references; add the latest user query only when a follow-up is elliptical.
            registry = request.app.state.registry
            with connect(registry.reader) as conn:
                repo = ToolkitRepository(conn)
                args = {"language": None, "top_k": 8, "model": registry.regulatory_model, "research": research}
                matches, notes = search(repo, retrieval_query, day, settings(), **args)
                if history and (len(question.split()) < 7 or question.endswith(("?", "؟")) and len(question.split()) < 10):
                    prior_question = history[-1]["question"]
                    expanded = question + " " + prior_question
                    extra, _ = search(repo, expanded, day, settings(), **args)
                    matches = list({item["chunk_id"]: item for item in [*matches, *extra]}.values())[:8]
                sources = []
                for item in matches:
                    state, citation = verify(repo, item["chunk_id"], day, expected={"text": item["text"]}, research=research)
                    if state == "verified":
                        sources.append({**citation, **{k: item[k] for k in (
                            "text", "document_title", "retrieval_method", "applicability_scope", "mode")}})
            if not update(sources=sources, limitations=notes):
                return
            yield event("sources", {"sources": sources, "limitations": notes})
            llm = request.app.state.llm
            provider_error = None
            error_code = None
            if sources and llm.configured:
                try:
                    for generated in stream_research(llm, question, history, sources, chat["language"], chat["mode"]):
                        if generated["type"] == "status":
                            error_code = generated["error"]
                            if generated["partial"]:
                                notes.append("Uncited or unsupported generated text was omitted; only cited passages are shown.")
                            if error_code and blocks:
                                notes.append(f"Generation stopped ({error_code}); the cited partial answer is preserved.")
                            continue
                        block = generated["block"]
                        if block.get("partial") and "Uncited or unsupported generated text was omitted; only cited passages are shown." not in notes:
                            notes.append("Uncited or unsupported generated text was omitted; only cited passages are shown.")
                        blocks.append(block)
                        if not update(answer=blocks):
                            return
                        yield event("block", block)
                except LLMError as exc:
                    error_code = exc.code
                    notes.append(str(exc))
            elif sources:
                error_code = "not_configured"
            if not blocks:
                excerpts = extract_relevant(question, sources, chat["language"])
                if excerpts:
                    notes.append("Generated answer unavailable; showing exact retrieved passages instead.")
                for block in excerpts:
                    blocks.append(block)
                    if not update(answer=blocks):
                        return
                    yield event("block", block)
            if not blocks:
                if not sources:
                    error_code = "no_relevant_documents"
                    notes.append("No relevant regulatory passages were found for this query at the selected research date.")
                elif error_code:
                    notes.append(f"Answer generation failed ({error_code}); relevant verified sources are available below.")
                else:
                    error_code = "insufficient_evidence"
                    notes.append("Relevant passages were found, but none could be safely summarized; inspect the sources below.")
            if update(status="completed", limitations=notes, error=error_code):
                yield event("done", {"limitations": notes})
        except Exception as exc:
            message = str(exc) if isinstance(exc, LLMError) else "The regulatory response could not be completed."
            if update(status="failed", error=message):
                yield event("failure", {"message": message})
        finally:
            update(status="stopped")

    if poll:
        def generate_in_background():
            for _ in events():
                pass
        background.add_task(generate_in_background)
        return {"turn_id": str(turn["id"])}

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-store", "X-Accel-Buffering": "no"})
