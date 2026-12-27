import tiktoken

def count_tokens(messages: list[dict], model: str = "gpt-4o-mini") -> int:
    """Estimate chat tokens. Falls back to cl100k_base for unknown model names."""
    try:
        enc = tiktoken.encoding_for_model(model)
    except KeyError:
        enc = tiktoken.get_encoding("cl100k_base")
    total = 3
    for message in messages:
        total += 4
        for value in message.values():
            if isinstance(value, str):
                total += len(enc.encode(value))
    return total

def trim_history(messages: list[dict], budget: int, model: str = "gpt-4o-mini") -> list[dict]:
    """Keep the newest complete turns that fit. System message is kept separately."""
    kept = []
    for msg in reversed(messages):
        candidate = [msg] + kept
        if count_tokens(candidate, model) > budget:
            break
        kept = candidate
    return kept
