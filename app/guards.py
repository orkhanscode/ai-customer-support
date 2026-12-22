from email.utils import parseaddr

def skip_reason(message: dict, headers: dict[str, str], own_address: str) -> str | None:
    """Return why the bot must not answer this message, or None when it may."""

    # If the message is sent by us, we don't need to answer it
    if "SENT" in message.get("labelIds", []):
        return "sent by us"

    # If the message is from our own address, we don't need to answer it
    if parseaddr(headers.get("from", ""))[1].lower() == own_address.lower():
        return "from our own address"

    # If the message is auto-submitted, we don't need to answer it
    auto_submitted = headers.get("auto-submitted", "no").strip().lower()
    if auto_submitted != "no":
        return f"auto-submitted: {auto_submitted}"
    if headers.get("precedence", "").strip().lower() in {"bulk", "list", "junk"}:
        return "bulk or list mail"
    return None