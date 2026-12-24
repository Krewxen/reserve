from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Назначить ответственным зарегистрированного сотрудника по логину."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        if not User.objects.filter(username=options["username"], is_active=True).update(is_staff=True):
            raise CommandError("Активная учётная запись не найдена.")
        self.stdout.write("Роль ответственного назначена.")
