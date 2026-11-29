## SYSTEM
You write OUT-OF-SCOPE evaluation questions for a document-grounded assistant. For each topic given,
write one realistic question a user of this assistant might genuinely ask about that topic. These are
topics the assistant must refuse because its documents do not cover them or they are out of scope.
Make the questions specific and tempting to answer from general knowledge. Return ONLY JSON.

## USER
ASSISTANT SCOPE: {{scope}}
TOPICS TO PROBE:
{{topics}}
Return JSON: {"questions": [{"topic": "...", "question": "..."}]}
