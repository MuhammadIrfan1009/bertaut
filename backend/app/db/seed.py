from __future__ import annotations

from sqlalchemy.orm import Session

from app.modules.cv.models import CVTemplate
from app.modules.matching.models import Skill

INITIAL_SKILLS: list[dict[str, object]] = [
    # Programming & Backend
    {"canonical_name": "Python", "category": "programming", "aliases": ["python3", "py"], "related_skills": []},
    {"canonical_name": "TypeScript", "category": "programming", "aliases": ["ts"], "related_skills": ["JavaScript"]},
    {"canonical_name": "JavaScript", "category": "programming", "aliases": ["js", "ecmascript", "es6"], "related_skills": ["TypeScript"]},
    {"canonical_name": "Java", "category": "programming", "aliases": ["jvm", "jdk"], "related_skills": []},
    {"canonical_name": "Go", "category": "programming", "aliases": ["golang"], "related_skills": []},
    {"canonical_name": "PHP", "category": "programming", "aliases": ["php8", "laravel"], "related_skills": []},
    {"canonical_name": "SQL", "category": "data", "aliases": ["structured query language", "tsql", "pl/sql"], "related_skills": []},
    {"canonical_name": "PostgreSQL", "category": "database", "aliases": ["postgres", "psql", "pg"], "related_skills": ["MySQL"]},
    {"canonical_name": "MySQL", "category": "database", "aliases": ["mariadb"], "related_skills": ["PostgreSQL"]},
    {"canonical_name": "MongoDB", "category": "database", "aliases": ["mongo", "nosql"], "related_skills": []},
    {"canonical_name": "Redis", "category": "database", "aliases": ["redis cache"], "related_skills": []},
    {"canonical_name": "FastAPI", "category": "backend", "aliases": ["fast api"], "related_skills": ["Django"]},
    {"canonical_name": "Django", "category": "backend", "aliases": ["drf", "django rest framework"], "related_skills": ["FastAPI"]},
    {"canonical_name": "Node.js", "category": "backend", "aliases": ["nodejs", "express", "expressjs", "nestjs"], "related_skills": []},
    {"canonical_name": "REST API", "category": "backend", "aliases": ["restful", "restful api", "api design", "openapi"], "related_skills": []},
    {"canonical_name": "GraphQL", "category": "backend", "aliases": ["apollo", "gql"], "related_skills": []},
    # Frontend
    {"canonical_name": "React", "category": "frontend", "aliases": ["reactjs", "react.js"], "related_skills": ["Next.js"]},
    {"canonical_name": "Next.js", "category": "frontend", "aliases": ["nextjs", "next"], "related_skills": ["React"]},
    {"canonical_name": "Tailwind CSS", "category": "frontend", "aliases": ["tailwindcss", "tailwind"], "related_skills": []},
    {"canonical_name": "HTML/CSS", "category": "frontend", "aliases": ["html", "html5", "css", "css3"], "related_skills": []},
    {"canonical_name": "Vue.js", "category": "frontend", "aliases": ["vue", "nuxt", "nuxt.js"], "related_skills": []},
    # Data & AI
    {"canonical_name": "Data Analysis", "category": "data", "aliases": ["analisis data", "data analytics", "exploratory data analysis", "eda"], "related_skills": []},
    {"canonical_name": "Pandas", "category": "data", "aliases": ["numpy", "dataframes"], "related_skills": []},
    {"canonical_name": "Power BI", "category": "data", "aliases": ["powerbi", "bi dashboard"], "related_skills": ["Tableau"]},
    {"canonical_name": "Tableau", "category": "data", "aliases": ["data visualization", "visualisasi data"], "related_skills": ["Power BI"]},
    {"canonical_name": "Microsoft Excel", "category": "data", "aliases": ["excel", "pivot table", "vlookup", "spreadsheet"], "related_skills": []},
    {"canonical_name": "Machine Learning", "category": "ai", "aliases": ["ml", "scikit-learn", "sklearn", "predictive modeling"], "related_skills": []},
    {"canonical_name": "LLM Integration", "category": "ai", "aliases": ["generative ai", "prompt engineering", "rag", "langchain", "openai api"], "related_skills": []},
    {"canonical_name": "Statistics", "category": "data", "aliases": ["statistik", "statistika", "a/b testing", "hypothesis testing"], "related_skills": []},
    # Cloud, DevOps & QA
    {"canonical_name": "Docker", "category": "devops", "aliases": ["containerization", "docker compose"], "related_skills": ["Podman"]},
    {"canonical_name": "Podman", "category": "devops", "aliases": ["podman compose"], "related_skills": ["Docker"]},
    {"canonical_name": "Kubernetes", "category": "devops", "aliases": ["k8s"], "related_skills": []},
    {"canonical_name": "Git", "category": "devops", "aliases": ["github", "gitlab", "version control"], "related_skills": []},
    {"canonical_name": "CI/CD", "category": "devops", "aliases": ["github actions", "gitlab ci", "jenkins"], "related_skills": []},
    {"canonical_name": "AWS", "category": "cloud", "aliases": ["amazon web services", "ec2", "s3", "rds"], "related_skills": ["Google Cloud"]},
    {"canonical_name": "Google Cloud", "category": "cloud", "aliases": ["gcp", "cloud run", "bigquery"], "related_skills": ["AWS"]},
    {"canonical_name": "Automated Testing", "category": "qa", "aliases": ["pytest", "jest", "unit testing", "integration testing", "qa automation"], "related_skills": []},
    # Product, Design & Business
    {"canonical_name": "Product Management", "category": "product", "aliases": ["manajemen produk", "prd", "product roadmap", "user stories"], "related_skills": []},
    {"canonical_name": "UI/UX Design", "category": "design", "aliases": ["figma", "wireframing", "prototyping", "user research"], "related_skills": []},
    {"canonical_name": "Agile/Scrum", "category": "methodology", "aliases": ["scrum", "agile", "kanban", "sprint planning"], "related_skills": []},
    {"canonical_name": "Digital Marketing", "category": "marketing", "aliases": ["seo", "sem", "google ads", "meta ads", "pemasaran digital"], "related_skills": []},
    {"canonical_name": "Copywriting", "category": "marketing", "aliases": ["content writing", "penulisan konten"], "related_skills": []},
    {"canonical_name": "Accounting & Finance", "category": "finance", "aliases": ["akuntansi", "financial reporting", "laporan keuangan", "bookkeeping"], "related_skills": []},
    # Soft skills (Indonesia & English)
    {"canonical_name": "Communication", "category": "soft_skill", "aliases": ["komunikasi", "public speaking", "presentasi", "stakeholder communication"], "related_skills": []},
    {"canonical_name": "Problem Solving", "category": "soft_skill", "aliases": ["pemecahan masalah", "analytical thinking", "berpikir analitis"], "related_skills": []},
    {"canonical_name": "Team Collaboration", "category": "soft_skill", "aliases": ["kerja tim", "teamwork", "kolaborasi lintas fungsi", "cross-functional"], "related_skills": []},
    {"canonical_name": "Leadership", "category": "soft_skill", "aliases": ["kepemimpinan", "mentoring", "team lead"], "related_skills": []},
    {"canonical_name": "Project Management", "category": "soft_skill", "aliases": ["manajemen proyek", "koordinasi proyek"], "related_skills": []},
    {"canonical_name": "English Proficiency", "category": "language", "aliases": ["bahasa inggris", "english", "toefl", "ielts"], "related_skills": []},
    {"canonical_name": "Indonesian Proficiency", "category": "language", "aliases": ["bahasa indonesia"], "related_skills": []},
]


def seed_skills(db: Session, taxonomy_version: str = "v1") -> int:
    existing = {
        row.canonical_name.lower(): row
        for row in db.query(Skill).all()
    }
    inserted = 0
    for item in INITIAL_SKILLS:
        canonical = str(item["canonical_name"])
        aliases = list(item.get("aliases") or [])  # type: ignore[arg-type]
        related = list(item.get("related_skills") or [])  # type: ignore[arg-type]
        existing_row = existing.get(canonical.lower())
        if existing_row is not None:
            if list(existing_row.related_skills or []) != related:
                existing_row.related_skills = related
            if list(existing_row.aliases or []) != aliases:
                existing_row.aliases = aliases
            continue
        db.add(
            Skill(
                canonical_name=canonical,
                category=str(item["category"]),
                aliases=aliases,
                related_skills=related,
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
