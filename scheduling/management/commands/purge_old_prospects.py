"""Delete prospects who never became students and haven't had a lesson for a year
(the booking page promises this). Their trial lessons are deleted with them.

Runs daily in the "scheduler" service (see scheduling/job_runner.py), or by hand:
    python manage.py purge_old_prospects --dry-run
"""

from django.core.management.base import BaseCommand
from django.utils import timezone

from scheduling.prospects import old_prospects


class Command(BaseCommand):
    help = "Delete prospects who never became students, 12 months after their last lesson."

    def add_arguments(self, parser):
        parser.add_argument("--months", type=int, default=12)
        parser.add_argument("--dry-run", action="store_true", help="Only list who would be deleted.")

    def handle(self, *args, **options):
        prospects = old_prospects(timezone.now(), options["months"])
        names = [f"{p.name} <{p.email}>" for p in prospects]
        if not options["dry_run"]:
            prospects.delete()
        verb = "Would delete" if options["dry_run"] else "Deleted"
        self.stdout.write(f"{verb} {len(names)} prospect(s)." + "".join(f"\n  {n}" for n in names))
