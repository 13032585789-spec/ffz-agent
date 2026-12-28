"""Names of tabs, columns and allowed values. These match the candidate sheet."""

TAB_CANDIDATES = "Candidates"
TAB_EVIDENCE = "Evidence"
TAB_LOG = "Search log"
TAB_CONFIG = "Config"
TAB_RULES = "Rules"
TAB_QUESTIONNAIRE = "Questionnaire"

CANDIDATE_COLS = [
    "Candidate", "Place", "Type", "Status", "Tentative category",
    "Q1 Extraction", "Q2 Electricity", "Q3 Heating", "Q4 Fossil appliances",
    "Q5 Fossil vehicles", "Q6 Cooking", "Q7 Backup",
    "Still to ask", "Evidence", "Source 1", "Source 2", "Round", "Region",
]
EVIDENCE_COLS = [
    "Candidate", "Question", "Fuel", "Answer", "Evidence level",
    "Excerpt or figure (own words, with year)", "Source", "Recorded by", "Date",
    "Round", "Found via query", "Checked by a person", "Note",
]
LOG_COLS = ["Date", "Round", "Queries used", "New rows", "Next query ideas"]

QUESTIONS = [
    ("Q1", "Q1 Extraction", "Does the zone extract oil, gas or coal?"),
    ("Q2", "Q2 Electricity", "Does it use oil, gas or coal for electricity, counting imported or grid power?"),
    ("Q3", "Q3 Heating", "Does it use oil, gas or coal for heating?"),
    ("Q4", "Q4 Appliances", "Are there fossil appliances (cars, tractors, grills, chainsaws...)?"),
    ("Q5", "Q5 Vehicles", "Are fossil-powered vehicles allowed?"),
    ("Q6", "Q6 Cooking", "Does it use oil, gas or coal for cooking?"),
    ("Q7", "Q7 Backup", "Does it use oil, gas or coal for emergencies or backup (e.g. diesel generator)?"),
]
QKEYS = [q[0] for q in QUESTIONS]
EVIDENCE_QUESTION_LABEL = {q[0]: q[1] for q in QUESTIONS}

ANSWERS = ["No", "Partly", "Yes", "?"]
FUELS = ["Oil", "Gas", "Coal", "All"]
LEVELS = ["A Official", "B Media", "C Claim", "D AI inference"]
STATUSES = ["To verify", "Contacted", "Confirmed", "Not eligible"]

JURISDICTION_TYPES = {"Municipality", "Province", "Autonomous region", "City", "County"}

TYPE_NORMALISE = {
    "island village": "Island", "island villages": "Island", "island": "Island", "villages": "Village", "island town": "Island", "herder village": "Village",
    "monastery": "Temple", "data centre park": "Data centre", "data center": "Data centre",
    "data center park": "Data centre",
}
