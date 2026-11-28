#!/usr/bin/env python3
"""
Database Setup Script for Timetable Testing

Creates:
1. Lab rooms in database
2. Properly initialized class sessions with batch info
3. Test data for CSE 3, 5, 7
"""

import sys
from pathlib import Path

backend_path = Path(__file__).parent / 'backend'
sys.path.insert(0, str(backend_path))

def setup_database():
    """Setup database with required test data."""
    from app import create_app
    
    app = create_app()
    with app.app_context():
        from extensions import db
        from models.db_models import Institution, Room, TimeSlot, ClassSession, Subject, Section
        
        print("\n" + "="*70)
        print("DATABASE SETUP & FIXES")
        print("="*70)
        
        # 1. Add lab rooms
        print("\n▶ Adding lab rooms...")
        institution = Institution.query.first()
        if not institution:
            print("✗ No institution found")
            return False
        
        lab_room_numbers = ['L1-10', 'L2-11', 'L3-13']
        for room_num in lab_room_numbers:
            existing = Room.query.filter_by(
                institution_id=institution.id,
                room_number=room_num
            ).first()
            
            if existing:
                # Fix room type if needed
                if existing.room_type != 'lab':
                    print(f"  Fixing room type for {room_num}: lecture → lab")
                    existing.room_type = 'lab'
                    existing.capacity = 30
                    db.session.add(existing)
            else:
                # Create new lab room
                lab_room = Room(
                    institution_id=institution.id,
                    name=f'Lab {room_num}',
                    room_number=room_num,
                    room_type='lab',
                    capacity=30,
                    building='Lab Block',
                    floor=int(room_num[1]) if room_num[1].isdigit() else 1
                )
                db.session.add(lab_room)
                print(f"  ✓ Created lab room: {room_num}")
        
        db.session.commit()
        print(f"✓ Lab rooms ready ({len(lab_room_numbers)} rooms)")
        
        # 2. Fix/create class sessions with batch info
        print("\n▶ Fixing class sessions with batch information...")
        
        sessions_fixed = 0
        for section in Section.query.all():
            for subject in section.subjects:
                if subject.requires_lab:
                    # Find existing lab sessions for this subject+section
                    existing_labs = ClassSession.query.filter_by(
                        subject_id=subject.id,
                        section_id=section.id,
                        duration_slots=2
                    ).all()
                    
                    # Ensure 2 batch sessions
                    batches_needed = 2
                    
                    # Remove extras if exists
                    for session in existing_labs[batches_needed:]:
                        db.session.delete(session)
                    
                    # Ensure we have enough batches
                    while len(existing_labs) < batches_needed:
                        batch_idx = len(existing_labs) + 1
                        new_session = ClassSession(
                            subject_id=subject.id,
                            section_id=section.id,
                            teacher_id=subject.teachers[0].id if subject.teachers else None,
                            secondary_teacher_id=subject.teachers[1].id if len(subject.teachers) > 1 else None,
                            batch=f'B{batch_idx}',
                            duration_slots=2,
                            is_scheduled=False
                        )
                        db.session.add(new_session)
                        existing_labs.append(new_session)
                        sessions_fixed += 1
                    
                    # Update batch names
                    for idx, session in enumerate(existing_labs[:batches_needed]):
                        expected_batch = f'B{idx + 1}'
                        if session.batch != expected_batch:
                            print(f"  Fixing {subject.code} batch: empty → {expected_batch}")
                            session.batch = expected_batch
                            db.session.add(session)
                            sessions_fixed += 1
        
        db.session.commit()
        print(f"✓ Class sessions fixed ({sessions_fixed} sessions updated)")
        
        # 3. Verify data
        print("\n▶ Verifying data integrity...")
        
        lab_rooms = Room.query.filter_by(room_type='lab').count()
        print(f"  ✓ Lab rooms: {lab_rooms}")
        
        lab_sessions = ClassSession.query.filter_by(duration_slots=2).count()
        print(f"  ✓ Lab sessions: {lab_sessions}")
        
        # Check batch population
        missing_batch = ClassSession.query.filter(
            (ClassSession.batch == '') | (ClassSession.batch == None),
            ClassSession.duration_slots == 2
        ).count()
        
        if missing_batch > 0:
            print(f"  ✗ {missing_batch} lab sessions still missing batch")
            return False
        else:
            print(f"  ✓ All lab sessions have batch information")
        
        # Check time slots
        time_slots = TimeSlot.query.filter_by(institution_id=institution.id).count()
        print(f"  ✓ Time slots: {time_slots}")
        
        print("\n" + "="*70)
        print("✓ DATABASE SETUP COMPLETE")
        print("="*70 + "\n")
        
        return True


if __name__ == '__main__':
    success = setup_database()
    sys.exit(0 if success else 1)
