# AutoApply AI — Human Voice & Story Bank (v0.11)

## 1. Why the answer generator changed

Earlier drafts relied too much on generic phrasing such as “I am writing to express my interest” or “I would welcome the opportunity”. The result sounded interchangeable across candidates and roles.

A 2026 Nature Human Behaviour study, “The Shrinking Landscape of Linguistic Diversity in the Age of Large Language Models”, reports that LLM-assisted writing can preserve core content while homogenising language style and changing individual stylistic features. Research: https://doi.org/10.1038/s41562-026-02550-0

AutoApply does not promise AI-detector evasion. It preserves the candidate's own experience and phrasing.

## 2. Story Bank

Candidate-confirmed categories:
- Internship / work
- Project
- Leadership / college role
- Coursework
- Freelance
- Other

Each story stores:
- Short title.
- Situation/context.
- Actions the candidate personally took.
- Result (optional).
- Learning (optional).
- Skills actually used.

Stories live in the local candidate_stories table and are scoped to the saved candidate.

The preparation builder ranks stories by overlap between job skills and story content, then uses the best matching example in the role-specific answers. Results and learning are included only when the candidate entered them.

Do not invent metrics. Do not transform a team effort into an unsupported claim of sole ownership. Preserve first-person or team wording provided by the candidate.

## 3. Writing preference and sample

Candidate options:
- Natural (default)
- Direct and concise
- Warm and approachable
- Confident and specific

The optional writing sample is a short passage the candidate wrote. It is used only by the local Ollama writer after explicit consent; it is not used for job matching or employer eligibility.

## 4. Two writing modes

### Fact-based drafts (always available)

- Deterministic and works without an AI API.
- Uses saved profile facts.
- Includes exact excerpts from the parsed resume where job skills match.
- Uses candidate-confirmed Story Bank examples when available.
- If there is no relevant story, the draft stays general and asks the candidate to add a real example.
- Edits persist per application.

### Optional local voice rewrite

- Uses Ollama at http://127.0.0.1:11434 only.
- Default model: qwen3:1.7b.
- No remote provider or paid API key is used.
- The Studio asks for consent before current drafts, writing sample, profile summary and saved Story Bank details are sent to Ollama on the same computer.
- The model returns a full draft packet; AutoApply validates the structure before saving.
- Existing drafts remain unchanged if the local writer is unavailable or returns invalid output.
- The candidate reviews every sentence before using it.

Setup:
1. Install Ollama for Windows: https://ollama.com/download/windows
2. Run in PowerShell: ollama pull qwen3:1.7b
3. Keep the Ollama service running.
4. Restart AutoApply and open Preparation Studio.
5. Wait for the local model status to show Ready.
6. Check the local-processing consent box and click Rewrite locally in my voice.

If the model is slow or not useful on your laptop, skip it. Story Bank-based drafts still work without Ollama.

## 5. Truthfulness rules

- Never invent experience, employers, projects, skills, outcomes, metrics, grades, salary or dates.
- A skill not found in a resume excerpt is not proof the candidate lacks it.
- Do not invent notice period, salary expectations, work authorisation, backlogs, relocation or availability.
- A language model may still make mistakes; candidate review is mandatory.
- Do not promise to bypass AI detectors or present generated text as guaranteed human-authored.
