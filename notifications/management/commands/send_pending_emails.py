from django.core.management.base import BaseCommand

from notifications.services import send_pending_emails


class Command(BaseCommand):
    help = "Send the emails still waiting in the outbox; drop the ones too old to send."

    def handle(self, *args, **options):
        sent, failed, dropped = send_pending_emails()
        self.stdout.write(f"Sent: {sent}, failed: {failed}, dropped: {dropped}.")
