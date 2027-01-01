from enum import StrEnum


class SchoolRole(StrEnum):
    """School-scoped roles assigned via `school_memberships`."""

    SCHOOL_ADMIN = "school_admin"
    PRINCIPAL = "principal"
    BOM_CHAIR = "bom_chair"
    SENIOR_TEACHER = "senior_teacher"
    BURSAR = "bursar"
    LIBRARIAN = "librarian"
    TEACHER = "teacher"
    NON_TEACHING_STAFF = "non_teaching_staff"
    STUDENT = "student"
    GUARDIAN = "guardian"


class StaffDepartment(StrEnum):
    """Operational department scope (primarily for non-teaching & support staff)."""

    ACADEMICS = "academics"
    BOARDING = "boarding"
    CATERING = "catering"
    TRANSPORT = "transport"
    CLINIC = "clinic"
    INVENTORY = "inventory"
    ADMINISTRATION = "administration"
    GENERAL = "general"


class StaffDuty(StrEnum):
    """Assignable school duties held alongside one or more school roles."""

    CLASS_TEACHER = "class_teacher"
    DIRECTOR_OF_STUDIES = "director_of_studies"
    GAMES_TEACHER = "games_teacher"
    DUTY_TEACHER = "duty_teacher"


class CurriculumPreset(StrEnum):
    """Built-in curriculum & grading presets selectable per school."""

    CBC = "cbc"
    KCSE_844 = "844"
    CUSTOM = "custom"
