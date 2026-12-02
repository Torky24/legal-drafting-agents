from typing import Any, Literal

from pydantic import BaseModel

from legal_agent.runs import CODE, Run


class Finding(BaseModel):
    severity: Literal["error", "warning"]
    message: str
    section: str | None = None


class Check(BaseModel):
    name: str
    findings: list[Finding]


def errors(checks: list[Check]) -> list[Finding]:
    return [finding for check in checks for finding in check.findings if finding.severity == "error"]


def describe(checks: list[Check]) -> str:
    lines = [f"- [{finding.severity}] {finding.message}" for check in checks for finding in check.findings]
    return "\n".join(lines) or "All checks passed."


def failing(checks: list[Check]) -> int:
    return sum(any(finding.severity == "error" for finding in check.findings) for check in checks)


def summary(checks: list[Check]) -> str:
    failed = failing(checks)
    warned = sum(bool(check.findings) for check in checks) - failed
    passed = f"{failed} of {len(checks)} checks failed" if failed else f"all {len(checks)} checks passed"
    return f"{passed}, {warned} with notes for you" if warned else passed


def report(run: Run, stage: str, title: str, checks: list[Check], **result: Any) -> None:
    status = "failed" if failing(checks) else "done"
    run.note(
        stage, CODE, title, summary(checks), status=status, checks=[check.model_dump() for check in checks], **result
    )
