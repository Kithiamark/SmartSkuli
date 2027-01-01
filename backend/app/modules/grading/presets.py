from typing import Any

# Official Kenyan KICD / KNEC CBC 8-Point Assessment Scale (EE1 - BE2)
CBC_8_POINT_BANDS: list[dict[str, Any]] = [
    {
        "grade": "EE1",
        "min_score": 90.0,
        "max_score": 100.0,
        "points": 8.0,
        "descriptor": "Exceeding Expectation (Level 1)",
        "remark": "Exceptional mastery; consistently exceeds curriculum expectations.",
    },
    {
        "grade": "EE2",
        "min_score": 75.0,
        "max_score": 89.99,
        "points": 7.0,
        "descriptor": "Exceeding Expectation (Level 2)",
        "remark": "Very strong mastery; exceeds curriculum expectations.",
    },
    {
        "grade": "ME1",
        "min_score": 58.0,
        "max_score": 74.99,
        "points": 6.0,
        "descriptor": "Meeting Expectation (Level 1)",
        "remark": "Good understanding; solidly meets expectations.",
    },
    {
        "grade": "ME2",
        "min_score": 41.0,
        "max_score": 57.99,
        "points": 5.0,
        "descriptor": "Meeting Expectation (Level 2)",
        "remark": "Satisfactory progress; meets core expectations.",
    },
    {
        "grade": "AE1",
        "min_score": 31.0,
        "max_score": 40.99,
        "points": 4.0,
        "descriptor": "Approaching Expectation (Level 1)",
        "remark": "Developing; needs targeted practice on key strands.",
    },
    {
        "grade": "AE2",
        "min_score": 21.0,
        "max_score": 30.99,
        "points": 3.0,
        "descriptor": "Approaching Expectation (Level 2)",
        "remark": "Basic grasp; requires closer teacher and parent support.",
    },
    {
        "grade": "BE1",
        "min_score": 11.0,
        "max_score": 20.99,
        "points": 2.0,
        "descriptor": "Below Expectation (Level 1)",
        "remark": "Struggling with foundational concepts; remedial plan advised.",
    },
    {
        "grade": "BE2",
        "min_score": 0.0,
        "max_score": 10.99,
        "points": 1.0,
        "descriptor": "Below Expectation (Level 2)",
        "remark": "Urgent individualized intervention required.",
    },
]

# Official KNEC KCSE / 8-4-4 12-Point Grading Scale (A - E)
KCSE_12_POINT_BANDS: list[dict[str, Any]] = [
    {
        "grade": "A",
        "min_score": 80.0,
        "max_score": 100.0,
        "points": 12.0,
        "descriptor": "Plain A",
        "remark": "Excellent performance; keep up the exemplary standard.",
    },
    {
        "grade": "A-",
        "min_score": 75.0,
        "max_score": 79.99,
        "points": 11.0,
        "descriptor": "A Minus",
        "remark": "Very good work; within reach of a plain A.",
    },
    {
        "grade": "B+",
        "min_score": 70.0,
        "max_score": 74.99,
        "points": 10.0,
        "descriptor": "B Plus",
        "remark": "Strong performance; polish higher-order questions.",
    },
    {
        "grade": "B",
        "min_score": 65.0,
        "max_score": 69.99,
        "points": 9.0,
        "descriptor": "Plain B",
        "remark": "Good effort; aim higher next exam.",
    },
    {
        "grade": "B-",
        "min_score": 60.0,
        "max_score": 64.99,
        "points": 8.0,
        "descriptor": "B Minus",
        "remark": "Above average; strengthen revision consistency.",
    },
    {
        "grade": "C+",
        "min_score": 55.0,
        "max_score": 59.99,
        "points": 7.0,
        "descriptor": "C Plus",
        "remark": "Fairly good; university entry pace — push for B range.",
    },
    {
        "grade": "C",
        "min_score": 50.0,
        "max_score": 54.99,
        "points": 6.0,
        "descriptor": "Plain C",
        "remark": "Average; more past-paper practice needed.",
    },
    {
        "grade": "C-",
        "min_score": 45.0,
        "max_score": 49.99,
        "points": 5.0,
        "descriptor": "C Minus",
        "remark": "Fair; focus on weak syllabus topics.",
    },
    {
        "grade": "D+",
        "min_score": 40.0,
        "max_score": 44.99,
        "points": 4.0,
        "descriptor": "D Plus",
        "remark": "Below average; attend remedial clinics.",
    },
    {
        "grade": "D",
        "min_score": 35.0,
        "max_score": 39.99,
        "points": 3.0,
        "descriptor": "Plain D",
        "remark": "Weak performance; closer supervision needed.",
    },
    {
        "grade": "D-",
        "min_score": 30.0,
        "max_score": 34.99,
        "points": 2.0,
        "descriptor": "D Minus",
        "remark": "Poor; immediate academic follow-up required.",
    },
    {
        "grade": "E",
        "min_score": 0.0,
        "max_score": 29.99,
        "points": 1.0,
        "descriptor": "E",
        "remark": "Very weak; urgent remedial intervention needed.",
    },
]

CBC_DEFAULT_COMPETENCIES: list[str] = [
    "Communication & Collaboration",
    "Critical Thinking & Problem Solving",
    "Imagination & Creativity",
    "Citizenship & Leadership",
    "Learning to Learn",
    "Digital Literacy",
]


def default_bands_for_preset(curriculum_preset: str) -> tuple[str, list[dict[str, Any]]]:
    preset = (curriculum_preset or "cbc").lower()
    if preset in {"8-4-4", "844", "kcse"}:
        return "KNEC 8-4-4 12-Point Scale (A–E)", [dict(b) for b in KCSE_12_POINT_BANDS]
    return "KICD CBC 8-Point Scale (EE1–BE2)", [dict(b) for b in CBC_8_POINT_BANDS]


def sorted_bands(bands: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(bands, key=lambda b: float(b.get("min_score", 0)), reverse=True)


def evaluate_percentage(percentage: float, bands: list[dict[str, Any]]) -> tuple[str, float, str]:
    """Return `(grade_label, points, default_remark)` for a percentage score."""
    ordered = sorted_bands(bands)
    clamped = max(0.0, min(100.0, float(percentage)))
    for band in ordered:
        if clamped >= float(band["min_score"]):
            return (
                str(band["grade"]),
                float(band["points"]),
                str(band.get("remark") or ""),
            )
    last = ordered[-1]
    return str(last["grade"]), float(last["points"]), str(last.get("remark") or "")


def mean_points_to_grade(mean_points: float, bands: list[dict[str, Any]]) -> str:
    """Convert a class or student mean points value (e.g. 6.7 / 8 or 9.4 / 12) to a mean grade."""
    if not bands:
        return "—"
    ordered = sorted(bands, key=lambda b: float(b["points"]), reverse=True)
    # Standard KNEC/Zeraki nearest-band rounding (threshold at points - 0.5)
    for band in ordered:
        if mean_points >= float(band["points"]) - 0.5:
            return str(band["grade"])
    return str(ordered[-1]["grade"])


def default_principal_remark(mean_percentage: float, curriculum_preset: str) -> str:
    if mean_percentage >= 80:
        return "Outstanding termly performance. Keep aiming for excellence and inspiring peers."
    if mean_percentage >= 65:
        return "Very good effort this term. Maintain focus and aim for the top performance band."
    if mean_percentage >= 50:
        return "Steady progress recorded. Consistent daily revision will lift all learning areas."
    if curriculum_preset == "cbc":
        return "Developing steadily. Let us partner closely at home and school on priority strands."
    return "Needs stronger revision discipline and closer follow-up in weak subjects next term."
