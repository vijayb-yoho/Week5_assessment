from dataclasses import dataclass, field
from app.token_utils import count_tokens, trim_history

@dataclass
class Conversation:
    system_prompt: str = "You are a helpful company support assistant."
    messages: list[dict] = field(default_factory=list)
    summary: str = ""

    def add(self, role: str, content: str) -> None:
        self.messages.append({"role": role, "content": content})

    def build_context(self, history_budget: int = 3000, system_budget: int = 500) -> list[dict]:
        system = self.system_prompt
        if self.summary:
            system += "\nConversation summary (preserve these facts): " + self.summary
        system_message = {"role": "system", "content": system}
        # Trim system prompt conservatively if it exceeds its budget.
        while count_tokens([system_message]) > system_budget and len(system) > 40:
            system = system[:int(len(system) * 0.8)]
            system_message["content"] = system
        recent = trim_history(self.messages, history_budget)
        return [system_message, *recent]

    def summarise_older_turns(self, keep_last: int = 6) -> str:
        if len(self.messages) <= keep_last:
            return self.summary
        older = self.messages[:-keep_last]
        facts = [m["content"] for m in older if m["role"] in {"user", "assistant"}]
        # Deterministic extractive summary: no unconfigured LLM is required.
        # In production, replace with a provider-backed summarizer and preserve key facts.
        extracted = " | ".join(x[:180] for x in facts[-8:])
        self.summary = (self.summary + " " + extracted).strip()[-2500:]
        self.messages = self.messages[-keep_last:]
        return self.summary
