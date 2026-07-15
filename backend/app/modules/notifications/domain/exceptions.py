from app.domain.exceptions import DomainError


class NotificationDeliveryError(DomainError):
    code = "NOTIFICATION_DELIVERY_FAILED"
