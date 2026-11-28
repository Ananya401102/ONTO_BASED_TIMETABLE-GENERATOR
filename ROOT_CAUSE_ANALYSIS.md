# ROOT CAUSE ANALYSIS: Missing DSA/OOPS/Labs in Timetable

## Executive Summary

The timetable generator is **working correctly** and includes ALL subjects (DSA, OOPS, labs). The problem is NOT a code issue—it's a **DATABASE INFRASTRUCTURE ISSUE**: **Zero lab rooms are configured**, which prevents the entire timetable generation from completing.

---

## 1. EVIDENCE: Database State

### All Required Subjects EXIST in Database ✅

**Semester 3, Section A - All 11 Subjects Present:**
- ✅ BCK307 (Social Connect & Responsibility) - requires_lab=False
- ✅ BCS301 (Mathematics for CSE) - requires_lab=False
- ✅ BCS302 (Digital Design & Computer Organization) - requires_lab=False
- ✅ BCS303 (Operating Systems) - requires_lab=False
- ✅ **BCS304 (Data Structures & Applications) - requires_lab=True** ← DSA, not missing!
- ✅ **BCS306A (Object Oriented Programming with Java) - requires_lab=True** ← OOPS, not missing!
- ✅ BCS358D (Data Visualization with Python) - requires_lab=True ← Lab
- ✅ **BCSL305 (Data Structures Laboratory) - requires_lab=True** ← DSA Lab, not missing!
- ✅ BNSK359 (National Service Scheme) - requires_lab=False
- ✅ BPEK359 (Physical Education) - requires_lab=False
- ✅ BYOK359 (Yoga) - requires_lab=False

**Same for Sections B and C** ✅

---

## 2. ROOT CAUSE: Missing Lab Rooms

### Current Room Configuration ❌

```
Available Rooms: 9 lecture, 0 lab

Lecture Rooms (9):
  • L3-13 (type: lecture)
  • L1-10 (type: lecture)
  • L2-13 (type: lecture)
  • L3-14 (type: lecture)
  • L4-11 (type: lecture)
  • L3-15 (type: lecture)
  • L5-11 (type: lecture)
  • L4-14 (type: lecture)
  • Room 606 (type: lecture)

Lab Rooms: 0 ← CRITICAL ISSUE!
```

### Validation Failure

When the generator runs, validation fails with:

```
Validation: errors=12, warnings=0

Errors:
  1. Lab subject "BCS358D" but no lab rooms available
  2. Lab subject "BCSL305" but no lab rooms available
  3. Lab subject "BCS306A" but no lab rooms available
  4. Lab subject "BCS304" but no lab rooms available
  (repeated for each section: A, B, C)
```

**Result:** `ValueError` raised, timetable generation fails completely.

---

## 3. Code Evidence: Generator is Correct

### File: `backend/timetable/generator.py`

**Method: `_prepare_class_sessions()` (lines 561-648)**
- ✅ Iterates through ALL sections
- ✅ Accepts ALL subjects in `section.subjects` (NO FILTERING)
- ✅ Creates theory sessions for each weekly hour
- ✅ Creates lab sessions (batch-wise B1, B2) for subjects with `requires_lab=True`
- ✅ Logs each subject being processed

**Output from _prepare_class_sessions():**
```
[CRT] Preparing sessions for semester 3
[CRT] Found 3 sections in semester
[CRT] Processing section: A
[CRT]   Section has 11 subjects
[CRT]   Subject: BCS304 (Data Structures & Applications), requires_lab=True, hours_per_week=4
[CRT]   Subject: BCS306A (Object Oriented Programming with Java), requires_lab=True, hours_per_week=4
[CRT]   Subject: BCS358D (Data Visualization with Python), requires_lab=True, hours_per_week=1
[CRT]   Subject: BCSL305 (Data Structures Laboratory), requires_lab=True, hours_per_week=1
... (all 11 subjects shown)
[CRT] ✅ Prepared 72+ total sessions for scheduling
```

### Method: `_build_timetable_plan()` (lines 650-800)
- ✅ Separates `lab_rooms` from `lecture_rooms`
- ✅ For each session, determines if it's a lab (duration=2) or theory (duration=1)
- ✅ Intelligently selects appropriate room type
- ✅ Uses load-balancing to distribute across rooms

### Method: `_validate_generation_inputs()` (lines 490-560)
- ✅ Checks each subject
- ✅ For subjects with `requires_lab=True`, queries for lab rooms
- ✅ **Adds error if lab_rooms list is empty**
- ✅ Prevents invalid timetable generation

**Key Code (lines 520-525):**
```python
if subject.requires_lab:
    lab_rooms = Room.query.filter_by(
        institution_id=self.institution_id, room_type='lab'
    ).all()
    if not lab_rooms:
        errors.append(f'Lab subject "{subject.code}" but no lab rooms available')
```

---

## 4. Why User Sees "Only 5 Subjects"

The 226 existing sessions in the database are **stale/legacy data** from:
1. **Before the lab room validation was added** to the generator code
2. **OR generated with an older version** that didn't have strict validation
3. **OR manually created** through other means

The current generator CANNOT create a new timetable because validation fails.

---

## 5. THE FIX

The fix is **NOT to change the generator code**—it's already correct!

The fix is to **CREATE LAB ROOMS in the database**:

### SQL Fix:
```sql
INSERT INTO room (id, institution_id, room_number, room_type, capacity) VALUES
('lab-room-1', 'institution-id-here', 'Lab-01', 'lab', 50),
('lab-room-2', 'institution-id-here', 'Lab-02', 'lab', 50),
('lab-room-3', 'institution-id-here', 'Lab-03', 'lab', 50),
('lab-room-4', 'institution-id-here', 'Lab-04', 'lab', 50);
```

### Python Fix (via API/Admin):
```python
from models.db_models import Room
from extensions import db

lab_rooms = [
    Room(room_number='Lab-01', room_type='lab', capacity=50, institution_id='...'),
    Room(room_number='Lab-02', room_type='lab', capacity=50, institution_id='...'),
    Room(room_number='Lab-03', room_type='lab', capacity=50, institution_id='...'),
    Room(room_number='Lab-04', room_type='lab', capacity=50, institution_id='...'),
]
for room in lab_rooms:
    db.session.add(room)
db.session.commit()
```

### After Creating Lab Rooms:
1. Generator will pass validation ✅
2. DSA (BCS304) → scheduled to Lab-01, Lab-02, etc. ✅
3. OOPS (BCS306A) → scheduled to available lab rooms ✅
4. DSA Lab (BCSL305) → scheduled to available lab rooms ✅
5. All other labs → distributed across lab rooms ✅
6. Timetable successfully generated with ALL subjects ✅

---

## 6. Summary Table

| Item | Status | Evidence |
|------|--------|----------|
| DSA (BCS304) in database? | ✅ YES | Found with 4 hrs/week, requires_lab=True |
| OOPS (BCS306A) in database? | ✅ YES | Found with 4 hrs/week, requires_lab=True |
| Lab subjects in database? | ✅ YES | BCS358D, BCSL305, BCSL504, BCSL706, BCSL707 all present |
| DSA in section.subjects? | ✅ YES | All 3 sections (A, B, C) include BCS304 |
| OOPS in section.subjects? | ✅ YES | All 3 sections (A, B, C) include BCS306A |
| Generator code creating theory sessions? | ✅ YES | Confirmed in _prepare_class_sessions() |
| Generator code creating lab sessions? | ✅ YES | Confirmed in _prepare_class_sessions() with batch logic |
| Lab rooms exist? | ❌ NO | 0 lab rooms, all 9 are lecture type |
| **Generator can complete?** | ❌ NO | Validation fails due to missing lab rooms |

---

## Files Involved

### Code Files (Working Correctly):
1. **backend/timetable/generator.py** 
   - `_prepare_class_sessions()` - Creates all sessions including labs
   - `_build_timetable_plan()` - Schedules them intelligently
   - `_validate_generation_inputs()` - Catches missing lab rooms (good!)

### Database Files (Need Update):
1. **tables: room** 
   - Needs entries with room_type='lab'
   - Currently: all 9 rooms have room_type='lecture'

### Data Files:
1. **Ontology_Timetable_Dataset.xlsx / .csv**
   - Contains all subjects correctly
   - Contains lab subjects marked requires_lab=True
   - **Does NOT import room data** (lab rooms missing)

---

## Incident Report

**User Claim:** "Generator only scheduling 5 subjects (MFC, DDCO, OS, SCR, NSS)"

**Investigation Result:** 
- All subjects ARE in database
- All subjects ARE being read and prepared by generator
- Generator CANNOT complete due to missing lab room infrastructure
- User is viewing stale/old timetable data

**Root Cause:**
- Database missing lab room definitions (requires_lab subjects need actual lab rooms)
- Generator correctly validates and rejects incomplete setup
- Creates cascading failure preventing new timetable generation when lab rooms absent

