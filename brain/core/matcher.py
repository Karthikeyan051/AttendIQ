"""
Face Matching and Enrollment Storage Engine.
Implements:
  1. Cosine similarity calculation between query embedding and enrolled database.
  2. The Margin Rule: requires a confidence gap between 1st and 2nd best candidate.
  3. JSON-based vector persistence for Phase 1 (replaced with PostgreSQL in Phase 4).
"""

import json
from datetime import datetime
from pathlib import Path
from enum import Enum
from dataclasses import dataclass
from typing import List, Dict, Optional, Tuple
import numpy as np


class MatchOutcome(Enum):
    CONFIRMED = "CONFIRMED"      # High confidence match, margin satisfied
    UNCERTAIN = "UNCERTAIN"      # High score but ambiguous margin (close to 2nd candidate)
    UNKNOWN = "UNKNOWN"          # Low score (below similarity threshold)
    QUALITY_FAILED = "QUALITY_FAILED"  # Skipped recognition due to quality gate


@dataclass
class MatchResult:
    outcome: MatchOutcome
    matched_name: Optional[str]
    similarity: float
    margin: float
    second_candidate: Optional[str] = None
    second_similarity: float = 0.0


class EnrollmentStore:
    """
    Manages enrolled identity profiles and their 512-dim ArcFace embeddings.
    Privacy note: RAW PHOTOS ARE NEVER STORED. Only 512-D float vectors.
    """

    def __init__(self, store_path: str = "data/enrollments/enrollments.json"):
        self.store_path = Path(store_path)
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        # In-memory dictionary: { "Name": np.ndarray of shape (N, 512) }
        self._profiles: Dict[str, np.ndarray] = {}
        # Metadata dictionary: { "Name": { role, department, position, roll_or_id, enrolled_at } }
        self._metadata: Dict[str, dict] = {}
        self.load()

    def add_person(
        self,
        name: str,
        embeddings: List[np.ndarray],
        role: str = "student",
        department: str = "General",
        position: str = "Student",
        roll_or_id: str = "",
    ) -> int:
        """
        Add or update embeddings and profile metadata for a person.
        Supports both Students and Staff/Faculty.
        """
        clean_name = name.strip()
        stacked = np.array(embeddings, dtype=np.float32)

        # Normalize each embedding
        norms = np.linalg.norm(stacked, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        stacked = stacked / norms

        if clean_name in self._profiles:
            self._profiles[clean_name] = np.vstack([self._profiles[clean_name], stacked])
        else:
            self._profiles[clean_name] = stacked

        self._metadata[clean_name] = {
            "role": role,
            "department": department,
            "position": position,
            "roll_or_id": roll_or_id,
            "enrolled_at": datetime.now().isoformat() if "datetime" in globals() else "now",
        }

        self.save()
        return len(self._profiles[clean_name])

    def delete_person(self, name: str) -> bool:
        """Remove a person and their biometrics from the system."""
        clean_name = name.strip()
        found = False
        if clean_name in self._profiles:
            del self._profiles[clean_name]
            found = True
        if clean_name in self._metadata:
            del self._metadata[clean_name]
            found = True
        if found:
            self.save()
            return True
        return False

    def list_people(self) -> Dict[str, int]:
        """Returns { person_name: number_of_enrolled_embeddings }."""
        return {name: len(embs) for name, embs in self._profiles.items()}

    def get_metadata(self, name: str) -> dict:
        """Return role, department, position for person."""
        return self._metadata.get(name, {
            "role": "student",
            "department": "General",
            "position": "Student",
            "roll_or_id": "",
            "enrolled_at": "unknown",
        })

    def get_all_profiles(self) -> Dict[str, np.ndarray]:
        return self._profiles

    def save(self):
        """Serialize embeddings and metadata to JSON file."""
        data = {}
        for name, embs in self._profiles.items():
            meta = self.get_metadata(name)
            data[name] = {
                "role": meta.get("role", "student"),
                "department": meta.get("department", "General"),
                "position": meta.get("position", "Student"),
                "roll_or_id": meta.get("roll_or_id", ""),
                "enrolled_at": meta.get("enrolled_at", "unknown"),
                "embeddings": embs.tolist(),
            }

        with open(self.store_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def load(self):
        """Load enrolled embeddings and metadata from disk (supports legacy and rich schemas)."""
        if not self.store_path.exists():
            return

        try:
            with open(self.store_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            self._profiles = {}
            self._metadata = {}

            for name, val in data.items():
                if isinstance(val, dict):
                    embs = val.get("embeddings", [])
                    self._profiles[name] = np.array(embs, dtype=np.float32)
                    self._metadata[name] = {
                        "role": val.get("role", "student"),
                        "department": val.get("department", "General"),
                        "position": val.get("position", "Student"),
                        "roll_or_id": val.get("roll_or_id", ""),
                        "enrolled_at": val.get("enrolled_at", "unknown"),
                    }
                elif isinstance(val, list):
                    # Legacy flat list of embeddings
                    self._profiles[name] = np.array(val, dtype=np.float32)
                    self._metadata[name] = {
                        "role": "student",
                        "department": "General",
                        "position": "Student",
                        "roll_or_id": "",
                        "enrolled_at": "legacy",
                    }
        except Exception as e:
            print(f"[Warning] Failed to load enrollments from {self.store_path}: {e}")


class FaceMatcher:
    """
    Compares query face embeddings against the EnrollmentStore.
    Enforces the similarity threshold and the margin rule.
    """

    def __init__(
        self,
        store: EnrollmentStore,
        similarity_threshold: float = 0.45,
        margin_threshold: float = 0.08,
    ):
        self.store = store
        self.similarity_threshold = similarity_threshold
        self.margin_threshold = margin_threshold

    def match(self, query_emb: Optional[np.ndarray]) -> MatchResult:
        """
        Match a single 512-dim face vector against the enrolled database.
        """
        if query_emb is None:
            return MatchResult(
                outcome=MatchOutcome.QUALITY_FAILED,
                matched_name=None,
                similarity=0.0,
                margin=0.0,
            )

        # If the store is backed by PostgreSQL + pgvector, use native DB search
        if hasattr(self.store, "search_face"):
            return self.store.search_face(
                query_emb,
                similarity_threshold=self.similarity_threshold,
                margin_threshold=self.margin_threshold,
            )

        profiles = self.store.get_all_profiles()
        if not profiles:
            return MatchResult(
                outcome=MatchOutcome.UNKNOWN,
                matched_name=None,
                similarity=0.0,
                margin=0.0,
            )

        # Normalize query vector
        q_norm = np.linalg.norm(query_emb)
        if q_norm > 0:
            query_emb = query_emb / q_norm

        # Calculate max similarity for each candidate
        candidate_scores = []
        for name, enrolled_embs in profiles.items():
            # Dot product against all enrolled photos for this person
            sims = np.dot(enrolled_embs, query_emb)
            max_sim = float(np.max(sims))
            candidate_scores.append((name, max_sim))

        # Sort candidates descending by similarity
        candidate_scores.sort(key=lambda x: x[1], reverse=True)

        best_name, best_score = candidate_scores[0]
        second_name, second_score = (None, 0.0)
        if len(candidate_scores) > 1:
            second_name, second_score = candidate_scores[1]

        margin = best_score - second_score

        # Apply Decision Rules
        if best_score < self.similarity_threshold:
            return MatchResult(
                outcome=MatchOutcome.UNKNOWN,
                matched_name=None,
                similarity=best_score,
                margin=margin,
                second_candidate=second_name,
                second_similarity=second_score,
            )

        # Candidate is above threshold: check margin
        if len(candidate_scores) > 1 and margin < self.margin_threshold:
            return MatchResult(
                outcome=MatchOutcome.UNCERTAIN,
                matched_name=best_name,
                similarity=best_score,
                margin=margin,
                second_candidate=second_name,
                second_similarity=second_score,
            )

        # Confirmed match
        return MatchResult(
            outcome=MatchOutcome.CONFIRMED,
            matched_name=best_name,
            similarity=best_score,
            margin=margin,
            second_candidate=second_name,
            second_similarity=second_score,
        )


class PostgresEnrollmentStore:
    """
    PostgreSQL + pgvector backed enrollment store.
    Leverages native vector cosine distance indexing (`<=>`).
    """

    def __init__(self):
        from brain.db.connection import get_session
        from brain.db.repository import DatabaseRepository
        self.repo = DatabaseRepository(session_factory=get_session)

    def add_person(self, name: str, embeddings: List[np.ndarray], role: str = "Student", dept: str = "Computer Science") -> int:
        person = self.repo.add_person(name=name, embeddings=embeddings, role=role, department=dept)
        return len(person.embeddings)

    def delete_person(self, name: str) -> bool:
        return self.repo.delete_person(name)

    def list_people(self) -> Dict[str, int]:
        people = self.repo.list_people()
        return {p["name"]: p["embedding_count"] for p in people}

    def search_face(self, query_emb: np.ndarray, similarity_threshold: float, margin_threshold: float) -> MatchResult:
        return self.repo.search_face(query_emb, similarity_threshold, margin_threshold)

    def log_event(self, person_name, confidence, margin, outcome, camera_id="cam_default", track_id=None):
        self.repo.log_event(person_name, confidence, margin, outcome, camera_id, track_id)


def get_store(mode: str = "auto"):
    """
    Returns PostgresEnrollmentStore if available and configured,
    otherwise gracefully falls back to JSON file-based EnrollmentStore.
    """
    if mode in ["postgres", "auto"]:
        try:
            store = PostgresEnrollmentStore()
            # Test query
            store.list_people()
            return store
        except Exception:
            if mode == "postgres":
                print("[Info] PostgreSQL not reachable. Using file store.")
    return EnrollmentStore()

