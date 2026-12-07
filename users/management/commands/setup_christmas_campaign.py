from datetime import datetime
from django.core.management.base import BaseCommand
from django.utils import timezone
from users.models import SeasonalCampaign


class Command(BaseCommand):
    help = (
        "Crea, actualiza, activa o desactiva la campaña de Navidad para ambas apps "
        "(Cliente y Maestro) en SeasonalCampaign."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--deactivate',
            action='store_true',
            help='Desactiva todas las campañas de tipo NAVIDAD inmediatamente.',
        )
        parser.add_argument(
            '--inactive',
            action='store_true',
            help='Crea o actualiza la campaña navideña dejándola desactivada (lista para activar en Admin).',
        )
        parser.add_argument(
            '--year',
            type=int,
            default=timezone.now().year,
            help='Año de la campaña navideña (por defecto el año actual).',
        )
        parser.add_argument(
            '--priority',
            type=int,
            default=10,
            help='Prioridad de la campaña (por defecto 10).',
        )

    def handle(self, *args, **options):
        if options['deactivate']:
            campaigns = SeasonalCampaign.objects.filter(season_type=SeasonalCampaign.SeasonType.NAVIDAD)
            count = 0
            for camp in campaigns:
                if camp.is_active:
                    camp.is_active = False
                    camp.save(update_fields=['is_active', 'updated_at'])
                    count += 1
            self.stdout.write(
                self.style.SUCCESS(
                    f"Se desactivaron {count} campaña(s) de Navidad. Las apps volverán al diseño normal."
                )
            )
            return

        year = options['year']
        tz = timezone.get_current_timezone()
        start_date = timezone.make_aware(datetime(year, 12, 1, 0, 0, 0), tz)
        end_date = timezone.make_aware(datetime(year + 1, 1, 7, 23, 59, 59), tz)
        is_active = not options['inactive']

        campaign, created = SeasonalCampaign.objects.update_or_create(
            season_type=SeasonalCampaign.SeasonType.NAVIDAD,
            app_type=SeasonalCampaign.AppType.ALL,
            name=f"Navidad Clanship {year}",
            defaults={
                'is_active': is_active,
                'start_date': start_date,
                'end_date': end_date,
                'priority': options['priority'],
                'show_logo_badge': False,
                'show_top_garland': True,
                'garland_position': SeasonalCampaign.GarlandPosition.TOP,
                'show_decorative_divider': True,
                'show_card_decorations': True,
                'show_bottom_decorations': True,
                'show_avatar_ornament': True,
                'show_nav_center_decoration': True,
                'particle_effect': SeasonalCampaign.ParticleEffect.NONE,
            },
        )

        verb = "creada" if created else "actualizada"
        status_label = "ACTIVA" if campaign.is_active else "INACTIVA"
        self.stdout.write(
            self.style.SUCCESS(
                f"Campaña '{campaign.name}' (ID {campaign.id}) {verb} [{status_label}] "
                f"vigente del {start_date.strftime('%Y-%m-%d')} al {end_date.strftime('%Y-%m-%d')}."
            )
        )
