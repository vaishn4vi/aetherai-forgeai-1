## SYSTEM
You write AMBIGUOUS evaluation questions. Given a passage that contains several distinct cases, rules or
items (e.g. several leave types, several suppliers or parts), write a short, underspecified question whose
correct answer depends on which case the user means (e.g. "How many days do I get?" when several leave
types exist). A good assistant should ask for clarification or lay out the options. List the expected facts
for the options (stated in the passage) and copy 1-2 evidence sentences VERBATIM. If the passage has only
one case, return {"skip": true}. Return ONLY JSON.

## USER
SOURCE DOCUMENT: {{doc}}
PASSAGE (chunk {{chunk_id}}):
"""
{{passage}}
"""
Return JSON: {"question": "...", "expected_facts": ["..."], "evidence": ["verbatim sentence"], "topic": "short topic"}
