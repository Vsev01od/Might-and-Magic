from django.core.management.base import BaseCommand, CommandError

from apps.economy.services import reconcile
from apps.heroes.models import Hero


class Command(BaseCommand):
    help = "Сверить опыт, золото, ранг и очки навыков с журналом."

    def add_arguments(self, parser):
        parser.add_argument("--fix", action="store_true", help="Исправить расхождения в кэшах.")

    def handle(self, *args, **options):
        mismatches = 0
        for hero in Hero.objects.only("pk").order_by("pk").iterator():
            for line in reconcile(hero, repair=options["fix"]):
                self.stdout.write(line)
                mismatches += 1
        if mismatches and not options["fix"]:
            raise CommandError(f"Расхождений: {mismatches}. Для исправления используйте --fix.")
        if mismatches:
            self.stdout.write(f"Исправлено расхождений: {mismatches}.")
        else:
            self.stdout.write("Расхождений нет.")
