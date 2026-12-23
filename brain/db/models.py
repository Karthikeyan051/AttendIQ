"""
SQLAlchemy Database Models for AI Attendance System.
Uses pgvector for native 512-dimensional vector indexing and similarity search.
"""

from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    Boolean,
    ForeignKey,
    Text,
    Date,
)
from sqlalchemy.orm import declarative_base, relationship
from pgvector.sqlalchemy import Vector

Base = declarative_base()


class Person(Base):
    __tablename__ = "people"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(120), nullable=False, index=True)
    external_id = Column(String(60), nullable=True, unique=True)  # Student/Staff ID
    role = Column(String(50), default="Student")                   # Student, TA, Staff, Faculty
    department = Column(String(100), default="Computer Science")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    embeddings = relationship("FaceEmbedding", back_populates="person", cascade="all, delete-orphan")
    attendance_events = relationship("AttendanceEvent", back_populates="person")

    def __repr__(self):
        return f"<Person id={self.id} name='{self.name}' role='{self.role}'>"


class FaceEmbedding(Base):
    __tablename__ = "face_embeddings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    person_id = Column(Integer, ForeignKey("people.id", ondelete="CASCADE"), nullable=False, index=True)
    # 512-dimensional vector for ArcFace representation
    embedding = Column(Vector(512), nullable=False)
    quality_score = Column(Float, default=1.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    person = relationship("Person", back_populates="embeddings")

    def __repr__(self):
        return f"<FaceEmbedding id={self.id} person_id={self.person_id}>"


class AttendanceEvent(Base):
    """
    Log of each individual detection/recognition event emitted by the AI worker.
    """
    __tablename__ = "attendance_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    person_id = Column(Integer, ForeignKey("people.id", ondelete="SET NULL"), nullable=True, index=True)
    person_name = Column(String(120), nullable=True)
    timestamp = Column(DateTime, default=datetime.now, index=True)
    confidence = Column(Float, nullable=False)
    margin = Column(Float, default=0.0)
    outcome = Column(String(30), nullable=False)     # CONFIRMED, UNCERTAIN, UNKNOWN
    camera_id = Column(String(50), default="cam_default")
    track_id = Column(Integer, nullable=True)

    person = relationship("Person", back_populates="attendance_events")

    def __repr__(self):
        return f"<AttendanceEvent {self.timestamp} name='{self.person_name}' outcome={self.outcome}>"


class DailyAttendance(Base):
    """
    Daily aggregated attendance session per person.
    First seen, last seen, total presence duration.
    """
    __tablename__ = "daily_attendance"

    id = Column(Integer, primary_key=True, autoincrement=True)
    person_id = Column(Integer, ForeignKey("people.id", ondelete="CASCADE"), nullable=False, index=True)
    date = Column(Date, default=datetime.utcnow().date, index=True)
    first_seen = Column(DateTime, nullable=False)
    last_seen = Column(DateTime, nullable=False)
    total_minutes = Column(Float, default=0.0)
    status = Column(String(30), default="PRESENT")   # PRESENT, ABSENT, LEFT_EARLY

    person = relationship("Person")

