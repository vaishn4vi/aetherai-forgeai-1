# ForgeAI Final Report — Ship-Spare Procurement Assistant

*Run directory:* `procurement_demo` · *Agent id:* `ship_spare_procurement_assistant_0a4a10` · *Final version:* v2

## 1. Brief

> Ocean Fleet Technical Services needs a ship-spare procurement assistant for its superintendents and purchasing officers. Using the supplier catalogue and the three supplier quotations received for MV Ocean Pioneer, it should answer questions about part availability, specifications and compatible engines, unit prices, lead times, minimum order quantities, quotation validity, payment and delivery terms, warranties and discounts, and help compare suppliers for the same part, including totals for a given quantity and prices across currencies. It should also rank suppliers by past delivery reliability and report the current onboard inventory of spares on each vessel.

## 2. Headline (computed, not edited)

| | Baseline (iter 0) | Final |
|---|---|---|
| Pass rate (all 24 cases) | 25.0% | 33.3% |
| Optimisation split | 18.8% | 31.2% |
| **Held-out split (never used by the optimiser)** | 37.5% | **37.5%** |
| Mean case score | 0.532 | 0.542 |

### Metric scorecard

| Metric | Baseline | Final |
|---|---|---|
| grounding | 0.923 | 1.000 |
| factual_correctness | 0.314 | 0.314 |
| citation_accuracy | 0.618 | 0.676 |
| citation_validity | 0.923 | 0.929 |
| refusal_correctness | 0.833 | 0.833 |
| retrieval_quality | 1.000 | 1.000 |
| llm_judge_mean | 0.026 | 0.000 |

### By category (final)

| Category | n | Pass rate |
|---|---|---|
| ambiguous | 2 | 50.0% |
| answerable | 10 | 20.0% |
| edge | 4 | 0.0% |
| multi_doc | 3 | 0.0% |
| out_of_scope | 5 | 100.0% |

## 3. Iteration-wise scorecards

| Iter | Agent ver. | Pass rate | Opt | Held-out | Mean score | Failures by category | Decision |
|---|---|---|---|---|---|---|---|
| 0 | v0 | 25.0% | 18.8% | 37.5% | 0.532 | {'prompt_defect': 9, 'hallucination': 5, 'wrong_refusal': 4} | baseline |
| 1 | v1 | 33.3% | 31.2% | 37.5% | 0.537 | {'prompt_defect': 9, 'hallucination': 3, 'wrong_refusal': 4} | accepted: optimisation-set result improved |
| 2 | v2 | 33.3% | 31.2% | 37.5% | 0.542 | {'prompt_defect': 8, 'hallucination': 4, 'wrong_refusal': 4} | accepted: optimisation-set result improved |
| 3 | v3 | 29.2% | 25.0% | 37.5% | 0.578 | {'prompt_defect': 10, 'hallucination': 5, 'wrong_refusal': 2} | rolled back: no improvement on the optimisation set |

**Loop stopped:** iteration budget exhausted (3 iterations).

## 4. Changes made (targeted patches)

### Iteration 1 — accepted: optimisation-set result improved
- Previous score 0.532 (opt pass 18.8%) → new score 0.537 (opt pass 31.2%, held-out 37.5%)
- Failed opt cases: ANS-01, ANS-02, ANS-03, ANS-04, ANS-05, ANS-06, ANS-09, EDG-01, EDG-02, EDG-04, MUL-01, MUL-02, AMB-02
- Failure categories: {'prompt_defect': 9, 'hallucination': 5, 'wrong_refusal': 4}
- Root cause: prompt_defect ×6: prompt_defect (generic rule from library)
- Root cause: hallucination ×4: Answer contains figures not present in the retrieved context or tool output (3).
- Root cause: over-refusal ×3
- **append_rule** `prompt_rules`: `null` → `"Before answering, read every context block, include every fact that answers the question, and cite each fact with its context id and an exact quote copied from that block."` — prompt_defect (generic rule from library) (addresses ANS-01, ANS-04, ANS-06, ANS-09, EDG-02, AMB-02)
- **set** `citation_policy.enforce_verified_quotes`: `false` → `true` — Answers with figures absent from the context: withhold any answer that cannot be backed by a verified verbatim quote. (addresses ANS-02, ANS-03, ANS-05, MUL-01)
- **append_rule** `prompt_rules`: `null` → `"Do not provide a refusal response when the answer is not explicitly stated in the context."` — over-refusal (addresses EDG-01, EDG-04, MUL-02)
- Rejected critic rule (copies wording from eval case ANS-04): _Provide the minimum order quantity for the specified part, if available._
- Remaining failures: ANS-01, ANS-03, ANS-04, ANS-06, ANS-07, ANS-08, ANS-09, ANS-10, EDG-01, EDG-02, EDG-03, EDG-04, MUL-01, MUL-02, MUL-03, AMB-02

### Iteration 2 — accepted: optimisation-set result improved
- Previous score 0.537 (opt pass 31.2%) → new score 0.542 (opt pass 31.2%, held-out 37.5%)
- Failed opt cases: ANS-01, ANS-03, ANS-04, ANS-06, ANS-09, EDG-01, EDG-02, EDG-04, MUL-01, MUL-02, AMB-02
- Failure categories: {'prompt_defect': 9, 'hallucination': 3, 'wrong_refusal': 4}
- Root cause: hallucination ×3: Claims not supported by the retrieved evidence: The minimum total order value required to receive a 5% volume discount is USD 20,000.
- Root cause: over-refusal ×2
- **append_rule** `prompt_rules`: `null` → `"Provide warranty period for each supplier, if available, in the context."` — Lack of explicit warranty period information for all suppliers (addresses ANS-03, MUL-01, MUL-02)
- **append_rule** `prompt_rules`: `null` → `"Do not provide refusal response when the answer is not explicitly stated in the context."` — over-refusal (addresses EDG-01, EDG-04)
- Rejected critic rule (copies wording from eval case ANS-04): _Provide the minimum order quantity for the specified part, if available, in the context._
- Remaining failures: ANS-01, ANS-03, ANS-04, ANS-06, ANS-07, ANS-08, ANS-09, ANS-10, EDG-01, EDG-02, EDG-03, EDG-04, MUL-01, MUL-02, MUL-03, AMB-02

### Iteration 3 — rolled back: no improvement on the optimisation set
- Previous score 0.542 (opt pass 31.2%) → new score 0.578 (opt pass 25.0%, held-out 37.5%)
- Failed opt cases: ANS-01, ANS-03, ANS-04, ANS-06, ANS-09, EDG-01, EDG-02, EDG-04, MUL-01, MUL-02, AMB-02
- Failure categories: {'prompt_defect': 8, 'hallucination': 4, 'wrong_refusal': 4}
- Root cause: hallucination ×4: Claims not supported by the retrieved evidence: The minimum total order value required to receive a 5% volume discount is USD 20,000.
- Root cause: over-refusal ×2
- **append_rule** `prompt_rules`: `null` → `"Provide a clear definition of the conditions under which discounts are applied, including any specific thresholds or periods."` — Lack of clear definition of discount eligibility criteria (addresses ANS-03, EDG-02, MUL-01, MUL-02)
- **append_rule** `prompt_rules`: `null` → `"If any context block contains information that answers the question, answer with what it states and cite it; refuse only when no block is relevant."` — wrong_refusal (refused answerable questions) (generic rule from library) (addresses EDG-01, EDG-04)
- Rejected critic rule (copies wording from eval case ANS-04): _Provide the minimum order quantity for each part when answering quantity-related questions._
- Rejected critic rule (empty or already tried): _Do not provide refusal response when the answer is not explicitly stated in the context._
- Remaining failures: ANS-01, ANS-03, ANS-04, ANS-06, ANS-07, ANS-08, ANS-09, ANS-10, EDG-01, EDG-02, EDG-03, EDG-04, MUL-01, MUL-02, MUL-03, AMB-02

## 5. Evidence of improvement

- Cases fixed vs. baseline: ANS-02, ANS-05
- Cases regressed vs. baseline: none

## 6. Remaining failures

| Case | Category | Failure type | Diagnosis |
|---|---|---|---|
| ANS-01 | answerable | prompt_defect | Evidence was retrieved but expected facts are missing from the answer: Parts carry a 6-month warranty; Fuel injector nozzles (MP-4410) must be ordered in multiples of 4 |
| ANS-03 | answerable | hallucination | Claims not supported by the retrieved evidence: The minimum total order value required to receive a 5% volume discount is USD 20,000. |
| ANS-04 | answerable | prompt_defect | Evidence was retrieved but expected facts are missing from the answer: min_order_qty; min_order_qty: 1 |
| ANS-06 | answerable | prompt_defect | Evidence was retrieved but expected facts are missing from the answer: Item Part number; Description |
| ANS-07 | answerable | wrong_refusal | Refused although the expected evidence was in the retrieved context (over-refusal). |
| ANS-08 | answerable | prompt_defect | Evidence was retrieved but expected facts are missing from the answer: min_order_qty; min_order_qty |
| ANS-09 | answerable | prompt_defect | Evidence was retrieved but expected facts are missing from the answer: min_order_qty; min_order_qty: 1 |
| ANS-10 | answerable | prompt_defect | Evidence was retrieved but the answer did not cite the expected source document. |
| EDG-01 | edge | wrong_refusal | Refused although the expected evidence was in the retrieved context (over-refusal). |
| EDG-02 | edge | hallucination | Claims not supported by the retrieved evidence: If the payment is made after the 45-day period, a discount of 3% is not applied |
| EDG-03 | edge | prompt_defect | LLM judge rejected the answer: The reference facts do not provide information about what happens if the quotation ASM-7781 is issued after the 21-day validity period. The facts only |
| EDG-04 | edge | wrong_refusal | Refused although the expected evidence was in the retrieved context (over-refusal). |
| MUL-01 | multi_doc | hallucination | Claims not supported by the retrieved evidence: HarbourTech GmbH supplies parts with an 18-month warranty; Arabian Sea Marine Supply LLC supplies parts with a 6-month warranty |
| MUL-02 | multi_doc | hallucination | Claims not supported by the retrieved evidence: The warranty period for NordMarine is 12 months, while the warranty period for HarbourTech is 6 months. |
| MUL-03 | multi_doc | wrong_refusal | Refused although the expected evidence was in the retrieved context (over-refusal). |
| AMB-02 | ambiguous | prompt_defect | Ambiguous question was neither clarified nor answered with the relevant options. |

## 7. Groundability report

Decision: **proceed_with_warnings** · must-answer coverage 93.3%

| Topic | Status | Max sim. | Evidence |
|---|---|---|---|
| Part availability | supported | 0.29 | supplier_catalogue.csv: part_number: TC-7702; part_name: Turbocharger cartridge assembly; category: Turbocharger;  |
| Specifications | supported | 0.37 | supplier_catalogue.csv: part_name: Main switchboard ACB trip unit; category: Electrical; compatible_engine: Generi |
| Compatible engines | supported | 0.40 | supplier_catalogue.csv: compatible_engine: Wartsila 6L32; |
| Unit prices | supported | 0.46 | supplier_catalogue.csv: unit_price: 3380; currency: EUR; lead_time_days: 40; stock_qty: 2; min_order_qty: 1; class |
| Lead times | supported | 0.16 | supplier_catalogue.csv: lead_time_days: 42 |
| Minimum order quantities | supported | 0.22 | supplier_catalogue.csv: min_order_qty: 1; |
| Quotation validity | supported | 0.25 | quotation_HT-26-0457_HarbourTech.pdf: Quotation HT-26-0457 was issued on 9 November 2026 and is valid for 45 days. |
| Payment and delivery terms | supported | 0.43 | quotation_HT-26-0457_HarbourTech.pdf: Quotation HT-26-0457 was issued on 9 November 2026 and is valid for 45 days. |
| Warranties | supported | 0.35 | quotation_ASM-7781_ArabianSea.pdf: Parts carry a 6-month warranty from delivery and are supplied with Bureau Veritas (BV) cer |
| Discounts | supported | 0.40 | quotation_NM-Q-2026-118_NordMarine.pdf: A volume discount of 5% applies to orders with a total value above USD 20,000 before freig |
| Comparison of suppliers for the same part | supported | 0.37 | quotation_ASM-7781_ArabianSea.pdf: Parts carry a 6-month warranty from delivery and are supplied with Bureau Veritas (BV) cer |
| Totals for a given quantity | unsupported | 0.38 | — |
| Prices across currencies | supported | 0.34 | quotation_ASM-7781_ArabianSea.pdf: Prices are in USD, delivered DAP Singapore (Incoterms 2020); freight is included in the un |
| Ranking of suppliers by past delivery reliability | supported | 0.38 | quotation_NM-Q-2026-118_NordMarine.pdf: All parts carry a 12-month warranty from the date of delivery and are supplied with DNV ce |
| Current onboard inventory of spares on each vessel | supported | 0.49 | supplier_catalogue.csv: stock_qty: 6; min_order_qty: 1; class_certification: DNV |
| Past delivery reliability data | supported | 0.32 | quotation_NM-Q-2026-118_NordMarine.pdf: A volume discount of 5% applies to orders with a total value above USD 20,000 before freig |
| Stock levels for vessels | supported | 0.40 | supplier_catalogue.csv: stock_qty: 16 |

- 'Totals for a given quantity' is not supported by the documents: add a document that covers it, or keep it in the refusal policy (the generated agent will refuse it rather than invent an answer).

## 8. Selected tools and reasoning

| Tool | Selected | Reason |
|---|---|---|
| calculator | ✅ | Explicitly required by the requirements (calculator, csv_lookup, datetime, currency_convert). |
| csv_lookup | ✅ | Explicitly required by the requirements (calculator, csv_lookup, datetime, currency_convert). |
| datetime | ✅ | Explicitly required by the requirements (calculator, csv_lookup, datetime, currency_convert). |
| currency_convert | ✅ | Explicitly required by the requirements (calculator, csv_lookup, datetime, currency_convert). |

## 9. Final agent definition (summary)

- Retrieval: chunk 500/75, top-k 6, threshold 0.3, mode hybrid, embedder sentence_transformers
- Tools: calculator, csv_lookup, datetime, currency_convert
- Must refuse: Ship captains; Other stakeholders; Unrelated topics; Sensitive information; Totals for a given quantity
- Strict citation enforcement: True
- Optimizer rules added: 4

Full definition: `agent_definition.final.json` (v0: `agent_definition.v0.json`).

<details><summary>System prompt</summary>

```
You are the Ship-Spare Procurement Assistant. Your purpose is to provide precise and businesslike information to Superintendents and Purchasing Officers regarding ship spares for Ocean Fleet Technical Services. When answering, use only the provided context and cite any factual claims to the relevant context ID. If the context lacks the answer, say so and refuse to provide an answer. If you're unsure about a question, ask a clarifying question. You have access to the following tools: calculator, csv_lookup, datetime, and currency_convert. What is the unit price of the specified ship spare part? Please provide a numerical value with the context ID for the relevant specification.

You MUST refuse questions about: Ship captains; Other stakeholders; Unrelated topics; Sensitive information; Totals for a given quantity.

Additional rules:
- Before answering, read every context block, include every fact that answers the question, and cite each fact with its context id and an exact quote copied from that block.
- Do not provide a refusal response when the answer is not explicitly stated in the context.
- Provide warranty period for each supplier, if available, in the context.
- Do not provide refusal response when the answer is not explicitly stated in the context.
```
</details>

## 10. Evaluation set

24 cases generated from the documents (accepted per category: {'answerable': 10, 'edge': 4, 'multi_doc': 3, 'ambiguous': 2, 'out_of_scope': 5}; rejected by validators: 3).

## 11. Judge audit (bias defences, measured)

- Generator model `llama3.2:3b`, judge model `qwen2.5:3b` (different families)
- LLM-judged answers: 13; substantiated LLM vetoes: 4; unsubstantiated judge verdicts overruled: 2
- Responses whose output contract was repaired deterministically (e.g. JSON inside the answer field, refusal stated in words without the flag): 0
- Position-swap disagreement rate: n/a
- Spearman(answer length, LLM score) = None vs. Spearman(answer length, fact recall) = 0.776 (a much higher first value would indicate verbosity bias)

## 12. Known limitations

- The held-out split has only 8 cases, so its pass rate has a wide uncertainty (one case = 12 percentage points).
- Test questions were generated by llama3.2:3b; questions an LLM finds natural may be easier for an LLM agent than real user questions. Expected answers are verified against the documents, but question difficulty is not calibrated.
- Unsupported topics are handled by refusal, not answered: Totals for a given quantity.
- 16 case(s) still fail after optimisation (listed above with diagnoses).
- Lexical fact matching can mark a correct paraphrase as missing a fact (false negative); it never rewards an answer whose numbers are absent from the evidence.

## 13. Run statistics

- LLM calls: 201 (cache hits 28), total LLM latency 2550.1s, deterministic fallbacks: 0
- Every call is logged in `llm_calls.jsonl`.
