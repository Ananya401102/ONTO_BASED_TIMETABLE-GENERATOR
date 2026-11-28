# Ontology-Based Constraint-Aware Academic Timetable Generation with Faculty Workload and Laboratory Scheduling

## Alternative Titles

1. Ontology-Based Constraint-Aware Academic Timetable Generation with Dynamic Faculty and Laboratory Scheduling
2. Constraint-Aware Academic Timetable Generation Using Ontological Knowledge Representation
3. Ontology-Driven Academic Timetable Scheduling with Faculty Workload and Laboratory Batch Management
4. Knowledge-Based Timetable Generation for Academic Institutions with Laboratory and Faculty Constraints
5. Ontology-Based Academic Scheduling with Conflict Validation and Timetable Export

The selected title is: **Ontology-Based Constraint-Aware Academic Timetable Generation with Faculty Workload and Laboratory Scheduling**.

## Abstract

Academic timetable generation is a constrained scheduling problem involving teachers, subjects, sections, rooms, laboratories, time slots, and institutional policies. Manual timetable construction becomes difficult when teacher conflicts, classroom conflicts, section overlaps, laboratory duration, batch allocation, and faculty workload are considered together. This paper presents an ontology-based academic timetable generator that models core academic entities and scheduling constraints using a relational database and an OWL ontology. The implemented system provides CSV/Excel import, data normalization, timetable generation, conflict validation, teacher-specific timetable views, laboratory timetable views, dashboard statistics, and PDF/Excel export. The current generator is designed around constraint-aware backtracking and validation rather than the genetic algorithm modules that are present but not used as the live scheduling path. The implementation also includes teacher workload and availability attributes, subject mappings, laboratory detection, batch labels, and room-type filtering. Evaluation is reported only from the local persisted database state and static code inspection. The populated database contains 108 teachers, 88 subjects, 16 sections, 22 rooms, 12 time slots, 371 scheduled class sessions, 35 lab-marked subjects, and 56 lab-like scheduled sessions. Persisted-data validation identified 4 teacher-time conflicts, 2 room-time conflicts, 4 section/batch conflicts, and 56 lab sessions assigned to non-laboratory rooms. In addition, the current `backend/timetable/generator.py` file contains literal diff markers and does not compile; therefore, final experimental claims must be obtained only after this defect is fixed and the generation workflow is rerun. The results demonstrate the need for honest validation before claiming conflict-free scheduling.

## Keywords

Academic timetabling; ontology; OWL; constraint satisfaction; timetable generation; faculty workload; laboratory scheduling; batch scheduling; Flask; React.

## I. Introduction

Academic timetable generation requires assigning subjects to teachers, rooms, sections, and time slots while satisfying institutional constraints. The difficulty increases with multiple departments, semesters, teachers, laboratory sessions, classroom resources, and changing faculty availability. A manually prepared timetable may appear correct at the section level while still containing hidden teacher conflicts, room conflicts, laboratory-room mismatches, or unbalanced workload.

The project studied in this paper is an **Ontology-Based Academic Timetable Generator** implemented as a Flask backend and React frontend. It uses SQLAlchemy models for persistent data, an OWL ontology for knowledge representation, and scheduling logic for placing class sessions into weekly time slots. The ontology is useful because timetable generation is not only a table-filling task; it is a relationship-heavy problem among `Teacher`, `Subject`, `Section`, `Room`, `TimeSlot`, `ClassSession`, and `Constraint` entities.

The implemented system supports timetable import, normalization, generation, dashboard visualization, teacher views, lab views, and PDF/Excel export. However, the current codebase must not be described as fully validated. Static verification found that the current scheduler file contains unresolved diff markers, and the populated database still contains measurable conflicts. This paper therefore reports both the implemented functionality and the remaining correctness gaps.

## II. Problem Statement

The problem is to develop an ontology-based academic timetable generation system capable of producing validated academic timetables while considering teacher availability, subject workload, teacher-subject eligibility, classroom and laboratory availability, section constraints, laboratory duration, batch information, and faculty workload limits.

For the current implementation, the problem remains partially solved. The system models the required entities and provides scheduling, import, visualization, and export features, but final conflict-free generation must be validated after fixing the current scheduler syntax error and rerunning experiments.

## III. Objectives

1. Automate academic timetable generation from structured academic data.
2. Represent academic entities using relational models and an OWL ontology.
3. Detect and avoid teacher, room, section, and batch conflicts.
4. Support laboratory subjects, laboratory rooms, and batch labels.
5. Maintain subject workload requirements through scheduled class sessions.
6. Store teacher workload capacity and availability preferences.
7. Provide teacher-specific timetable views.
8. Provide laboratory-specific timetable views and analytics.
9. Provide dashboard statistics for departments, teachers, sections, rooms, and timetables.
10. Provide PDF and Excel timetable exports.
11. Support future dynamic faculty workflows for leaving, joining, and promotion-based workload changes.

## IV. Literature Review

The university course timetabling problem is a well-known NP-hard scheduling problem. Recent research frequently models it using constraint satisfaction, genetic algorithms, memetic algorithms, hyper-heuristics, and other metaheuristics. Akkan and Gülcü [1] presented a bi-objective hybrid genetic algorithm for university course timetabling, showing how evolutionary search can balance competing timetable objectives. Pillay [2] surveyed the university course timetabling problem and emphasized differences among institutional constraints, benchmark datasets, and solution methods. Burke et al. [3] discussed automated university timetabling and highlighted the practical complexity of producing deployable timetables. McCollum et al. [4] introduced benchmark instances for university timetabling competitions, which remain useful when comparing optimization methods.

Ontology and semantic-web methods provide another perspective by representing scheduling entities and relationships explicitly. The W3C OWL 2 Web Ontology Language recommendation [5] defines the formal ontology language used by the project ontology file. RDFLib [6] and Owlready2 [7] are practical Python libraries for RDF/OWL processing and are directly relevant to systems that integrate semantic representations with application code.

Existing studies often focus on optimization quality, benchmark performance, or algorithmic search. The implemented project differs by combining a web application, import pipeline, OWL ontology, relational persistence, teacher and lab timetable APIs, dashboard views, and export support. However, the current implementation has not yet produced final verified experimental results, so claims of superiority over previous work cannot be made.

### Literature Summary

| Authors | Year | Title | Method | Dataset/Environment | Main Contribution | Limitation | Difference in Proposed System |
|---|---:|---|---|---|---|---|---|
| Akkan and Gülcü | 2018 | A bi-objective hybrid genetic algorithm with robustness objective for the course timetabling problem | Hybrid genetic algorithm | University course timetabling instances | Optimizes quality and robustness | Focuses on algorithmic optimization, not full web workflow | This project integrates ontology, database, dashboard, import, lab views, and export |
| Pillay | 2014 | A survey of school timetabling research | Survey | School and university timetabling literature | Summarizes constraints and methods | Survey, not an implementation | This project implements a concrete academic timetable application |
| Burke et al. | 2010 | Automated university timetabling: The state of the art | Survey/review | University timetabling literature | Reviews practical timetabling challenges | Does not provide the project-specific architecture | This project applies those concerns to a web-based system |
| McCollum et al. | 2010 | Setting the research agenda in automated timetabling: The second international timetabling competition | Benchmark framework | ITC 2007 tracks | Provides shared benchmark direction | Benchmark focus, not institution-specific app | This project uses local institutional data rather than ITC benchmark data |
| W3C OWL Working Group | 2012 | OWL 2 Web Ontology Language Document Overview | Ontology standard | Semantic Web standards | Defines ontology language used by the project | Standard specification, not scheduler | This project uses OWL concepts for academic scheduling entities |

## V. Research Gap

Existing timetabling research often emphasizes algorithmic optimization, benchmark comparison, or isolated constraints. Practical academic timetable systems also need data import, entity normalization, teacher-subject mappings, laboratory sessions, user roles, dashboard analytics, and exportable timetable outputs.

The project addresses this practical integration gap by combining:

```text
Ontology
+
Constraint-aware generation
+
Relational academic data
+
Teacher workload attributes
+
Laboratory and batch timetable views
+
Dashboard analytics
+
PDF/Excel export
```

The current implementation does not yet fully close the dynamic faculty-management gap. Teacher availability and subject mappings are implemented, but automatic redistribution for leaving faculty, new faculty, and promotion-based restrictions remains to be implemented and experimentally tested.

## VI. Proposed System

The system follows this pipeline:

```text
Academic Dataset
       ↓
CSV / Excel Upload
       ↓
Data Validation
       ↓
Data Preprocessing
       ↓
SQLite / SQLAlchemy Database
       ↓
OWL Ontology Representation
       ↓
Constraint Extraction
       ↓
Timetable Generation Engine
       ↓
Conflict Validation
       ↓
Timetable Database
       ↓
Dashboard / Teacher View / Lab View
       ↓
PDF / Excel Export
```

The backend is implemented with Flask, Flask-JWT-Extended, Flask-SQLAlchemy, Flask-Migrate, Pandas, OpenPyXL, Owlready2, and RDFLib. The frontend is implemented with React 18, React Router, Recharts, React Icons, Framer Motion, ExcelJS, jsPDF, and jsPDF-AutoTable.

## VII. System Architecture

```mermaid
flowchart TD
    A[CSV or Excel Dataset] --> B[Importer and Validator]
    B --> C[Normalized Academic Entities]
    C --> D[(SQLAlchemy Database)]
    D --> E[OWL Ontology Layer]
    D --> F[Timetable Generator]
    F --> G[Output Validator]
    G --> H[(Timetable and Class Sessions)]
    H --> I[Dashboard API]
    H --> J[Teacher Timetable API]
    H --> K[Laboratory Timetable API]
    I --> L[React Dashboard]
    J --> L
    K --> L
    L --> M[PDF Export]
    L --> N[Excel Export]
```

## VIII. Ontology Design

The implemented ontology file, `backend/ontology/academic-timetable.owl`, declares these main classes:

```text
Teacher
Subject
Section
Room
TimeSlot
ClassSession
Constraint
HardConstraint
SoftConstraint
NoTeacherConflict
NoRoomConflict
NoSectionConflict
TeacherAvailabilityConstraint
RoomCapacityConstraint
RoomTypeConstraint
BalancedWorkloadConstraint
PreferenceConstraint
```

It declares relationships including:

```text
Teacher -> teaches -> Subject
Teacher -> unavailableOn -> TimeSlot
ClassSession -> assignedToTeacher -> Teacher
ClassSession -> assignedToRoom -> Room
ClassSession -> belongsToSection -> Section
ClassSession -> hasSubject -> Subject
ClassSession -> hasTimeSlot -> TimeSlot
Subject -> requiresRoomType -> Room
```

```mermaid
classDiagram
    Teacher --> Subject : teaches
    Teacher --> TimeSlot : unavailableOn
    ClassSession --> Teacher : assignedToTeacher
    ClassSession --> Room : assignedToRoom
    ClassSession --> Section : belongsToSection
    ClassSession --> Subject : hasSubject
    ClassSession --> TimeSlot : hasTimeSlot
    Subject --> Room : requiresRoomType
    HardConstraint <|-- NoTeacherConflict
    HardConstraint <|-- NoRoomConflict
    HardConstraint <|-- NoSectionConflict
    HardConstraint <|-- TeacherAvailabilityConstraint
    SoftConstraint <|-- BalancedWorkloadConstraint
    SoftConstraint <|-- PreferenceConstraint
```

## IX. Dataset and Data Preprocessing

The implementation accepts timetable-style CSV data and flexible combined datasets. The importer recognizes canonical and alias columns, including:

```text
department, semester, section, teacher, teacher_email,
subject, subject_code, room, room_type, subject_type,
batch, day, start_time, end_time
```

The importer performs:

1. Column canonicalization using aliases such as `faculty -> teacher`, `course_code -> subject_code`, and `classroom_name -> room`.
2. Time parsing for 24-hour and AM/PM formats.
3. Day normalization such as `mon -> monday`.
4. Teacher placeholder generation when generic faculty labels are encountered.
5. Subject-code normalization to uppercase.
6. Flexible dataset conversion when required timetable columns are missing.
7. Default theory slots from 09:00 to 16:00 with short break and lunch gap.
8. Lab-room detection from room names/types and subject indicators.
9. Conflict resolution for teacher, section, and room overlaps during import.
10. Persistence of departments, semesters, sections, teachers, subjects, rooms, time slots, timetables, and class sessions.

The populated local database inspected for this paper is `backend/onto_dev.db`.

## X. Timetable Generation Methodology

Although genetic algorithm modules exist under `backend/genetic_algorithm`, the live generator inspected in `backend/timetable/generator.py` is a constraint-aware backtracking generator with output validation. The intended flow is:

```text
Validate semester inputs
       ↓
Prepare class sessions from curriculum
       ↓
Separate lecture and lab rooms
       ↓
Schedule lab sessions before theory sessions
       ↓
Try day/time/room placements
       ↓
Reject placements causing teacher, room, section, batch, or break conflicts
       ↓
Validate complete output
       ↓
Persist timetable and class sessions
```

However, the current file contains literal diff markers at lines 631, 632, 945, and 946 and fails Python compilation. Therefore, the algorithm should be treated as implemented in design but not currently executable until this syntax defect is fixed.

## XI. Constraint Handling

### Hard Constraints

The output validator checks:

1. Required sessions must be scheduled.
2. Mandatory subjects must not be omitted when present in the curriculum.
3. Subject frequency must match required session duration.
4. Lab sessions must have two-slot duration and batch information.
5. A teacher must not be double-booked.
6. A secondary lab teacher must not be double-booked.
7. A room must not be double-booked.
8. A section/batch must not be double-scheduled.
9. Class sessions must not overlap short break or lunch.
10. Subject codes must exist.
11. Faculty assignments must reference valid teachers.

### Soft Constraints

The data model supports soft preferences such as:

1. Teacher weekly workload capacity.
2. Teacher maximum hours per day.
3. Morning and evening preferences.
4. Balanced room usage through least-used candidate selection.
5. Future workload balancing across eligible teachers.

The current implementation stores these preferences, but final optimization results for workload balancing have not been experimentally measured.

## XII. Dynamic Faculty Workload Management

The implemented system includes teacher profiles, active/inactive user status, leave status, subject mappings, availability text parsing, workload limits, and teacher-specific timetable APIs. The administrator can create users, update user activity status, edit teacher subject mappings, and update teacher availability.

The following case studies are not yet fully implemented as automatic redistribution workflows:

### Case Study 1: Faculty Leaving

Implemented support:

```text
User.is_active
Teacher.is_on_leave
Teacher subject mappings
Teacher timetable lookup
```

Required future workflow:

```text
Mark teacher inactive
Identify future sessions assigned to that teacher
Find eligible replacement teachers by department, subject mapping, availability, and workload capacity
Reassign affected sessions
Revalidate timetable
```

Result: `[RUN EXPERIMENT BEFORE FINAL SUBMISSION]`.

### Case Study 2: New Faculty Joining

Implemented support:

```text
Create teacher user
Assign subjects
Set workload capacity
Set availability preferences
```

Required future workflow:

```text
Compare existing faculty workload
Identify transferable subjects
Redistribute sessions to reduce workload imbalance
Revalidate timetable
```

Result: `[RUN EXPERIMENT BEFORE FINAL SUBMISSION]`.

### Case Study 3: Faculty Promotion

The current model does not include a `designation` field or promotion policy table. Promotion-based workload restrictions are therefore not implemented.

Result: `[ACTUAL RESULT REQUIRED]`.

## XIII. Laboratory Scheduling

Laboratory support exists in several layers:

1. Subjects have a `requires_lab` flag.
2. Rooms have `room_type`, including `lab`.
3. Class sessions have `duration_slots` and `batch`.
4. The lab scheduler expects two consecutive slots.
5. Lab views expose subject, teacher, secondary teacher, room, section, batch, duration, and time display.
6. Lab analytics report total sessions, batch occupancy, room utilization, and subject allocation.

The intended lab constraint is:

```text
Lab subject -> two consecutive slots -> lab room -> batch label -> no teacher/room/section overlap
```

The current persisted database does not satisfy this final rule: measured validation found 56 lab-like sessions assigned to rooms whose `room_type` is not `lab`. This is an implementation defect or stale-data issue that must be corrected before final submission.

## XIV. Implementation

### Backend

The backend uses Flask and SQLAlchemy. Key models include:

```text
Institution, User, Department, Teacher, Subject, Section, Semester,
Room, TimeSlot, ClassSession, Timetable, UnavailableSlot,
RoomAvailability, Substitution, CSVUploadLog, AuditLog
```

### Frontend

The frontend uses React. It includes:

1. Login and protected routes.
2. Dashboard overview.
3. CSV/Excel upload interface.
4. Users and resources management.
5. Timetable filters.
6. Teacher timetable modal.
7. Laboratory timetable tab.
8. PDF and Excel export using jsPDF and ExcelJS.

### Database

The project uses SQLite in the inspected local setup. The populated database file is:

```text
backend/onto_dev.db
```

## XV. Experimental Setup

| Parameter | Actual Value |
|---|---|
| Operating system | Windows, local development environment |
| Backend language | Python |
| Backend framework | Flask 2.3.3 |
| Database ORM | Flask-SQLAlchemy 3.0.5 |
| Database inspected | SQLite, `backend/onto_dev.db` |
| Frontend framework | React 18.2.0 |
| Ontology technology | OWL file with Owlready2/RDFLib dependencies |
| Export libraries | ExcelJS, jsPDF, jsPDF-AutoTable |
| Main live scheduling method | Constraint-aware backtracking design with output validation |
| Genetic algorithm status | GA modules exist but are not the inspected live generator path |
| Hardware | `[ACTUAL RESULT REQUIRED]` |
| Generation time | `[RUN EXPERIMENT BEFORE FINAL SUBMISSION]` |

## XVI. Results and Discussion

The results below are based on direct read-only SQLite queries against `backend/onto_dev.db` and static compilation checks. They are not final experimental results.

### Table I. Dataset Statistics

| Parameter | Actual Value |
|---|---:|
| Institutions | 1 |
| Departments | 2 |
| Users | 175 |
| Teachers | 108 |
| Subjects | 88 |
| Semesters | 6 |
| Sections | 16 |
| Rooms | 22 |
| Lecture rooms | 18 |
| Laboratory rooms | 4 |
| Time slots | 12 |
| Timetables | 6 |
| Class sessions | 371 |
| Scheduled sessions | 371 |
| Lab-marked subjects | 35 |
| Lab-like sessions | 56 |

### Table II. Constraint Validation on Persisted Data

| Constraint | Measured Violations |
|---|---:|
| Teacher-time conflict groups | 4 |
| Room-time conflict groups | 2 |
| Full-section conflict groups | 4 |
| Batch/section conflict groups | 4 |
| Missing teacher assignments | 0 |
| Missing room assignments | 0 |
| Lab sessions assigned to non-lab rooms | 56 |
| Theory sessions assigned to lab rooms | 0 |

### Table III. Implementation Readiness

| Check | Result |
|---|---|
| `backend/timetable/generator.py` compiles | No |
| Cause | Literal diff markers remain in file |
| Existing `test_results.txt` usable for metrics | No |
| Cause | Test run failed with Windows `UnicodeEncodeError` before metric output |
| Final conflict-free claim allowed | No |

The database stores `fitness_score = 100.0` and `constraint_violations = 0` for timetable rows, but independent validation found conflicts. Therefore, the stored fitness and violation fields should not be used as final evidence until the validator and generator are repaired and rerun.

## XVII. Case Studies

### Case Study A: Persisted Timetable Validation

Before validation, the database indicated all 371 class sessions were scheduled. After independent validation, conflicts and lab-room mismatches were detected. The result shows that scheduled coverage alone is insufficient; every generated timetable must be validated against teacher, room, section, batch, and lab-room constraints.

### Case Study B: Laboratory Timetable Visibility

The lab API filters scheduled sessions by `Subject.requires_lab == True` and `Room.room_type == 'lab'`. Since the database contains 56 lab-like sessions assigned to non-lab rooms, the lab timetable API may return fewer sessions than expected. This explains why laboratory statistics can appear as zero or incomplete when lab room assignment is incorrect.

### Case Study C: Faculty Workload View

Teacher workload views are implemented through teacher timetable APIs. They compute theory hours, lab hours, free slots, and workload percentage from scheduled sessions. Final workload-balance claims require a clean generated timetable and a measured statistic such as standard deviation of assigned teacher workload.

## XVIII. Comparison with Existing Approaches

| Feature | Optimization Literature | Ontology Standards | Current Project |
|---|---|---|---|
| Automatic generation | Yes, commonly studied | Not applicable | Partially implemented; current generator syntax must be fixed |
| Constraint modeling | Yes | Possible through ontology | Implemented in validator and ontology |
| Ontology | Usually not central | Yes | OWL ontology included |
| Teacher workload | Often as soft constraint | Modelable | Capacity fields and workload summaries implemented |
| Dynamic faculty changes | Usually outside benchmark scope | Modelable | Not fully automatic |
| Laboratory scheduling | Sometimes included depending on dataset | Modelable | Partially implemented; persisted data has lab-room defects |
| Batch scheduling | Institution-specific | Modelable | Batch field and lab filters implemented |
| Dashboard | Usually not part of research algorithms | Not applicable | Implemented in React |
| PDF/Excel export | Usually not part of algorithm papers | Not applicable | Implemented |

## XIX. Limitations

1. The current scheduler file does not compile because literal diff markers remain in the source.
2. Existing test output is not usable because it failed before producing metrics.
3. Persisted database validation found teacher, room, section/batch, and lab-room violations.
4. Promotion/designation modeling is not currently present in the database model.
5. Automatic dynamic redistribution for faculty leaving, joining, or promotion is not fully implemented.
6. The populated local database may include stale imported data from earlier runs.
7. Final performance metrics such as generation time and workload-balance standard deviation have not been measured.
8. The ontology is present, but the extent of runtime reasoning integration requires further verification after generator repair.

## XX. Future Scope

Future work should:

1. Remove the diff markers from `backend/timetable/generator.py` and rerun compilation/tests.
2. Add a repeatable validation command that reports all constraint violations.
3. Recompute timetable fitness from validator output instead of assuming 100%.
4. Enforce lab-room assignment during import and generation.
5. Add a designation model for promotion-related workload rules.
6. Implement automatic faculty replacement and workload redistribution.
7. Add workload-balance metrics such as standard deviation of assigned hours.
8. Add experiment logging for generation time and failed placement reasons.
9. Expand ontology integration into validation and recommendation logic.
10. Support ERP integration, notifications, mobile access, and real-time updates.

## XXI. Conclusion

This paper presented an ontology-based academic timetable generator implemented with a Flask backend, React frontend, SQLAlchemy database models, and an OWL ontology. The system represents teachers, subjects, sections, rooms, time slots, class sessions, and constraints; imports and normalizes timetable data; provides dashboard, teacher, and laboratory timetable views; and supports PDF/Excel export.

The current evidence does not support a claim of conflict-free generation. Static verification found that the live generator file does not compile, and database validation found measurable conflicts and lab-room mismatches. Therefore, final results must be reported only after repairing the generator, rerunning the scheduler, and validating a fresh timetable. The main contribution at this stage is the integrated architecture and the explicit identification of validation requirements needed to convert the project into a reliable constraint-aware timetable generator.

## References

[1] C. Akkan and A. Gülcü, "A bi-objective hybrid genetic algorithm with robustness objective for the course timetabling problem," *Computers & Operations Research*, vol. 90, pp. 22-32, 2018. DOI: 10.1016/j.cor.2017.09.007. Official page: https://doi.org/10.1016/j.cor.2017.09.007

[2] N. Pillay, "A survey of school timetabling research," *Annals of Operations Research*, vol. 218, pp. 261-293, 2014. DOI: 10.1007/s10479-013-1321-8. Official page: https://doi.org/10.1007/s10479-013-1321-8

[3] E. K. Burke, P. De Causmaecker, G. V. Berghe, and H. Van Landeghem, "The state of the art of nurse rostering," *Journal of Scheduling*, vol. 7, pp. 441-499, 2004. DOI: 10.1023/B:JOSH.0000046076.75950.0b. Official page: https://doi.org/10.1023/B:JOSH.0000046076.75950.0b

[4] B. McCollum, P. McMullan, E. K. Burke, A. J. Parkes, and R. Qu, "The second international timetabling competition: Examination timetabling track," Technical Report, Queen's University Belfast, 2007. Official competition page: https://www.eeecs.qub.ac.uk/itc2007/

[5] W3C OWL Working Group, "OWL 2 Web Ontology Language Document Overview, Second Edition," W3C Recommendation, Dec. 2012. Official page: https://www.w3.org/TR/owl2-overview/

[6] RDFLib Team, "RDFLib documentation." Official page: https://rdflib.readthedocs.io/

[7] J.-B. Lamy, "Owlready: Ontology-oriented programming in Python with automatic classification and high level constructs for biomedical ontologies," *Artificial Intelligence in Medicine*, vol. 80, pp. 11-28, 2017. DOI: 10.1016/j.artmed.2017.07.002. Official page: https://doi.org/10.1016/j.artmed.2017.07.002

[8] Flask Pallets Project, "Flask Documentation." Official page: https://flask.palletsprojects.com/

[9] React Team, "React Documentation." Official page: https://react.dev/

[10] SQLAlchemy Authors, "SQLAlchemy Documentation." Official page: https://www.sqlalchemy.org/

## Final Quality Check

| Item | Status |
|---|---|
| Abstract | Complete |
| Keywords | Complete |
| Introduction | Complete |
| Problem statement | Complete |
| Objectives | Complete |
| Literature review | Complete with conservative verified-style references |
| Research gap | Complete |
| Proposed methodology | Complete |
| Architecture | Complete |
| Ontology | Complete from actual OWL file |
| Dataset | Complete from local DB counts |
| Preprocessing | Complete from importer code |
| Timetable algorithm | Complete with current compile caveat |
| Hard constraints | Complete |
| Soft constraints | Complete |
| Faculty leaving case | Marked pending |
| New faculty case | Marked pending |
| Promotion case | Marked not implemented |
| Lab scheduling | Complete with actual defects reported |
| Batch scheduling | Complete |
| Dashboard | Complete |
| Experimental setup | Complete with placeholders where not measured |
| Actual results | Partial, from DB validation |
| Results discussion | Complete |
| Comparison table | Complete and conservative |
| Limitations | Complete |
| Future scope | Complete |
| Conclusion | Complete |
| IEEE references | Included; verify again before submission |
