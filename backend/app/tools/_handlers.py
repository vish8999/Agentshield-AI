from sqlalchemy import select
from app.models.company import Document, Email, Employee, Report


class Unavailable(Exception):
    pass


def rows(db, model, *conditions):
    return db.scalars(select(model).where(*conditions).order_by(model.id)).all()


def require(db, model, identifier):
    row = db.get(model, identifier)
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
                    created_by="sandbox")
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
