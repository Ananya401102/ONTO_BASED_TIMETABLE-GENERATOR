# Timetable Generator Fixes - Implementation & Troubleshooting Guide

## Quick Start: Verify the Fixes Are Working

### 1. Check Backend Logs During Generation

When generating a timetable, check for these key log patterns:

```
✅ GOOD LOGS (shows fix is working):
[CRT] Preparing sessions for semester CSE-3
[CRT] Processing section: Section A
[CRT]   Section has 8 subjects
[CRT]   Subject: Mathematics for CSE (MFC), requires_lab=False, hours_per_week=3
[CRT]   Subject: Digital Design & Computer Organization (DDCO), requires_lab=True, hours_per_week=2
[CRT]   Subject: Operating Systems (OS), requires_lab=False, hours_per_week=2
[CRT]   Subject: Data Structures and Algorithms (DSA), requires_lab=True, hours_per_week=2
[CRT]   Subject: Object-Oriented Programming Concepts (OOPS), requires_lab=True, hours_per_week=2
[CRT] ✅ Prepared 48 total sessions for scheduling
[CRT] Available rooms: 6 lecture, 4 lab
[CRT] Scheduled lab DSA batch B1 → L101 (Monday)
[CRT] Scheduled lab DDCO batch B1 → L102 (Tuesday)
[CRT] Scheduled lab OOPS batch B1 → L103 (Wednesday)
[CRT] SUCCESS: Generated valid timetable

❌ BAD LOGS (indicates problem):
[CRT] Processing section: Section A
[CRT]   Section has 5 subjects
[CRT]   Subject: Mathematics (MFC), ...
[CRT]   Subject: Digital Design (DDCO), ...
[CRT]   Subject: Operating Systems (OS), ...
[CRT]   Subject: National Service Scheme (NSS), ...
[CRT]   Subject: Social Connect & Responsibility (SCR), ...
[CRT] ⚠️  Missing DSA and OOPS!
```

---

## Database Verification Queries

### Query 1: Check All Subjects in a Section

```sql
-- Database: Check what subjects are actually assigned to a section
SELECT 
    s.name,
    s.code,
    s.hours_per_week,
    s.requires_lab,
    COUNT(t.id) as teacher_count,
    GROUP_CONCAT(t.employee_id) as teachers
FROM section_subject ss
JOIN subjects s ON s.id = ss.subject_id
LEFT JOIN teacher_subject ts ON ts.subject_id = s.id
LEFT JOIN teachers t ON t.id = ts.teacher_id
WHERE ss.section_id = '<YOUR_SECTION_ID>'
GROUP BY s.id
ORDER BY s.code;
```

**Expected Output** (CSE III Semester):
| name                      | code | hours_per_week | requires_lab | teacher_count |
|---------------------------|------|----------------|--------------|---------------|
| Mathematics for CSE       | MFC  | 3              | 0            | 1             |
| Digital Design & Computer | DDCO | 2              | 1            | 2             |
| Operating Systems         | OS   | 2              | 0            | 1             |
| **Data Structures**       | **DSA** | **2**      | **1**        | **2**         |
| **Obj-Oriented Prog**     | **OOPS** | **2**     | **1**        | **2**         |
| Social Connect            | SCR  | 1              | 0            | 1             |
| National Service Scheme   | NSS  | 1              | 0            | 1             |

**If DSA/OOPS missing:** They need to be added to the section via CSV import or manually.

---

### Query 2: Check Lab Rooms Available

```sql
-- Check what lab rooms exist and their capacity
SELECT 
    id,
    room_number,
    name,
    capacity,
    room_type,
    building
FROM rooms
WHERE institution_id = '<YOUR_INSTITUTION_ID>'
  AND room_type = 'lab'
ORDER BY room_number;
```

**Expected Output:**
| room_number | name         | capacity | room_type |
|-------------|--------------|----------|-----------|
| L101        | Computer Lab 1 | 40       | lab       |
| L102        | Computer Lab 2 | 40       | lab       |
| L103        | Computer Lab 3 | 30       | lab       |
| L104        | Physics Lab    | 35       | lab       |

**If only 1 lab room:** Multiple labs will conflict - add more lab rooms manually.

---

### Query 3: Verify Generated Timetable Sessions

```sql
-- After timetable generation, check what was actually scheduled
SELECT 
    s.code as subject_code,
    cs.batch,
    r.room_number,
    cs.day_of_week,
    ts.start_time,
    ts.end_time,
    cs.duration_slots,
    CONCAT(t.user.first_name, ' ', t.user.last_name) as teacher
FROM class_sessions cs
JOIN subjects s ON s.id = cs.subject_id
LEFT JOIN rooms r ON r.id = cs.room_id
LEFT JOIN time_slots ts ON ts.id = cs.time_slot_id
LEFT JOIN teachers t ON t.id = cs.teacher_id
WHERE cs.timetable_id = '<YOUR_TIMETABLE_ID>'
ORDER BY s.code, cs.batch, cs.day_of_week;
```

**Expected Output** (showing DSA and OOPS labs with different rooms):
| subject_code | batch | room_number | day_of_week | start_time | end_time | duration_slots |
|--------------|-------|-------------|-------------|------------|----------|-----------------|
| DDCO         | NULL  | L203        | Monday     | 09:00      | 10:00    | 1               |
| DDCO         | B1    | L102        | Tuesday    | 14:00      | 16:00    | 2               |
| DDCO         | B2    | L102        | Wednesday  | 14:00      | 16:00    | 2               |
| **DSA**      | **NULL** | **L203** | **Monday** | **10:00** | **11:00** | **1** |
| **DSA**      | **B1** | **L101** | **Thursday** | **14:00** | **16:00** | **2** |
| **DSA**      | **B2** | **L103** | **Friday** | **14:00** | **16:00** | **2** |
| **OOPS**     | **NULL** | **L203** | **Tuesday** | **10:00** | **11:00** | **1** |
| **OOPS**     | **B1** | **L104** | **Monday** | **14:00** | **16:00** | **2** |
| **OOPS**     | **B2** | **L101** | **Wednesday** | **14:00** | **16:00** | **2** |
| OS           | NULL  | L203       | Wednesday  | 11:20      | 12:20    | 1               |

**✅ Key Indicators of Correct Fix:**
- DSA appears with theory (1 hour) + 2 lab sessions (B1, B2 with 2 hours each)
- OOPS appears with theory (1 hour) + 2 lab sessions (B1, B2 with 2 hours each)
- Labs use DIFFERENT rooms (L101≠L102≠L103≠L104)
- All theory sessions have batch=NULL
- All lab sessions have batch=B1 or B2

---

## API Response Verification

### Endpoint: `POST /api/timetable/generate`

**Request:**
```json
{
  "semester_id": "abc123-semester",
  "num_solutions": 3
}
```

**Response (✅ GOOD - Shows DSA and OOPS):**
```json
{
  "status": "success",
  "message": "Timetables generated successfully",
  "solutions_generated": 1,
  "timetables": [
    {
      "id": "tt-001",
      "name": "Timetable Solution 1",
      "semester_id": "abc123-semester",
      "fitness_score": 95.5,
      "constraint_violations": 0,
      "is_active": true,
      "sessions": [
        {
          "id": "cs-mfc-1",
          "subject_code": "MFC",
          "subject": "Mathematics for CSE",
          "is_lab": false,
          "batch": null,
          "room": "L203",
          "day_of_week": "Monday",
          "start_time": "09:00",
          "end_time": "10:00",
          "teacher": "Dr. Nagabhushana P"
        },
        {
          "id": "cs-dsa-1",
          "subject_code": "DSA",
          "subject": "Data Structures and Algorithms",
          "is_lab": false,
          "batch": null,
          "room": "L203",
          "day_of_week": "Tuesday",
          "start_time": "10:00",
          "end_time": "11:00",
          "teacher": "Dr. DSA Faculty"
        },
        {
          "id": "cs-dsa-lab-b1",
          "subject_code": "DSA",
          "subject": "Data Structures and Algorithms",
          "is_lab": true,
          "batch": "B1",
          "room": "L101",
          "day_of_week": "Thursday",
          "start_time": "14:00",
          "end_time": "16:00",
          "teacher": "Dr. DSA Faculty / Dr. DSA Co-instructor",
          "duration_slots": 2
        },
        {
          "id": "cs-oops-lab-b1",
          "subject_code": "OOPS",
          "subject": "Object-Oriented Programming",
          "is_lab": true,
          "batch": "B1",
          "room": "L102",
          "day_of_week": "Monday",
          "start_time": "14:00",
          "end_time": "16:00",
          "teacher": "Dr. OOPS Faculty / Dr. OOPS Co-instructor",
          "duration_slots": 2
        }
      ]
    }
  ]
}
```

**Response (❌ BAD - Missing DSA and OOPS):**
```json
{
  "status": "error",
  "message": "Failed to generate valid timetable. Constraint violations: Mandatory subject 'DSA' is in curriculum but NOT SCHEDULED in timetable; Mandatory subject 'OOPS' is in curriculum but NOT SCHEDULED in timetable",
  "error": "..."
}
```

---

## Troubleshooting Checklist

### Problem: "Missing DSA" or "Missing OOPS" Error

**Step 1: Check if subjects exist in database**
```sql
SELECT id, code, name, requires_lab 
FROM subjects 
WHERE code IN ('DSA', 'OOPS')
  AND department_id = '<YOUR_DEPT_ID>';
```
- ✅ If found: Continue to Step 2
- ❌ If not found: **Create subjects first**

**Step 2: Check if subjects assigned to section**
```sql
SELECT s.code, s.name
FROM section_subject ss
JOIN subjects s ON s.id = ss.subject_id
WHERE ss.section_id = '<YOUR_SECTION_ID>'
  AND s.code IN ('DSA', 'OOPS');
```
- ✅ If found: Continue to Step 3
- ❌ If not found: **Assign subjects to section** (via CSV import with all subjects)

**Step 3: Check if subjects have teachers assigned**
```sql
SELECT s.code, COUNT(t.id) as teacher_count
FROM subjects s
LEFT JOIN teacher_subject ts ON ts.subject_id = s.id
LEFT JOIN teachers t ON t.id = ts.teacher_id
WHERE s.code IN ('DSA', 'OOPS')
  AND s.department_id = '<YOUR_DEPT_ID>'
GROUP BY s.id;
```
- ✅ If teacher_count > 0: Continue to Step 4
- ❌ If teacher_count = 0: **Assign teachers to subjects**

**Step 4: Check generation logs**
- Re-run generation
- Look for "[CRT] Section has X subjects" - should be 8+, not 5
- If only 5 subjects listed: problem is in database, not code

---

### Problem: "All labs assigned to same room"

**Step 1: Check available lab rooms**
```sql
SELECT COUNT(*) as lab_room_count
FROM rooms
WHERE room_type = 'lab'
  AND institution_id = '<YOUR_INSTITUTION_ID>';
```
- ✅ If count ≥ 2: Continue to Step 2
- ❌ If count < 2: **Add more lab rooms to database**

**Step 2: Check generated timetable**
```sql
SELECT DISTINCT r.room_number, COUNT(*) as lab_count
FROM class_sessions cs
JOIN subjects s ON s.id = cs.subject_id
LEFT JOIN rooms r ON r.id = cs.room_id
WHERE cs.timetable_id = '<YOUR_TIMETABLE_ID>'
  AND s.requires_lab = 1
GROUP BY r.id;
```
- ✅ If different rooms listed: Fix is working!
- ❌ If all same room (e.g., only L101): Continue to Step 3

**Step 3: Check generation logs**
- Look for "Scheduled lab X batch Y → " lines
- Should show different rooms (L101, L102, L103, etc.)
- If same room repeated: Likely not enough slots in other rooms

---

### Problem: "Validation failing" with unclear error

**Step 1: Check API error message**
```
Error message should contain one of:
- "Mandatory subject 'DSA' is in curriculum but NOT SCHEDULED"
- "Subject X: need Yh, got Zh" (frequency mismatch)
- "Lab X: missing batch information"
- "Faculty X double-booked on Day"
- "Room X double-booked on Day"
```

**Step 2: Based on error, check:**

**If mandatory subject error:**
→ Use "Missing DSA/OOPS troubleshooting" above

**If frequency mismatch:**
```sql
-- Check if subject appears in curriculum with correct hours
SELECT code, hours_per_week, requires_lab
FROM subjects
WHERE code = 'X_FROM_ERROR_MESSAGE';
```

**If batch information error:**
```sql
-- Check lab sessions have batch assigned
SELECT cs.id, s.code, cs.batch, cs.duration_slots
FROM class_sessions cs
JOIN subjects s ON s.id = cs.subject_id
WHERE cs.timetable_id = '<TIMETABLE_ID>'
  AND s.requires_lab = 1
  AND cs.batch IS NULL;
```
- Should return 0 rows
- If returns rows: Batch isn't being set properly

**If faculty double-booked:**
```sql
-- Find the conflict
SELECT t.employee_id, cs.day_of_week, ts.start_time, 
       GROUP_CONCAT(s.code) as subjects
FROM class_sessions cs
JOIN teachers t ON t.id = cs.teacher_id
JOIN subjects s ON s.id = cs.subject_id
JOIN time_slots ts ON ts.id = cs.time_slot_id
WHERE cs.timetable_id = '<TIMETABLE_ID>'
GROUP BY t.id, cs.day_of_week, ts.id
HAVING COUNT(*) > 1;
```
- Reduce teacher workload or add teachers

**If room conflict:**
```sql
-- Find room double-booking
SELECT r.room_number, cs.day_of_week, ts.start_time,
       GROUP_CONCAT(s.code) as subjects, COUNT(*) as session_count
FROM class_sessions cs
JOIN rooms r ON r.id = cs.room_id
JOIN subjects s ON s.id = cs.subject_id
JOIN time_slots ts ON ts.id = cs.time_slot_id
WHERE cs.timetable_id = '<TIMETABLE_ID>'
GROUP BY r.id, cs.day_of_week, ts.id
HAVING COUNT(*) > 1;
```
- Add more time slots or rooms

---

## Deployment Checklist

Before deploying fixes to production:

- [ ] **Backup database** backup before testing
- [ ] **Test with sample semester** (try generating timetable)
- [ ] **Check logs** for all subjects being listed
- [ ] **Verify DSA & OOPS** in generated timetable
- [ ] **Verify multiple lab rooms** used for different labs
- [ ] **Test with all semesters** not just one
- [ ] **Monitor first generation** in production
- [ ] **Keep old timetables** for rollback if needed

---

## Quick Reference: File Locations

```
Backend Generator:
  backend/timetable/generator.py
  - _prepare_class_sessions()      [Fixed to include all subjects]
  - _build_timetable_plan()         [Fixed for smart room allocation]
  - _check_mandatory_subjects()     [NEW: validates DSA/OOPS]

Database Models:
  backend/models/db_models.py
  - Subject.requires_lab            [Distinguishes theory vs lab]
  - Section.subjects                [Must contain ALL subjects]

Imports/Logs:
  backend/timetable/generator.py   [Line 1-30: imports]
                                   [Enhanced logging throughout]

Frontend (No changes needed):
  frontend/src/pages/Dashboard.js   [Already updated to show room info]
  frontend/src/lib/exportTimetable.js [Already updated to remove dashes]
```

---

## Success Indicators

✅ **Generator is working correctly if:**
1. Logs show all subjects (8+) not just 5
2. DSA appears both in theory and lab sessions
3. OOPS appears both in theory and lab sessions
4. Each lab batch (B1, B2) gets different room
5. Validation passes with no errors
6. "Timetable generated successfully" message displayed
7. Timetable contains all expected subjects and labs

❌ **Still broken if:**
1. Logs show only 5 subjects
2. DSA or OOPS completely missing
3. All labs in same room (L101)
4. Validation fails with missing subject error
5. Error message about constraint violations

---

## Still Need Help?

Check backend logs first:
```bash
# If running via Docker:
docker logs <backend_container> | grep "\[CRT\]"

# If running locally:
tail -f /path/to/log/file | grep "\[CRT\]"
```

All critical logging starts with `[CRT]` prefix for easy filtering.
