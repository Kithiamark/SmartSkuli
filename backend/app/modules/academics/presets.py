from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import CurriculumPreset
from app.modules.academics.models import (
    AcademicYear,
    EducationStage,
    GradeLevel,
    SeniorPathway,
    Stream,
    Subject,
    SubjectCategory,
    SyllabusTopic,
    Term,
)
from app.modules.academics.schemas import BootstrapPresetResult
from app.modules.schools.models import School

# Official KICD CBC Senior School (Grades 10–12) 4 compulsory core subject codes
CBC_SENIOR_CORE_CODES: tuple[str, ...] = ("ENG", "KIS", "MATH", "CSL")

# Official Kenya Curriculum Metadata (8-4-4 / KCSE marked Legacy — final cohort 2027)
CURRICULUM_METADATA: dict[str, dict[str, object]] = {
    CurriculumPreset.CBC.value: {
        "code": CurriculumPreset.CBC.value,
        "label": "CBC / CBE (Kenya)",
        "is_legacy": False,
        "final_cohort_year": None,
        "notice": (
            "Active national curriculum. PP1–Grade 9 use default-all subjects with exemptions; "
            "Grades 10–12 (Senior School) use pathway-based per-learner elective selection."
        ),
    },
    CurriculumPreset.KCSE_844.value: {
        "code": CurriculumPreset.KCSE_844.value,
        "label": "8-4-4 / KCSE (Legacy — final cohort 2027)",
        "is_legacy": True,
        "final_cohort_year": 2027,
        "notice": (
            "Legacy curriculum: Kenya's final KCSE examination under the 8-4-4 system is in 2027. "
            "New cohorts should be onboarded under CBC / CBE."
        ),
    },
    CurriculumPreset.CUSTOM.value: {
        "code": CurriculumPreset.CUSTOM.value,
        "label": "Custom Curriculum",
        "is_legacy": False,
        "final_cohort_year": None,
        "notice": "School-defined grades, streams, and subjects.",
    },
}

SENIOR_PATHWAYS_CATALOG: list[dict[str, object]] = [
    {
        "code": SeniorPathway.STEM.value,
        "name": "STEM (Science, Technology, Engineering & Mathematics)",
        "description": (
            "Pure sciences, applied sciences, computing, agriculture, and technical tracks "
            "for medicine, engineering, ICT, and research careers."
        ),
        "recommended_electives": 3,
    },
    {
        "code": SeniorPathway.SOCIAL_SCIENCES.value,
        "name": "Social Sciences",
        "description": (
            "Humanities, languages, literature, religious education, and business studies "
            "for law, commerce, media, education, and public administration."
        ),
        "recommended_electives": 3,
    },
    {
        "code": SeniorPathway.ARTS_SPORTS.value,
        "name": "Arts & Sports Science",
        "description": (
            "Sports and recreation, music and dance, theatre and film, and fine arts "
            "for the creative economy and sports science careers."
        ),
        "recommended_electives": 3,
    },
]

CBC_GRADE_LEVELS: list[tuple[str, str, int, EducationStage]] = [
    ("PP1", "PP1", 1, EducationStage.PRE_PRIMARY),
    ("PP2", "PP2", 2, EducationStage.PRE_PRIMARY),
    ("Grade 1", "G1", 3, EducationStage.LOWER_PRIMARY),
    ("Grade 2", "G2", 4, EducationStage.LOWER_PRIMARY),
    ("Grade 3", "G3", 5, EducationStage.LOWER_PRIMARY),
    ("Grade 4", "G4", 6, EducationStage.UPPER_PRIMARY),
    ("Grade 5", "G5", 7, EducationStage.UPPER_PRIMARY),
    ("Grade 6", "G6", 8, EducationStage.UPPER_PRIMARY),
    ("Grade 7", "G7", 9, EducationStage.JUNIOR_SECONDARY),
    ("Grade 8", "G8", 10, EducationStage.JUNIOR_SECONDARY),
    ("Grade 9", "G9", 11, EducationStage.JUNIOR_SECONDARY),
    ("Grade 10", "G10", 12, EducationStage.SENIOR_SECONDARY),
    ("Grade 11", "G11", 13, EducationStage.SENIOR_SECONDARY),
    ("Grade 12", "G12", 14, EducationStage.SENIOR_SECONDARY),
]

# (name, code, category, senior_pathway_code)
CBC_SUBJECTS: list[tuple[str, str, SubjectCategory, str | None]] = [
    # Core learning areas (PP1–G12; ENG/KIS/MATH/CSL are compulsory Senior School cores)
    ("Mathematics", "MATH", SubjectCategory.CORE, SeniorPathway.CORE.value),
    ("English", "ENG", SubjectCategory.CORE, SeniorPathway.CORE.value),
    ("Kiswahili", "KIS", SubjectCategory.CORE, SeniorPathway.CORE.value),
    ("Community Service Learning", "CSL", SubjectCategory.CORE, SeniorPathway.CORE.value),
    # Primary & Junior School core learning areas
    ("Integrated Science", "INT-SCI", SubjectCategory.CORE, None),
    ("Social Studies", "SST", SubjectCategory.CORE, None),
    (
        "Christian Religious Education",
        "CRE",
        SubjectCategory.CORE,
        SeniorPathway.SOCIAL_SCIENCES.value,
    ),
    ("Agriculture & Nutrition", "AGRI", SubjectCategory.CORE, SeniorPathway.STEM.value),
    ("Creative Arts & Sports", "CAS", SubjectCategory.CORE, SeniorPathway.ARTS_SPORTS.value),
    ("Pre-Technical Studies", "PRE-TECH", SubjectCategory.ELECTIVE, SeniorPathway.STEM.value),
    # Senior School (Grades 10–12) STEM Pathway Electives
    ("Biology", "BIO", SubjectCategory.ELECTIVE, SeniorPathway.STEM.value),
    ("Chemistry", "CHEM", SubjectCategory.ELECTIVE, SeniorPathway.STEM.value),
    ("Physics", "PHY", SubjectCategory.ELECTIVE, SeniorPathway.STEM.value),
    ("Computer Studies", "COMP", SubjectCategory.ELECTIVE, SeniorPathway.STEM.value),
    ("Home Science", "HSCI", SubjectCategory.ELECTIVE, SeniorPathway.STEM.value),
    # Senior School (Grades 10–12) Social Sciences Pathway Electives
    (
        "History & Citizenship",
        "HIST",
        SubjectCategory.ELECTIVE,
        SeniorPathway.SOCIAL_SCIENCES.value,
    ),
    ("Geography", "GEO", SubjectCategory.ELECTIVE, SeniorPathway.SOCIAL_SCIENCES.value),
    ("Business Studies", "BST", SubjectCategory.ELECTIVE, SeniorPathway.SOCIAL_SCIENCES.value),
    ("Literature in English", "LIT", SubjectCategory.ELECTIVE, SeniorPathway.SOCIAL_SCIENCES.value),
    # Senior School (Grades 10–12) Arts & Sports Science Pathway Electives
    ("Sports & Recreation", "SPRT", SubjectCategory.ELECTIVE, SeniorPathway.ARTS_SPORTS.value),
    ("Music & Dance", "MUS", SubjectCategory.ELECTIVE, SeniorPathway.ARTS_SPORTS.value),
    ("Theatre & Film", "THEA", SubjectCategory.ELECTIVE, SeniorPathway.ARTS_SPORTS.value),
    ("Fine Arts", "FART", SubjectCategory.ELECTIVE, SeniorPathway.ARTS_SPORTS.value),
]

KCSE_844_GRADE_LEVELS: list[tuple[str, str, int, EducationStage]] = [
    ("Form 1", "F1", 1, EducationStage.SECONDARY),
    ("Form 2", "F2", 2, EducationStage.SECONDARY),
    ("Form 3", "F3", 3, EducationStage.SECONDARY),
    ("Form 4", "F4", 4, EducationStage.SECONDARY),
]

KCSE_844_SUBJECTS: list[tuple[str, str, SubjectCategory, str | None]] = [
    ("Mathematics", "MATH", SubjectCategory.CORE, None),
    ("English", "ENG", SubjectCategory.CORE, None),
    ("Kiswahili", "KIS", SubjectCategory.CORE, None),
    ("Biology", "BIO", SubjectCategory.CORE, None),
    ("Chemistry", "CHEM", SubjectCategory.CORE, None),
    ("Physics", "PHY", SubjectCategory.CORE, None),
    ("History & Government", "HIST", SubjectCategory.ELECTIVE, None),
    ("Geography", "GEO", SubjectCategory.ELECTIVE, None),
    ("Christian Religious Education", "CRE", SubjectCategory.ELECTIVE, None),
    ("Business Studies", "BST", SubjectCategory.ELECTIVE, None),
    ("Computer Studies", "COMP", SubjectCategory.ELECTIVE, None),
]

# Starter syllabus topics / CBC strands: (grade_code, subject_code, term_number, order, code, title)
CBC_STARTER_TOPICS: list[tuple[str, str, int, int, str, str]] = [
    ("G7", "MATH", 1, 1, "STR-1.1", "Whole Numbers & Operations"),
    ("G7", "MATH", 1, 2, "STR-1.2", "Fractions, Decimals & Percentages"),
    ("G7", "MATH", 2, 3, "STR-2.1", "Algebraic Expressions & Linear Equations"),
    ("G7", "MATH", 3, 4, "STR-3.1", "Geometry, Angles & Measurement"),
    ("G7", "INT-SCI", 1, 1, "STR-1.1", "Scientific Investigation & Lab Safety"),
    ("G7", "INT-SCI", 2, 2, "STR-2.1", "Mixtures, Elements & Compounds"),
    ("G7", "INT-SCI", 3, 3, "STR-3.1", "Living Things & Their Environment"),
    ("G7", "ENG", 1, 1, "STR-1.1", "Listening, Comprehension & Summary"),
    ("G7", "ENG", 2, 2, "STR-2.1", "Grammar, Tenses & Functional Writing"),
]

KCSE_844_STARTER_TOPICS: list[tuple[str, str, int, int, str, str]] = [
    ("F1", "MATH", 1, 1, "F1-M1", "Natural Numbers, Factors & Divisibility"),
    ("F1", "MATH", 1, 2, "F1-M2", "Integers, Fractions & Decimals"),
    ("F1", "MATH", 2, 3, "F1-M3", "Algebraic Expressions & Linear Equations"),
    ("F2", "MATH", 1, 1, "F2-M1", "Indices, Logarithms & Gradients"),
    ("F2", "MATH", 2, 2, "F2-M2", "Quadratic Expressions & Equations"),
    ("F1", "BIO", 1, 1, "F1-B1", "Introduction to Biology & Classification I"),
    ("F1", "BIO", 2, 2, "F1-B2", "The Cell & Cell Physiology"),
    ("F1", "CHEM", 1, 1, "F1-C1", "Introduction to Chemistry & Simple Classification"),
    ("F1", "CHEM", 2, 2, "F1-C2", "Acids, Bases & Indicators"),
]


async def bootstrap_curriculum_preset(
    db: AsyncSession,
    school: School,
    *,
    year_number: int = 2026,
    default_stream_name: str = "East",
) -> BootstrapPresetResult:
    """
    Idempotently seeds sensible academic defaults matching the school's curriculum preset
    (Kenyan CBC or 8-4-4). Safe to run multiple times without creating duplicates.
    """
    preset = CurriculumPreset(school.curriculum_preset)
    years_created = 0
    terms_created = 0
    grades_created = 0
    streams_created = 0
    subjects_created = 0

    # 1. Academic Year + 3 Standard Kenyan Terms
    year_name = str(year_number)
    year = (
        await db.execute(
            select(AcademicYear).where(
                AcademicYear.school_id == school.id,
                AcademicYear.name == year_name,
            )
        )
    ).scalar_one_or_none()

    if year is None:
        has_any_current = (
            await db.execute(
                select(AcademicYear.id).where(
                    AcademicYear.school_id == school.id,
                    AcademicYear.is_current.is_(True),
                )
            )
        ).first() is not None

        year = AcademicYear(
            school_id=school.id,
            name=year_name,
            start_date=date(year_number, 1, 5),
            end_date=date(year_number, 11, 20),
            is_current=not has_any_current,
            is_active=True,
        )
        db.add(year)
        await db.flush()
        years_created += 1

    default_terms = [
        ("Term 1", 1, date(year_number, 1, 5), date(year_number, 4, 3), True),
        ("Term 2", 2, date(year_number, 4, 27), date(year_number, 8, 7), False),
        ("Term 3", 3, date(year_number, 8, 31), date(year_number, 11, 20), False),
    ]
    existing_term_numbers = set(
        (
            await db.execute(
                select(Term.term_number).where(
                    Term.school_id == school.id,
                    Term.academic_year_id == year.id,
                )
            )
        ).scalars()
    )
    has_current_term = (
        await db.execute(
            select(Term.id).where(Term.school_id == school.id, Term.is_current.is_(True))
        )
    ).first() is not None

    for t_name, t_num, t_start, t_end, default_current in default_terms:
        if t_num not in existing_term_numbers:
            db.add(
                Term(
                    school_id=school.id,
                    academic_year_id=year.id,
                    name=t_name,
                    term_number=t_num,
                    start_date=t_start,
                    end_date=t_end,
                    is_current=(default_current and not has_current_term),
                )
            )
            terms_created += 1

    # 2. Grade Levels + Default Stream per Grade Level
    if preset == CurriculumPreset.CBC:
        grade_specs = CBC_GRADE_LEVELS
        subject_specs = CBC_SUBJECTS
    elif preset == CurriculumPreset.KCSE_844:
        grade_specs = KCSE_844_GRADE_LEVELS
        subject_specs = KCSE_844_SUBJECTS
    else:
        grade_specs = []
        subject_specs = []

    existing_grades = {
        g.code: g
        for g in (
            await db.execute(select(GradeLevel).where(GradeLevel.school_id == school.id))
        ).scalars()
    }

    for g_name, g_code, g_order, g_stage in grade_specs:
        grade = existing_grades.get(g_code)
        if grade is None:
            grade = GradeLevel(
                school_id=school.id,
                name=g_name,
                code=g_code,
                level_order=g_order,
                education_stage=g_stage.value,
                is_active=True,
            )
            db.add(grade)
            await db.flush()
            existing_grades[g_code] = grade
            grades_created += 1

        existing_stream = (
            await db.execute(
                select(Stream.id).where(
                    Stream.school_id == school.id,
                    Stream.grade_level_id == grade.id,
                    Stream.name == default_stream_name,
                )
            )
        ).first()
        if existing_stream is None:
            db.add(
                Stream(
                    school_id=school.id,
                    grade_level_id=grade.id,
                    name=default_stream_name,
                    capacity=40,
                    is_active=True,
                )
            )
            streams_created += 1

    # 3. Core & Elective Subjects (including CBC Senior School Pathway tags)
    existing_subjects = {
        s.code: s
        for s in (await db.execute(select(Subject).where(Subject.school_id == school.id))).scalars()
    }
    for s_name, s_code, s_cat, s_pathway in subject_specs:
        existing_sub = existing_subjects.get(s_code)
        if existing_sub is None:
            sub = Subject(
                school_id=school.id,
                name=s_name,
                code=s_code,
                category=s_cat.value,
                pathway_code=s_pathway,
                is_active=True,
            )
            db.add(sub)
            await db.flush()
            existing_subjects[s_code] = sub
            subjects_created += 1
        elif s_pathway is not None and existing_sub.pathway_code is None:
            existing_sub.pathway_code = s_pathway

    # 4. Starter Syllabus Topics / CBC Strands
    topic_specs = (
        CBC_STARTER_TOPICS
        if preset == CurriculumPreset.CBC
        else KCSE_844_STARTER_TOPICS
        if preset == CurriculumPreset.KCSE_844
        else []
    )
    topics_created = 0
    for g_code, s_code, term_num, order, strand_code, title in topic_specs:
        grade = existing_grades.get(g_code)
        subject = existing_subjects.get(s_code)
        if grade is None or subject is None:
            continue
        exists_topic = (
            await db.execute(
                select(SyllabusTopic.id).where(
                    SyllabusTopic.school_id == school.id,
                    SyllabusTopic.grade_level_id == grade.id,
                    SyllabusTopic.subject_id == subject.id,
                    SyllabusTopic.title == title,
                )
            )
        ).first()
        if exists_topic is None:
            db.add(
                SyllabusTopic(
                    school_id=school.id,
                    grade_level_id=grade.id,
                    subject_id=subject.id,
                    term_number=term_num,
                    topic_order=order,
                    strand_code=strand_code,
                    title=title,
                )
            )
            topics_created += 1

    await db.flush()
    return BootstrapPresetResult(
        preset_applied=preset.value,
        academic_years_created=years_created,
        terms_created=terms_created,
        grade_levels_created=grades_created,
        streams_created=streams_created,
        subjects_created=subjects_created,
        topics_created=topics_created,
    )
