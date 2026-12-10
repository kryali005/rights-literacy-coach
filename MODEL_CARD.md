# Model card: Rights Literacy Coach

**What the AI does:** writes a plain-language explanation and next step for each song's rights check result. It does not decide whether a song is registered; deterministic code does.

**Models:** set in `config.yaml`. Coach: Claude Sonnet. Eval judge: Claude Opus. No model is fine-tuned.

**Inputs:** the check result (status, reason, registration numbers) and curated notes with source URLs.

**Guardrails:**
- Citations limited to approved source URLs; otherwise the answer is replaced with standard text.
- Banned phrases (promises of money, legal advice) block the answer.
- `possible_match` must be presented as needing confirmation.

**Evals:** lookup accuracy on a gold set; AI judge scores for faithfulness, uncertainty, clarity, actionability and safety (faithfulness and safety must score 5).

**Known risks:**
- A wrong "registered" result could make an artist skip a registration. Mitigation: confidence rules, `possible_match` wording, and links to the official records search.
- Over-trust in AI guidance. Mitigation: "not legal advice" on every screen, and referrals to lawyers for contracts and disputes.
- Small gold set (23 songs, including a spelling variant, a Hindi title and a song first released in India). Mitigation: grow it with pilot artists before wider release.

**Human oversight:** the artist decides every action. The tool never submits registrations or contacts anyone.
