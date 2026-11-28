#!/usr/bin/env python3
"""Analyze database content to find DSA, OOPS, and lab subjects."""

import sys
sys.path.insert(0, '.')

from app import create_app
from models.db_models import Subject, Semester, Section, Teacher, Room, ClassSession
from extensions import db

app = create_app()

with app.app_context():
    print("=" * 110)
    print("DATABASE CONTENT ANALYSIS - CRITICAL ROOT CAUSE INVESTIGATION")
    print("=" * 110)
    
    # All subjects
    all_subjects = Subject.query.all()
    print(f"\n✓ TOTAL SUBJECTS IN DATABASE: {len(all_subjects)}")
    print("\nAll Subjects (sorted by code):")
    print("-" * 110)
    print(f"{'Code':<20} {'Name':<50} {'Hours/W':<10} {'Lab?':<6} {'Dept':<15}")
    print("-" * 110)
    
    dsa_found = False
    oops_found = False
    lab_subjects = []
    
    for subj in sorted(all_subjects, key=lambda s: s.code.lower()):
        dept_name = subj.department.name if subj.department else "Unknown"
        print(f"{subj.code:<20} {subj.name:<50} {str(subj.hours_per_week):<10} {str(getattr(subj, 'requires_lab', False)):<6} {dept_name:<15}")
        
        if 'dsa' in subj.code.lower() or 'data structure' in subj.name.lower():
            dsa_found = True
            print(" " * 110 + " ↑ DSA FOUND")
        if 'oops' in subj.code.lower() or 'oop' in subj.code.lower() or 'object' in subj.name.lower():
            oops_found = True
            print(" " * 110 + " ↑ OOPS FOUND")
        if 'lab' in subj.code.lower() or 'lab' in subj.name.lower():
            lab_subjects.append(subj)
    
    print("\n" + "=" * 110)
    print("CRITICAL STATUS CHECK:")
    print("=" * 110)
    print(f"DSA Subjects Found:  {'✓ YES' if dsa_found else '✗ NO':<30}")
    print(f"OOPS Subjects Found: {'✓ YES' if oops_found else '✗ NO':<30}")
    print(f"Lab Subjects Found:  ✓ {len(lab_subjects)} lab-related subjects")
    
    if lab_subjects:
        print("\nLab Subjects:")
        for ls in lab_subjects:
            print(f"  - {ls.code}: {ls.name}")
    
    # Check semesters and sections
    semesters = Semester.query.all()
    print(f"\n" + "=" * 110)
    print(f"SEMESTER & SECTION MAPPING ({len(semesters)} semesters):")
    print("=" * 110)
    
    for sem in sorted(semesters, key=lambda s: s.semester_number):
        print(f"\n📚 {sem.name} (Sem #{sem.semester_number}, ID: {sem.id[:8]}...)")
        
        for section in sem.sections:
            subj_count = len(section.subjects)
            print(f"   └─ {section.name}: {subj_count} subjects")
            
            # Show all subjects in this section
            for s in sorted(section.subjects, key=lambda x: x.code):
                is_dsa = "🔴 DSA" if 'dsa' in s.code.lower() or 'data structure' in s.name.lower() else ""
                is_oops = "🔴 OOPS" if 'oops' in s.code.lower() or 'oop' in s.code.lower() else ""
                is_lab = f"(Lab: {s.requires_lab})" if s.requires_lab else ""
                
                marker = f" {is_dsa}{is_oops}".strip()
                if marker:
                    marker = f" ← {marker}"
                
                print(f"      • {s.code:<15} {s.name:<45} {is_lab}{marker}")
    
    # Check rooms
    rooms = Room.query.all()
    print(f"\n" + "=" * 110)
    print(f"ROOMS AVAILABLE ({len(rooms)} total):")
    print("=" * 110)
    lecture_rooms = [r for r in rooms if r.room_type != 'lab']
    lab_rooms = [r for r in rooms if r.room_type == 'lab']
    
    print(f"\n📊 Lecture Rooms ({len(lecture_rooms)}):")
    for r in lecture_rooms:
        print(f"  - {r.room_number:<10} {r.name:<40} Cap: {r.capacity}")
    
    print(f"\n🧪 Lab Rooms ({len(lab_rooms)}):")
    for r in lab_rooms:
        print(f"  - {r.room_number:<10} {r.name:<40} Cap: {r.capacity}")
    
    # Check for existing class sessions (to see what was previously scheduled)
    sessions = ClassSession.query.all()
    print(f"\n" + "=" * 110)
    print(f"EXISTING CLASS SESSIONS: {len(sessions)}")
    print("=" * 110)
    
    if sessions:
        # Group by subject
        by_subject = {}
        by_room = {}
        for session in sessions:
            subj_code = session.subject.code if session.subject else "?"
            room_num = session.room.room_number if session.room else "?"
            
            if subj_code not in by_subject:
                by_subject[subj_code] = []
            by_subject[subj_code].append(session)
            
            if room_num not in by_room:
                by_room[room_num] = 0
            by_room[room_num] += 1
        
        print(f"\nSessions by Subject Code:")
        for code in sorted(by_subject.keys()):
            count = len(by_subject[code])
            print(f"  {code:<15} {count:>3} sessions")
        
        print(f"\nSessions by Room:")
        for room in sorted(by_room.keys()):
            count = by_room[room]
            print(f"  {room:<10} {count:>3} sessions")
            if count > 5 and room == "L101":
                print(f"           ⚠️  ALERT: Many sessions in {room} - possible hardcoding!")

print("\n✓ Analysis complete!")
