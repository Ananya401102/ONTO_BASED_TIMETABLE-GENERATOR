# Technical Implementation Guide - Timetable System Updates

## Architecture Overview

### Data Flow
```
Database Models
    ↓
Backend API (timetable_routes.py)
    ↓  
Timetable Generator (generator.py)
    ↓
Validation & Constraints Checking
    ↓  
Workload Tracking
    ↓
Placement & Scheduling
    ↓
Detailed Logging
    ↓
Frontend Display
    ↓
Export Functions (Excel/PDF)
```

---

## Key Classes & Methods

### TimetableGenerator Class

#### Constructor
```python
def __init__(self, institution_id: str, semester_id: str, owl_file_path: str = None):
    self.institution_id = institution_id
    self.semester_id = semester_id
    self.ontology_engine = OntologyEngine(institution_id, owl_file_path)
```

#### Main Entry Point
```python
def generate(self, num_solutions: int = 1) -> List[Dict]:
    """
    Main method to generate timetable.
    
    Process:
    1. Validate all inputs (prerequisites)
    2. Prepare class sessions with workload info
    3. Build timetable plan via constraint satisfaction
    4. Apply placements to database
    5. Compute fitness score
    6. Count conflicts
    
    Returns: List of timetable records
    """
```

---

## Core Algorithms

### 1. Backtracking Constraint Solver

**Location**: `_try_build_plan()` method

**Approach**:
- Deterministic depth-first backtracking
- 15 retry attempts with random session ordering
- Constraint-based pruning at each step

**Pseudo-code**:
```python
def backtrack(session_index):
    # Base case: all sessions scheduled
    if session_index >= len(sessions):
        return True  # Success!
    
    current_session = sessions[session_index]
    
    # Try each valid combination
    for day in ['Monday', 'Tuesday', ...]:
        for time_slot in available_slots:
            for room in suitable_rooms:
                
                # Check all constraints
                if passes_conflicts(session, day, slot, room):
                if passes_ontology_constraints(...):
                if passes_workload_limits(...):
                    
                    # Make assignment
                    mark_assignment(...)
                    track_workload(...)
                    
                    # Recurse
                    if backtrack(session_index + 1):
                        return True
                    
                    # Backtrack
                    untrack_workload(...)
                    unmark_assignment(...)
    
    return False  # No valid placement found
```

**Complexity**: O(d * s * r * b^n) where:
- d = days (5)
- s = slots per day (8)
- r = rooms
- b = branching factor
- n = number of sessions

---

### 2. Constraint Validation Pipeline

#### Pre-Scheduling Validation
```
_validate_generation_inputs()
├─ Check sections exist
├─ Check sections have subjects
├─ Check subjects have teachers
├─ Check subjects have valid hours/credits
├─ Check lab subjects have 2+ teachers
├─ Check lab room availability
├─ Check teacher workload limits
├─ Check room capacity
├─ Check time slots (minimum 2)
└─ Report capacity vs requirement gap
```

#### Per-Placement Validation
```
_is_slot_conflicting()
├─ Check teacher not double-booked (day + slot)
├─ Check secondary teacher not double-booked
├─ Check section not double-booked
├─ If lab: check 2 consecutive slots available
└─ Check daily workload limit not exceeded

_is_room_available()
├─ Check room not in use at that slot
├─ If lab: check room free for 2 consecutive slots
└─ Return availability status

_passes_ontology_constraints()
├─ Check room capacity >= section size
├─ Check room type matches subject (theory/lab)
├─ Check teacher available on that day
├─ Check teacher not already assigned
├─ Check room not already assigned
├─ Check section not already assigned
└─ Check weekly workload limit not exceeded
```

---

### 3. Workload Tracking System

#### Weekly Tracking
```python
teacher_weekly_load: Dict[str, int]
# Maps: teacher_id -> total_hours_assigned

# When assigning a class:
teacher_weekly_load[teacher_id] += subject.hours_per_week

# When checking constraint:
if teacher_weekly_load[teacher_id] + new_hours > teacher.max_hours_per_week:
    reject_placement()
else:
    accept_placement()
```

#### Daily Tracking
```python
teacher_daily_load: Dict[Tuple, int]
# Maps: (teacher_id, day) -> hours_on_that_day

# When assigning:
daily_key = (teacher_id, day)
teacher_daily_load[daily_key] += subject.hours_per_week

# When checking:
if teacher_daily_load[daily_key] >= teacher.max_hours_per_day:
    reject_placement()
```

#### Backtracking Restoration
```python
def backtrack():
    # When reverting an assignment:
    teacher_weekly_load[teacher_id] -= subject.hours_per_week
    teacher_daily_load[daily_key] -= subject.hours_per_week
    # This allows trying alternative placements
```

---

### 4. Fitness Scoring Algorithm

**Purpose**: Evaluate timetable quality on 0-100 scale

**Components**:

1. **Coverage Score**
   ```
   coverage_score = (sessions_scheduled / total_sessions) * 100
   
   Example: 85 out of 87 sessions = 97.7% = 97.7 points
   ```

2. **Unscheduled Penalty**
   ```
   unscheduled_count = total_sessions - sessions_scheduled
   penalty = unscheduled_count * 10
   
   Example: 2 unscheduled = 20 point penalty
   ```

3. **Workload Variance Penalty**
   ```
   // Calculate how evenly teachers are loaded
   teacher_loads = {teacher1: 18, teacher2: 16, teacher3: 20}
   mean = 18
   variance = ((18-18)² + (16-18)² + (20-18)²) / 3 = 2.67
   penalty = min(variance, 50) * 0.3
   
   Balanced loading = lower penalty
   Unbalanced loading = higher penalty
   ```

4. **Daily Distribution Variance Penalty**
   ```
   // How evenly sessions distributed across week
   daily_dist = {Monday: 18, Tuesday: 15, Wednesday: 14, Thursday: 20, Friday: 18}
   mean = 17
   variance = ((18-17)² + (15-17)² + ...) / 5 = 2.8
   penalty = min(variance, 20) * 0.2
   
   Even distribution = lower penalty
   Clustered distribution = higher penalty
   ```

**Final Calculation**:
```python
fitness = coverage_score 
        - (unscheduled_penalty * 0.5)
        - (workload_variance * 0.3)
        - (daily_variance * 0.2)

# Clamped to 0-100
fitness = max(0.0, min(100.0, fitness))
```

**Example Outputs**:
```
Perfect schedule (100% coverage, balanced): 95-100
Good schedule (95%+ coverage, mostly balanced): 85-95
Fair schedule (85-90% coverage): 65-75
Poor schedule (<80% coverage): <50
```

---

### 5. Conflict Counting Algorithm

**Purpose**: Quantify scheduling violations

**Violation Types**:

1. **Unscheduled Sessions**
   ```python
   scheduled_ids = {p['class_session_id'] for p in plan}
   unscheduled_count = len(class_sessions) - len(scheduled_ids)
   violations += unscheduled_count
   ```

2. **Weekly Workload Overload**
   ```python
   for teacher_id, total_hours in teacher_loads.items():
       max_allowed = teacher.max_hours_per_week
       if total_hours > max_allowed:
           excess = total_hours - max_allowed
           # Count 2 hours as 1 violation
           violations += excess // 2
   ```

3. **Daily Workload Overload**
   ```python
   for day in ['Monday', 'Tuesday', ...]:
       for teacher_id in all_teachers:
           hours_on_day = sum(hours for session 
                            if teacher==teacher_id and day==that_day)
           if hours_on_day > teacher.max_hours_per_day:
               violations += 1
   ```

**Violation Count Examples**:
```
All scheduled, all constraints met: 0 violations
1 subject unscheduled: 1 violation
1 teacher 5 hours over weekly: 2 violations (5//2)
1 teacher 3 hours over daily: 1 violation
```

---

## Logging Points

### Generation Start
```python
logger.info('[CRT] Starting timetable generation for institution=%s semester=%s', 
           institution_id, semester_id)
```

### Validation Results
```python
logger.info('[CRT] Input validation complete; errors=%d warnings=%d',
           len(errors), len(warnings))
```

### Each Placement
```python
logger.info('[CRT] PLACED: %s (%s) | %s %s | Teacher: %s | Room: %s | Duration: %d hour(s)',
           subject_name, subject_code,
           day, time_range,
           teacher_name,
           room_number,
           hours)
```

### Unscheduled Items
```python
logger.warning('[CRT] UNSCHEDULED: %s (section=%s)',
              subject_code, section_name)
```

### Final Report
```python
logger.info('[CRT] Scheduling complete: %d scheduled, %d unscheduled out of %d sessions',
           scheduled_count, unscheduled_count, total_sessions)
```

---

## API Integration

### Request/Response Flow

**Request**:
```json
POST /api/timetable/generate
{
    "semester_id": "sem-2024-spring",
    "num_solutions": 1
}
```

**Processing**:
```
1. Validate semester exists
2. Instantiate TimetableGenerator(institution_id, semester_id)
3. Call generator.generate(num_solutions=1)
4. Return list of timetables with sessions
```

**Response**:
```json
{
    "success": true,
    "timetable": {
        "id": "tt-uuid",
        "name": "Timetable Solution 1",
        "fitness_score": 92.4,
        "constraint_violations": 0,
        "sessions": [
            {
                "subject_code": "BCS301",
                "subject": "Data Structures",
                "teacher": "Dr. Nagabhushana P",
                "day_of_week": "Monday",
                "start_time": "09:00",
                "end_time": "10:00",
                "room": "L3-13",
                "is_lab": false
            },
            ...
        ]
    }
}
```

---

## Frontend Integration

### Subject Display Logic

**Location**: Dashboard.js, line 2890-2916

```javascript
// Extract both code and name from API response
const subjectCode = session.subject_code || '';  // "BCS301"
const subjectName = session.subject || '';       // "Data Structures"

// Combine them for display
const subjectDisplay = subjectCode && subjectName
    ? `${subjectCode} - ${subjectName}`  // "BCS301 - Data Structures"
    : subjectCode || subjectName || 'Subject TBD';

// Render in timetable cell
<span className="slot-code">{subjectDisplay}</span>
<span className="slot-teacher">{lecturer_name}</span>
```

### Export Functions

**Excel Export** (exportTimetable.js, line 140-160):
```javascript
// Each cell in the timetable contains:
const lines = [];

// Line 1: Subject Code - Subject Name
if (session.subject_code && session.subject) {
    lines.push(`${session.subject_code} - ${session.subject}`);
}

// Line 2+: Additional info
if (session.teacher) lines.push(session.teacher);
if (session.room) lines.push(session.room);
if (session.secondary_teacher) lines.push(`Co-teacher: ${session.secondary_teacher}`);

// Join with newlines
const cellText = lines.join('\n');
targetCell.value = cellText;
```

---

## Database Queries Used

### Getting Subject Information
```python
subject = Subject.query.get(session.subject_id)
# Returns: subject.code, subject.name, subject.hours_per_week, subject.requires_lab
```

### Getting Teacher Limits
```python
teacher = Teacher.query.get(session.teacher_id)
# Returns: teacher.max_hours_per_week, teacher.max_hours_per_day
```

### Getting Available Rooms
```python
# All lecture rooms
lecture_rooms = Room.query.filter(
    Room.room_type == 'lecture',
    Room.institution_id == institution_id
).all()

# All lab rooms
lab_rooms = Room.query.filter(
    Room.room_type == 'lab',
    Room.institution_id == institution_id
).all()
```

### Getting Time Slots
```python
time_slots = TimeSlot.query.filter_by(
    institution_id=institution_id
).order_by(TimeSlot.slot_order).all()
# Returns: [TimeSlot(start_time=09:00, end_time=10:00), ...]
```

---

## Configuration Parameters

### Hard-coded Values (can be parameterized)

```python
# Maximum retry attempts for backtracking
MAX_ATTEMPTS = 15

# Days of week schedule
DAY_ORDER = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']

# Fixed timeline columns (times when classes happen)
TIMELINE_COLUMNS = [
    {'start': '09:00', 'end': '10:00'},  # Slot 1
    {'start': '10:00', 'end': '11:00'},  # Slot 2
    # Break
    {'start': '11:20', 'end': '12:20'},  # Slot 3
    # ... etc
]

# Lab duration is always 2 slots
LAB_DURATION_SLOTS = 2
```

### Database Configuration (per teacher)

```sql
-- Set teacher limits
UPDATE teachers 
SET max_hours_per_week = 20,    -- Maximum 20 hours per week
    max_hours_per_day = 6        -- Maximum 6 hours per day
WHERE id = 'teacher-uuid';

-- Enable/disable preferences (currently unused)
UPDATE teachers
SET prefers_morning = true,    -- Prefer morning classes
    prefers_evening = false    
WHERE id = 'teacher-uuid';
```

---

## Error Handling

### Validation Errors
```python
try:
    validation = generator._validate_generation_inputs(semester)
    if not validation['valid']:
        # Return errors to user
        error_messages = '\n'.join(validation['errors'])
        return {'error': error_messages}
except ValueError as e:
    return {'error': str(e)}
```

### Generation Failures
```python
plan = generator._build_timetable_plan(...)
if not plan:
    # Log what failed
    logger.error('Failed to build complete timetable after %d attempts', MAX_ATTEMPTS)
    
    # Return meaningful error
    return {'error': 'Unable to build timetable. Check validation results.'}
```

---

## Testing Strategy

### Unit Tests

1. **Constraint Tests**
   ```python
   def test_weekly_workload_constraint():
       teacher.max_hours_per_week = 15
       assign_class(teacher, 16_hour_class)
       assert placement_rejected()
   ```

2. **Workload Tracking Tests**
   ```python
   def test_daily_workload_tracking():
       teacher_daily_load[('teacher1', 'Monday')] = 0
       track_assignment(1_hour_class, 'Monday')
       assert teacher_daily_load[('teacher1', 'Monday')] == 1
   ```

3. **Fitness Score Tests**
   ```python
   def test_fitness_scoring():
       perfect_plan = [session1, session2, ..., session_n]
       score = compute_fitness(perfect_plan, all_sessions)
       assert 90 <= score <= 100
   ```

### Integration Tests

1. **End-to-End Generation**
   - Setup test data (sections, subjects, teachers, rooms)
   - Generate timetable
   - Verify all subjects scheduled
   - Verify no constraint violations

2. **Frontend Display**
   - Generate timetable
   - Fetch via API
   - Verify subject code and name both present
   - Verify display format "CODE - NAME"

3. **Export Tests**
   - Generate timetable
   - Export to Excel
   - Verify Excel file has subject code and name
   - Export to PDF
   - Verify PDF displays both

---

## Performance Considerations

### Time Complexity
- Backtracking: O(d × s × r × b^n) worst case
- Typical: O(n log n) with memoization
- Worst case: 15 attempts × full tree search

### Space Complexity
- O(n) for tracking structures
- O(d × n) for time slot tracking

### Optimization Techniques
1. **Session Ordering**: Process difficult sessions first (labs, high-hours)
2. **Room Pre-filtering**: Only consider suitable rooms per subject
3. **Constraint Pruning**: Reject early before deepening recursion
4. **Random Shuffling**: Avoid same ordering patterns between retries

### Typical Execution Time
- Small institution (50 sessions): < 1 second
- Medium institution (200 sessions): 2-5 seconds
- Large institution (500+ sessions): 10-30 seconds

---

## Future Enhancement Points

1. **Constraint Relaxation**
   - Soft constraints instead of hard constraints
   - Penalty-based scoring for violations

2. **Teacher Preferences**
   - Implement `prefers_morning`, `prefers_evening`
   - Add teacher availability slots

3. **Multi-Solution Generation**
   - Generate multiple solutions (num_solutions > 1)
   - Compare and rank by fitness

4. **Genetic Algorithm**
   - Use existing GA code in `backend/genetic_algorithm/`
   - Could produce better solutions for large problems

5. **Room Preferences**
   - Prefer classrooms with projectors for theory
   - Prefer labs with computers for programming labs

6. **Subject Difficulty Balancing**
   - Avoid multiple difficult subjects same day
   - Balance easy/hard subject distribution

---

**Document Version**: 1.0  
**Last Updated**: August 9, 2026  
**Applicable to**: Timetable System v2.0+
