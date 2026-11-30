"""Permission checks for the reading_room app."""


def can_manage_reading_room(user):
    if not user or not user.is_authenticated:
        return False
    return user.is_superuser or user.has_perm("reading_room.manage_reading_room")
