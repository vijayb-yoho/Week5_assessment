def estimate_cost(input_tokens: int, output_tokens: int,
                  input_rate: float, output_rate: float) -> float:
    """USD estimate per million tokens; provider billing remains authoritative."""
    return round((input_tokens * input_rate + output_tokens * output_rate) / 1_000_000, 8)
