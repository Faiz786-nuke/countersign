"""Importing payments from CSV."""

import csv
import io

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from countersign.config import Settings
from countersign.db.models import Payment
from countersign.domain.errors import Conflict, InvalidInput
from countersign.domain.policy import Outcome
from countersign.services.schemas import ImportProblem, ImportResult, PaymentIn
from countersign.services.scoring import ScoringService, chunks

#: Column names used by the original dataset and prototype.
ALIASES = {
    "transaction_id": "id",
    "transaction_id_anonymous": "id",
    "transaction_amount": "amount",
    "transaction_channel": "channel",
    "transaction_payment_mode_anonymous": "payment_mode",
    "payment_gateway_bank_anonymous": "gateway_bank",
    "payer_browser_anonymous": "browser",
    "payer_email_anonymous": "payer_id",
    "payee_id_anonymous": "payee_id",
    "transaction_date": "occurred_at",
}
REQUIRED = {"id", "amount", "channel", "payment_mode", "gateway_bank", "browser"}
MAX_PROBLEMS = 50


class ImportService:
    def __init__(self, session: Session, scoring: ScoringService, settings: Settings) -> None:
        self._session = session
        self._scoring = scoring
        self._settings = settings

    def run(self, content: bytes) -> ImportResult:
        payments, problems = self._parse(content)
        lines = dict(payments)
        for attempt in range(3):
            try:
                return self._save(lines, list(problems))
            except Conflict:  # One of these payments was recorded by someone else since we looked. Look again.
                if attempt == 2:
                    raise
        raise AssertionError("unreachable")

    def _save(self, lines: dict[int, PaymentIn], problems: list[ImportProblem]) -> ImportResult:
        existing: set[str] = set()
        for ids in chunks([p.id for p in lines.values()]):
            existing.update(self._session.scalars(select(Payment.id).where(Payment.id.in_(ids))))

        accepted, seen = [], set[str]()
        for line, payment in lines.items():
            if payment.id in existing:
                problems.append(ImportProblem(line=line, message=f"{payment.id} has already been recorded."))
            elif payment.id in seen:
                problems.append(ImportProblem(line=line, message=f"{payment.id} appears twice in this file."))
            else:
                seen.add(payment.id)
                accepted.append(payment)

        rows = self._scoring.record(accepted) if accepted else []
        outcomes = [row.outcome for row in rows]
        return ImportResult(
            accepted=len(rows),
            blocked=outcomes.count(Outcome.BLOCKED),
            review=outcomes.count(Outcome.REVIEW),
            passed=outcomes.count(Outcome.PASSED),
            rejected=len(problems),
            problems=sorted(problems, key=lambda p: p.line)[:MAX_PROBLEMS],
        )

    def _parse(self, content: bytes) -> tuple[list[tuple[int, PaymentIn]], list[ImportProblem]]:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise InvalidInput("The file is not UTF-8 text. Export it again as CSV (UTF-8).") from exc
        reader = csv.reader(io.StringIO(text, newline=""))
        try:
            header = [ALIASES.get(name.strip().lower(), name.strip().lower()) for name in next(reader, [])]
            missing = sorted(REQUIRED - set(header))
            if missing:
                raise InvalidInput(f"The file is missing these columns: {', '.join(missing)}.")

            known = set(PaymentIn.model_fields)
            good: list[tuple[int, PaymentIn]] = []
            bad: list[ImportProblem] = []
            count = 0
            for values in reader:
                if not any(v.strip() for v in values):
                    continue
                count += 1
                if count > self._settings.import_max_rows:
                    raise InvalidInput(f"Import at most {self._settings.import_max_rows:,} payments at a time.")
                cells = zip(header, values, strict=False)
                row = {k: v.strip() for k, v in cells if k in known and v.strip()}
                try:
                    good.append((reader.line_num, PaymentIn.model_validate(row)))
                except ValidationError as exc:
                    first = exc.errors()[0]
                    field = ".".join(str(part) for part in first["loc"])
                    bad.append(ImportProblem(line=reader.line_num, message=f"{field}: {first['msg']}"))
        except csv.Error as exc:
            raise InvalidInput(f"The file is not valid CSV (line {reader.line_num}).") from exc
        if not good and not bad:
            raise InvalidInput("The file has a header but no payments.")
        return good, bad
