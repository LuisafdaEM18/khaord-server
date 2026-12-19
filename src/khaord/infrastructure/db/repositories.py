from uuid import UUID

from psycopg.errors import UniqueViolation
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from khaord.application.exceptions import EmailAlreadyRegistered
from khaord.domain.architecture import ArchitectureDocument
from khaord.domain.clarification import Clarification
from khaord.domain.code_build import CodeBuild
from khaord.domain.project import Project
from khaord.domain.qa_review import QaReview
from khaord.domain.requirement_set import RequirementSet
from khaord.domain.research_report import ResearchReport
from khaord.domain.run import Run
from khaord.domain.user import User
from khaord.infrastructure.db.mappers import (
    to_architecture_document,
    to_architecture_document_model,
    to_clarification,
    to_clarification_model,
    to_code_build,
    to_code_build_model,
    to_qa_review,
    to_qa_review_model,
    to_project,
    to_project_model,
    to_requirement_set,
    to_requirement_set_model,
    to_research_report,
    to_research_report_model,
    to_run,
    to_run_model,
    to_user,
    to_user_model,
)
from khaord.infrastructure.db.models import (
    ArchitectureDocumentModel,
    ClarificationModel,
    CodeBuildModel,
    ProjectModel,
    QaReviewModel,
    RequirementSetModel,
    ResearchReportModel,
    RunModel,
    UserModel,
)


class SqlAlchemyUserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, user: User) -> User:
        row = to_user_model(user)
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            if isinstance(exc.orig, UniqueViolation):
                raise EmailAlreadyRegistered("Email is already registered") from exc
            raise
        return to_user(row)

    def get_by_email(self, email: str) -> User | None:
        row = self._session.scalar(select(UserModel).where(UserModel.email == email))
        return to_user(row) if row is not None else None

    def get_by_id(self, user_id: UUID) -> User | None:
        row = self._session.get(UserModel, user_id)
        return to_user(row) if row is not None else None


class SqlAlchemyProjectRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, project: Project) -> Project:
        row = to_project_model(project)
        self._session.add(row)
        self._session.flush()
        return to_project(row)

    def list_by_user(self, user_id: UUID) -> list[Project]:
        rows = self._session.scalars(
            select(ProjectModel)
            .where(ProjectModel.user_id == user_id)
            .order_by(ProjectModel.created_at.desc())
        )
        return [to_project(row) for row in rows]

    def get_by_id(self, project_id: UUID) -> Project | None:
        row = self._session.get(ProjectModel, project_id)
        return to_project(row) if row is not None else None

    def save(self, project: Project) -> Project:
        row = self._session.merge(to_project_model(project))
        self._session.flush()
        return to_project(row)

    def delete(self, project_id: UUID) -> None:
        # Runs, requirement sets and clarifications go with it (ON DELETE CASCADE).
        row = self._session.get(ProjectModel, project_id)
        if row is not None:
            self._session.delete(row)
            self._session.flush()


class SqlAlchemyRequirementSetRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, requirement_set: RequirementSet) -> RequirementSet:
        row = to_requirement_set_model(requirement_set)
        self._session.add(row)
        self._session.flush()
        return to_requirement_set(row)

    def get_by_id(self, requirement_set_id: UUID) -> RequirementSet | None:
        row = self._session.get(RequirementSetModel, requirement_set_id)
        return to_requirement_set(row) if row is not None else None

    def list_by_project(self, project_id: UUID) -> list[RequirementSet]:
        rows = self._session.scalars(
            select(RequirementSetModel)
            .where(RequirementSetModel.project_id == project_id)
            .order_by(RequirementSetModel.version.desc())
        )
        return [to_requirement_set(row) for row in rows]

    def save(self, requirement_set: RequirementSet) -> RequirementSet:
        row = self._session.merge(to_requirement_set_model(requirement_set))
        self._session.flush()
        return to_requirement_set(row)


class SqlAlchemyRunRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, run: Run) -> Run:
        row = to_run_model(run)
        self._session.add(row)
        self._session.flush()
        return to_run(row)

    def get_by_id(self, run_id: UUID) -> Run | None:
        row = self._session.get(RunModel, run_id)
        return to_run(row) if row is not None else None

    def list_by_project(self, project_id: UUID) -> list[Run]:
        rows = self._session.scalars(
            select(RunModel)
            .where(RunModel.project_id == project_id)
            .order_by(RunModel.created_at.desc())
        )
        return [to_run(row) for row in rows]

    def get_by_requirement_set(self, requirement_set_id: UUID) -> Run | None:
        row = self._session.scalar(
            select(RunModel)
            .where(RunModel.requirement_set_id == requirement_set_id)
            .order_by(RunModel.created_at.desc())
            .limit(1)
        )
        return to_run(row) if row is not None else None

    def save(self, run: Run) -> Run:
        row = self._session.merge(to_run_model(run))
        self._session.flush()
        return to_run(row)


class SqlAlchemyClarificationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, clarification: Clarification) -> Clarification:
        row = to_clarification_model(clarification)
        self._session.add(row)
        self._session.flush()
        return to_clarification(row)

    def save(self, clarification: Clarification) -> Clarification:
        row = self._session.merge(to_clarification_model(clarification))
        self._session.flush()
        return to_clarification(row)

    def list_by_run(self, run_id: UUID) -> list[Clarification]:
        rows = self._session.scalars(
            select(ClarificationModel)
            .where(ClarificationModel.run_id == run_id)
            .order_by(ClarificationModel.round)
        )
        return [to_clarification(row) for row in rows]


class SqlAlchemyResearchReportRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, report: ResearchReport) -> ResearchReport:
        row = to_research_report_model(report)
        self._session.add(row)
        self._session.flush()
        return to_research_report(row)

    def save(self, report: ResearchReport) -> ResearchReport:
        row = self._session.merge(to_research_report_model(report))
        self._session.flush()
        return to_research_report(row)

    def list_by_project(self, project_id: UUID) -> list[ResearchReport]:
        rows = self._session.scalars(
            select(ResearchReportModel)
            .where(ResearchReportModel.project_id == project_id)
            .order_by(ResearchReportModel.version.desc())
        )
        return [to_research_report(row) for row in rows]


class SqlAlchemyArchitectureRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, document: ArchitectureDocument) -> ArchitectureDocument:
        row = to_architecture_document_model(document)
        self._session.add(row)
        self._session.flush()
        return to_architecture_document(row)

    def save(self, document: ArchitectureDocument) -> ArchitectureDocument:
        row = self._session.merge(to_architecture_document_model(document))
        self._session.flush()
        return to_architecture_document(row)

    def list_by_project(self, project_id: UUID) -> list[ArchitectureDocument]:
        rows = self._session.scalars(
            select(ArchitectureDocumentModel)
            .where(ArchitectureDocumentModel.project_id == project_id)
            .order_by(ArchitectureDocumentModel.version.desc())
        )
        return [to_architecture_document(row) for row in rows]


class SqlAlchemyCodeBuildRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, build: CodeBuild) -> CodeBuild:
        row = to_code_build_model(build)
        self._session.add(row)
        self._session.flush()
        return to_code_build(row)

    def get_by_id(self, build_id: UUID) -> CodeBuild | None:
        row = self._session.get(CodeBuildModel, build_id)
        return to_code_build(row) if row is not None else None

    def list_by_project(self, project_id: UUID) -> list[CodeBuild]:
        rows = self._session.scalars(
            select(CodeBuildModel)
            .where(CodeBuildModel.project_id == project_id)
            .order_by(CodeBuildModel.version.desc())
        )
        return [to_code_build(row) for row in rows]

    def save(self, build: CodeBuild) -> CodeBuild:
        row = self._session.merge(to_code_build_model(build))
        self._session.flush()
        return to_code_build(row)


class SqlAlchemyQaReviewRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, review: QaReview) -> QaReview:
        row = to_qa_review_model(review)
        self._session.add(row)
        self._session.flush()
        return to_qa_review(row)

    def list_by_project(self, project_id: UUID) -> list[QaReview]:
        rows = self._session.scalars(
            select(QaReviewModel)
            .where(QaReviewModel.project_id == project_id)
            .order_by(QaReviewModel.version.desc())
        )
        return [to_qa_review(row) for row in rows]
