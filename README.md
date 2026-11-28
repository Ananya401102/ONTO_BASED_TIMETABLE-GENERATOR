# 🎓 Ontology-Based Academic Timetable Generator

An intelligent academic timetable generation system designed to simplify college and university scheduling. The system uses ontology-based knowledge representation and a Genetic Algorithm to help generate academic timetables while considering teachers, subjects, classrooms, sections, and scheduling constraints.

🔗 **GitHub Repository:** [ONTO_BASED_TIMETABLE-GENERATOR](https://github.com/Ananya401102/ONTO_BASED_TIMETABLE-GENERATOR)

## ✨ Features

- 🔐 Secure login and authentication
- 🏫 Institution and department management
- 👩‍🏫 Teacher and subject management
- 🎓 Semester and section management
- 🏢 Classroom and room management
- 🧬 Automated timetable generation using a Genetic Algorithm
- 🧠 Ontology-based academic knowledge representation
- 📅 Academic time-slot and availability management
- 📊 Timetable viewing and management
- 📥 CSV and Excel data import support
- 🔄 Teacher substitution management
- 📝 Audit logging and timetable-related records

## 🛠️ Technologies Used

| Component | Technology |
|---|---|
| Frontend | React.js, JavaScript, CSS |
| Backend | Python, Flask |
| Database | SQLite for local development |
| Scheduling Algorithm | Genetic Algorithm |
| Ontology | OWL, RDF-based ontology |
| API | REST API |

## 📁 Project Structure

```text
ONTO_BASED_TIMETABLE-GENERATOR/
│
├── backend/
│   ├── api/                 # Backend API routes
│   ├── models/               # Database models
│   ├── ontology/              # Ontology files and engine
│   ├── genetic_algorithm/     # Genetic Algorithm implementation
│   ├── timetable/             # Timetable generation logic
│   ├── csv_handler/           # CSV and Excel import utilities
│   ├── migrations/            # Database migrations
│   ├── app.py                 # Flask application entry point
│   └── requirements.txt        # Python dependencies
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/        # Reusable UI components
│   │   ├── pages/             # Application pages
│   │   ├── lib/               # API and utility functions
│   │   └── styles/            # CSS styles
│   └── package.json            # Frontend dependencies
│
├── setup_database.py           # Database setup script
├── docker-compose.yml
├── .gitignore
└── README.md
```

## ⚙️ Installation and Setup

### Prerequisites

Install the following:

- Python 3.11 or later
- Node.js and npm
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/Ananya401102/ONTO_BASED_TIMETABLE-GENERATOR.git
cd ONTO_BASED_TIMETABLE-GENERATOR
```

### 2. Set Up the Backend

Create and activate a Python virtual environment.

**Windows PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install the backend dependencies:

```powershell
python -m pip install -r .\backend\requirements.txt
```

### 3. Configure the Database

For local development, the application can use SQLite.

From the project root, run:

```powershell
python setup_database.py
```

If the database setup script requires configuration, follow the settings defined in the project.

### 4. Start the Backend

```powershell
cd backend
$env:DATABASE_URL="sqlite:///onto_dev.db"
python app.py
```

The backend should run at:

```text
http://127.0.0.1:5000
```

Keep the backend terminal running.

### 5. Set Up the Frontend

Open a **new terminal** in the project root:

```powershell
cd frontend
npm install
npm start
```

The frontend should open at:

```text
http://localhost:3000
```

## 🚀 How to Use

1. Start the backend and frontend servers.
2. Open the application in your browser.
3. Log in using your institution's account credentials.
4. Manage academic information such as teachers, subjects, sections, and rooms.
5. Configure academic time slots and scheduling requirements.
6. Generate the timetable using the timetable generation module.
7. View and manage the generated timetable.

## 🧬 Timetable Generation

The system uses a Genetic Algorithm to search for suitable timetable arrangements based on academic scheduling requirements.

The scheduling process considers resources such as:

- Teachers
- Subjects
- Student sections
- Classrooms
- Time slots
- Availability and scheduling constraints

The ontology component represents academic entities and their relationships, supporting structured academic knowledge and timetable-related reasoning.

## 🔒 Security Notes

- Do not commit passwords, API keys, or environment files.
- Use strong credentials when deploying the application.
- Configure production database and security settings before deployment.
- The local development database is excluded from Git.

## 🔮 Future Improvements

- Cloud deployment
- Advanced timetable optimization
- Improved timetable analytics
- More flexible scheduling constraints
- Enhanced reporting and export options
- Additional ontology-based reasoning capabilities

## 👥 Contributors

Developed as an academic project focused on ontology-based knowledge representation and automated academic timetable generation.

## 📄 License

This project is intended for academic and educational purposes. Add an appropriate license if you plan to distribute or reuse the project publicly.
