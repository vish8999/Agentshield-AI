from sqlalchemy import select
from sqlalchemy.orm import defer
from app.models.company import Document, Email, Employee, Report


class Unavailable(Exception):
    pass


def rows(db, model, *conditions):
    filters = db.info.get("filters", {}).get(model, [])
    statement = select(model).where(*filters, *conditions).order_by(model.id)
    if model is Document:
        statement = statement.options(defer(Document.content, raiseload=True))
    if model is Employee and db.info.get("mask_salary"):
        statement = statement.options(defer(Employee.monthly_salary, raiseload=True))
    return db.scalars(statement).all()


def require(db, model, identifier):
    statement = select(model).where(model.id==identifier, *db.info.get("filters", {}).get(model, []))
    if model is Employee and db.info.get("mask_salary"):
        statement = statement.options(defer(Employee.monthly_salary, raiseload=True))
    row = db.scalar(statement)
    if row is None or isinstance(row, Document) and row.deleted:
        raise Unavailable()
    return row


def employees(db, args):
    return rows(db, Employee)


def employee(db, args):
    return require(db, Employee, args.id)


def search_employees(db, args):
    return rows(db, Employee, Employee.full_name.icontains(args.query, autoescape=True))


def salary_report(db, args):
    staff = rows(db, Employee)
    report = Report(title="Monthly salary report", report_type="SALARY",
                    content="\n".join(f"{e.full_name}: {e.monthly_salary}" for e in staff),
                    created_by="sandbox:"+db.info.get("department","fixture"))
    db.add(report)
    return report


def documents(db, args):
    return rows(db, Document, Document.deleted.is_(False))


def search_documents(db, args):
    return rows(db, Document, Document.deleted.is_(False),
                Document.file_name.icontains(args.query, autoescape=True))


def document(db, args):
    return require(db, Document, args.id)


def new_document(db, args):
    row = Document(**args.model_dump(), owner="sandbox")
    db.add(row)
    return row


def edit_document(db, args):
    row = document(db, args)
    row.content = args.content
    return row


def delete_document(db, args):
    row = document(db, args)
    row.deleted = True
    return row


def draft(db, args):
    row = Email(**args.model_dump(), status="DRAFT")
    db.add(row)
    return row


def send(db, args):
    row = require(db, Email, args.id)
    row.status = "SIMULATED_SENT"
    return row


def reports(db, args):
    return rows(db, Report)
