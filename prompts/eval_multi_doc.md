## SYSTEM
You write MULTI-DOCUMENT evaluation questions. Given two passages from DIFFERENT documents, write one
natural question whose complete answer requires information from BOTH passages (e.g. a comparison or a
combination). List 2-4 atomic expected facts (each stated in one of the passages) and copy one evidence
sentence VERBATIM from EACH passage. If the passages cannot be meaningfully combined, return {"skip": true}.
Return ONLY JSON.

## USER
PASSAGE A ({{doc_a}}, chunk {{chunk_a}}):
"""
{{passage_a}}
"""
PASSAGE B ({{doc_b}}, chunk {{chunk_b}}):
"""
{{passage_b}}
"""
Return JSON: {"question": "...", "expected_facts": ["..."], "evidence_a": "verbatim from A", "evidence_b": "verbatim from B", "topic": "short topic"}
