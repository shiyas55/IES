"""Shared local student photo matching and folder scanning utilities."""

from __future__ import annotations

import os
import re
from pathlib import Path

from students.models import Student

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def normalize_photo_name(text: str) -> str:
    return re.sub(r"[\s._\-]+", " ", (text or "").strip().upper()).strip()


def compact_photo_name(text: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", (text or "").upper())


def build_student_photo_lookup() -> tuple[dict[str, Student], dict[str, Student], dict[str, Student]]:
    """Build admission-number and normalized student-name indexes for photo matching."""
    by_adm: dict[str, Student] = {}
    by_name: dict[str, Student] = {}
    by_compact: dict[str, Student] = {}
    qs = Student.objects.all().order_by("status", "admission_number")
    for s in qs:
        adm_key = (s.admission_number or "").strip().upper()
        if adm_key:
            by_adm[adm_key] = s
        n_key = normalize_photo_name(s.full_name)
        if n_key:
            by_name.setdefault(n_key, s)
        c_key = compact_photo_name(s.full_name)
        if c_key:
            by_compact.setdefault(c_key, s)
    return by_adm, by_name, by_compact


def match_student_photo_stem(
    raw_stem: str,
    by_adm: dict[str, Student],
    by_name: dict[str, Student],
    by_compact: dict[str, Student],
) -> Student | None:
    """Match an image filename stem against Admission Number first, then Student Name."""
    stem = (raw_stem or "").strip().upper()
    if not stem:
        return None
    if stem in by_adm:
        return by_adm[stem]
    tokens = [t for t in re.split(r"[\s_\-]+", stem) if t]
    for tok in tokens:
        if tok in by_adm:
            return by_adm[tok]

    cleaned = re.sub(r"\([^)]*\)", "", stem).strip()
    variants = [cleaned, re.sub(r"^\d+[\s._\-]+", "", cleaned).strip()]
    for cand in variants:
        norm = normalize_photo_name(cand)
        if norm and norm in by_name:
            return by_name[norm]
        comp = compact_photo_name(cand)
        if comp and comp in by_compact:
            return by_compact[comp]
    return None


def scan_local_photo_folder(base_dir: Path, *, only_missing: bool = False) -> tuple[int, int]:
    """Scan ``base_dir`` recursively and link image files to matching Student rows.

    Processes parenthesized duplicate names like ``Name (2).png`` before ``Name.png``
    so the clean canonical portrait wins when both exist.
    """
    if not base_dir.exists() or not base_dir.is_dir():
        return 0, 0

    by_adm, by_name, by_compact = build_student_photo_lookup()
    matched = 0
    total_files = 0
    for root, _dirs, files in os.walk(base_dir):
        # Put files containing '(' first so canonical non-duplicate files win last
        ordered = sorted(files, key=lambda n: (0 if "(" in n else 1, n.lower()))
        for fname in ordered:
            ext = Path(fname).suffix.lower()
            if ext not in IMAGE_EXTS:
                continue
            total_files += 1
            stu = match_student_photo_stem(Path(fname).stem, by_adm, by_name, by_compact)
            if not stu:
                continue
            if only_missing and stu.photo_filename:
                continue
            rel = str(Path(root, fname).relative_to(base_dir))
            if stu.photo_filename != rel:
                stu.photo_filename = rel
                stu.save(update_fields=["photo_filename", "updated_at"])
            matched += 1
    return matched, total_files
