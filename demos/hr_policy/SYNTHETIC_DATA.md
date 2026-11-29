# Synthetic data – HR demo

All four PDFs in `docs/` are **synthetic** and describe a fictional company (Meridian Analytics Pvt Ltd).
They are produced by `scripts/make_synthetic_docs.py` (the text is written in that script; no LLM was used,
so there is no generation prompt beyond the specification below).

Specification used to author them:
- Four policy documents typical of an Indian IT company: leave, attendance & remote work, benefits, code of conduct.
- Concrete, checkable numbers (days, amounts in INR, deadlines) so that answers can be verified exactly.
- Exceptions and conditions (probation, carry-forward caps, certificate thresholds) to create edge cases.
- **Deliberately missing:** payroll / salary structure, salary revisions, travel and expense reimbursement.
  The brief asks for these, so the groundability guard must flag them as unsupported and the agent must refuse them.
