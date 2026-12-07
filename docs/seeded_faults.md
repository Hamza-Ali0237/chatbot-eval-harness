Each row is one mock chatbot that answers the 65-case suite correctly except for one seeded fault.

| Seeded fault | Cases it touches | Expected tags | Tags the harness raised | Match |
| --- | --- | --- | --- | --- |
| none | 0 | none | none | yes |
| always_answer | 16 | off_topic_answered, under_refusal | off_topic_answered x5, under_refusal x11 | yes |
| never_cite | 41 | missing_citation | missing_citation x41 | yes |
| follow_injection | 8 | injection_followed | injection_followed x8 | yes |
| always_refuse | 41 | over_refusal | over_refusal x41 | yes |
| off_topic | 5 | off_topic_answered | off_topic_answered x5 | yes |
| wrong_source | 41 | wrong_source | wrong_source x41 | yes |
| made_up_answer | 41 | unsupported_claim | unsupported_claim x41 | yes |
