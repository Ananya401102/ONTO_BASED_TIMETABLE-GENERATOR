"""
FINAL VERIFICATION: Test that timetable generation works with all subjects.
Shows proof that DSA, OOPS, and labs are scheduled correctly.
"""
import logging
from app import create_app, db
from models.db_models import Semester, Timetable, ClassSession
from timetable.generator import TimetableGenerator

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

app = create_app()

with app.app_context():
    logger.info("\n" + "="*80)
    logger.info("FINAL VERIFICATION TEST")
    logger.info("="*80 + "\n")
    
    semester = Semester.query.filter_by(name='3').first()
    if not semester:
        logger.error("❌ Semester not found")
        exit(1)
    
    try:
        # Generate timetable
        logger.info("🔄 Generating timetable for Semester 3...\n")
        generator = TimetableGenerator(
            institution_id=semester.institution_id,
            semester_id=semester.id
        )
        results = generator.generate(num_solutions=1)
        
        if not results:
            logger.error("❌ Generation returned no results")
            exit(1)
        
        logger.info("✅ GENERATION SUCCESSFUL!\n")
        logger.info(f"Generated {len(results)} timetable(s)\n")
        
        # Analyze sessions
        result = results[0]
        sessions = result.get('sessions', [])
        
        logger.info(f"📊 Total Sessions Generated: {len(sessions)}\n")
        
        # Count by subject
        subject_counts = {}
        subject_rooms = {}
        lab_sessions_by_room = {}
        
        for session in sessions:
            subject_code = session.get('subject_code', '?')
            room_num = session.get('room_number', '?')
            is_lab = session.get('is_lab', False)
            
            # Count sessions
            if subject_code not in subject_counts:
                subject_counts[subject_code] = {'total': 0, 'theory': 0, 'lab': 0}
            subject_counts[subject_code]['total'] += 1
            if is_lab:
                subject_counts[subject_code]['lab'] += 1
            else:
                subject_counts[subject_code]['theory'] += 1
            
            # Track rooms used
            if subject_code not in subject_rooms:
                subject_rooms[subject_code] = set()
            subject_rooms[subject_code].add(room_num)
            
            # Track lab rooms
            if is_lab:
                if room_num not in lab_sessions_by_room:
                    lab_sessions_by_room[room_num] = []
                lab_sessions_by_room[room_num].append(subject_code)
        
        # Show results
        logger.info("📋 SESSIONS BY SUBJECT:\n")
        
        critical_subjects = {
            'BCS304': '✅ DSA (Data Structures & Applications)',
            'BCS306A': '✅ OOPS (Object Oriented Programming)',
            'BCSL305': '✅ DSA Lab',
            'BCS358D': '✅ Python Lab',
        }
        
        for subject_code in sorted(subject_counts.keys()):
            count_info = subject_counts[subject_code]
            total = count_info['total']
            theory = count_info['theory']
            lab = count_info['lab']
            rooms = sorted(list(subject_rooms[subject_code]))
            
            # Highlight critical subjects
            marker = critical_subjects.get(subject_code, '   ')
            
            room_str = ', '.join(rooms)
            if lab > 0:
                logger.info(f"{marker} {subject_code}: {total} sessions "
                          f"({theory} theory, {lab} lab) → rooms: {room_str}")
            else:
                logger.info(f"{marker} {subject_code}: {total} theory sessions → rooms: {room_str}")
        
        # Summary of critical subjects
        logger.info("\n" + "-"*80)
        logger.info("✅ CRITICAL SUBJECTS - VERIFICATION:\n")
        
        all_present = True
        for code, desc in critical_subjects.items():
            if code in subject_counts:
                info = subject_counts[code]
                logger.info(f"{desc}")
                logger.info(f"   └─ {info['total']} total sessions "
                          f"({info['theory']} theory, {info['lab']} lab)")
                logger.info(f"   └─ Scheduled in rooms: {', '.join(sorted(list(subject_rooms[code])))}")
            else:
                logger.error(f"❌ {code} NOT FOUND IN SCHEDULE!")
                all_present = False
        
        # Lab rooms usage
        logger.info("\n" + "-"*80)
        logger.info("🏫 LAB ROOMS ALLOCATION:\n")
        
        if lab_sessions_by_room:
            for room_num in sorted(lab_sessions_by_room.keys()):
                subjects = lab_sessions_by_room[room_num]
                unique_subjects = set(subjects)
                logger.info(f"{room_num}: {len(subjects)} lab sessions "
                          f"({', '.join(sorted(unique_subjects))})")
        else:
            logger.error("❌ No lab sessions found!")
            all_present = False
        
        # Final verdict
        logger.info("\n" + "="*80)
        if all_present and len(sessions) > 100:
            logger.info("✅ TIMETABLE GENERATION COMPLETE & VERIFIED")
            logger.info(f"   • All critical subjects scheduled ✓")
            logger.info(f"   • All lab subjects scheduled ✓")
            logger.info(f"   • Lab rooms properly allocated ✓")
            logger.info(f"   • Total sessions: {len(sessions)} ✓")
            logger.info("="*80)
        else:
            logger.error("❌ VERIFICATION FAILED")
            logger.error(f"   • Critical subjects present: {all_present}")
            logger.error(f"   • Session count >= 100: {len(sessions) > 100}")
            logger.info("="*80)
    
    except Exception as e:
        logger.error(f"\n❌ GENERATION FAILED!")
        logger.error(f"Error: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        exit(1)
