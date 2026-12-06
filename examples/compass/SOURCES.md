# Document sources

Five public documents used as the knowledge base for the Compass example. They are copied unmodified from the Compass repository (`backend/eval/docs`). Retrieved 2026-12-06. SHA-256 hashes are checked by `tests/test_docs.py`.

| File | Source | Licence / status | SHA-256 |
| --- | --- | --- | --- |
| `gsa-tts-leave.md` | https://github.com/GSA-TTS/handbook/blob/c220f93896b39e9e4ab0f486a1d5bf346ac06e3e/pages/travel-and-leave/leave.md | Public domain (US government work) and CC0 1.0, per the repository's `LICENSE.md` | `a404e45442db7ef5b2686ff84cbd9962e5d6a8322a756825bf8a32cda1c8bb43` |
| `gsa-tts-work-schedules.md` | https://github.com/GSA-TTS/handbook/blob/c220f93896b39e9e4ab0f486a1d5bf346ac06e3e/pages/general-information-and-resources/employee-resources-policies/work-schedules.md | Same | `b9d7c3e04f18b3f603e60bd40689c4b9338a115cb7c93f0521b46948ee3fd50a` |
| `gsa-tts-security-incidents.md` | https://github.com/GSA-TTS/handbook/blob/c220f93896b39e9e4ab0f486a1d5bf346ac06e3e/pages/general-information-and-resources/tech-policies/security-incidents.md | Same | `28691de3e0619726285e67de8e8265ae989bced69f066ea687909c3a24bcc51c` |
| `nist-sp-800-61r2.pdf` | https://nvlpubs.nist.gov/nistpubs/specialpublications/nist.sp.800-61r2.pdf (NIST SP 800-61 Rev. 2, Computer Security Incident Handling Guide) | The publication states it "is not subject to copyright in the United States" (US government work), attribution desired | `b1c5ead0632dcfb979c59d8c462b094ad2465ddaf62d5c246289d6d9b4419df1` |
| `cisa-incident-response-playbooks.pdf` | https://www.cisa.gov/sites/default/files/2024-08/Federal_Government_Cybersecurity_Incident_and_Vulnerability_Response_Playbooks_508C.pdf (CISA, Federal Government Cybersecurity Incident and Vulnerability Response Playbooks) | US government work, marked TLP:CLEAR ("may be distributed without restriction"). No explicit CC0 grant; the basis is its status as a US federal work | `2277247542d844d2258c0f6892d649d6885f783fc629664924e60638086f47f0` |

The GSA handbook repository is archived. The commit in the URLs is the version used, so the files can be fetched again exactly.

The scenarios in `scenarios.yaml` were written for this harness from these documents. They are not Compass's own question set.
