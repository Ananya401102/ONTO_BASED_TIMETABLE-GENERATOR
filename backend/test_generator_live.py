"""
Test the actual generator with real database to see why DSA/OOPS/labs aren't scheduling.
"""
import logging
import sys
from app import create_app, db
from models.db_models import Semester, Subject, Section, Room

# Enable detailed logging
logging.basicConfig(level=logging.DEBUG, format='%(levelname)-8s | %(name)s | %(message)s')
logger = logging.getLogger(__name__)

app = create_app()

with app.app_context():
    logger.info("="*80)
    logger.info("GENERATOR DEBUG TEST")
    logger.info("="*80)
    
    # Check database state BEFORE generation
    semester = Semester.query.filter_by(name='3').first()
    if not semester:
        logger.error("❌ Semester 3 not found!")
        sys.exit(1)
    
    logger.info(f"\n✅ Found Semester: {semester.name} (ID: {semester.id})")
    logger.info(f"   Sections: {len(semester.sections or [])}")
    
    # Check all subjects and required_lab status
    logger.info("\n📋 CHECKING ALL SUBJECTS IN DATABASE:")
    for section in semester.sections:
        logger.info(f"\n   Section {section.name}:")
        for subject in section.subjects:
            requires_lab = getattr(subject, 'requires_lab', False)
            logger.info(f"     • {subject.code}: {subject.name}")
            logger.info(f"       - hours_per_week: {subject.hours_per_week}")
            logger.info(f"       - requires_lab: {requires_lab}")
            logger.info(f"       - teachers: {len(subject.teachers or [])}")
    
    # Check lab rooms
    logger.info("\n🚪 CHECKING AVAILABLE ROOMS:")
    all_rooms = Room.query.all()
    lab_rooms = [r for r in all_rooms if r.room_type == 'lab']
    lecture_rooms = [r for r in all_rooms if r.room_type != 'lab']
    
    logger.info(f"   Total rooms: {len(all_rooms)}")
    logger.info(f"   Lecture rooms: {len(lecture_rooms)}")
    for r in lecture_rooms:
        logger.info(f"     • {r.room_number} (type: {r.room_type})")
    logger.info(f"   Lab rooms: {len(lab_rooms)}")
    for r in lab_rooms:
        logger.info(f"     • {r.room_number} (type: {r.room_type})")
    
    # NOW TRY GENERATING
    logger.info("\n" + "="*80)
    logger.info("ATTEMPTING TO GENERATE TIMETABLE...")
    logger.info("="*80 + "\n")
    
    from timetable.generator import TimetableGenerator
    
    try:
        generator = TimetableGenerator(
            institution_id=semester.institution_id,
            semester_id=semester.id
        )
        
        logger.info(f"\nGenerating timetable for {semester.name}/{section.name}...")
        results = generator.generate(num_solutions=1)
        
        logger.info(f"\n✅ SUCCESS! Generated {len(results)} timetable(s)")
        logger.info(f"\nTimetable details:")
        for i, result in enumerate(results):
            logger.info(f"  Solution {i+1}:")
            logger.info(f"    - ID: {result['id']}")
            logger.info(f"    - Sessions: {len(result.get('sessions', []))}")
            
            # Count by subject
            subject_counts = {}
            for session in result.get('sessions', []):
                subj_code = session.get('subject_code', '?')
                subject_counts[subj_code] = subject_counts.get(subj_code, 0) + 1
            
            logger.info(f"    - Subject breakdown:")
            for subj_code in sorted(subject_counts.keys()):
                count = subject_counts[subj_code]
                is_lab = "LAB" if any("LAB" in str(s.get('batch', '')).upper() or 
                                      s.get('duration_slots') == 2 
                                      for s in result['sessions'] 
                                      if s.get('subject_code') == subj_code) else ""
                logger.info(f"        {subj_code}: {count} sessions {is_lab}")
    
    except Exception as e:
        logger.error(f"\n❌ GENERATION FAILED!")
        logger.error(f"   Error: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()

logger.info("\n" + "="*80)
logger.info("TEST COMPLETE")
logger.info("="*80)
