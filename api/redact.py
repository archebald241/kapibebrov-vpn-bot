KEEP = "__KEEP__"
_SECRET_KEYS = {"private_key", "uuid", "password", "secret"}


def redact(value):
    if isinstance(value, dict):
        redacted = {}
        for key, item in value.items():
            if key in _SECRET_KEYS and isinstance(item, str) and item:
                redacted[key] = KEEP
            else:
                redacted[key] = redact(item)
        return redacted
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def _unredact_users(submitted: list, current: list) -> list:
    by_name = {item.get("name"): item for item in current if isinstance(item, dict) and item.get("name")}
    merged = []
    for index, user in enumerate(submitted):
        if not isinstance(user, dict):
            merged.append(user)
            continue
        current_user = by_name.get(user.get("name"))
        if current_user is None and index < len(current) and isinstance(current[index], dict):
            current_user = current[index]
        item = dict(user)
        if current_user:
            for key in ("uuid", "password"):
                if item.get(key) == KEEP and current_user.get(key):
                    item[key] = current_user[key]
        merged.append(item)
    return merged


def unredact(submitted, current):
    if submitted == KEEP:
        return current
    if isinstance(submitted, dict) and isinstance(current, dict):
        restored = {}
        for key, value in submitted.items():
            current_value = current.get(key)
            if key == "users" and isinstance(value, list):
                restored[key] = _unredact_users(value, current_value or [])
            else:
                restored[key] = unredact(value, current_value)
        return restored
    if isinstance(submitted, list) and isinstance(current, list):
        return [
            unredact(item, current[index] if index < len(current) else None)
            for index, item in enumerate(submitted)
        ]
    return submitted
