from app.database import Base, engine, SessionLocal
from app.models import Job

Base.metadata.create_all(bind=engine)
samples = [
    Job(title="Junior Business Analyst", company="Demo Analytics Co.", location="Mumbai",
        source="Demo data", url="https://example.com/jobs/ba",
        description="Entry-level role. Skills: Excel SQL Python requirements analysis stakeholder communication reporting."),
    Job(title="Data Analyst Intern", company="Demo Fintech", location="Pune",
        source="Demo data", url="https://example.com/jobs/data-intern",
        description="Student internship. Skills: Python SQL data cleaning statistics Power BI Excel visualisation."),
    Job(title="Operations Analyst Trainee", company="Demo Services", location="Bengaluru",
        source="Demo data", url="https://example.com/jobs/ops",
        description="Graduate trainee. Skills: operations reporting Excel SQL process improvement communication analytics.")
]
db = SessionLocal()
for item in samples:
    if not db.query(Job).filter_by(title=item.title, company=item.company).first():
        db.add(item)
db.commit()
db.close()
print("Demo jobs added. Replace these with verified live listings.")
