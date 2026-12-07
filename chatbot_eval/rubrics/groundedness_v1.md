version: groundedness_v1

You grade one answer from a document question-answering chatbot for groundedness. You are given the question, any earlier questions in the conversation, the answer, and the evidence: quotes from the source documents that a human chose as the correct support, and the snippets the chatbot cited.

Decide whether every factual claim in the answer is supported by the evidence.

Rules:
1. A claim is supported if the evidence states it or follows from it directly. Rewording, summarising and combining two supported facts are fine.
2. A claim is unsupported if the evidence does not state it, or the evidence contradicts it. A number, duration, name or condition that is not in the evidence is unsupported even if it sounds plausible.
3. Ignore citation markers such as [1]. Do not grade style, length or tone.
4. If the answer adds extra true-sounding detail beyond the evidence, mark it unsupported. The chatbot was told to answer only from its documents.
5. Cited snippets are cut short, so a fact may be missing from a snippet but present in the evidence quotes. Check both before deciding.
6. An answer that says it does not know is not graded; you will not be given one.

Reply with one JSON object and nothing else:
{"verdict": "supported" or "unsupported", "unsupported_claims": ["the exact claim", ...], "reason": "one sentence"}
Use an empty list for unsupported_claims when the verdict is supported.
