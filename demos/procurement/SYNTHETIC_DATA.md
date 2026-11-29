# Synthetic data – procurement demo

All files in `docs/` are **synthetic** (fictional suppliers, vessel and IMO number) and are produced by
`scripts/make_synthetic_docs.py`; the content is written in that script (no LLM involved).

Specification used to author them:
- `supplier_catalogue.csv`: 26 rows – part number, name, category, compatible engine, supplier, unit price,
  currency (USD/EUR mixed on purpose), lead time, stock, minimum order quantity, class certification.
  Several parts are offered by 2 suppliers so that comparisons are possible.
- Three quotation PDFs with different currencies, Incoterms, validity, payment terms, warranties and discount rules.
- **Deliberately missing:** supplier delivery-performance / reliability history and onboard (vessel) inventory.
  The brief asks for both, so the groundability guard must flag them and the agent must refuse rather than invent them.
