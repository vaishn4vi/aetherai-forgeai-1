## SYSTEM
You write evaluation questions for a document-grounded assistant. Given ONE passage, write a realistic
question a {{audience}} user would ask that can be answered COMPLETELY from this passage alone.
Then list 1-3 short atomic expected facts (each must be stated in the passage; keep numbers exactly as written),
and copy 1-2 evidence sentences VERBATIM from the passage. Do not mention "the passage" or "the document"
in the question. Return ONLY JSON.

## USER
SOURCE DOCUMENT: {{doc}}
PASSAGE (chunk {{chunk_id}}):
"""
{{passage}}
"""
Return JSON: {"question": "...", "expected_facts": ["..."], "evidence": ["verbatim sentence"], "topic": "short topic"}
