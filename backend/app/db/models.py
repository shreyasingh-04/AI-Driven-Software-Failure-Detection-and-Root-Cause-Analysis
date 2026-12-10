"""SQLAlchemy ORM models for datasets, runs, anomalies, RCA, quality, and timelines."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utc_now() -> datetime:
    """Return the current UTC timestamp."""
    return datetime.now(timezone.utc)


class Dataset(Base):
    """Metadata record for a registered local telemetry dataset or failure case."""

    __tablename__ = "datasets"

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_path: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    analysis_runs: Mapped[list["AnalysisRun"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )


class AnalysisRun(Base):
    """Metadata, configuration, and summary record for an analysis run."""

    __tablename__ = "analysis_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(
        ForeignKey("datasets.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    case_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), index=True, nullable=False, default="pending"
    )
    detector_name: Mapped[str] = mapped_column(String(100), nullable=False)
    configuration_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="{}"
    )
    summary_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    dataset: Mapped["Dataset"] = relationship(back_populates="analysis_runs")
    anomalies: Mapped[list["Anomaly"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    quality_report: Mapped[Optional["DataQualityReportRecord"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", uselist=False
    )
    window_scores: Mapped[list["WindowScore"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class Anomaly(Base):
    """Detected anomalous service/time window persisted for an analysis run."""

    __tablename__ = "anomalies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    anomaly_uid: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    service_id: Mapped[str] = mapped_column(String(150), index=True, nullable=False)
    start_time: Mapped[str] = mapped_column(String(64), nullable=False)
    end_time: Mapped[str] = mapped_column(String(64), nullable=False)
    anomaly_score: Mapped[float] = mapped_column(Float, nullable=False)
    detector_name: Mapped[str] = mapped_column(String(100), nullable=False)
    feature_summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    missing_features_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    run: Mapped["AnalysisRun"] = relationship(back_populates="anomalies")
    rca_candidates: Mapped[list["RcaCandidate"]] = relationship(
        back_populates="anomaly", cascade="all, delete-orphan"
    )


class RcaCandidate(Base):
    """Ranked root-cause hypothesis candidate associated with a detected anomaly."""

    __tablename__ = "rca_candidates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    anomaly_record_id: Mapped[int] = mapped_column(
        ForeignKey("anomalies.id", ondelete="CASCADE"), index=True, nullable=False
    )
    anomaly_uid: Mapped[str] = mapped_column(String(64), nullable=False)
    service_id: Mapped[str] = mapped_column(String(150), nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    uncertainty_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    score_breakdown_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    diagnosis_note: Mapped[str] = mapped_column(Text, nullable=False)
    topology_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    anomaly: Mapped["Anomaly"] = relationship(back_populates="rca_candidates")


class DataQualityReportRecord(Base):
    """Data-quality and missingness report persisted per analysis run."""

    __tablename__ = "data_quality_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    missingness_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    parse_errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    out_of_order_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unavailable_signals_json: Mapped[str] = mapped_column(
        Text, nullable=False, default="[]"
    )
    notes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")

    run: Mapped["AnalysisRun"] = relationship(back_populates="quality_report")


class WindowScore(Base):
    """Per-service, per-window anomaly score and metric summary for timeline charts."""

    __tablename__ = "window_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    service_id: Mapped[str] = mapped_column(String(150), index=True, nullable=False)
    start_time: Mapped[str] = mapped_column(String(64), nullable=False)
    end_time: Mapped[str] = mapped_column(String(64), nullable=False)
    anomaly_score: Mapped[float] = mapped_column(Float, nullable=False)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    split: Mapped[str] = mapped_column(String(16), nullable=False, default="all")
    feature_context_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    run: Mapped["AnalysisRun"] = relationship(back_populates="window_scores")
