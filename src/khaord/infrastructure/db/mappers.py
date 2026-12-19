from khaord.domain.architecture import ArchitectureDocument
from khaord.domain.qa_review import QaReview
from khaord.domain.clarification import Clarification
from khaord.domain.code_build import CodeBuild, CodeBuildStatus
from khaord.domain.project import Project, ProjectStatus
from khaord.domain.requirement_set import RequirementSet, RequirementSetStatus
from khaord.domain.research_report import ResearchReport
from khaord.domain.run import Run, RunStatus
from khaord.domain.user import User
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


def to_user(row: UserModel) -> User:
    return User(
        id=row.id,
        email=row.email,
        password_hash=row.password_hash,
        full_name=row.full_name,
        is_active=row.is_active,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_user_model(user: User) -> UserModel:
    return UserModel(
        id=user.id,
        email=user.email,
        password_hash=user.password_hash,
        full_name=user.full_name,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def to_project(row: ProjectModel) -> Project:
    return Project(
        id=row.id,
        user_id=row.user_id,
        name=row.name,
        idea_description=row.idea_description,
        status=ProjectStatus(row.status),
        settings=dict(row.settings or {}),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_project_model(project: Project) -> ProjectModel:
    return ProjectModel(
        id=project.id,
        user_id=project.user_id,
        name=project.name,
        idea_description=project.idea_description,
        status=project.status.value,
        settings=dict(project.settings),
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def to_requirement_set(row: RequirementSetModel) -> RequirementSet:
    return RequirementSet(
        id=row.id,
        project_id=row.project_id,
        version=row.version,
        items=list(row.items or []),
        status=RequirementSetStatus(row.status),
        approved_by_user_id=row.approved_by_user_id,
        approved_at=row.approved_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_requirement_set_model(requirement_set: RequirementSet) -> RequirementSetModel:
    return RequirementSetModel(
        id=requirement_set.id,
        project_id=requirement_set.project_id,
        version=requirement_set.version,
        items=list(requirement_set.items),
        status=requirement_set.status.value,
        approved_by_user_id=requirement_set.approved_by_user_id,
        approved_at=requirement_set.approved_at,
        created_at=requirement_set.created_at,
        updated_at=requirement_set.updated_at,
    )


def to_run(row: RunModel) -> Run:
    return Run(
        id=row.id,
        project_id=row.project_id,
        requirement_set_id=row.requirement_set_id,
        thread_id=row.thread_id,
        status=RunStatus(row.status),
        current_step=row.current_step,
        error_message=row.error_message,
        started_at=row.started_at,
        finished_at=row.finished_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def to_run_model(run: Run) -> RunModel:
    return RunModel(
        id=run.id,
        project_id=run.project_id,
        requirement_set_id=run.requirement_set_id,
        thread_id=run.thread_id,
        status=run.status.value,
        current_step=run.current_step,
        error_message=run.error_message,
        started_at=run.started_at,
        finished_at=run.finished_at,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


def to_clarification(row: ClarificationModel) -> Clarification:
    return Clarification(
        id=row.id,
        run_id=row.run_id,
        round=row.round,
        questions=list(row.questions or []),
        answers=list(row.answers) if row.answers is not None else None,
        created_at=row.created_at,
        answered_at=row.answered_at,
    )


def to_clarification_model(clarification: Clarification) -> ClarificationModel:
    return ClarificationModel(
        id=clarification.id,
        run_id=clarification.run_id,
        round=clarification.round,
        questions=list(clarification.questions),
        answers=list(clarification.answers) if clarification.answers is not None else None,
        created_at=clarification.created_at,
        answered_at=clarification.answered_at,
    )


def to_research_report(row: ResearchReportModel) -> ResearchReport:
    return ResearchReport(
        id=row.id,
        project_id=row.project_id,
        requirement_set_id=row.requirement_set_id,
        version=row.version,
        content=dict(row.content or {}),
        sources=list(row.sources or []),
        searched_web=row.searched_web,
        created_at=row.created_at,
        approved_at=row.approved_at,
    )


def to_research_report_model(report: ResearchReport) -> ResearchReportModel:
    return ResearchReportModel(
        id=report.id,
        project_id=report.project_id,
        requirement_set_id=report.requirement_set_id,
        version=report.version,
        content=dict(report.content),
        sources=list(report.sources),
        searched_web=report.searched_web,
        created_at=report.created_at,
        approved_at=report.approved_at,
    )


def to_architecture_document(row: ArchitectureDocumentModel) -> ArchitectureDocument:
    return ArchitectureDocument(
        id=row.id,
        project_id=row.project_id,
        research_report_id=row.research_report_id,
        version=row.version,
        content=dict(row.content or {}),
        created_at=row.created_at,
        approved_at=row.approved_at,
    )


def to_architecture_document_model(document: ArchitectureDocument) -> ArchitectureDocumentModel:
    return ArchitectureDocumentModel(
        id=document.id,
        project_id=document.project_id,
        research_report_id=document.research_report_id,
        version=document.version,
        content=dict(document.content),
        created_at=document.created_at,
        approved_at=document.approved_at,
    )


def to_code_build(row: CodeBuildModel) -> CodeBuild:
    return CodeBuild(
        id=row.id,
        project_id=row.project_id,
        architecture_document_id=row.architecture_document_id,
        version=row.version,
        status=CodeBuildStatus(row.status),
        plan=dict(row.plan or {}),
        files=list(row.files or []),
        error_message=row.error_message,
        created_at=row.created_at,
        updated_at=row.updated_at,
        finished_at=row.finished_at,
        approved_at=row.approved_at,
    )


def to_code_build_model(build: CodeBuild) -> CodeBuildModel:
    return CodeBuildModel(
        id=build.id,
        project_id=build.project_id,
        architecture_document_id=build.architecture_document_id,
        version=build.version,
        status=build.status.value,
        plan=dict(build.plan),
        files=list(build.files),
        error_message=build.error_message,
        created_at=build.created_at,
        updated_at=build.updated_at,
        finished_at=build.finished_at,
        approved_at=build.approved_at,
    )


def to_qa_review(row: QaReviewModel) -> QaReview:
    return QaReview(
        id=row.id,
        project_id=row.project_id,
        code_build_id=row.code_build_id,
        version=row.version,
        content=dict(row.content or {}),
        created_at=row.created_at,
    )


def to_qa_review_model(review: QaReview) -> QaReviewModel:
    return QaReviewModel(
        id=review.id,
        project_id=review.project_id,
        code_build_id=review.code_build_id,
        version=review.version,
        content=dict(review.content),
        created_at=review.created_at,
    )
