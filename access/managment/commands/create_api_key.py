from django.core.management.base import BaseCommand

from access import services
from access.models import ApiKey, AuditLog


class Command(BaseCommand):
    help = "Создаёт API-ключ для внешней интеграции (ключ показывается один раз)."

    def add_arguments(self, parser):
        parser.add_argument("name", help="Название интеграции, например 'hr-sync'")
        parser.add_argument("--write", action="store_true", help="Разрешить запись (по умолчанию только чтение)")

    def handle(self, *args, **options):
        key, raw = ApiKey.create_key(options["name"], can_write=options["write"])
        services.log(
            AuditLog.Action.API_KEY_CREATED,
            actor_label="cli",
            details={"name": key.name, "can_write": key.can_write},
        )
        self.stdout.write(self.style.SUCCESS(f"Ключ для «{key.name}» создан. Сохраните его, повторно он не покажется:"))
        self.stdout.write(raw)
