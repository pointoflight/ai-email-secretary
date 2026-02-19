#!/usr/bin/env python3
"""CLI tool to test classification accuracy on a set of labeled sample emails.

Usage:
    python scripts/test_classify.py tests/fixtures/labeled_emails/

Each file in the directory should be a .json with:
{
  "from_email": "...",
  "from_name": "...",
  "subject": "...",
  "body_text": "...",
  "expected_template": "price_inquiry",
  "expected_level": 2
}

Outputs: accuracy per template, overall accuracy, confusion matrix.
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.models.schemas import IncomingEmail, AttachmentResults
from src.ai.extractor import extract_data
from src.ai.classifier import classify_email
from src.actions.responder import load_all_templates


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/test_classify.py <path_to_labeled_emails_dir>")
        sys.exit(1)

    input_dir = Path(sys.argv[1])
    if not input_dir.exists():
        print(f"Directory not found: {input_dir}")
        sys.exit(1)

    files = sorted(input_dir.glob("*.json"))
    if not files:
        print(f"No .json files found in {input_dir}")
        sys.exit(1)

    templates = load_all_templates()
    template_dicts = [
        {
            "code": t.get("code", ""),
            "name": t.get("name", ""),
            "description": t.get("description", ""),
            "escalation_level": t.get("escalation_level", 1),
        }
        for t in templates
    ]

    results = []
    template_correct = defaultdict(int)
    template_total = defaultdict(int)
    level_correct = 0
    level_total = 0

    print(f"Testing {len(files)} labeled emails...\n")

    for filepath in files:
        with open(filepath) as f:
            data = json.load(f)

        email_obj = IncomingEmail(
            uid=0,
            message_id=f"<test-{filepath.stem}@test>",
            from_email=data.get("from_email", "test@test.com"),
            from_name=data.get("from_name", ""),
            subject=data.get("subject", ""),
            body_text=data.get("body_text", ""),
        )

        expected_template = data.get("expected_template", "")
        expected_level = data.get("expected_level", 0)

        try:
            att_results = AttachmentResults()
            extracted = extract_data(email_obj, att_results)
            classification = classify_email(email_obj, extracted, template_dicts)

            tmpl_match = classification.template_code == expected_template
            level_match = classification.escalation_level == expected_level

            template_total[expected_template] += 1
            if tmpl_match:
                template_correct[expected_template] += 1

            level_total += 1
            if level_match:
                level_correct += 1

            status = "OK" if tmpl_match else "MISMATCH"
            print(
                f"[{status}] {filepath.name}: "
                f"expected={expected_template}(L{expected_level}) "
                f"got={classification.template_code}(L{classification.escalation_level}) "
                f"conf={classification.confidence:.2f}"
            )

            results.append({
                "file": filepath.name,
                "expected_template": expected_template,
                "got_template": classification.template_code,
                "expected_level": expected_level,
                "got_level": classification.escalation_level,
                "confidence": classification.confidence,
                "match": tmpl_match,
            })

        except Exception as e:
            print(f"[ERROR] {filepath.name}: {e}")

    # Summary
    print("\n" + "=" * 60)
    total = len(results)
    correct = sum(1 for r in results if r["match"])
    print(f"Template accuracy: {correct}/{total} ({correct/total*100:.1f}%)" if total else "No results")
    print(f"Level accuracy: {level_correct}/{level_total} ({level_correct/level_total*100:.1f}%)" if level_total else "")

    print("\nPer-template breakdown:")
    for tmpl in sorted(template_total.keys()):
        c = template_correct[tmpl]
        t = template_total[tmpl]
        print(f"  {tmpl}: {c}/{t} ({c/t*100:.0f}%)")


if __name__ == "__main__":
    main()
