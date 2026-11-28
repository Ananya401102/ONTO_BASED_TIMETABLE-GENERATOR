"""
Global constants for the timetable scheduling system.
Centralizes magic numbers and hardcoded values for easy configuration.
"""

# ============================================================================
# SCHEDULING ALGORITHM PARAMETERS
# ============================================================================
MAX_SCHEDULING_ATTEMPTS = 15  # Number of retry attempts for backtracking
"""Maximum attempts to build a complete timetable before declaring failure"""

# ============================================================================
# TIME AND CALENDAR CONSTANTS
# ============================================================================
WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']
"""Standard school week days in order"""

WORKDAYS_COUNT = 5
"""Number of working days per week"""

MORNING_BOUNDARY_HOUR = 12
"""Boundary hour between morning (< this) and afternoon (>= this) sessions.
   Used for teacher preference checking (prefers_morning, prefers_evening)"""

# ============================================================================
# FITNESS SCORING WEIGHTS
# ============================================================================
class FitnessWeights:
    """Weights and thresholds for fitness score calculation.
    
    Final fitness = coverage_score - penalties
    where penalties include workload imbalance and poor daily distribution.
    """
    COVERAGE_PENALTY_WEIGHT = 0.5
    """Weight applied to coverage-related penalties (unscheduled sessions)"""
    
    WORKLOAD_VARIANCE_WEIGHT = 0.3
    """Weight applied to workload variance penalty (unbalanced teacher loads)"""
    
    DAY_VARIANCE_WEIGHT = 0.2
    """Weight applied to daily distribution variance penalty"""
    
    MAX_WORKLOAD_VARIANCE = 50
    """Clamp workload variance calculations to this maximum"""
    
    MAX_DAY_VARIANCE = 20
    """Clamp daily distribution variance calculations to this maximum"""
    
    MIN_FITNESS_SCORE = 0.0
    """Minimum possible fitness score"""
    
    MAX_FITNESS_SCORE = 100.0
    """Maximum possible fitness score"""


# ============================================================================
# LABORATORY SCHEDULING PARAMETERS
# ============================================================================
LAB_MIN_CONSECUTIVE_SLOTS = 2
"""Minimum consecutive time slots required for a lab session"""

LAB_PREFERRED_CONSECUTIVE_SLOTS = 2
"""Preferred consecutive time slots for lab sessions (can override with duration_slots)"""

LAB_BATCH_NAMING_PATTERN = ['B1', 'B2', 'B3', 'B4']
"""Common batch naming patterns for laboratory batch allocation"""

# ============================================================================
# WORKLOAD AND ALLOCATION PARAMETERS
# ============================================================================
CREDITS_TO_WEEKLY_CLASSES = {
    1: 1,  # 1 credit  = 1 class per week
    2: 2,  # 2 credits = 2 classes per week
    3: 3,  # 3 credits = 3 classes per week
    4: 4,  # 4 credits = 4 classes per week
    5: 5,  # 5 credits = 5 classes per week
}
"""Mapping from subject credits to expected weekly class sessions.
   Falls back to subject.hours_per_week if credits not in this map."""

DEFAULT_HOURS_PER_CLASS = 1
"""Default duration in hours if not specified in time slot"""

# ============================================================================
# ROOM TYPE CONSTANTS
# ============================================================================
ROOM_TYPE_CLASSROOM = 'classroom'
"""Standard lecture hall for non-lab classes"""

ROOM_TYPE_LAB = 'lab'
"""Laboratory or practical room for lab sessions"""

VALID_ROOM_TYPES = [ROOM_TYPE_CLASSROOM, ROOM_TYPE_LAB]
"""List of valid room types"""

# ============================================================================
# BREAK TIME CONSTANTS
# ============================================================================
BREAK_NAMES = ['Short Break', 'Lunch Break', 'Mid-Day Break', 'Recess']
"""Names that identify break periods in the timetable"""

BREAK_SLOT_KEYWORDS = ['break', 'lunch', 'recess']
"""Keywords that identify break time slots (case-insensitive)"""

# ============================================================================
# VALIDATION AND CONSTRAINT CHECKING
# ============================================================================
MIN_TEACHERS_FOR_LAB = 2
"""Minimum number of teachers required for a lab session
   (primary teacher + secondary teacher)"""

MIN_AVAILABLE_LAB_ROOMS = 1
"""Minimum number of lab rooms that must be available
   before attempting to schedule lab subjects"""

MAX_DAILY_CONSECUTIVE_PERIODS_SAME_SUBJECT = 2
"""Maximum consecutive periods of the same subject per day
   to avoid student fatigue"""

# ============================================================================
# DATABASE QUERY OPTIMIZATION
# ============================================================================
QUERY_CACHE_ENABLED = True
"""Enable in-memory caching of frequently accessed database objects"""

PREFETCH_BATCH_SIZE = 100
"""Number of records to prefetch in bulk queries to reduce round trips"""

# ============================================================================
# LOGGING AND DEBUGGING
# ============================================================================
LOG_PLACEMENT_DETAILS = True
"""Log detailed information about each class placement decision"""

LOG_CONFLICT_DETAILS = True
"""Log detailed information about constraint violations and conflicts"""

LOG_UNSCHEDULED_ITEMS = True
"""Log items that couldn't be scheduled with reasons"""

# ============================================================================
# EXPORT AND DISPLAY SETTINGS
# ============================================================================
DISPLAY_ROOM_NUMBER_IN_TIMETABLE = False
"""Whether to display room numbers in timetable cells by default"""

EXCEL_AUTO_COL_WIDTH = True
"""Auto-fit column widths in Excel exports"""

EXCEL_AUTO_ROW_HEIGHT = True
"""Auto-fit row heights in Excel exports"""

PDF_PAGE_ORIENTATION = 'landscape'
"""Default page orientation for PDF exports"""

PDF_INCLUDE_PAGE_NUMBERS = True
"""Include page numbers in PDF exports"""

# ============================================================================
# API AND FRONTEND SETTINGS
# ============================================================================
TIMETABLE_GRID_COMPACT_MODE = False
"""Whether to use compact grid layout in frontend by default"""

TIMETABLE_SHOW_ROOM_CAPACITY = False
"""Whether to show room capacity in frontend timetable"""

MAX_TIMETABLES_TO_GENERATE = 5
"""Maximum number of alternative timetables to generate on a single request"""

# ============================================================================
# GENETIC ALGORITHM PARAMETERS (if GA is enabled)
# ============================================================================
class GAConfig:
    """Configuration for genetic algorithm-based scheduling (currently unused)"""
    POPULATION_SIZE = 100
    GENERATIONS = 200
    MUTATION_RATE = 0.15
    CROSSOVER_RATE = 0.8
    ELITE_RATIO = 0.1
    TIMEOUT_SECONDS = 300  # 5 minutes max


# ============================================================================
# PERFORMANCE THRESHOLDS
# ============================================================================
PERFORMANCE_WARNING_THRESHOLDS = {
    'large_institution': 100,  # Teachers
    'large_semester': 500,     # Subjects
    'large_schedule': 1000,    # Total classes
    'query_time_ms': 5000,     # Slow database query threshold
}
"""Thresholds that trigger performance warnings"""
