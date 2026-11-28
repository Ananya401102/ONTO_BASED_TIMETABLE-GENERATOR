import pandas as pd
import sys

# Read CSV
df = pd.read_csv('Ontology_Timetable_Dataset.csv')

print("=" * 80)
print("DATASET ANALYSIS")
print("=" * 80)
print(f"\nDataset shape: {df.shape} (rows, columns)")
print(f"\nColumn names:\n{df.columns.tolist()}")

print("\n" + "=" * 80)
print("FIRST 10 ROWS:")
print("=" * 80)
print(df.head(10).to_string())

if 'Semester' in df.columns:
    print("\n" + "=" * 80)
    print("UNIQUE SEMESTERS:")
    print("=" * 80)
    for sem in sorted(df['Semester'].unique()):
        count = len(df[df['Semester'] == sem])
        print(f"  {sem}: {count} records")

if 'Subject' in df.columns:
    print("\n" + "=" * 80)
    print("ALL UNIQUE SUBJECTS:")
    print("=" * 80)
    subjects = sorted(df['Subject'].unique())
    for i, s in enumerate(subjects, 1):
        sem = df[df['Subject'] == s]['Semester'].iloc[0] if len(df[df['Subject'] == s]) > 0 else "?"
        print(f"  {i:2}. {s:30} (Sem: {sem})")
    print(f"\nTotal unique subjects: {len(subjects)}")

# Check for DSA and OOPS specifically
print("\n" + "=" * 80)
print("DSA & OOPS SEARCH:")
print("=" * 80)
for keyword in ['DSA', 'Data Structure', 'Object', 'OOP', 'OOPS', 'Java']:
    matches = df[df['Subject'].str.contains(keyword, case=False, na=False)]
    if len(matches) > 0:
        print(f"\nMatches for '{keyword}':")
        for idx, row in matches.iterrows():
            print(f"  {row.get('Subject', 'N/A'):40} | Sem: {row.get('Semester', 'N/A')} | Faculty: {row.get('Faculty', 'N/A')}")

# Check for LAB subjects
print("\n" + "=" * 80)
print("LAB SUBJECTS SEARCH:")
print("=" * 80)
lab_matches = df[df['Subject'].str.contains('Lab|Laboratory', case=False, na=False)]
if len(lab_matches) > 0:
    print(f"Found {len(lab_matches)} lab-related entries:")
    for idx, row in lab_matches.iterrows():
        print(f"  {row.get('Subject', 'N/A'):40} | Sem: {row.get('Semester', 'N/A')} | Faculty: {row.get('Faculty', 'N/A')}")
else:
    print("No lab subjects found in Subject column")

# Check all columns for lab-related data
print(f"\nAll columns: {df.columns.tolist()}")
if 'Lab_Hours' in df.columns or 'Lab' in df.columns or 'Laboratory' in df.columns:
    print("Lab-related columns found:")
    for col in df.columns:
        if 'lab' in col.lower():
            print(f"  Column: {col}")
            print(f"  Sample values: {df[col].unique()[:5]}")

print("\n" + "=" * 80)
print("SEMESTER 3 SUBJECTS & LABS:")
print("=" * 80)
sem3 = df[df['Semester'] == 3]
if len(sem3) > 0:
    print(f"Found {len(sem3)} records for Semester 3")
    print("\nSubjects in Semester 3:")
    for subject in sorted(sem3['Subject'].unique()):
        count = len(sem3[sem3['Subject'] == subject])
        print(f"  {subject:40} ({count} records)")
else:
    print("No records found for Semester 3")
    print(f"Available semesters: {sorted(df['Semester'].unique().tolist())}")
