# Demo video script (about 6 minutes)

Record after both demo runs are committed. Have the Streamlit app open (`streamlit run ui/app.py`).

| Time | Screen | What to say |
|---|---|---|
| 0:00–0:30 | README architecture diagram | "AetherAI runs ForgeAI, a factory that turns a brief and documents into a tested agent. Two principles: the LLM reasons, code verifies. And every score is computed, never typed." |
| 0:30–1:30 | **Create Agent** → choose `demos/hr_policy/docs`, brief prefilled → *Analyse* | Show the inventory and the ≤5 clarification questions. "Unanswered questions use a labelled default assumption, so I can always tell user input from assumption." |
| 1:30–2:15 | Groundability report (HR run) | "The brief asks about payroll and travel reimbursement. The documents don't cover them, so they're flagged *unsupported*. Every *supported* topic has a quote that code verified verbatim. Unsupported topics become refusals in the agent." |
| 2:15–3:00 | **Agent Generation** (procurement run) | System prompt, RAG table with reasons, hybrid retrieval because of part numbers. Tool table: csv_lookup, calculator, currency converter selected with reasons; datetime rejected. "The HR agent got no tools: no CSV and no arithmetic need." |
| 3:00–4:00 | **Evaluation Centre** | Cases by category and validator rejections ("cases whose evidence isn't verbatim in the document are thrown away"). Open one failed case: answer, citations, checks, failure category. |
| 4:00–5:00 | **Optimization Centre** | Timeline: baseline → patches (e.g. top-k 6→9, verified-quote enforcement) → accepted or rolled back. "The optimizer only sees the optimisation split. The held-out line is the honest number." Show a rejected critic rule caught by the leak guard, if there is one. |
| 5:00–5:40 | **Agent Playground** (procurement) | Ask: "Compare the MP-4410 nozzle price from both suppliers for 8 units." Show the csv_lookup and calculator calls and the citations. Then ask "Which supplier delivered on time most often last year?" and show the refusal. |
| 5:40–6:10 | **Reports** | Remaining failures with diagnoses, known limitations, judge audit (position-flip rate, length correlation). "I'd rather show 80% I can explain than 100% I can't." |
| 6:10–6:30 | Terminal: `python -m pytest`, then `python -m aether.cli chat --agent runs/hr_policy_demo/agent_definition.final.json` | "The runner is generic: any definition, from the CLI, API or UI." |
