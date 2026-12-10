# Project Library Reference

Pinned version floors (from requirements.txt): anthropic>=2.17.0,<3, openai>=2.30.0, google-genai>=1.69.0, xai-sdk>=1.11.0

---

## anthropic

```python
import anthropic
client = anthropic.Anthropic(api_key="...")

# Model listing
page = client.models.list()
for model in page.data:
    model.id           # e.g. "claude-sonnet-4-20250514"
    model.display_name # e.g. "Claude Sonnet 4"

# Inference (temperature/top_p/top_k removed in SDK 2.x; use output_config.effort)
msg = client.messages.create(
    model="claude-sonnet-5-5",
    max_tokens=16000,
    output_config={"effort": "low"},
    messages=[{"role": "user", "content": "..."}],
)
text = "\n".join(b.text for b in (msg.content or []) if getattr(b, "text", None))
```

---

## openai

```python
from openai import OpenAI
client = OpenAI(api_key="...")

# Model listing
models = client.models.list()
for m in models.data:
    m.id  # e.g. "gpt-4o"

# Inference (classic models use temperature; reasoning models o\d/gpt-5+ use reasoning_effort)
completion = client.chat.completions.create(
    model="gpt-5-mini",
    reasoning_effort="low",
    messages=[{"role": "user", "content": "..."}],
)
text = completion.choices[0].message.content
```

---

## google-genai

```python
from google import genai
client = genai.Client(api_key="...")

# Model listing
models = list(client.models.list())
for model in models:
    name = model.name.split('/')[-1]  # strip "models/" prefix
    model.supported_actions            # list; check for 'generateContent'

# Inference (plain dict config accepted; Gemini 3+ uses thinking_config)
response = client.models.generate_content(
    model="gemini-3.8-flash",
    contents="...",
    config={"thinking_config": {"thinking_level": "LOW"}},
)
text = response.text
```

---

## xai-sdk

Different pattern from the others — uses a chat builder, not a single call.

```python
from xai_sdk import Client
from xai_sdk.chat import user as xai_user

client = Client(api_key="...")

# Model listing
language_models = client.models.list_language_models()
for m in language_models:
    m.name  # e.g. "grok-3"

# Inference
chat = client.chat.create(model="grok-3")
chat.append(xai_user("..."))
response = chat.sample()
text = response.content
```

---

## Trivial packages (no reference needed)

- **python-dotenv**: `from dotenv import load_dotenv; load_dotenv()`
- **langdetect**: `from langdetect import detect; lang = detect(text)` → ISO 639-1 code
- **flask**: standard Flask app factory — rely on training knowledge
