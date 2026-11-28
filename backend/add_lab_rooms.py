"""
Add lab rooms to database to fix timetable generation.

This script adds the missing lab rooms that are required for:
- DSA Lab scheduling
- OOPS Lab scheduling  
- Python Lab scheduling
- All other require_lab=True subjects
"""
import logging
import sys
from app import create_app, db
from models.db_models import Room, Department

logging.basicConfig(level=logging.INFO, format='%(levelname)-8s | %(message)s')
logger = logging.getLogger(__name__)

app = create_app()

with app.app_context():
    logger.info("="*80)
    logger.info("ADDING LAB ROOMS TO DATABASE")
    logger.info("="*80)
    
    # Get institution (assuming first one or get from config)
    dept = Department.query.first()
    if not dept:
        logger.error("❌ No departments found! Cannot add rooms.")
        sys.exit(1)
    
    institution_id = dept.institution_id
    logger.info(f"\n✅ Found Institution ID: {institution_id}")
    
    # Define lab rooms to add
    lab_rooms = [
        {'room_number': 'Lab-01', 'capacity': 30, 'description': 'Laboratory 01 - DSA/OOPS'},
        {'room_number': 'Lab-02', 'capacity': 30, 'description': 'Laboratory 02 - DSA/OOPS'},
        {'room_number': 'Lab-03', 'capacity': 30, 'description': 'Laboratory 03 - Python/Others'},
        {'room_number': 'Lab-04', 'capacity': 30, 'description': 'Laboratory 04 - Python/Others'},
    ]
    
    logger.info(f"\nAdding {len(lab_rooms)} lab rooms:")
    
    added_count = 0
    for lab_config in lab_rooms:
        # Check if room already exists
        existing = Room.query.filter_by(
            institution_id=institution_id,
            room_number=lab_config['room_number']
        ).first()
        
        if existing:
            logger.warning(f"  ⚠️  {lab_config['room_number']} already exists, skipping")
            continue
        
        # Create new room
        room = Room(
            name=lab_config['room_number'],  # Add name field
            room_number=lab_config['room_number'],
            room_type='lab',  # CRITICAL: Must be 'lab' not 'lecture'
            capacity=lab_config['capacity'],
            institution_id=institution_id,
            floor=1,
            building='Laboratory Building',
            has_computers=True,  # Lab rooms typically have computers
            has_projector=False  # Labs don't need projectors
        )
        
        db.session.add(room)
        logger.info(f"  ✅ Added: {lab_config['room_number']} (capacity: {lab_config['capacity']})")
        added_count += 1
    
    if added_count > 0:
        db.session.commit()
        logger.info(f"\n✅ Successfully added {added_count} lab rooms")
        
        # Verify
        lab_rooms_count = Room.query.filter_by(
            institution_id=institution_id,
            room_type='lab'
        ).count()
        
        lecture_rooms_count = Room.query.filter_by(
            institution_id=institution_id,
            room_type='lecture'
        ).count()
        
        logger.info(f"\n📊 Updated Room Configuration:")
        logger.info(f"   Lecture Rooms: {lecture_rooms_count}")
        logger.info(f"   Lab Rooms: {lab_rooms_count} ← NOW AVAILABLE!")
        
        logger.info("\n" + "="*80)
        logger.info("NEXT STEP: Run timetable generator again")
        logger.info("The generator will now successfully schedule:")
        logger.info("  ✓ DSA (BCS304) + DSA Lab (BCSL305)")
        logger.info("  ✓ OOPS (BCS306A) - Lab sessions")
        logger.info("  ✓ Python Lab (BCS358D)")
        logger.info("  ✓ All other lab subjects")
        logger.info("="*80)
    else:
        logger.info("\n✅ No changes needed - all lab rooms already exist")
        
        # Still show current status
        lab_rooms_count = Room.query.filter_by(
            institution_id=institution_id,
            room_type='lab'
        ).count()
        
        lecture_rooms_count = Room.query.filter_by(
            institution_id=institution_id,
            room_type='lecture'
        ).count()
        
        logger.info(f"\n📊 Current Room Configuration:")
        logger.info(f"   Lecture Rooms: {lecture_rooms_count}")
        logger.info(f"   Lab Rooms: {lab_rooms_count}")
