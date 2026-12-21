"""Bot commands that manage the keyword list."""

from promo_filter.keywords import KeywordStore


def handle_command(store: KeywordStore, text: str) -> str | None:
    """Run ``/add``, ``/del`` or ``/list`` and return the reply.

    Args:
        store: The keyword list.
        text: The message the owner sent to the bot.

    Returns:
        The reply text, or None when the message is not a known command.
    """
    head, _, arg = text.strip().partition(" ")
    command = head.split("@", 1)[0].lower()
    arg = arg.strip()
    if command == "/list":
        entries = store.entries()
        return "\n".join(f"• {e}" for e in entries) if entries else "lista vazia"
    if command == "/add":
        if not arg:
            return "uso: /add <termo> [-exclusão]"
        if "\n" in arg:
            return "um termo por /add"
        return f"✅ adicionado: {arg}" if store.add(arg) else f"já existe ou é inválido: {arg}"
    if command == "/del":
        if not arg:
            return "uso: /del <termo>"
        return f"🗑 removido: {arg}" if store.remove(arg) else f"não encontrado: {arg}"
    return None
