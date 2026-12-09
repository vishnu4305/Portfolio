"""First-run content. It only runs while a table is empty; after that, edit
everything from /admin. Items marked CHECK are guesses - correct them there."""
PROJECTS = [
    # slug, title, summary, category, tech, featured, order
    ("coding-judge", "Coding Judge",
     "An online judge that runs submitted solutions against test cases and reports the verdict.",
     "fullstack", "", 1, 1),
    ("job-portal", "Job Portal",
     "A job portal where recruiters post openings and candidates apply to them.",
     "fullstack", "", 1, 2),
    ("resume-builder", "Resume Builder",
     "A resume builder that turns form input into a ready-to-download resume.",
     "fullstack", "", 1, 3),
    ("shapdrop", "ShapDrop",
     "Python e-commerce application.",
     "python", "Python, FastAPI, MySQL", 0, 4),
    ("tabletap", "TableTap",
     "Restaurant ordering management system.",
     "java", "Java, Spring Boot, MySQL", 0, 5),
    ("recipe-recommender", "Recipe Recommendation System",
     "AI-based recipe recommendation platform.",
     "ai", "Python, Machine Learning, React", 0, 6),
]

SKILLS = [  # category, name, level (Learning | Comfortable | Strong)   CHECK levels
    ("Languages", "Python", "Strong"), ("Languages", "Java", "Comfortable"),
    ("Languages", "JavaScript", "Comfortable"), ("Languages", "SQL", "Strong"),
    ("Backend", "FastAPI", "Strong"), ("Backend", "Spring Boot", "Comfortable"),
    ("Frontend", "HTML", "Strong"), ("Frontend", "CSS", "Strong"),
    ("Frontend", "React.js", "Comfortable"),
    ("Databases", "MySQL", "Strong"),
    ("Tools", "Git", "Comfortable"),
    ("AI / ML", "Machine Learning", "Learning"),
]

EXPERIENCE = [  # kind, title, org, period, description
    ("work", "Java Full Stack Developer Intern", "Novantix", "April 2026 - July 2026",
     "Worked with Java, OOP, Spring Boot, Hibernate, MySQL and React.js."),
    ("education", "B.Tech - Computer Science and AI",
     "Vignan's Lara Institute of Technology and Science", "2022 - 2026", "CGPA: 8.2"),
    ("certification", "Full Stack Python Training", "Innomatics Research Labs", "2026",
     "Python fundamentals, database connectivity, SQL, FastAPI and SQLAlchemy."),
]


def seed_if_empty():
    import database as db  # imported here so the data above can be reused without MySQL installed

    if not db.scalar("SELECT COUNT(*) FROM projects"):
        for slug, title, summary, cat, tech, featured, order in PROJECTS:
            db.execute(
                """INSERT INTO projects (slug, title, summary, category, tech, featured, sort_order)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                (slug, title, summary, cat, tech, featured, order),
            )
    if not db.scalar("SELECT COUNT(*) FROM skills"):
        for i, (cat, name, level) in enumerate(SKILLS):
            db.execute("INSERT INTO skills (category, name, level, sort_order) VALUES (%s,%s,%s,%s)",
                       (cat, name, level, i))
    if not db.scalar("SELECT COUNT(*) FROM experience"):
        for i, (kind, title, org, period, desc) in enumerate(EXPERIENCE):
            db.execute(
                """INSERT INTO experience (kind, title, org, period, description, sort_order)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (kind, title, org, period, desc, i),
            )
