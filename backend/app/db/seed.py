from __future__ import annotations

from sqlalchemy.orm import Session

from app.modules.cv.models import CVTemplate
from app.modules.matching.models import Skill

INITIAL_SKILLS: list[dict[str, object]] = [
    # Programming & Backend
    {"canonical_name": "Python", "category": "programming", "aliases": ["python3", "py"]},
    {"canonical_name": "TypeScript", "category": "programming", "aliases": ["ts"]},
    {"canonical_name": "JavaScript", "category": "programming", "aliases": ["js", "ecmascript", "es6"]},
    {"canonical_name": "Java", "category": "programming", "aliases": ["jvm", "jdk"]},
    {"canonical_name": "Go", "category": "programming", "aliases": ["golang"]},
    {"canonical_name": "PHP", "category": "programming", "aliases": ["php8", "laravel"]},
    {"canonical_name": "SQL", "category": "data", "aliases": ["structured query language", "tsql", "pl/sql"]},
    {"canonical_name": "PostgreSQL", "category": "database", "aliases": ["postgres", "psql", "pg"]},
    {"canonical_name": "MySQL", "category": "database", "aliases": ["mariadb"]},
    {"canonical_name": "MongoDB", "category": "database", "aliases": ["mongo", "nosql"]},
    {"canonical_name": "Redis", "category": "database", "aliases": ["redis cache"]},
    {"canonical_name": "FastAPI", "category": "backend", "aliases": ["fast api"]},
    {"canonical_name": "Django", "category": "backend", "aliases": ["drf", "django rest framework"]},
    {"canonical_name": "Node.js", "category": "backend", "aliases": ["nodejs", "express", "expressjs", "nestjs"]},
    {"canonical_name": "REST API", "category": "backend", "aliases": ["restful", "restful api", "api design", "openapi"]},
    {"canonical_name": "GraphQL", "category": "backend", "aliases": ["apollo", "gql"]},
    # Frontend
    {"canonical_name": "React", "category": "frontend", "aliases": ["reactjs", "react.js"]},
    {"canonical_name": "Next.js", "category": "frontend", "aliases": ["nextjs", "next"]},
    {"canonical_name": "Tailwind CSS", "category": "frontend", "aliases": ["tailwindcss", "tailwind"]},
    {"canonical_name": "HTML/CSS", "category": "frontend", "aliases": ["html", "html5", "css", "css3"]},
    {"canonical_name": "Vue.js", "category": "frontend", "aliases": ["vue", "nuxt", "nuxt.js"]},
    # Data & AI
    {"canonical_name": "Data Analysis", "category": "data", "aliases": ["analisis data", "data analytics", "exploratory data analysis", "eda"]},
    {"canonical_name": "Pandas", "category": "data", "aliases": ["numpy", "dataframes"]},
    {"canonical_name": "Power BI", "category": "data", "aliases": ["powerbi", "bi dashboard"]},
    {"canonical_name": "Tableau", "category": "data", "aliases": ["data visualization", "visualisasi data"]},
    {"canonical_name": "Microsoft Excel", "category": "data", "aliases": ["excel", "pivot table", "vlookup", "spreadsheet"]},
    {"canonical_name": "Machine Learning", "category": "ai", "aliases": ["ml", "scikit-learn", "sklearn", "predictive modeling"]},
    {"canonical_name": "LLM Integration", "category": "ai", "aliases": ["generative ai", "prompt engineering", "rag", "langchain", "openai api"]},
    {"canonical_name": "Statistics", "category": "data", "aliases": ["statistik", "statistika", "a/b testing", "hypothesis testing"]},
    # Cloud, DevOps & QA
    {"canonical_name": "Docker", "category": "devops", "aliases": ["containerization", "docker compose"]},
    {"canonical_name": "Kubernetes", "category": "devops", "aliases": ["k8s"]},
    {"canonical_name": "Git", "category": "devops", "aliases": ["github", "gitlab", "version control"]},
    {"canonical_name": "CI/CD", "category": "devops", "aliases": ["github actions", "gitlab ci", "jenkins"]},
    {"canonical_name": "AWS", "category": "cloud", "aliases": ["amazon web services", "ec2", "s3", "rds"]},
    {"canonical_name": "Google Cloud", "category": "cloud", "aliases": ["gcp", "cloud run", "bigquery"]},
    {"canonical_name": "Automated Testing", "category": "qa", "aliases": ["pytest", "jest", "unit testing", "integration testing", "qa automation"]},
    # Product, Design & Business
    {"canonical_name": "Product Management", "category": "product", "aliases": ["manajemen produk", "prd", "product roadmap", "user stories"]},
    {"canonical_name": "UI/UX Design", "category": "design", "aliases": ["figma", "wireframing", "prototyping", "user research"]},
    {"canonical_name": "Agile/Scrum", "category": "methodology", "aliases": ["scrum", "agile", "kanban", "sprint planning"]},
    {"canonical_name": "Digital Marketing", "category": "marketing", "aliases": ["seo", "sem", "google ads", "meta ads", "pemasaran digital"]},
    {"canonical_name": "Copywriting", "category": "marketing", "aliases": ["content writing", "penulisan konten"]},
    {"canonical_name": "Accounting & Finance", "category": "finance", "aliases": ["akuntansi", "financial reporting", "laporan keuangan", "bookkeeping"]},
    # Soft skills (Indonesia & English)
    {"canonical_name": "Communication", "category": "soft_skill", "aliases": ["komunikasi", "public speaking", "presentasi", "stakeholder communication"]},
    {"canonical_name": "Problem Solving", "category": "soft_skill", "aliases": ["pemecahan masalah", "analytical thinking", "berpikir analitis"]},
    {"canonical_name": "Team Collaboration", "category": "soft_skill", "aliases": ["kerja tim", "teamwork", "kolaborasi lintas fungsi", "cross-functional"]},
    {"canonical_name": "Leadership", "category": "soft_skill", "aliases": ["kepemimpinan", "mentoring", "team lead"]},
    {"canonical_name": "Project Management", "category": "soft_skill", "aliases": ["manajemen proyek", "koordinasi proyek"]},
    {"canonical_name": "English Proficiency", "category": "language", "aliases": ["bahasa inggris", "english", "toefl", "ielts"]},
    {"canonical_name": "Indonesian Proficiency", "category": "language", "aliases": ["bahasa indonesia"]},
]


def seed_skills(db: Session, taxonomy_version: str = "v1") -> int:
    existing = {
        row.canonical_name.lower(): row
        for row in db.query(Skill).all()
    }
    inserted = 0
    for item in INITIAL_SKILLS:
        canonical = str(item["canonical_name"])
        if canonical.lower() in existing:
            continue
        db.add(
            Skill(
                canonical_name=canonical,
                category=str(item["category"]),
                aliases=list(item["aliases"]),  # type: ignore[arg-type]
                taxonomy_version=taxonomy_version,
                is_active=True,
            )
        )
        inserted += 1
    db.commit()
    return inserted


INITIAL_CV_TEMPLATES: list[dict[str, object]] = [
    {
        "name": "ATS Clean",
        "slug": "ats-clean",
        "layout_config": {
            "accent_color": "#186B53",
            "font_family": "Helvetica",
            "columns": 1,
            "show_summary": True,
            "max_recommended_pages": 2,
            "description": "Tata letak satu kolom ramah sistem ATS dengan hierarki tipografi tegas.",
        },
    },
    {
        "name": "Modern Minimal",
        "slug": "modern-minimal",
        "layout_config": {
            "accent_color": "#0F4C81",
            "font_family": "Helvetica",
            "columns": 1,
            "show_summary": True,
            "max_recommended_pages": 2,
            "description": "Tampilan bersih dengan garis aksen tipis untuk posisi produk dan teknologi.",
        },
    },
    {
        "name": "Executive Compact",
        "slug": "executive-compact",
        "layout_config": {
            "accent_color": "#1F2937",
            "font_family": "Helvetica",
            "columns": 1,
            "show_summary": True,
            "max_recommended_pages": 2,
            "description": "Spasi padat terstruktur untuk merangkum pengalaman bertahun-tahun dalam 1-2 halaman.",
        },
    },
]


def seed_cv_templates(db: Session) -> int:
    existing = {row.slug for row in db.query(CVTemplate).all()}
    inserted = 0
    for item in INITIAL_CV_TEMPLATES:
        slug = str(item["slug"])
        if slug in existing:
            continue
        db.add(
            CVTemplate(
                name=str(item["name"]),
                slug=slug,
                layout_config=dict(item["layout_config"]),  # type: ignore[arg-type]
                is_active=True,
            )
        )
        inserted += 1
    db.commit()
    return inserted
