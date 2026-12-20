"""Thin wrapper around the Anthropic API (optional)."""

def ai_text(api_key, model, prompt, max_tokens=1500):
    import anthropic
    msg = anthropic.Anthropic(api_key=api_key).messages.create(
        model=model, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in msg.content if b.type == "text")
