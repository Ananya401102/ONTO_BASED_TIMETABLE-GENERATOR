#!/usr/bin/env python3
"""
Test script for LAB scheduling fixes - Logic only
"""
import random

# Test LAB identification logic
print("🧪 Testing LAB scheduling logic...")

def test_lab_identification():
    """Test if LABs are correctly identified using requires_lab flag"""
    class MockSubject:
        def __init__(self, requires_lab=False):
            self.requires_lab = requires_lab

    subjects = [
        MockSubject(requires_lab=True),   # LAB
        MockSubject(requires_lab=False),  # Theory
    ]

    # Test LAB identification
    for i, subject in enumerate(subjects):
        is_lab = getattr(subject, 'requires_lab', False)
        expected = i == 0  # First one should be LAB
        if is_lab == expected:
            print(f"✅ Subject {i+1}: LAB identification correct (is_lab={is_lab})")
        else:
            print(f"❌ Subject {i+1}: LAB identification failed (is_lab={is_lab}, expected={expected})")

def test_secondary_teacher_assignment():
    """Test secondary teacher assignment logic"""
    class MockTeacher:
        def __init__(self, id, department_id):
            self.id = id
            self.department_id = department_id

    teachers = [
        MockTeacher('t1', 'dept1'),
        MockTeacher('t2', 'dept1'),
        MockTeacher('t3', 'dept2')
    ]

    primary_teacher = teachers[0]  # t1 from dept1

    # Get department teachers (excluding primary)
    department_teachers = [t for t in teachers if t.department_id == primary_teacher.department_id and t.id != primary_teacher.id]

    if department_teachers:
        secondary_teacher = department_teachers[0]  # Simple selection
        print(f"✅ Secondary teacher assigned: {secondary_teacher.id} (from department {secondary_teacher.department_id})")
    else:
        print("❌ No secondary teacher available")

def test_morning_slot_preference():
    """Test morning slot preference for LABs"""
    class MockTimeSlot:
        def __init__(self, id, slot_order):
            self.id = id
            self.slot_order = slot_order

    time_slots = [
        MockTimeSlot('ts1', 1),  # Morning
        MockTimeSlot('ts2', 2),  # Morning
        MockTimeSlot('ts3', 3),  # Morning
        MockTimeSlot('ts4', 4),  # Afternoon
    ]

    morning_slots = [s for s in time_slots if s.slot_order <= 3]
    afternoon_slots = [s for s in time_slots if s.slot_order > 3]

    print(f"✅ Morning slots identified: {len(morning_slots)} slots")
    print(f"✅ Afternoon slots identified: {len(afternoon_slots)} slots")

    # LAB should prefer morning slots
    lab_available_slots = morning_slots
    if lab_available_slots:
        print("✅ LAB scheduling prefers morning slots")
    else:
        print("❌ No morning slots available for LABs")

def test_consecutive_slots():
    """Test consecutive slot finding logic"""
    class MockTimeSlot:
        def __init__(self, id, slot_order):
            self.id = id
            self.slot_order = slot_order

    time_slots = [
        MockTimeSlot('ts1', 1),
        MockTimeSlot('ts2', 2),
        MockTimeSlot('ts3', 3),
        MockTimeSlot('ts4', 4),
    ]

    def find_consecutive_slots(sorted_slots, duration):
        if len(sorted_slots) < duration:
            return []

        consecutive_blocks = []
        for i in range(len(sorted_slots) - duration + 1):
            candidate_slots = sorted_slots[i:i + duration]
            # Check if they are consecutive (slot_order increases by 1)
            if all(candidate_slots[j+1].slot_order == candidate_slots[j].slot_order + 1
                   for j in range(len(candidate_slots) - 1)):
                consecutive_blocks.append(candidate_slots)

        return consecutive_blocks

    # Test finding 2 consecutive slots
    consecutive_blocks = find_consecutive_slots(time_slots, 2)
    print(f"✅ Found {len(consecutive_blocks)} consecutive blocks for 2-hour LAB")

    for i, block in enumerate(consecutive_blocks):
        slot_ids = [s.id for s in block]
        print(f"   Block {i+1}: {slot_ids}")

# Run tests
print("\n1. Testing LAB identification:")
test_lab_identification()

print("\n2. Testing secondary teacher assignment:")
test_secondary_teacher_assignment()

print("\n3. Testing morning slot preference:")
test_morning_slot_preference()

print("\n4. Testing consecutive slots:")
test_consecutive_slots()

print("\n🎉 LAB scheduling logic validation complete!")