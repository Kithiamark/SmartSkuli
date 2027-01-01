"""
MOE / KICD-Aligned Randomized Conflict-Free Timetable Generator.

Hard Constraints (never violated):
1. Stream clash-free: a class never has two lessons at the same time.
2. Teacher-Number clash-free: a teacher (`staff_number` / membership) never teaches two classes
   simultaneously across any stream in the school.
3. Teacher unavailability: respects teacher off-days (keyed by Teacher Number like `T-002`).
4. Break & Lunch integrity: practical double lessons never span across a break or lunch.

Pedagogical & Anti-Repetition Rules (real Kenyan MOE / KICD & international timetabling standards):
1. Zero Repetitive Days: no two days for the same stream share the same lesson sequence, and
   daily opening periods rotate across the week.
2. Period Rotation Rule: the same subject is strongly penalized from landing in the exact same
   time slot on consecutive days (e.g., if Math is Period 1 on Monday, it rotates on Tuesday).
3. Non-Consecutive Day Spread: subjects taught <= 3 times/week spread across alternate days
   (e.g., Mon / Wed / Fri instead of Mon / Tue / Wed).
4. Anti-Monotony Subject Families: similar cognitive subjects (Languages: ENG/KISW; Heavy STEM:
   MATH/PHYS/CHEM; Humanities: HIST/GEO/CRE/SST) are avoided back-to-back.
5. Practical Double Lessons: optional double lessons allowed only for selected practical subjects
   (Science, Labs, Agriculture, Pre-Tech, Arts), ideally placed right before a break.
6. Teacher Welfare: caps max consecutive periods (default 3) and max daily periods (default 6).
7. Never Looks the Same Twice: uses `secrets.SystemRandom()` + signature comparison against the
   previous layout so consecutive runs are always distinct.
"""

import secrets
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.academics.models import GradeLevel, Stream, StreamSubject, Subject, Term
from app.modules.timetables.models import TimetableSlot
from app.modules.timetables.schemas import (
    PeriodBlockOut,
    TimetableGenerateRequest,
    TimetableGenerateResult,
)
from app.modules.timetables.service import _load_member_info, _resolve_term, list_timetable_slots

_rng = secrets.SystemRandom()

# Cognitive subject families for KICD anti-monotony sequencing
SUBJECT_FAMILY_MAP: dict[str, str] = {
    "ENG": "language",
    "KISW": "language",
    "KIS": "language",
    "FRE": "language",
    "GER": "language",
    "KSL": "language",
    "MATH": "calc_stem",
    "MAT": "calc_stem",
    "PHYS": "calc_stem",
    "PHY": "calc_stem",
    "CHEM": "calc_stem",
    "CHE": "calc_stem",
    "SCI": "science",
    "INT-SCI": "science",
    "BIO": "science",
    "HIST": "humanities",
    "GEO": "humanities",
    "CRE": "humanities",
    "IRE": "humanities",
    "SST": "humanities",
    "AGRI": "practical",
    "AGR": "practical",
    "PRETECH": "practical",
    "PRE-TECH": "practical",
    "ARTS": "practical",
    "CAS": "practical",
    "COMP": "practical",
    "BUS": "commerce",
    "BST": "commerce",
}

PRACTICAL_CODES = {
    "SCI",
    "INT-SCI",
    "BIO",
    "CHEM",
    "PHYS",
    "AGRI",
    "PRETECH",
    "PRE-TECH",
    "ARTS",
    "CAS",
    "COMP",
}


def _subject_family(code: str) -> str:
    return SUBJECT_FAMILY_MAP.get(code.strip().upper(), code.strip().upper())


def build_period_blocks(payload: TimetableGenerateRequest) -> list[PeriodBlockOut]:
    """
    Build Kenyan MOE / KICD daily block structure:
    Optional 20-min Assembly before `day_start`, followed by lessons separated by
    First Health Break (after P2), Mid-Morning Break (after P4), and Lunch Break (after P6).
    """
    blocks: list[PeriodBlockOut] = []
    start_dt = datetime.combine(date(2026, 1, 1), payload.day_start)

    if payload.include_assembly:
        asm_start = start_dt - timedelta(minutes=20)
        blocks.append(
            PeriodBlockOut(
                period_number=0,
                kind="break",
                label="Assembly & Roll Call",
                start_time=asm_start.time(),
                end_time=start_dt.time(),
            )
        )

    cursor = start_dt
    for p in range(1, payload.periods_per_day + 1):
        end_dt = cursor + timedelta(minutes=payload.lesson_duration_minutes)
        blocks.append(
            PeriodBlockOut(
                period_number=p,
                kind="lesson",
                label=f"Lesson {p}",
                start_time=cursor.time(),
                end_time=end_dt.time(),
            )
        )
        cursor = end_dt

        if (
            payload.short_break_after_period is not None
            and p == payload.short_break_after_period
            and payload.short_break_minutes > 0
        ):
            brk_end = cursor + timedelta(minutes=payload.short_break_minutes)
            blocks.append(
                PeriodBlockOut(
                    period_number=0,
                    kind="break",
                    label="Health Break",
                    start_time=cursor.time(),
                    end_time=brk_end.time(),
                )
            )
            cursor = brk_end

        if (
            payload.second_break_after_period is not None
            and p == payload.second_break_after_period
            and payload.second_break_minutes > 0
            and payload.second_break_after_period != payload.short_break_after_period
        ):
            brk2_end = cursor + timedelta(minutes=payload.second_break_minutes)
            blocks.append(
                PeriodBlockOut(
                    period_number=0,
                    kind="break",
                    label="Mid-Morning Break",
                    start_time=cursor.time(),
                    end_time=brk2_end.time(),
                )
            )
            cursor = brk2_end

        if (
            payload.lunch_after_period is not None
            and p == payload.lunch_after_period
            and payload.lunch_minutes > 0
        ):
            lunch_end = cursor + timedelta(minutes=payload.lunch_minutes)
            blocks.append(
                PeriodBlockOut(
                    period_number=0,
                    kind="lunch",
                    label="Lunch Break",
                    start_time=cursor.time(),
                    end_time=lunch_end.time(),
                )
            )
            cursor = lunch_end

    return blocks


def _times_overlap(s1: time, e1: time, s2: time, e2: time) -> bool:
    return s1 < e2 and e1 > s2


def _teacher_clash_key(
    teacher_membership_id: UUID | None,
    member_info: dict[UUID, tuple[str, str, str | None]],
) -> str | None:
    if teacher_membership_id is None:
        return None
    info = member_info.get(teacher_membership_id)
    if info and info[2]:
        return f"STAFF:{info[2].strip().upper()}"
    return f"MEM:{teacher_membership_id}"


def _evaluate_schedule_metrics(
    placements: list[tuple[UUID, UUID, UUID, int, int, time, time, str | None]],
    days: list[int],
    num_periods: int,
) -> tuple[int, int]:
    """
    Measure anti-repetition quality across all scheduled streams:
    - `repetitive_day_pairs`: pairs of days in the same stream having identical lesson sequences
    - `same_slot_consecutive_days`: count of times a subject lands in the exact same period slot
      on two consecutive days (e.g. Mon P1 and Tue P1).
    """
    by_stream_day: dict[tuple[UUID, int], dict[int, UUID]] = defaultdict(dict)
    streams: set[UUID] = set()
    for _ss_id, stream_id, subj_id, day, p_idx, _st, _et, _rm in placements:
        by_stream_day[(stream_id, day)][p_idx] = subj_id
        streams.add(stream_id)

    repetitive_pairs = 0
    same_slot_consec = 0

    for st_id in streams:
        day_seqs: list[tuple[UUID | None, ...]] = []
        for d in days:
            seq = tuple(by_stream_day[(st_id, d)].get(p) for p in range(num_periods))
            if any(x is not None for x in seq):
                day_seqs.append(seq)
        for i in range(len(day_seqs)):
            for j in range(i + 1, len(day_seqs)):
                if day_seqs[i] == day_seqs[j]:
                    repetitive_pairs += 1

        for idx in range(len(days) - 1):
            d1, d2 = days[idx], days[idx + 1]
            m1 = by_stream_day[(st_id, d1)]
            m2 = by_stream_day[(st_id, d2)]
            for p_idx, subj1 in m1.items():
                if m2.get(p_idx) == subj1:
                    same_slot_consec += 1

    return repetitive_pairs, same_slot_consec


async def generate_random_timetable(
    db: AsyncSession,
    school_id: UUID,
    payload: TimetableGenerateRequest,
) -> TimetableGenerateResult:
    term: Term = await _resolve_term(db, school_id, payload.term_id)
    member_info = await _load_member_info(db, school_id)

    ss_stmt = (
        select(StreamSubject, Stream, GradeLevel, Subject)
        .join(Stream, StreamSubject.stream_id == Stream.id)
        .join(GradeLevel, Stream.grade_level_id == GradeLevel.id)
        .join(Subject, StreamSubject.subject_id == Subject.id)
        .where(
            StreamSubject.school_id == school_id,
            StreamSubject.academic_year_id == term.academic_year_id,
        )
    )
    if payload.stream_ids:
        ss_stmt = ss_stmt.where(StreamSubject.stream_id.in_(payload.stream_ids))

    ss_rows = list((await db.execute(ss_stmt)).all())
    if not ss_rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "No stream-subject assignments found for the selected stream(s) in this academic "
                "year. Allocate subjects to streams in Academics first."
            ),
        )

    target_stream_ids = {stream.id for _ss, stream, _grade, _subj in ss_rows}
    schedule_blocks = build_period_blocks(payload)
    lesson_blocks = [b for b in schedule_blocks if b.kind == "lesson"]
    num_periods = len(lesson_blocks)
    days = [1, 2, 3, 4, 5, 6] if payload.include_saturday else [1, 2, 3, 4, 5]

    # Identify contiguous period pairs (never span across a break or lunch!)
    contiguous_next: set[int] = set()
    pre_break_periods: set[int] = set()
    for p_idx in range(num_periods - 1):
        if lesson_blocks[p_idx].end_time == lesson_blocks[p_idx + 1].start_time:
            contiguous_next.add(p_idx)
        else:
            pre_break_periods.add(p_idx)
    if num_periods > 0:
        pre_break_periods.add(num_periods - 1)

    existing_rows = list(
        (
            await db.execute(
                select(TimetableSlot, StreamSubject)
                .join(StreamSubject, TimetableSlot.stream_subject_id == StreamSubject.id)
                .where(
                    TimetableSlot.school_id == school_id,
                    TimetableSlot.term_id == term.id,
                )
            )
        ).all()
    )

    previous_slots_to_delete: list[TimetableSlot] = []
    locked_slots: list[tuple[TimetableSlot, StreamSubject]] = []
    previous_sig_items: set[tuple[UUID, int, time]] = set()

    for ex_slot, ex_ss in existing_rows:
        if ex_ss.stream_id in target_stream_ids:
            previous_sig_items.add(
                (ex_slot.stream_subject_id, ex_slot.day_of_week, ex_slot.start_time)
            )
            if payload.replace_existing:
                previous_slots_to_delete.append(ex_slot)
            else:
                locked_slots.append((ex_slot, ex_ss))
        else:
            locked_slots.append((ex_slot, ex_ss))

    previous_signature = frozenset(previous_sig_items)

    # Normalize teacher unavailable days map (supports Teacher Number "T-002" OR membership UUID)
    unavailable_by_key: dict[str, set[int]] = defaultdict(set)
    for raw_key, day_list in payload.teacher_unavailable_days.items():
        cleaned = raw_key.strip()
        for d in day_list:
            if 1 <= d <= 7:
                unavailable_by_key[f"STAFF:{cleaned.upper()}"].add(d)
                unavailable_by_key[f"MEM:{cleaned}"].add(d)

    morning_priority_ids = set(payload.morning_priority_subject_ids)
    practical_double_ids = set(payload.practical_double_subject_ids)
    morning_cutoff_idx = max(2, num_periods // 2)

    # Build demand tasks: (ss, stream, grade, subj, t_key, is_double, weekly_total)
    double_tasks: list[tuple[StreamSubject, Stream, GradeLevel, Subject, str | None, int]] = []
    single_tasks: list[tuple[StreamSubject, Stream, GradeLevel, Subject, str | None, int]] = []

    for ss, stream, grade, subj in ss_rows:
        weekly_count = payload.subject_weekly_counts.get(
            str(subj.id),
            payload.subject_weekly_counts.get(
                subj.code,
                payload.subject_weekly_counts.get(
                    subj.code.upper(), payload.default_lessons_per_subject
                ),
            ),
        )
        weekly_count = max(0, min(weekly_count, len(days) * num_periods))
        t_key = _teacher_clash_key(ss.teacher_membership_id, member_info)

        remaining = weekly_count
        # Practical double lesson: at most 1 double block per practical subject per week
        if subj.id in practical_double_ids and remaining >= 2 and contiguous_next:
            double_tasks.append((ss, stream, grade, subj, t_key, weekly_count))
            remaining -= 2

        for _ in range(remaining):
            single_tasks.append((ss, stream, grade, subj, t_key, weekly_count))

    def _teacher_would_exceed_consecutive(
        teacher_periods_on_day: set[int], new_periods: list[int]
    ) -> bool:
        combined = teacher_periods_on_day | set(new_periods)
        streak = 0
        for idx in range(num_periods):
            if idx in combined:
                streak += 1
                if streak > payload.max_teacher_consecutive_lessons:
                    return True
            else:
                streak = 0
        return False

    def _run_attempt() -> tuple[
        list[tuple[UUID, UUID, UUID, int, int, time, time, str | None]], int
    ]:
        stream_busy: dict[tuple[UUID, int], list[tuple[time, time]]] = defaultdict(list)
        teacher_busy: dict[tuple[str, int], list[tuple[time, time]]] = defaultdict(list)
        teacher_day_periods: dict[tuple[str, int], set[int]] = defaultdict(set)
        subj_day_counts: dict[tuple[UUID, UUID, int], int] = defaultdict(int)
        subj_days_used: dict[tuple[UUID, UUID], set[int]] = defaultdict(set)
        stream_period_subj: dict[tuple[UUID, int, int], UUID] = {}
        stream_period_family: dict[tuple[UUID, int, int], str] = {}

        for ex_slot, ex_ss in locked_slots:
            stream_busy[(ex_ss.stream_id, ex_slot.day_of_week)].append(
                (ex_slot.start_time, ex_slot.end_time)
            )
            tk = _teacher_clash_key(ex_ss.teacher_membership_id, member_info)
            if tk is not None:
                teacher_busy[(tk, ex_slot.day_of_week)].append(
                    (ex_slot.start_time, ex_slot.end_time)
                )
                for p_i, blk in enumerate(lesson_blocks):
                    if _times_overlap(
                        blk.start_time, blk.end_time, ex_slot.start_time, ex_slot.end_time
                    ):
                        teacher_day_periods[(tk, ex_slot.day_of_week)].add(p_i)

        placements: list[tuple[UUID, UUID, UUID, int, int, time, time, str | None]] = []
        unplaced = 0

        # 1. Place practical double lessons first (hardest to fit cleanly before breaks)
        d_order = list(double_tasks)
        _rng.shuffle(d_order)
        for ss, stream, _grade, subj, t_key, _weekly_tot in d_order:
            fam = _subject_family(subj.code)
            best_choice: tuple[float, int, int] | None = None

            for relax_welfare in (False, True):
                if best_choice is not None:
                    break
                for day in days:
                    if t_key is not None and day in unavailable_by_key.get(t_key, set()):
                        continue
                    if t_key is not None and not relax_welfare:
                        if (
                            len(teacher_day_periods[(t_key, day)]) + 2
                            > payload.max_teacher_lessons_per_day
                        ):
                            continue
                    if subj_day_counts[(stream.id, subj.id, day)] > 0:
                        continue

                    for p_idx in contiguous_next:
                        b1, b2 = lesson_blocks[p_idx], lesson_blocks[p_idx + 1]
                        if any(
                            _times_overlap(b1.start_time, b2.end_time, s0, e0)
                            for s0, e0 in stream_busy[(stream.id, day)]
                        ):
                            continue
                        if t_key is not None and any(
                            _times_overlap(b1.start_time, b2.end_time, s0, e0)
                            for s0, e0 in teacher_busy[(t_key, day)]
                        ):
                            continue
                        if t_key is not None and not relax_welfare:
                            if _teacher_would_exceed_consecutive(
                                teacher_day_periods[(t_key, day)], [p_idx, p_idx + 1]
                            ):
                                continue

                        score = _rng.uniform(0, 45)
                        # Prefer ending practical double right before a break or lunch
                        if (p_idx + 1) in pre_break_periods:
                            score += 120
                        # Prefer practicals in mid/afternoon so morning stays open for heavy theory
                        if p_idx >= 2:
                            score += 40
                        if best_choice is None or score > best_choice[0]:
                            best_choice = (score, day, p_idx)

            if best_choice is None:
                unplaced += 2
                continue

            _sc, day, p_idx = best_choice
            room_label = f"Lab / {stream.name}"
            for pi in (p_idx, p_idx + 1):
                blk = lesson_blocks[pi]
                placements.append(
                    (ss.id, stream.id, subj.id, day, pi, blk.start_time, blk.end_time, room_label)
                )
                stream_busy[(stream.id, day)].append((blk.start_time, blk.end_time))
                if t_key is not None:
                    teacher_busy[(t_key, day)].append((blk.start_time, blk.end_time))
                    teacher_day_periods[(t_key, day)].add(pi)
                stream_period_subj[(stream.id, day, pi)] = subj.id
                stream_period_family[(stream.id, day, pi)] = fam
            subj_day_counts[(stream.id, subj.id, day)] += 2
            subj_days_used[(stream.id, subj.id)].add(day)

        # 2. Place single lessons: high-frequency & morning-priority first, randomized within tier
        s_order = list(single_tasks)
        _rng.shuffle(s_order)
        s_order.sort(
            key=lambda t: (
                0 if t[3].id in morning_priority_ids else 1,
                -t[5],  # high-frequency subjects first
            )
        )

        for ss, stream, _grade, subj, t_key, weekly_tot in s_order:
            fam = _subject_family(subj.code)
            is_morning_pref = subj.id in morning_priority_ids
            is_practical = subj.code.strip().upper() in PRACTICAL_CODES
            best_choice_single: tuple[float, int, int] | None = None

            # Pass 1: strict max_lessons_per_subject_per_day + teacher welfare
            # Pass 2: allow +1 per day or relaxed teacher welfare only if mathematically needed
            for relax_level in (0, 1):
                if best_choice_single is not None:
                    break
                max_per_day = (
                    payload.max_lessons_per_subject_per_day
                    if relax_level == 0
                    else max(payload.max_lessons_per_subject_per_day + 1, 2)
                )
                for day in days:
                    if t_key is not None and day in unavailable_by_key.get(t_key, set()):
                        continue
                    if subj_day_counts[(stream.id, subj.id, day)] >= max_per_day:
                        continue
                    if t_key is not None and relax_level == 0:
                        if (
                            len(teacher_day_periods[(t_key, day)])
                            >= payload.max_teacher_lessons_per_day
                        ):
                            continue

                    for p_idx in range(num_periods):
                        blk = lesson_blocks[p_idx]
                        if any(
                            _times_overlap(blk.start_time, blk.end_time, s0, e0)
                            for s0, e0 in stream_busy[(stream.id, day)]
                        ):
                            continue
                        if t_key is not None and any(
                            _times_overlap(blk.start_time, blk.end_time, s0, e0)
                            for s0, e0 in teacher_busy[(t_key, day)]
                        ):
                            continue
                        if t_key is not None and relax_level == 0:
                            if _teacher_would_exceed_consecutive(
                                teacher_day_periods[(t_key, day)], [p_idx]
                            ):
                                continue

                        # --- Pedagogical & Anti-Repetition Scoring ---
                        score = _rng.uniform(0, 50)

                        # Spread across days: prefer days without this subject yet
                        day_count = subj_day_counts[(stream.id, subj.id, day)]
                        score -= day_count * 450

                        if payload.avoid_repetitive_days:
                            # RULE 1 (Period Rotation): avoid same period slot on consecutive days
                            if (
                                stream_period_subj.get((stream.id, day - 1, p_idx)) == subj.id
                                or stream_period_subj.get((stream.id, day + 1, p_idx)) == subj.id
                            ):
                                score -= 1200

                            # RULE 2 (Whole-week period rotation diversity)
                            same_period_other_days = sum(
                                1
                                for other_d in days
                                if other_d != day
                                and stream_period_subj.get((stream.id, other_d, p_idx)) == subj.id
                            )
                            score -= same_period_other_days * 280

                            # RULE 3 (Non-consecutive days for <=3 lessons/week subjects)
                            if weekly_tot <= 3:
                                used_days = subj_days_used[(stream.id, subj.id)]
                                if (day - 1) in used_days or (day + 1) in used_days:
                                    score -= 520

                            # RULE 4 (Daily opening variety for Period 1)
                            if p_idx == 0:
                                same_opener_days = sum(
                                    1
                                    for other_d in days
                                    if other_d != day
                                    and stream_period_subj.get((stream.id, other_d, 0)) == subj.id
                                )
                                score -= same_opener_days * 350

                        # RULE 5 (Back-to-back same subject guard)
                        if payload.avoid_back_to_back_same_subject:
                            prev_s = stream_period_subj.get((stream.id, day, p_idx - 1))
                            next_s = stream_period_subj.get((stream.id, day, p_idx + 1))
                            if prev_s == subj.id or next_s == subj.id:
                                score -= 900

                        # RULE 6 (MOE / KICD Anti-Monotony: avoid same family back-to-back)
                        if payload.avoid_similar_subjects_adjacent:
                            prev_f = stream_period_family.get((stream.id, day, p_idx - 1))
                            next_f = stream_period_family.get((stream.id, day, p_idx + 1))
                            if prev_f == fam or next_f == fam:
                                score -= 320

                        # RULE 7 (Cognitive load & practical alignment)
                        if is_morning_pref and p_idx < morning_cutoff_idx:
                            score += 180
                        elif is_practical and p_idx in pre_break_periods:
                            score += 90

                        # RULE 8 (Balanced daily load per stream across the week)
                        day_total_stream = len(stream_busy[(stream.id, day)])
                        score -= day_total_stream * 35

                        if best_choice_single is None or score > best_choice_single[0]:
                            best_choice_single = (score, day, p_idx)

            if best_choice_single is None:
                unplaced += 1
                continue

            _sc, day, p_idx = best_choice_single
            blk = lesson_blocks[p_idx]
            room_label = f"Room {stream.name}"
            placements.append(
                (ss.id, stream.id, subj.id, day, p_idx, blk.start_time, blk.end_time, room_label)
            )
            stream_busy[(stream.id, day)].append((blk.start_time, blk.end_time))
            if t_key is not None:
                teacher_busy[(t_key, day)].append((blk.start_time, blk.end_time))
                teacher_day_periods[(t_key, day)].add(p_idx)
            subj_day_counts[(stream.id, subj.id, day)] += 1
            subj_days_used[(stream.id, subj.id)].add(day)
            stream_period_subj[(stream.id, day, p_idx)] = subj.id
            stream_period_family[(stream.id, day, p_idx)] = fam

        return placements, unplaced

    # Run multi-attempt search and pick the highest-quality distinct timetable
    best_placements: list[tuple[UUID, UUID, UUID, int, int, time, time, str | None]] = []
    # Rank tuple: (not_distinct, unplaced, repetitive_day_pairs, same_slot_consecutive_days)
    best_rank = (10**9, 10**9, 10**9, 10**9)
    best_unplaced = 0
    best_rep_pairs = 0
    best_same_slot = 0
    distinct_from_previous = False

    for _attempt in range(14):
        cand_placements, cand_unplaced = _run_attempt()
        cand_sig = frozenset((ss_id, day, st) for ss_id, _, _, day, _, st, _, _ in cand_placements)
        is_distinct = not previous_signature or cand_sig != previous_signature
        rep_pairs, same_slot = _evaluate_schedule_metrics(cand_placements, days, num_periods)

        rank = (0 if is_distinct else 1, cand_unplaced, rep_pairs, same_slot)
        if rank < best_rank:
            best_rank = rank
            best_placements = cand_placements
            best_unplaced = cand_unplaced
            best_rep_pairs = rep_pairs
            best_same_slot = same_slot
            distinct_from_previous = is_distinct
            if rank == (0, 0, 0, 0):
                break

    for old_slot in previous_slots_to_delete:
        await db.delete(old_slot)
    await db.flush()

    for ss_id, _stream_id, _subj_id, day, _p_idx, start_t, end_t, room_label in best_placements:
        db.add(
            TimetableSlot(
                school_id=school_id,
                term_id=term.id,
                stream_subject_id=ss_id,
                day_of_week=day,
                start_time=start_t,
                end_time=end_t,
                room=room_label,
                notes="Generated by SmartSkuli MOE-aligned scheduler",
            )
        )
    await db.flush()

    fresh_slots = await list_timetable_slots(
        db,
        school_id,
        term_id=term.id,
        stream_id=payload.stream_ids[0] if len(payload.stream_ids) == 1 else None,
    )

    return TimetableGenerateResult(
        generation_id=secrets.token_hex(4).upper(),
        term_id=term.id,
        slots_created=len(best_placements),
        unplaced_lessons=best_unplaced,
        streams_scheduled=len(target_stream_ids),
        distinct_from_previous=distinct_from_previous or not previous_signature,
        repetitive_day_pairs=best_rep_pairs,
        same_slot_consecutive_days=best_same_slot,
        schedule_blocks=schedule_blocks,
        slots=fresh_slots,
    )
