from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.html import format_html, mark_safe
from django.urls import path, reverse
from django.shortcuts import get_object_or_404, redirect
from unfold.admin import ModelAdmin, TabularInline
from unfold.decorators import display, action
from .models import User, Specialty, Municipality, ProfessionalProfile, Tag, SubTag, ProfessionalPhoto, ProfessionalDocument, SubscriptionPlan, UserAddress, UserDevice, SystemSetting, AppVersionConfig, UserReport, SeasonalCampaign, AssociateReferral, ReferralRewardLog, ReferralProgramContent, Banner, WelcomeEmailTemplate

@admin.register(SeasonalCampaign)
class SeasonalCampaignAdmin(ModelAdmin):
    list_display = (
        'name',
        'season_type',
        'app_type',
        'is_active',
        'show_top_garland',
        'display_live_status',
        'start_date',
        'end_date',
        'priority',
        'particle_effect',
    )
    list_editable = ('is_active', 'show_top_garland')
    list_filter = ('is_active', 'show_top_garland', 'show_logo_badge', 'season_type', 'app_type', 'particle_effect')
    search_fields = ('name', 'greeting_prefix', 'promo_banner_title')
    filter_horizontal = ('featured_tags',)
    actions = ('activate_selected_campaigns', 'deactivate_selected_campaigns')

    fieldsets = (
        ('Configuración General', {
            'fields': (
                'name',
                'season_type',
                'app_type',
                'is_active',
                'priority',
                ('start_date', 'end_date'),
            ),
            'description': 'Define el período de vigencia y si la campaña está habilitada.'
        }),
        ('Paleta de Colores (Opcional / Overrides)', {
            'fields': (
                'primary_color',
                'secondary_color',
                'accent_color',
                ('header_gradient_start', 'header_gradient_end'),
                'search_bar_border_color',
                'nav_center_color',
                'stat_cards_bg_color',
                ('stat_card_active_bg_color', 'stat_card_completed_bg_color'),
                ('stat_card_rejected_bg_color', 'stat_card_scheduled_bg_color'),
                ('stat_cards_number_color', 'stat_cards_text_color', 'stat_cards_icon_color'),
                ('stat_card_active_number_color', 'stat_card_active_text_color', 'stat_card_active_icon_color'),
                ('stat_card_completed_number_color', 'stat_card_completed_text_color', 'stat_card_completed_icon_color'),
                ('stat_card_rejected_number_color', 'stat_card_rejected_text_color', 'stat_card_rejected_icon_color'),
                ('stat_card_scheduled_number_color', 'stat_card_scheduled_text_color', 'stat_card_scheduled_icon_color'),
            ),
            'classes': ('collapse',),
            'description': 'Personaliza los colores de la app durante esta temporada. Si se dejan vacíos, se usarán los colores estándar.'
        }),
        ('Banners, Insignias y Decoraciones', {
            'fields': (
                ('show_logo_badge', 'logo_badge_icon'),
                'nav_center_icon',
                'banner_image',
                'stat_cards_bg_image',
                ('stat_card_active_bg_image', 'stat_card_completed_bg_image'),
                ('stat_card_rejected_bg_image', 'stat_card_scheduled_bg_image'),
                'stat_cards_image_opacity',
                ('stat_card_active_image_opacity', 'stat_card_completed_image_opacity'),
                ('stat_card_rejected_image_opacity', 'stat_card_scheduled_image_opacity'),
                ('show_top_garland', 'garland_position'),
                'custom_garland_image',
                ('show_decorative_divider', 'show_card_decorations'),
                ('show_bottom_decorations', 'show_avatar_ornament', 'show_nav_center_decoration'),
                'particle_effect',
            ),
            'description': 'Configura elementos visuales decorativos como insignias sobre el logo, iconos de navegación, fondos de tarjetas, guirnaldas y adornos navideños.'
        }),
        ('Textos Promocionales y Llamados a la Acción', {
            'fields': (
                'greeting_prefix',
                'promo_banner_title',
                'promo_banner_subtitle',
                'promo_banner_cta_text',
                ('promo_banner_action_type', 'promo_banner_action_value'),
            ),
            'classes': ('collapse',),
            'description': 'Configura los mensajes del banner promocional principal.'
        }),
        ('Etiquetas Destacadas de la Temporada', {
            'fields': ('featured_tags',),
            'description': 'Servicios o especialidades que se destacarán prioritariamente en la Home durante esta campaña.'
        }),
    )

    @display(description="Estado de Vigencia", label=True)
    def display_live_status(self, obj):
        if obj.is_currently_live:
            return "Activa Ahora", "success"
        elif not obj.is_active:
            return "Inactiva (Apagada)", "danger"
        else:
            return "Fuera de Rango de Fechas", "warning"

    @admin.action(description="Activar campañas seleccionadas")
    def activate_selected_campaigns(self, request, queryset):
        from django.core.cache import cache
        updated = queryset.update(is_active=True)
        for key in ("seasonal_cfg_CLIENT", "seasonal_cfg_TRADESMAN", "seasonal_cfg_ALL"):
            cache.delete(key)
        self.message_user(
            request,
            f"{updated} campaña(s) activada(s) y caché actualizada.",
            messages.SUCCESS,
        )

    @admin.action(description="Desactivar campañas seleccionadas (restaurar diseño normal)")
    def deactivate_selected_campaigns(self, request, queryset):
        from django.core.cache import cache
        updated = queryset.update(is_active=False)
        for key in ("seasonal_cfg_CLIENT", "seasonal_cfg_TRADESMAN", "seasonal_cfg_ALL"):
            cache.delete(key)
        self.message_user(
            request,
            f"{updated} campaña(s) desactivada(s). Las apps volverán al diseño normal.",
            messages.SUCCESS,
        )

@admin.register(AppVersionConfig)
class AppVersionConfigAdmin(ModelAdmin):
    list_display = (
        'app_type',
        'min_version',
        'latest_version',
        'is_active',
        'updated_at'
    )
    list_filter = ('app_type', 'is_active')
    search_fields = ('min_version', 'latest_version', 'title', 'message')

    fieldsets = (
        ('Configuración General', {
            'fields': ('app_type', 'is_active')
        }),
        ('Control de Versiones', {
            'fields': (('min_version', 'latest_version'),)
        }),
        ('Enlaces de Tiendas', {
            'fields': ('store_url_android', 'store_url_ios')
        }),
        ('Mensaje de Bloqueo', {
            'fields': ('title', 'message')
        }),
        ('Actualizaciones Forzadas (Shorebird)', {
            'fields': (
                'shorebird_mandatory',
                'shorebird_minimum_version',
            )
        }),
    )

@admin.register(SystemSetting)
class SystemSettingAdmin(ModelAdmin):
    list_display = (
        '__str__',
        'nationwide_coverage_mode',
        'use_global_coverage_radius',
        'global_coverage_radius_km',
        'municipality_code_registration_enabled',
        'quotes_enabled',
        'startup_sound_client_enabled',
        'startup_sound_tradesman_enabled',
        'referral_program_active',
        'referral_target_count',
        'referral_reward_plan',
        'referral_reward_days',
        'referral_max_rewards_per_user',
        'max_specialties_per_tradesman',
        'subscriptions_enabled_ios',
        'subscriptions_enabled_android',
    )
    list_editable = (
        'nationwide_coverage_mode',
        'use_global_coverage_radius',
        'global_coverage_radius_km',
        'municipality_code_registration_enabled',
        'quotes_enabled',
        'startup_sound_client_enabled',
        'startup_sound_tradesman_enabled',
    )
    fieldsets = (
        ('Cobertura y Radio de Búsqueda de Maestros', {
            'fields': (
                'use_global_coverage_radius',
                'global_coverage_radius_km',
                'nationwide_coverage_mode',
            ),
            'description': (
                'Controla el radio en km con el que los maestros aparecen a los clientes y reciben solicitudes. '
                'Prioridad: 1) Si "Modo Cobertura Nacional" está activo, todos los maestros aparecen en todo Chile sin límite de distancia. '
                '2) Si "Usar radio de cobertura global" está activo, se usa el valor editable en km (por defecto 100 km) para todos los maestros. '
                '3) Si ambos están desactivados, se respeta el radio individual (service_radius) configurado por cada maestro en su perfil.'
            )
        }),
        ('Municipalidades (Feature Flag)', {
            'fields': ('municipality_code_registration_enabled',),
            'description': 'Activa o desactiva el campo opcional de código de municipalidad en el registro de maestros.'
        }),
        ('Cotizaciones (Feature Flag)', {
            'fields': ('quotes_enabled',),
            'description': 'Activa o desactiva la visibilidad del módulo de cotizaciones en las apps Cliente y Maestro.'
        }),
        ('Sonido de Inicio (Al llegar al Home)', {
            'fields': (
                'startup_sound_client_enabled',
                'startup_sound_client_file',
                'startup_sound_client_url',
                'startup_sound_tradesman_enabled',
                'startup_sound_tradesman_file',
                'startup_sound_tradesman_url',
            ),
            'description': (
                'Controla de forma independiente si las apps Cliente y Maestro reproducen un sonido de bienvenida '
                'al llegar a la pantalla Home tras iniciar. Puedes subir un archivo de audio (.mp3, .wav, .m4a, .ogg, .aac) '
                'o ingresar una URL externa; si ambos quedan vacíos y el sonido está activo, cada app reproducirá su sonido integrado por defecto.'
            )
        }),
        ('Programa de Código de Asociados (Referidos)', {
            'fields': (
                'referral_program_active',
                'referral_target_count',
                'referral_reward_plan',
                'referral_reward_days',
                'referral_max_rewards_per_user',
                'referral_eligible_user_type',
            ),
            'description': 'Configura la meta (N personas) que deben registrarse con el código de un maestro para que este gane un período (X días) del plan asociado por gerencia, y el límite máximo de veces que puede ganarlo (0 = ilimitado).'
        }),
        ('Límites Generales', {
            'fields': ('max_specialties_per_tradesman',)
        }),
        ('Control de Suscripciones y Planes por Versión (Apple Review / Android)', {
            'fields': (
                ('subscriptions_enabled_ios', 'subscriptions_min_version_ios'),
                'subscriptions_blocked_versions_ios',
                'subscription_ios_link',
                'subscription_ios_message',
                ('subscriptions_enabled_android', 'subscriptions_min_version_android'),
                'subscriptions_blocked_versions_android',
            ),
            'description': 'Controla si los planes de suscripción son visibles y contratables por plataforma y versión de la app. Para Apple Review, puedes ingresar la versión en revisión (ej: 1.0.6) en "Versiones bloqueadas en iOS" para ocultar planes únicamente a los revisores de Apple sin afectar a usuarios en producción.'
        }),
    )

@admin.register(UserDevice)
class UserDeviceAdmin(ModelAdmin):
    list_display = ('user', 'fcm_token_truncated', 'created_at', 'updated_at')
    search_fields = ('user__username', 'fcm_token')
    list_filter = ('created_at', 'updated_at')

    def fcm_token_truncated(self, obj):
        return f"{obj.fcm_token[:30]}..." if obj.fcm_token else ""
    fcm_token_truncated.short_description = 'FCM Token'

@admin.register(UserAddress)
class UserAddressAdmin(ModelAdmin):
    list_display = ('user', 'alias', 'address', 'latitude', 'longitude')
    search_fields = ('user__username', 'alias', 'address')
    list_filter = ('user',)

class ProfessionalProfileInline(TabularInline):
    model = ProfessionalProfile
    extra = 0
    raw_id_fields = ('specialty', )

class ProfessionalPhotoInline(TabularInline):
    model = ProfessionalPhoto
    extra = 0
    readonly_fields = ('photo_preview',)

    def photo_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="max-height: 80px; border-radius: 8px; object-fit: cover;" />', obj.image.url)
        return "Sin imagen"
    photo_preview.short_description = "Vista Previa"

class ProfessionalDocumentInline(TabularInline):
    model = ProfessionalDocument
    extra = 0
    fields = ('name', 'document_preview', 'file', 'status', 'rejection_reason', 'is_visible')
    readonly_fields = ('document_preview',)

    def document_preview(self, obj):
        if obj.file:
            url = obj.file.url
            if url.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                return format_html('<a href="{}" target="_blank"><img src="{}" style="max-height: 80px; border-radius: 8px; object-fit: cover;" /></a>', url, url)
            return format_html('<a href="{}" target="_blank" class="button">📄 Ver Documento</a>', url)
        return "Sin archivo"
    document_preview.short_description = "Vista Previa"


@admin.register(User)
class CustomUserAdmin(ModelAdmin, BaseUserAdmin):
    inlines = [ProfessionalProfileInline]
    fieldsets = BaseUserAdmin.fieldsets + (
        ('Información de Clanship', {'fields': ('phone_number', 'user_type', 'avatar', 'is_available', 'favorite_professionals', 'blocked_users')}),
        ('Autenticación y Registro', {'fields': ('auth_provider', 'social_uid', 'is_profile_complete', 'last_platform', 'last_active_at')}),
        ('Ubicación', {'fields': ('address', 'latitude', 'longitude')}),
    )
    readonly_fields = getattr(BaseUserAdmin, 'readonly_fields', ()) + ('last_platform', 'last_active_at')
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ('Información de Clanship', {'fields': ('phone_number', 'user_type', 'avatar', 'is_available')}),
        ('Autenticación y Registro', {'fields': ('auth_provider', 'social_uid', 'is_profile_complete')}),
        ('Ubicación', {'fields': ('address', 'latitude', 'longitude')}),
    )
    list_display = ('user_full_name', 'username', 'email', 'phone_number', 'user_type', 'platform_badge', 'last_active_formatted', 'auth_provider', 'is_profile_complete', 'is_available', 'is_staff', 'avatar')
    list_display_links = ('user_full_name', 'username')
    list_filter = ('last_platform', 'user_type', 'auth_provider', 'is_profile_complete', 'is_available', 'is_staff', 'is_superuser', 'is_active')
    filter_horizontal = ('favorite_professionals', 'blocked_users')
    search_fields = ('username', 'first_name', 'last_name', 'email', 'phone_number', 'social_uid')

    @display(description="Plataforma", ordering="last_platform")
    def platform_badge(self, obj):
        if not obj.last_platform:
            return "-"
        plat = obj.last_platform.upper()
        if plat == 'IOS':
            return "🍎 iOS"
        elif plat == 'ANDROID':
            return "🤖 Android"
        elif plat == 'WEB':
            return "🌐 Web"
        return plat

    @display(description="Última Actividad", ordering="last_active_at")
    def last_active_formatted(self, obj):
        if not obj.last_active_at:
            return "-"
        return obj.last_active_at.strftime("%d/%m/%Y %H:%M")

    @display(description="Nombre y Apellido", ordering="first_name")
    def user_full_name(self, obj):
        name = obj.get_full_name()
        return name if name else "-"

class TagInline(TabularInline):
    model = Tag
    extra = 1
    fields = ('name', 'color', 'synonyms')

@admin.register(Specialty)
class SpecialtyAdmin(ModelAdmin):
    list_display = ('name', 'icon', 'color')
    search_fields = ('name', 'color')
    inlines = [TagInline]

class SubTagInline(TabularInline):
    model = SubTag
    extra = 1
    fields = ('name', 'color')

@admin.register(Tag)
class TagAdmin(ModelAdmin):
    list_display = ('name', 'specialty', 'color', 'icon')
    list_filter = ('specialty',)
    search_fields = ('name', 'color', 'specialty__name')
    inlines = [SubTagInline]

@admin.register(SubTag)
class SubTagAdmin(ModelAdmin):
    list_display = ('name', 'tag', 'color')
    list_filter = ('tag__specialty', 'tag')
    search_fields = ('name', 'color', 'tag__name')

@admin.register(SubscriptionPlan)
class SubscriptionPlanAdmin(ModelAdmin):
    list_display = ('display_order', 'name', 'price', 'is_coming_soon', 'duration_days', 'monthly_requests', 'urgent_requests', 'service_categories', 'search_position', 'featured_badge', 'support_level')
    list_display_links = ('name',)
    list_editable = ('display_order', 'is_coming_soon')
    search_fields = ('name',)
    list_filter = ('is_coming_soon', 'price', 'duration_days', 'search_position', 'support_level')
    ordering = ('display_order', 'id')

@admin.register(ProfessionalPhoto)
class ProfessionalPhotoAdmin(ModelAdmin):
    list_display = ('id', 'profile', 'image', 'uploaded_at')
    list_filter = ('uploaded_at',)

@admin.register(Municipality)
class MunicipalityAdmin(ModelAdmin):
    list_display = (
        'logo_preview',
        'name',
        'code',
        'banner_display_mode',
        'max_professionals',
        'professionals_quota_display',
        'is_active',
        'updated_at',
    )
    list_editable = ('max_professionals', 'is_active')
    list_filter = ('is_active', 'banner_display_mode')
    search_fields = ('name', 'code')
    ordering = ('name',)
    fieldsets = (
        ('Información de la Municipalidad', {
            'fields': ('name', 'code', 'logo', 'is_active'),
        }),
        ('Cupo de Invitaciones y Banners', {
            'fields': ('max_professionals', 'banner_display_mode'),
            'description': 'Define el límite máximo de maestros que pueden registrarse o asociarse con el código de esta municipalidad (dejar vacío para ilimitado).'
        }),
    )

    @display(description="Logo")
    def logo_preview(self, obj):
        if obj.logo:
            return format_html('<img src="{}" style="height:32px;width:32px;object-fit:contain;border-radius:6px;" />', obj.logo.url)
        return "—"

    @display(description="Uso de cupo")
    def professionals_quota_display(self, obj):
        count = obj.professionals.count()
        if obj.max_professionals is None:
            return f"{count} / ∞"
        return f"{count} / {obj.max_professionals}"


@admin.register(ProfessionalProfile)
class ProfessionalProfileAdmin(ModelAdmin):
    inlines = [ProfessionalPhotoInline, ProfessionalDocumentInline]
    list_display = (
        'avatar_preview', 
        'user_name_and_contact', 
        'specialty', 
        'municipality',
        'plan', 
        'referral_code',
        'referrals_count_display',
        'plan_expires_at',
        'documents_summary', 
        'photos_count', 
        'verification_badge', 
        'quick_action'
    )
    list_filter = ('is_verified', 'verification_status', 'specialty', 'municipality', 'plan')
    filter_horizontal = ('tags', 'subtags', 'specialties')
    search_fields = ('user__username', 'user__email', 'user__first_name', 'user__last_name', 'user__phone_number', 'referral_code', 'municipality__name', 'municipality__code')
    actions = ['make_verified', 'make_unverified', 'make_rejected']
    readonly_fields = ('verification_banner', 'documents_and_photos_gallery')

    fieldsets = (
        ('Información del Profesional', {
            'fields': ('user', 'municipality', 'referral_code', 'specialty', 'specialties', 'plan', 'plan_start_date', 'plan_expires_at', 'bio', 'hourly_rate', 'rating', 'service_radius')
        }),
        ('Estado de Habilitación y Verificación', {
            'fields': ('verification_status', 'is_verified', 'rejection_reason', 'verification_banner')
        }),
        ('Galería de Fotos y Documentos', {
            'fields': ('documents_and_photos_gallery',)
        }),
        ('Categorías y Oficios', {
            'fields': ('tags', 'subtags')
        }),
        ('Ubicación y Contacto', {
            'fields': ('address', 'latitude', 'longitude', 'facebook_url', 'instagram_url', 'tiktok_url')
        }),
    )

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                '<int:profile_id>/toggle-verify/', 
                self.admin_site.admin_view(self.toggle_verification_view), 
                name='users_professionalprofile_toggle_verify'
            ),
        ]
        return custom_urls + urls

    def toggle_verification_view(self, request, profile_id):
        profile = get_object_or_404(ProfessionalProfile, pk=profile_id)
        if profile.is_verified:
            profile.is_verified = False
            profile.verification_status = ProfessionalProfile.VerificationStatus.PENDING
        else:
            profile.is_verified = True
            profile.verification_status = ProfessionalProfile.VerificationStatus.APPROVED
            profile.rejection_reason = None
        profile.save()
        status_str = "HABILITADO Y VERIFICADO" if profile.is_verified else "DESHABILITADO"
        user_name = profile.user.get_full_name() or profile.user.username
        self.message_user(
            request, 
            f"El perfil de {user_name} ha sido marcado como {status_str}.", 
            level=messages.SUCCESS
        )
        return redirect(request.META.get('HTTP_REFERER', reverse('admin:users_professionalprofile_changelist')))

    @display(description="Foto")
    def avatar_preview(self, obj):
        if obj.user and obj.user.avatar:
            return format_html('<img src="{}" class="profile-avatar-img" />', obj.user.avatar.url)
        initial = (obj.user.first_name[:1] if obj.user and obj.user.first_name else 'P').upper()
        return format_html('<div class="profile-avatar-placeholder">{}</div>', initial)

    @display(description="Profesional / Contacto")
    def user_name_and_contact(self, obj):
        if not obj.user:
            return "Sin usuario"
        full_name = obj.user.get_full_name() or obj.user.username
        email = obj.user.email or "Sin correo"
        phone = obj.user.phone_number or "Sin teléfono"
        return format_html(
            '<div><strong>{}</strong><br/><span style="color: #64748b; font-size: 0.8rem;">✉ {} | 📞 {}</span></div>',
            full_name, email, phone
        )

    @display(description="Documentos")
    def documents_summary(self, obj):
        docs = obj.documents.all()
        count = docs.count()
        if count == 0:
            return format_html('<span style="color: #94a3b8; font-size: 0.8rem;">Sin documentos</span>')
        approved = docs.filter(status='APPROVED').count()
        pending = docs.filter(status='PENDING').count()
        rejected = docs.filter(status='REJECTED').count()
        return format_html(
            '<div style="font-size: 0.8rem;"><strong>{} doc(s)</strong><br/><span style="color: #059669;">✓ {} aprobados</span> | <span style="color: #d97706;">⏳ {} pendientes</span> | <span style="color: #ef4444;">❌ {} rechazados</span></div>',
            count, approved, pending, rejected
        )

    @display(description="Fotos Portafolio")
    def photos_count(self, obj):
        count = obj.photos.count()
        return format_html('<span>📷 {} foto(s)</span>', count)

    @display(description="Asociados")
    def referrals_count_display(self, obj):
        earned = obj.referrals_rewards_earned_count
        limit = obj.referral_max_rewards_per_user
        if obj.referral_has_reached_max_rewards:
            badge = f'<span style="background: #e0e7ff; color: #3730a3; padding: 2px 6px; border-radius: 4px; font-weight: 600; font-size: 0.75rem;">🏆 {earned}/{limit} max</span>'
        elif limit > 0:
            badge = f'<span style="color: #64748b; font-size: 0.75rem;">🎁 {earned}/{limit}</span>'
        else:
            badge = f'<span style="color: #64748b; font-size: 0.75rem;">🎁 {earned} (ilim.)</span>'
        return format_html(
            '<div style="font-size: 0.8rem;"><strong>{} pend.</strong> / {} tot.<br>{}</div>',
            obj.referrals_pending_count, obj.referrals_total_count, format_html(badge)
        )

    @display(description="Estado")
    def verification_badge(self, obj):
        if obj.is_verified:
            return format_html('<span class="badge-status-verified" style="background: #dcfce7; color: #15803d; padding: 4px 8px; border-radius: 6px; font-weight: 700;">✓ Habilitado</span>')
        if obj.verification_status == 'REJECTED' or obj.rejection_reason:
            return format_html('<span class="badge-status-rejected" style="background: #fee2e2; color: #b91c1c; padding: 4px 8px; border-radius: 6px; font-weight: 700;">❌ Rechazado</span>')
        return format_html('<span class="badge-status-pending" style="background: #fef3c7; color: #b45309; padding: 4px 8px; border-radius: 6px; font-weight: 700;">⏳ Pendiente</span>')

    @display(description="Acción Rápida")
    def quick_action(self, obj):
        url = reverse('admin:users_professionalprofile_toggle_verify', args=[obj.pk])
        if obj.is_verified:
            return format_html('<a href="{}" class="btn-verify-action unverify">Deshabilitar</a>', url)
        return format_html('<a href="{}" class="btn-verify-action verify">✓ Habilitar</a>', url)

    def verification_banner(self, obj):
        if not obj:
            return ""
        if obj.is_verified:
            return format_html(
                '<div style="background-color: #d1fae5; border: 1px solid #a7f3d0; color: #065f46; padding: 12px 16px; border-radius: 8px; font-weight: 600;">'
                '✓ Este perfil profesional está VERIFICADO y HABILITADO para recibir trabajos.'
                '</div>'
            )
        if obj.verification_status == 'REJECTED' or obj.rejection_reason:
            reason_text = obj.rejection_reason or "Sin motivo especificado"
            return format_html(
                '<div style="background-color: #fee2e2; border: 1px solid #fca5a5; color: #991b1b; padding: 12px 16px; border-radius: 8px; font-weight: 600;">'
                '❌ Este perfil profesional ha sido RECHAZADO / OBSERVADO.<br/>'
                '<span style="font-size: 0.85rem; font-weight: normal; margin-top: 4px; display: block;">'
                '<strong>Motivo del Rechazo visible en la app del maestro:</strong> {}</span>'
                '</div>',
                reason_text
            )
        return format_html(
            '<div style="background-color: #fef3c7; border: 1px solid #fde68a; color: #92400e; padding: 12px 16px; border-radius: 8px; font-weight: 600;">'
            '⏳ Este perfil está PENDIENTE DE REVISIÓN y deshabilitado para recibir trabajos en la app.'
            '</div>'
        )
    verification_banner.short_description = "Estado de Verificación Actual"


    def documents_and_photos_gallery(self, obj):
        if not obj or not obj.pk:
            return "Guarda el perfil primero para adjuntar documentos o fotos."

        html = ['<div style="background: #ffffff; padding: 16px; border: 1px solid #e2e8f0; border-radius: 12px;">']

        # Avatar foto
        html.append('<h4 style="font-weight: 700; color: #0d2b45; margin-bottom: 10px;">Foto de Perfil del Usuario:</h4>')
        if obj.user and obj.user.avatar:
            html.append(f'<div style="margin-bottom: 20px;"><a href="{obj.user.avatar.url}" target="_blank"><img src="{obj.user.avatar.url}" style="max-height: 160px; border-radius: 12px; border: 2px solid #e2e8f0; object-fit: cover;" /></a></div>')
        else:
            html.append('<p style="color: #94a3b8; font-size: 0.9rem; margin-bottom: 20px;">No ha subido foto de perfil.</p>')

        # Documentos
        docs = obj.documents.all()
        html.append('<h4 style="font-weight: 700; color: #0d2b45; margin-bottom: 10px;">Documentos de Identidad y Certificados Registrados:</h4>')
        if docs.exists():
            html.append('<div class="doc-gallery-grid" style="display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 14px;">')
            for doc in docs:
                file_url = doc.file.url if doc.file else '#'
                is_img = file_url.lower().endswith(('.png', '.jpg', '.jpeg', '.webp'))
                status_color = '#10b981' if doc.status == 'APPROVED' else ('#ef4444' if doc.status == 'REJECTED' else '#f59e0b')
                status_bg = '#d1fae5' if doc.status == 'APPROVED' else ('#fee2e2' if doc.status == 'REJECTED' else '#fef3c7')
                edit_url = reverse('admin:users_professionaldocument_change', args=[doc.pk])
                is_cedula = 'cédula' in doc.name.lower() or 'cedula' in doc.name.lower()
                
                html.append(f'<div class="doc-card-item" style="border: 2px solid {"#3b82f6" if is_cedula else "#e2e8f0"}; padding: 12px; border-radius: 10px; background: {"#eff6ff" if is_cedula else "#f8fafc"}; display: flex; flex-direction: column;">')
                if is_img:
                    html.append(f'<a href="{file_url}" target="_blank"><img src="{file_url}" style="width: 100%; height: 120px; object-fit: cover; border-radius: 8px; border: 1px solid #cbd5e1;" /></a>')
                else:
                    html.append(f'<div style="height: 120px; display: flex; align-items: center; justify-content: center; background: #e2e8f0; border-radius: 8px; font-size: 36px;">📄</div>')
                
                html.append(f'<div style="font-weight: 700; font-size: 0.9rem; color: #0f172a; margin-top: 8px;" title="{doc.name}">')
                if is_cedula:
                    html.append('🪪 ')
                html.append(f'{doc.name}</div>')
                
                html.append(f'<div style="display: inline-block; margin-top: 4px; padding: 2px 8px; border-radius: 6px; font-size: 0.75rem; color: {status_color}; background-color: {status_bg}; font-weight: 700; align-self: flex-start;">{doc.get_status_display()}</div>')
                
                if doc.status == 'REJECTED' and doc.rejection_reason:
                    html.append(f'<div style="font-size: 0.72rem; color: #b91c1c; margin-top: 4px; font-weight: 500; background: #fff; padding: 4px; border-radius: 4px; border: 1px solid #fca5a5;"><strong>Motivo:</strong> {doc.rejection_reason}</div>')
                
                html.append('<div style="margin-top: auto; padding-top: 8px; display: flex; justify-content: space-between; align-items: center; font-size: 0.75rem;">')
                html.append(f'<a href="{file_url}" target="_blank" style="color: #0284c7; font-weight: 600; text-decoration: underline;">🔍 Ver original</a>')
                html.append(f'<a href="{edit_url}" style="background-color: #0d2b45; color: #ffffff; padding: 4px 8px; border-radius: 6px; font-weight: 600; text-decoration: none;">⚙️ Estado / Motivo</a>')
                html.append('</div>')
                html.append('</div>')
            html.append('</div>')
        else:
            html.append('<p style="color: #94a3b8; font-size: 0.9rem; margin-bottom: 20px;">Sin documentos adjuntos.</p>')


        # Fotos de Portafolio
        photos = obj.photos.all()
        html.append('<h4 style="font-weight: 700; color: #0d2b45; margin-top: 16px; margin-bottom: 10px;">Fotos del Portafolio de Trabajos:</h4>')
        if photos.exists():
            html.append('<div class="doc-gallery-grid">')
            for p in photos:
                if p.image:
                    html.append(f'<div class="doc-card-item"><a href="{p.image.url}" target="_blank"><img src="{p.image.url}" /></a><span style="font-size: 0.75rem; color: #64748b;">Trabajo Portafolio</span></div>')
            html.append('</div>')
        else:
            html.append('<p style="color: #94a3b8; font-size: 0.9rem;">Sin fotos de portafolio.</p>')

        html.append('</div>')
        return mark_safe(''.join(html))
    documents_and_photos_gallery.short_description = "Galería Completa de Fotos y Documentación"

    @admin.action(description="Marcar perfiles seleccionados como HABILITADOS / VERIFICADOS")
    def make_verified(self, request, queryset):
        for profile in queryset:
            profile.is_verified = True
            profile.verification_status = ProfessionalProfile.VerificationStatus.APPROVED
            profile.rejection_reason = None
            profile.save()
        self.message_user(request, "Los perfiles seleccionados han sido verificados y habilitados con éxito.", level=messages.SUCCESS)

    @admin.action(description="Poner perfiles seleccionados en PENDIENTE DE REVISIÓN")
    def make_unverified(self, request, queryset):
        for profile in queryset:
            profile.is_verified = False
            profile.verification_status = ProfessionalProfile.VerificationStatus.PENDING
            profile.save()
        self.message_user(request, "Los perfiles seleccionados han sido puestos en estado Pendiente de Revisión.", level=messages.SUCCESS)

    @admin.action(description="Marcar perfiles seleccionados como RECHAZADOS / OBSERVADOS")
    def make_rejected(self, request, queryset):
        for profile in queryset:
            profile.is_verified = False
            profile.verification_status = ProfessionalProfile.VerificationStatus.REJECTED
            if not profile.rejection_reason:
                profile.rejection_reason = "Antecedentes o documentos no cumplen con los estándares requeridos. Por favor vuelve a subir fotos legibles de tu carnet o certificados."
            profile.save()
        self.message_user(request, "Los perfiles seleccionados han sido marcados como RECHAZADOS y notificados.", level=messages.WARNING)

@admin.register(ProfessionalDocument)
class ProfessionalDocumentAdmin(ModelAdmin):
    list_display = ('name', 'profile', 'status', 'rejection_reason', 'is_visible', 'uploaded_at')
    list_filter = ('status', 'is_visible', 'uploaded_at')
    search_fields = ('name', 'profile__user__username', 'profile__user__email', 'rejection_reason')
    actions = ['approve_documents', 'reject_documents']

    @admin.action(description="Aprobar documentos seleccionados")
    def approve_documents(self, request, queryset):
        for doc in queryset:
            doc.status = 'APPROVED'
            doc.rejection_reason = None
            doc.save()
            if doc.profile:
                # If all docs are approved, mark profile as verified
                if not doc.profile.documents.filter(status__in=['PENDING', 'REJECTED']).exists():
                    doc.profile.is_verified = True
                    doc.profile.verification_status = ProfessionalProfile.VerificationStatus.APPROVED
                    doc.profile.rejection_reason = None
                    doc.profile.save()
        self.message_user(request, "Los documentos seleccionados han sido APROBADOS.", level=messages.SUCCESS)

    @admin.action(description="Rechazar documentos seleccionados")
    def reject_documents(self, request, queryset):
        for doc in queryset:
            doc.status = 'REJECTED'
            if not doc.rejection_reason:
                doc.rejection_reason = f"El documento '{doc.name}' fue rechazado por el administrador. Por favor vuelve a subirlo con mejor calidad."
            doc.save()
            if doc.profile:
                doc.profile.is_verified = False
                doc.profile.verification_status = ProfessionalProfile.VerificationStatus.REJECTED
                doc.profile.rejection_reason = doc.rejection_reason
                doc.profile.save()
        self.message_user(request, "Los documentos seleccionados han sido RECHAZADOS y el perfil notificado.", level=messages.WARNING)


@admin.register(UserReport)
class UserReportAdmin(ModelAdmin):
    list_display = ('reporter', 'reported_user', 'reason', 'is_resolved', 'created_at')
    list_filter = ('is_resolved', 'created_at')
    search_fields = ('reporter__username', 'reported_user__username', 'reason')
    list_editable = ('is_resolved',)


@admin.register(AssociateReferral)
class AssociateReferralAdmin(ModelAdmin):
    list_display = ('referred_user', 'referrer', 'referral_code_used', 'reward_granted', 'created_at')
    list_filter = ('reward_granted', 'created_at')
    search_fields = (
        'referral_code_used',
        'referrer__username',
        'referrer__first_name',
        'referrer__last_name',
        'referrer__email',
        'referred_user__username',
        'referred_user__first_name',
        'referred_user__last_name',
        'referred_user__email',
    )
    readonly_fields = ('created_at',)
    ordering = ('-created_at',)


@admin.register(ReferralRewardLog)
class ReferralRewardLogAdmin(ModelAdmin):
    list_display = ('professional', 'plan', 'days_granted', 'referrals_count_at_time', 'new_plan_expires_at', 'granted_at')
    list_filter = ('plan', 'granted_at')
    search_fields = (
        'professional__username',
        'professional__first_name',
        'professional__last_name',
        'professional__email',
    )
    readonly_fields = ('granted_at',)
    ordering = ('-granted_at',)


@admin.register(ReferralProgramContent)
class ReferralProgramContentAdmin(ModelAdmin):
    list_display = ('language_badge', 'hero_title', 'is_active', 'updated_at')
    list_filter = ('language', 'is_active')
    search_fields = ('hero_title', 'hero_description', 'share_message')

    @display(description="Idioma")
    def language_badge(self, obj):
        flag_map = {
            'es': '🇪🇸 Español (es)',
            'en': '🇬🇧 English (en)',
            'fr': '🇫🇷 Français (fr)',
        }
        return flag_map.get(obj.language, obj.get_language_display())

    fieldsets = (
        ('Idioma y Estado', {
            'fields': (
                ('language', 'is_active'),
            ),
            'description': 'Selecciona el idioma correspondiente a este grupo de textos y si está activo.'
        }),
        ('Pantalla Principal del Código de Asociado', {
            'fields': (
                'hero_title',
                'hero_description',
                'share_message',
            ),
            'description': 'Textos de la cabecera y plantilla para compartir en redes/WhatsApp. Usa comodines {target}, {days}, {plan} y {code}.'
        }),
        ('Instructivo: ¿Cómo funciona?', {
            'fields': (
                'how_it_works_title',
                'step_1',
                'step_2',
                'step_3',
            ),
            'description': 'Pasos mostrados al final de la pantalla de asociados. En el Paso 3 puedes usar {target}, {days} y {plan}.'
        }),
        ('Banners y Secciones en la App', {
            'fields': (
                ('banner_title', 'banner_subtitle'),
                'my_plan_invite_text',
                'active_benefit_text',
            ),
            'description': 'Textos del banner en Perfil y tarjeta informativa en la pantalla "Mi Plan".'
        }),
        ('Notificaciones (Push FCM y WebSocket)', {
            'fields': (
                'notification_new_referral',
                'notification_reward_earned',
            ),
            'description': 'Mensajes enviados al maestro. En nuevo referido usa {name}, {pending}, {target}. En meta alcanzada usa {target}, {days}, {plan}.'
        }),
        ('Formularios de Registro', {
            'fields': (
                ('registration_code_label', 'registration_code_hint'),
            ),
            'description': 'Etiqueta y placeholder del campo opcional de código en los registros de clientes y maestros.'
        }),
    )



@admin.register(Banner)
class BannerAdmin(ModelAdmin):
    list_display = ('display_title', 'app_type', 'municipality', 'is_active', 'display_order')
    list_filter = ('app_type', 'municipality', 'is_active')
    search_fields = ('title', 'subtitle', 'municipality__name', 'municipality__code')
    list_editable = ('is_active', 'display_order')

    @display(description="Título", ordering="title")
    def display_title(self, obj):
        return obj.title if obj.title else mark_safe('<span class="text-gray-400 italic">(Sin título)</span>')


@admin.register(WelcomeEmailTemplate)
class WelcomeEmailTemplateAdmin(ModelAdmin):
    list_display = ('user_type', 'is_active', 'subject', 'sender_name', 'updated_at')
    list_editable = ('is_active',)
    list_filter = ('user_type', 'is_active', 'use_raw_html')
    fieldsets = (
        ('Estado y Remitente', {
            'fields': ('user_type', 'is_active', ('sender_name', 'reply_to'))
        }),
        ('Asunto y Vista Previa', {
            'fields': ('subject', 'preheader')
        }),
        ('Encabezado del Correo', {
            'fields': (('header_bg_color', 'accent_color'), 'header_badge', 'header_title', 'header_subtitle')
        }),
        ('Contenido del Correo', {
            'fields': ('body_html', 'body_text', ('cta_text', 'cta_url'), 'footer_text'),
            'description': 'Variables disponibles: {first_name}, {last_name}, {full_name}, {email}, {phone_number}, {user_type}, {support_email}, {year}'
        }),
        ('Modo HTML Completo (Avanzado)', {
            'fields': ('use_raw_html', 'raw_html'),
            'classes': ('collapse',)
        }),
    )

