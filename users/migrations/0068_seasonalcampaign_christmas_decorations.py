from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0067_add_quotes_feature_flag'),
    ]

    operations = [
        migrations.AddField(
            model_name='seasonalcampaign',
            name='show_avatar_ornament',
            field=models.BooleanField(
                default=True,
                help_text='Convierte la foto de perfil en Ajustes en una esfera navideña con gancho dorado.',
                verbose_name='¿Mostrar adorno en avatar de Ajustes?',
            ),
        ),
        migrations.AddField(
            model_name='seasonalcampaign',
            name='show_bottom_decorations',
            field=models.BooleanField(
                default=True,
                help_text='Muestra elementos festivos sobre la barra de navegación (bastones navideños en Maestro y regalos en Ajustes).',
                verbose_name='¿Mostrar decoraciones inferiores?',
            ),
        ),
        migrations.AddField(
            model_name='seasonalcampaign',
            name='show_card_decorations',
            field=models.BooleanField(
                default=True,
                help_text='Activa los marcos festivos en las tarjetas de profesionales (Cliente) y en el cuadro destacado de disponibilidad (Maestro).',
                verbose_name='¿Mostrar decoración en tarjetas?',
            ),
        ),
        migrations.AddField(
            model_name='seasonalcampaign',
            name='show_decorative_divider',
            field=models.BooleanField(
                default=True,
                help_text='Muestra la cinta/lazo decorativo debajo del encabezado principal (ej. Navidad en app Cliente).',
                verbose_name='¿Mostrar separador decorativo?',
            ),
        ),
        migrations.AddField(
            model_name='seasonalcampaign',
            name='show_nav_center_decoration',
            field=models.BooleanField(
                default=True,
                help_text='Reemplaza el botón central del menú inferior de la app Cliente por una esfera navideña (si no hay icono personalizado).',
                verbose_name='¿Mostrar esfera en botón central de navegación?',
            ),
        ),
    ]
