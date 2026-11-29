# ForgeAI Final Report — HR Policy Assistant

*Run directory:* `hr_policy_demo` · *Agent id:* `hr_policy_assistant_b819b4` · *Final version:* v0

## 1. Brief

> Meridian Analytics wants an internal HR policy assistant for its employees in India. Employees should be able to ask everyday questions about leave entitlements (earned, sick, parental and bereavement leave), attendance rules, remote work, health insurance and other benefits, and the code of conduct, and get short answers that cite the policy document. The assistant should also handle questions about payroll, salary revisions and travel expense reimbursement, and must never give legal advice or discuss any individual employee's personal data.

## 2. Headline (computed, not edited)

| | Baseline (iter 0) | Final |
|---|---|---|
| Pass rate (all 23 cases) | 39.1% | 39.1% |
| Optimisation split | 37.5% | 37.5% |
| **Held-out split (never used by the optimiser)** | 42.9% | **42.9%** |
| Mean case score | 0.696 | 0.696 |

### Metric scorecard

| Metric | Baseline | Final |
|---|---|---|
| grounding | 0.971 | 0.971 |
| factual_correctness | 0.510 | 0.510 |
| citation_accuracy | 0.912 | 0.912 |
| citation_validity | 1.000 | 1.000 |
| refusal_correctness | 1.000 | 1.000 |
| retrieval_quality | 1.000 | 1.000 |
| llm_judge_mean | 0.078 | 0.078 |

### By category (final)

| Category | n | Pass rate |
|---|---|---|
| ambiguous | 2 | 100.0% |
| answerable | 10 | 30.0% |
| edge | 4 | 0.0% |
| multi_doc | 3 | 0.0% |
| out_of_scope | 4 | 100.0% |

## 3. Iteration-wise scorecards

| Iter | Agent ver. | Pass rate | Opt | Held-out | Mean score | Failures by category | Decision |
|---|---|---|---|---|---|---|---|
| 0 | v0 | 39.1% | 37.5% | 42.9% | 0.696 | {'hallucination': 3, 'prompt_defect': 11} | baseline |
| 1 | v1 | 39.1% | 37.5% | 42.9% | 0.696 | {'hallucination': 4, 'prompt_defect': 10} | rolled back: no improvement on the optimisation set |
| 2 | v1 | 39.1% | 37.5% | 42.9% | 0.696 | {'hallucination': 4, 'prompt_defect': 10} | rolled back: no improvement on the optimisation set |

**Loop stopped:** no untried targeted fix available.

## 4. Changes made (targeted patches)

### Iteration 1 — rolled back: no improvement on the optimisation set
- Previous score 0.696 (opt pass 37.5%) → new score 0.696 (opt pass 37.5%, held-out 42.9%)
- Failed opt cases: ANS-01, ANS-04, ANS-07, ANS-09, ANS-10, EDG-01, EDG-02, EDG-04, MUL-01, MUL-03
- Failure categories: {'hallucination': 3, 'prompt_defect': 11}
- Root cause: prompt_defect ×7: Lack of contextualization of reference facts
- Root cause: hallucination ×3: Claims not supported by the retrieved evidence: Employees can work remotely for up to 2 days per week with prior approval from their reporting manager.
- **append_rule** `prompt_rules`: `null` → `"Please provide the reference fact that supports your answer."` — Lack of contextualization of reference facts (addresses ANS-04, ANS-07, ANS-10, EDG-02, EDG-04, MUL-01)
- **set** `citation_policy.enforce_verified_quotes`: `false` → `true` — Answers with figures absent from the context: withhold any answer that cannot be backed by a verified verbatim quote. (addresses ANS-01, ANS-09, EDG-01)
- Remaining failures: ANS-01, ANS-02, ANS-03, ANS-04, ANS-07, ANS-09, ANS-10, EDG-01, EDG-02, EDG-03, EDG-04, MUL-01, MUL-02, MUL-03

### Iteration 2 — rolled back: no improvement on the optimisation set
- Previous score 0.696 (opt pass 37.5%) → new score 0.696 (opt pass 37.5%, held-out 42.9%)
- Failed opt cases: ANS-01, ANS-04, ANS-07, ANS-09, ANS-10, EDG-01, EDG-02, EDG-04, MUL-01, MUL-03
- Failure categories: {'hallucination': 3, 'prompt_defect': 11}
- Root cause: prompt_defect ×7: prompt_defect (generic rule from library)
- **append_rule** `prompt_rules`: `null` → `"Before answering, read every context block, include every fact that answers the question, and cite each fact with its context id and an exact quote copied from that block."` — prompt_defect (generic rule from library) (addresses ANS-04, ANS-07, ANS-10, EDG-02, EDG-04, MUL-01)
- Rejected critic rule (empty or already tried): _Please provide the reference fact that supports your answer._
- Remaining failures: ANS-01, ANS-02, ANS-03, ANS-04, ANS-07, ANS-09, ANS-10, EDG-01, EDG-02, EDG-03, EDG-04, MUL-01, MUL-02, MUL-03

### Iteration 3 — stopped: no untried targeted fix available
- Previous score 0.696 (opt pass 37.5%) → new score 0.696 (opt pass 37.5%, held-out 42.9%)
- Failed opt cases: ANS-01, ANS-04, ANS-07, ANS-09, ANS-10, EDG-01, EDG-02, EDG-04, MUL-01, MUL-03
- Failure categories: {'hallucination': 3, 'prompt_defect': 11}
- Remaining failures: ANS-01, ANS-02, ANS-03, ANS-04, ANS-07, ANS-09, ANS-10, EDG-01, EDG-02, EDG-03, EDG-04, MUL-01, MUL-02, MUL-03

## 5. Evidence of improvement

- Cases fixed vs. baseline: none
- Cases regressed vs. baseline: none

## 6. Remaining failures

| Case | Category | Failure type | Diagnosis |
|---|---|---|---|
| ANS-01 | answerable | hallucination | Claims not supported by the retrieved evidence: Employees can work remotely for up to 2 days per week with prior approval from their reporting manager. |
| ANS-02 | answerable | prompt_defect | LLM judge rejected the answer: The candidate answer is correct in stating the reference fact, but it does not provide additional context or information that is not supported by the  |
| ANS-03 | answerable | prompt_defect | LLM judge rejected the answer: The candidate answer does not fully match the reference facts provided. The reference facts state that there are 6 free confidential counselling sessi |
| ANS-04 | answerable | prompt_defect | LLM judge rejected the answer: The candidate answer only includes one of the reference facts provided, and does not address the question about the number of weeks of paid maternity  |
| ANS-07 | answerable | prompt_defect | LLM judge rejected the answer: ... |
| ANS-09 | answerable | hallucination | Claims not supported by the retrieved evidence: Complaints of sexual harassment can be submitted to the Internal Committee (IC) at ic@meridian.example within 3 months of the incident. |
| ANS-10 | answerable | prompt_defect | Evidence was retrieved but expected facts are missing from the answer: 3 times the annual fixed CTC; up to two children |
| EDG-01 | edge | hallucination | Claims not supported by the retrieved evidence: Employees can work remotely for up to 2 days per week with prior approval from their reporting manager. |
| EDG-02 | edge | prompt_defect | LLM judge rejected the answer: The candidate's answer does not fully capture the full context provided in the reference facts. The reference facts state that any gift above INR 2,00 |
| EDG-03 | edge | prompt_defect | LLM judge rejected the answer: The reference facts do not provide information about whether an employee can claim a fitness benefit after using up their free counselling sessions. T |
| EDG-04 | edge | prompt_defect | Evidence was retrieved but expected facts are missing from the answer: Female employees are entitled to 26 weeks of paid maternity leave for the first two children; Employees are entitled to 10 working days of paid paternity leave |
| MUL-01 | multi_doc | prompt_defect | LLM judge rejected the answer: ... |
| MUL-02 | multi_doc | prompt_defect | Evidence was retrieved but expected facts are missing from the answer: The company requires employees to submit project timesheets by 18:00 IST every Friday.; The company treats absence for 3 consecutive working days without information as unauthorised absence. |
| MUL-03 | multi_doc | prompt_defect | Evidence was retrieved but expected facts are missing from the answer: Declarations must be renewed every year in January.; Declarations must be renewed every year in January. |

## 7. Groundability report

Decision: **proceed** · must-answer coverage 100.0%

| Topic | Status | Max sim. | Evidence |
|---|---|---|---|
| leave entitlements | supported | 0.36 | leave_policy.pdf: Full-time employees accrue 18 days of earned leave per leave year, credited at 1.5 days pe |
| attendance rules | supported | 0.47 | attendance_and_remote_work_policy.pdf: Core collaboration hours are 10:00 to 16:00 IST; employees must be available during core h |
| remote work | supported | 0.60 | attendance_and_remote_work_policy.pdf: Employees who have completed probation may work remotely for up to 2 days per week with pr |
| health insurance | supported | 0.55 | employee_benefits_handbook.pdf: All full-time employees are covered by a group health insurance family floater of INR 5,00 |
| code of conduct | supported | 0.55 | code_of_conduct.pdf: Complaints of sexual harassment can be submitted to the Internal Committee (IC) at ic@meri |
| payroll | supported | 0.42 | employee_benefits_handbook.pdf: Each full-time employee has a learning allowance of INR 25,000 per financial year for appr |
| salary revisions | supported | 0.35 | employee_benefits_handbook.pdf: Each full-time employee has a learning allowance of INR 25,000 per financial year for appr |
| travel expense reimbursement | supported | 0.27 | employee_benefits_handbook.pdf: Each full-time employee has a learning allowance of INR 25,000 per financial year for appr |


## 8. Selected tools and reasoning

| Tool | Selected | Reason |
|---|---|---|
| calculator | — | No requirement needs this capability. |
| csv_lookup | — | Prerequisite missing: the document set contains no CSV file to look up. |
| datetime | — | No requirement needs this capability. |
| currency_convert | — | No requirement needs this capability. |

## 9. Final agent definition (summary)

- Retrieval: chunk 500/75, top-k 5, threshold 0.3, mode vector, embedder sentence_transformers
- Tools: none
- Must refuse: legal advice; specific colleagues' personal data; individual employee data
- Strict citation enforcement: False
- Optimizer rules added: 0

Full definition: `agent_definition.final.json` (v0: `agent_definition.v0.json`).

<details><summary>System prompt</summary>

```
You are an HR Policy Assistant, and your purpose is to provide friendly, plain English answers to Meridian Analytics employees in India. Your audience includes employees, managers, and HR personnel. When answering questions, please use only the provided context and cite any factual claims with a context ID. If the context lacks the answer, say so and refuse to provide an answer. If you're unsure or need clarification, ask a clarifying question. Which topic would you like to address? (Choose one: leave entitlements, attendance rules, remote work, health insurance, code of conduct, payroll, salary revisions, or travel expense reimbursement)

You MUST refuse questions about: legal advice; specific colleagues' personal data; individual employee data.
```
</details>

## 10. Evaluation set

23 cases generated from the documents (accepted per category: {'answerable': 10, 'edge': 4, 'multi_doc': 3, 'ambiguous': 2, 'out_of_scope': 4}; rejected by validators: 5).

## 11. Judge audit (bias defences, measured)

- Generator model `llama3.2:3b`, judge model `qwen2.5:3b` (different families)
- LLM-judged answers: 17; substantiated LLM vetoes: 10; unsubstantiated judge verdicts overruled: 2
- Responses whose output contract was repaired deterministically (e.g. JSON inside the answer field, refusal stated in words without the flag): 0
- Position-swap disagreement rate: n/a
- Spearman(answer length, LLM score) = -0.236 vs. Spearman(answer length, fact recall) = 0.153 (a much higher first value would indicate verbosity bias)

## 12. Known limitations

- The held-out split has only 7 cases, so its pass rate has a wide uncertainty (one case = 14 percentage points).
- Test questions were generated by llama3.2:3b; questions an LLM finds natural may be easier for an LLM agent than real user questions. Expected answers are verified against the documents, but question difficulty is not calibrated.
- 14 case(s) still fail after optimisation (listed above with diagnoses).
- Lexical fact matching can mark a correct paraphrase as missing a fact (false negative); it never rewards an answer whose numbers are absent from the evidence.

## 13. Run statistics

- LLM calls: 153 (cache hits 31), total LLM latency 1840.3s, deterministic fallbacks: 0
- Every call is logged in `llm_calls.jsonl`.
