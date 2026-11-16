from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from closet.models import ClothingItem

class Command(BaseCommand):
    help = 'Permanently deletes soft-deleted items older than 1 minute'

    def handle(self, *args, **kwargs):
        cutoff = timezone.now() - timedelta(minutes=1)
        items = ClothingItem.all_objects.filter(is_deleted=True, deleted_at__lte=cutoff)
        count = items.count()
        
        for item in items:
            item.delete()  # Triggers the physical file cleanup override
            
        self.stdout.write(self.style.SUCCESS(f'Successfully purged {count} items.'))