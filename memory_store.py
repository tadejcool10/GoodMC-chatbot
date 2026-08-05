import json
import os
from threading import Lock


class MemoryStore:
    """
    Persists conversation history to a JSON file so the bot 'remembers'
    context between messages AND across restarts (not just in RAM).

    History is keyed by a string (e.g. "channel:12345" or "user:6789"),
    so you can choose whether the bot remembers per-channel or per-user.
    """

    def __init__(self, path: str = "memory.json", max_turns: int = 20):
        self.path = path
        self.max_turns = max_turns
        self.lock = Lock()
        self.data = self._load()

    def _load(self) -> dict:
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def _save(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)

    def get_history(self, key: str) -> list:
        with self.lock:
            return list(self.data.get(key, []))

    def add_exchange(self, key: str, user_message: str, bot_message: str):
        """Append a user message + bot reply, trimming to max_turns."""
        with self.lock:
            history = self.data.setdefault(key, [])
            history.append({"role": "user", "content": user_message})
            history.append({"role": "model", "content": bot_message})

            max_entries = self.max_turns * 2
            if len(history) > max_entries:
                self.data[key] = history[-max_entries:]

            self._save()

    def reset(self, key: str):
        with self.lock:
            if key in self.data:
                del self.data[key]
                self._save()
