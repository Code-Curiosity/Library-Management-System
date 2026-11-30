"""Business rules for core: read, seed, and update library-wide settings."""

from decimal import Decimal, InvalidOperation

from django.db import transaction

from apps.audit import services as audit_services

from .models import Setting


class SettingError(Exception):
    """Raised when a setting value cannot be parsed or saved."""


DEFAULT_SETTINGS = [
    {
        "key": "library_name",
        "value": "Central Library",
        "value_type": Setting.ValueType.STR,
        "description": "Library display name shown on receipts, cards, and headers",
    },
    {
        "key": "library_contact",
        "value": "library@example.com",
        "value_type": Setting.ValueType.STR,
        "description": "Library contact phone or email shown to members",
    },
    {
        "key": "fine_block_amount",
        "value": "100",
        "value_type": Setting.ValueType.DECIMAL,
        "description": "Unpaid fine amount (INR) at or above which borrowing is blocked",
    },
    {
        "key": "lost_processing_fee",
        "value": "50",
        "value_type": Setting.ValueType.DECIMAL,
        "description": "Processing fee (INR) added to book price for lost books",
    },
    {
        "key": "hold_pickup_days",
        "value": "2",
        "value_type": Setting.ValueType.INT,
        "description": "Days a reserved copy is held before passing to the next member",
    },
    {
        "key": "due_soon_days",
        "value": "2",
        "value_type": Setting.ValueType.INT,
        "description": "Days before due date to send the due-soon email reminder",
    },
    {
        "key": "reading_day_fee",
        "value": "50",
        "value_type": Setting.ValueType.DECIMAL,
        "description": "Day pass fee (INR) for walk-in reading room visitors",
    },
    {
        "key": "reading_hourly_fee",
        "value": "",
        "value_type": Setting.ValueType.DECIMAL,
        "description": "Hourly fee (INR) for walk-in visitors; leave blank to use day pass only",
    },
    {
        "key": "reading_room_max_books",
        "value": "2",
        "value_type": Setting.ValueType.INT,
        "description": "Maximum in-library books a reader can hold simultaneously in the reading room",
    },
]


def ensure_default_settings():
    """Create any missing launch settings with their default values."""
    for item in DEFAULT_SETTINGS:
        Setting.objects.get_or_create(
            key=item["key"],
            defaults={
                "value": item["value"],
                "value_type": item["value_type"],
                "description": item["description"],
            },
        )


def _parse_value(raw_value, value_type):
    """Convert stored text into its typed Python value."""
    text = (raw_value or "").strip()
    if text == "":
        return None
    try:
        if value_type == Setting.ValueType.INT:
            return int(text)
        if value_type == Setting.ValueType.DECIMAL:
            return Decimal(text)
        if value_type == Setting.ValueType.BOOL:
            lowered = text.lower()
            if lowered in ("true", "1", "yes"):
                return True
            if lowered in ("false", "0", "no"):
                return False
            raise ValueError("Invalid boolean")
        return text
    except (ValueError, InvalidOperation) as exc:
        raise SettingError(f"Invalid value '{raw_value}' for type {value_type}.") from exc


def get_setting(key, default=None):
    """Fetch a setting by key and return its typed value, or default if blank/missing."""
    setting = Setting.objects.filter(key=key).first()
    if setting is None:
        return default
    parsed = _parse_value(setting.value, setting.value_type)
    return default if parsed is None else parsed


@transaction.atomic
def update_setting(key, new_value, *, actor, ip_address=""):
    """Update a setting's value and write an audit log entry in the same transaction."""
    setting = Setting.objects.select_for_update().get(key=key)
    new_text = "" if new_value is None else str(new_value).strip()

    # Validate that the new text parses cleanly for this setting's type.
    _parse_value(new_text, setting.value_type)

    old_text = setting.value
    setting.value = new_text
    setting.updated_by = actor
    setting.save(update_fields=["value", "updated_by", "updated_at"])

    audit_services.record(
        actor=actor,
        action="SETTING_CHANGED",
        entity_type="Setting",
        entity_id=setting.pk,
        summary=f"Changed {setting.key} from '{old_text}' to '{new_text}'",
        details={"key": setting.key, "old": old_text, "new": new_text},
        ip_address=ip_address,
    )
    return setting
