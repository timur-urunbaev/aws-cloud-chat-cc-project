#!/usr/bin/env python3
"""Turn `terraform plan -no-color` output into a pull request comment.

Usage: ACCOUNT_ID=<id> plan_comment.py <plan output> <plan exit code>
"""

import os
import re
import sys

LIMIT = 60_000  # GitHub rejects comments over 65,536 characters


def render(output: str, exit_code: int, account_id: str) -> str:
    # The repository is public.
    output = output.replace(account_id, "<account>")

    if exit_code != 0:
        start = output.find("Error:")
        title, listed, details = "Plan failed", [], output[max(start, 0) :]
    else:
        # Skip the "Refreshing state..." lines.
        start = re.search(r"^(Terraform will perform|No changes\.|Changes to Outputs)", output, re.M)
        details = output[start.start() :] if start else output
        summary = re.search(r"^(Plan: .*|No changes\..*)$", output, re.M)
        title = summary.group(1) if summary else "Only outputs change"
        listed = re.findall(r"^  # (.+ (?:will be|must be) .+)$", output, re.M)

    risky = [line for line in listed if "destroyed" in line or "replaced" in line]
    parts = ["## Terraform plan: `envs/dev`", f"**{title}**"]
    if risky:
        parts.append("Destroyed or replaced:\n" + "\n".join(f"- `{line}`" for line in risky[:50]))

    details = details.strip()
    if len(details) > LIMIT - 10_000:
        details = details[: LIMIT - 10_000] + "\n... cut, too long for a comment"
    # Four tildes: the plan itself may contain ``` fences.
    parts.append(f"<details><summary>Details</summary>\n\n~~~~text\n{details}\n~~~~\n\n</details>")
    parts.append("`infra/bootstrap` is not planned here: its state is local.")
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    account = os.environ.get("ACCOUNT_ID", "")
    if not re.fullmatch(r"\d{12}", account):
        sys.exit("ACCOUNT_ID must be the 12-digit account id, otherwise it cannot be hidden")
    with open(sys.argv[1], encoding="utf-8") as f:
        sys.stdout.write(render(f.read(), int(sys.argv[2]), account))
