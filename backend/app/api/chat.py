from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents import gemini, service
from app.database.company import session
from app.models.chat import Conversation, Run, Message
from app.models.company import Execution, now
from app.schemas.company import ExecutionView, Timestamp
from app.tools.registry import catalog
from app.services.audit import emit
from app.api.security import current
from app.models.security import Owner,Contract,Passport
from app.security.contracts import AGENT,intent,propose,expire
from sqlalchemy import text,update

router = APIRouter(prefix="/api")


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int


class Chat(View):
    title: str
    created_at: Timestamp
    updated_at: Timestamp


class Turn(View):
    role: str
    content: str
    created_at: Timestamp


class RunView(View):
    conversation_id: int
    status: str
    tool_calls: int
    error: str | None
    started_at: Timestamp
    ended_at: Timestamp | None


class History(Chat):
    messages: list[Turn]
    runs: list[RunView]


class Prompt(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    content: str = Field(min_length=1, max_length=service.MAX_INPUT)


class Profile(BaseModel):
    name: str
    identifier: str
    provider: str
    model: str
    implemented: bool
    configured: bool
    connectivity_verified: bool
    sandbox: str
    registered: int
    available: int
    restricted: int
    conversations: int
    runs: int
    successful_calls: int
    failed_calls: int
    recent: list[RunView]


def get_chat(db, cid):
    chat = db.get(Conversation, cid)
    owner=db.get(Owner,cid)
    if not chat or chat.archived or (owner and owner.session!=current.get()):
        raise HTTPException(404, "Conversation unavailable")
    return chat


@router.post("/conversations", status_code=201)
def create(db: Session = Depends(session)) -> Chat:
    chat = Conversation()
    db.add(chat)
    db.flush()
    db.add(Owner(id=chat.id,session=current.get()))
    db.commit()
    return chat


@router.get("/conversations")
def chats(db: Session = Depends(session)) -> list[Chat]:
    return db.scalars(select(Conversation).outerjoin(Owner,Owner.id==Conversation.id).where(
        ~Conversation.archived,(Owner.session==current.get())|Owner.id.is_(None)).order_by(Conversation.updated_at.desc())).all()


@router.get("/conversations/{cid}")
def history(cid: int, db: Session = Depends(session)) -> History:
    chat = Chat.model_validate(get_chat(db, cid))
    return History(**chat.model_dump(), messages=db.scalars(select(Message).where(Message.conversation_id == cid)
                   .order_by(Message.id)).all(), runs=db.scalars(select(Run).where(Run.conversation_id == cid)
                   .order_by(Run.id.desc())).all())


@router.delete("/conversations/{cid}")
def archive(cid: int, db: Session = Depends(session)) -> Chat:
    chat = get_chat(db, cid)
    if db.scalar(select(Run.id).where(Run.conversation_id == cid, Run.status.in_(["processing","waiting_for_approval"]))):
        raise HTTPException(409, "Wait for the current run to finish.")
    chat.archived = True
    db.commit()
    return chat


@router.post("/conversations/{cid}/messages", status_code=202)
def send(cid: int, prompt: Prompt, background: BackgroundTasks, db: Session = Depends(session)) -> RunView:
    db.execute(text("BEGIN IMMEDIATE"))
    chat = get_chat(db, cid)
    if not db.get(Owner,cid):
        db.add(Owner(id=cid,session=current.get()))
    if db.scalar(select(Run.id).where(Run.conversation_id==cid,Run.status.in_(["processing","waiting_for_approval"]))):
        raise HTTPException(409,"A run is already processing.")
    expire(db)
    old_proposals=select(Contract.run_id).where(Contract.conversation_id==cid,Contract.status=="PROPOSED")
    db.execute(update(Run).where(Run.id.in_(old_proposals),Run.status=="proposed").values(status="rejected",ended_at=now()))
    db.execute(update(Contract).where(Contract.conversation_id==cid,Contract.status=="PROPOSED").values(status="REJECTED"))
    run = Run(conversation_id=cid)
    db.add_all([run, Message(conversation_id=cid, role="user", content=prompt.content)])
    if chat.title == "New chat":
        chat.title = prompt.content[:60]
    chat.updated_at = now()
    try:
        db.flush()
        emit(db,"USER_REQUEST",run_id=run.id,actor="demo-user",details={"content":"omitted"})
        try:
            scope=intent(db,prompt.content)
            if scope:
                db.add(propose(db,run,current.get(),prompt.content,scope))
                run.status="proposed"
                emit(db,"TASK_PROPOSED",run_id=run.id,actor="system",details={"tools":scope.tools})
        except ValueError as exc:
            run.status="clarification"
            run.error=str(exc)
            run.ended_at=now()
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A run is already processing.")
    if run.status=="processing":
        background.add_task(service.process, run.id)
    return run


@router.get("/agent/runs/{rid}")
def get_run(rid: int, db: Session = Depends(session)) -> RunView:
    run = db.get(Run, rid)
    if not run:
        raise HTTPException(404, "Run unavailable")
    get_chat(db, run.conversation_id)
    return run


@router.get("/agent/runs/{rid}/events")
def events(rid: int, db: Session = Depends(session)) -> list[ExecutionView]:
    get_run(rid, db)
    return db.scalars(select(Execution).where(Execution.source == f"agent:{rid}").order_by(Execution.id)).all()


@router.get("/agent/status")
def profile(db: Session = Depends(session)) -> Profile:
    def count(model, *criteria):
        return db.scalar(select(func.count()).select_from(model).where(*criteria))
    tools = catalog()
    passport=db.get(Passport,AGENT)
    available = len(passport.permissions["tools"]) if passport.status=="ACTIVE" else 0
    scope = Execution.source.like("agent:%")
    return Profile(name="NexaCore AI Assistant", identifier="nexacore-assistant", provider="Google Gemini",
                   model=gemini.MODEL, implemented=True, configured=gemini.configured(),
                   connectivity_verified=gemini.verified, sandbox="restricted", registered=len(tools),
                   available=available, restricted=len(tools)-available, conversations=count(Conversation, ~Conversation.archived),
                   runs=count(Run), successful_calls=count(Execution, scope, Execution.status=="SUCCEEDED"),
                   failed_calls=count(Execution, scope, Execution.status=="FAILED"),
                   recent=db.scalars(select(Run).join(Conversation).join(Owner,Owner.id==Conversation.id)
                       .where(~Conversation.archived,Owner.session==current.get()).order_by(Run.id.desc()).limit(5)).all())
