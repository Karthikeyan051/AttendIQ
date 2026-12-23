"""
Database Repository: CRUD and Vector Similarity Operations using pgvector.
"""

from datetime import datetime, date
from typing import List, Dict, Optional, Tuple
import numpy as np
from sqlalchemy import text, func
from sqlalchemy.orm import Session

from brain.db.models import Person, FaceEmbedding, AttendanceEvent, DailyAttendance
from brain.core.matcher import MatchOutcome, MatchResult


class DatabaseRepository:
    def __init__(self, session_factory):
        self.session_factory = session_factory

    def add_person(
        self,
        name: str,
        embeddings: List[np.ndarray],
        external_id: Optional[str] = None,
        role: str = "Student",
        department: str = "Computer Science",
    ) -> Person:
        """
        Enroll a new person with multiple 512-D ArcFace vectors.
        """
        session: Session = self.session_factory()
        try:
            # Check if person already exists by name
            person = session.query(Person).filter(Person.name == name.strip()).first()
            if not person:
                person = Person(
                    name=name.strip(),
                    external_id=external_id,
                    role=role,
                    department=department,
                )
                session.add(person)
                session.flush()

            for emb in embeddings:
                # Normalize vector before storing
                vec = np.array(emb, dtype=np.float32)
                norm = np.linalg.norm(vec)
                if norm > 0:
                    vec = vec / norm

                face_emb = FaceEmbedding(
                    person_id=person.id,
                    embedding=vec.tolist(),
                    quality_score=1.0,
                )
                session.add(face_emb)

            session.commit()
            session.refresh(person)
            return person
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def search_face(
        self,
        query_embedding: np.ndarray,
        similarity_threshold: float = 0.45,
        margin_threshold: float = 0.08,
    ) -> MatchResult:
        """
        Native pgvector cosine distance search:
          Cosine Distance: d = (embedding <=> query_vector)
          Cosine Similarity: s = 1 - d
        """
        if query_embedding is None:
            return MatchResult(
                outcome=MatchOutcome.QUALITY_FAILED,
                matched_name=None,
                similarity=0.0,
                margin=0.0,
            )

        vec = np.array(query_embedding, dtype=np.float32)
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm

        vec_list = vec.tolist()
        session: Session = self.session_factory()

        try:
            # Query top 5 nearest neighbors using pgvector cosine distance `<=>`
            stmt = text("""
                SELECT 
                    p.id AS person_id,
                    p.name AS person_name,
                    1.0 - (fe.embedding <=> :query_vec) AS similarity
                FROM face_embeddings fe
                JOIN people p ON fe.person_id = p.id
                WHERE p.is_active = TRUE
                ORDER BY fe.embedding <=> :query_vec ASC
                LIMIT 5;
            """)

            rows = session.execute(stmt, {"query_vec": str(vec_list)}).fetchall()
            if not rows:
                return MatchResult(
                    outcome=MatchOutcome.UNKNOWN,
                    matched_name=None,
                    similarity=0.0,
                    margin=0.0,
                )

            # Consolidate by person (take max similarity per person)
            candidate_map = {}
            for row in rows:
                pid, pname, sim = row[0], row[1], float(row[2])
                if pname not in candidate_map or sim > candidate_map[pname]:
                    candidate_map[pname] = sim

            sorted_candidates = sorted(candidate_map.items(), key=lambda x: x[1], reverse=True)

            best_name, best_score = sorted_candidates[0]
            second_name, second_score = (None, 0.0)
            if len(sorted_candidates) > 1:
                second_name, second_score = sorted_candidates[1]

            margin = best_score - second_score

            if best_score < similarity_threshold:
                return MatchResult(
                    outcome=MatchOutcome.UNKNOWN,
                    matched_name=None,
                    similarity=best_score,
                    margin=margin,
                    second_candidate=second_name,
                    second_similarity=second_score,
                )

            if len(sorted_candidates) > 1 and margin < margin_threshold:
                return MatchResult(
                    outcome=MatchOutcome.UNCERTAIN,
                    matched_name=best_name,
                    similarity=best_score,
                    margin=margin,
                    second_candidate=second_name,
                    second_similarity=second_score,
                )

            return MatchResult(
                outcome=MatchOutcome.CONFIRMED,
                matched_name=best_name,
                similarity=best_score,
                margin=margin,
                second_candidate=second_name,
                second_similarity=second_score,
            )
        finally:
            session.close()

    def log_event(
        self,
        person_name: Optional[str],
        confidence: float,
        margin: float,
        outcome: MatchOutcome,
        camera_id: str = "cam_default",
        track_id: Optional[int] = None,
    ):
        """
        Insert an attendance event log in PostgreSQL.
        """
        session: Session = self.session_factory()
        try:
            person_id = None
            if person_name:
                p = session.query(Person).filter(Person.name == person_name).first()
                if p:
                    person_id = p.id

            event = AttendanceEvent(
                person_id=person_id,
                person_name=person_name,
                timestamp=datetime.now(),
                confidence=float(confidence),
                margin=float(margin),
                outcome=outcome.value,
                camera_id=camera_id,
                track_id=track_id,
            )
            session.add(event)
            session.commit()
        except Exception:
            session.rollback()
        finally:
            session.close()

    def list_people(self) -> List[Dict]:
        session: Session = self.session_factory()
        try:
            people = session.query(Person).all()
            return [
                {
                    "id": p.id,
                    "name": p.name,
                    "role": p.role,
                    "department": p.department,
                    "embedding_count": len(p.embeddings),
                    "created_at": p.created_at.isoformat() if p.created_at else None,
                }
                for p in people
            ]
        finally:
            session.close()

    def delete_person(self, name: str) -> bool:
        session: Session = self.session_factory()
        try:
            person = session.query(Person).filter(Person.name == name.strip()).first()
            if person:
                session.delete(person)
                session.commit()
                return True
            return False
        except Exception:
            session.rollback()
            return False
        finally:
            session.close()

