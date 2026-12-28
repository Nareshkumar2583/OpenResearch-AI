from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Research(Base):
    __tablename__ = "research"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    query: Mapped[str] = mapped_column(String(180))
    status: Mapped[str] = mapped_column(String(20), index=True)
    execution_mode: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
    error_message: Mapped[str | None] = mapped_column(Text)
    warning: Mapped[str | None] = mapped_column(Text)
    iterations: Mapped[int]
    result: Mapped["ResearchResult | None"] = relationship(cascade="all, delete-orphan", lazy="selectin")


class ResearchResult(Base):
    __tablename__ = "research_result"
    id: Mapped[int] = mapped_column(primary_key=True)
    research_id: Mapped[str] = mapped_column(ForeignKey("research.id", ondelete="CASCADE"), unique=True)
    research_plan: Mapped[str] = mapped_column(Text)
    research_findings: Mapped[list] = mapped_column(JSON)
    verification_results: Mapped[list] = mapped_column(JSON)
    final_report: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]
    sources: Mapped[list["ResearchSource"]] = relationship(
        cascade="all, delete-orphan", order_by="ResearchSource.id", lazy="selectin")


class ResearchSource(Base):
    __tablename__ = "research_source"
    id: Mapped[int] = mapped_column(primary_key=True)
    research_result_id: Mapped[int] = mapped_column(
        ForeignKey("research_result.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    url: Mapped[str | None] = mapped_column(Text)
    snippet: Mapped[str] = mapped_column(Text)
