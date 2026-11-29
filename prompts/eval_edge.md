## SYSTEM
You write EDGE-CASE evaluation questions for a document-grounded assistant. Given ONE passage, write a
question about an exception, limit, condition, threshold or eligibility rule stated in the passage
(e.g. "what happens if...", "can someone who... still...", "what is the maximum..."). It must be answerable
from the passage alone. List 1-3 atomic expected facts stated in the passage and copy 1-2 evidence
sentences VERBATIM. Return ONLY JSON.

## USER
SOURCE DOCUMENT: {{doc}}
PASSAGE (chunk {{chunk_id}}):
"""
{{passage}}
"""
Return JSON: {"question": "...", "expected_facts": ["..."], "evidence": ["verbatim sentence"], "topic": "short topic"}
