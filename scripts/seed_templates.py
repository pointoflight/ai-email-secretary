#!/usr/bin/env python3
"""Seed response templates from YAML config files into the database.

Loads all .yml files from config/templates/, upserts them into the DB,
and deactivates any DB templates whose codes no longer exist in YAML.

Usage:
    python scripts/seed_templates.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db.database import SyncSessionLocal
from src.db.orm import ResponseTemplate
from src.actions.responder import load_all_templates


def main():
    templates = load_all_templates()
    if not templates:
        print("No YAML templates found in config/templates/")
        return

    session = SyncSessionLocal()
    created = 0
    updated = 0

    yaml_codes = set()

    for tmpl in templates:
        code = tmpl.get("code", "")
        if not code:
            continue

        yaml_codes.add(code)

        existing = session.query(ResponseTemplate).filter_by(code=code).first()
        if existing:
            existing.name = tmpl.get("name", existing.name)
            existing.description = tmpl.get("description", existing.description)
            existing.escalation_level = tmpl.get("escalation_level", existing.escalation_level)
            existing.subject_template = tmpl.get("subject_template", existing.subject_template)
            existing.body_template = tmpl.get("body_template", existing.body_template)
            existing.variables = tmpl.get("variables", existing.variables)
            existing.is_active = True
            updated += 1
        else:
            db_tmpl = ResponseTemplate(
                code=code,
                name=tmpl.get("name", ""),
                description=tmpl.get("description", ""),
                escalation_level=tmpl.get("escalation_level", 1),
                subject_template=tmpl.get("subject_template", "Re: {original_subject}"),
                body_template=tmpl.get("body_template", ""),
                variables=tmpl.get("variables", []),
                is_active=True,
            )
            session.add(db_tmpl)
            created += 1

    # Deactivate templates that no longer exist in YAML
    deactivated = 0
    all_db_templates = session.query(ResponseTemplate).filter(
        ResponseTemplate.is_active == True,
        ~ResponseTemplate.code.in_(yaml_codes),
    ).all()
    for old_tmpl in all_db_templates:
        old_tmpl.is_active = False
        deactivated += 1

    session.commit()
    session.close()
    print(
        f"Done: {created} created, {updated} updated, {deactivated} deactivated "
        f"({len(templates)} active templates)"
    )


if __name__ == "__main__":
    main()
