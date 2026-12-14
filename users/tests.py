from django.test import TestCase, override_settings
from users.models import SystemSetting, User, UserAddress
from core.schema import schema

class SubscriptionVersionBlockingTestCase(TestCase):
    def setUp(self):
        self.setting = SystemSetting.get_settings()

    def test_version_blocking_logic(self):
        self.setting.subscriptions_enabled_ios = True
        self.setting.subscriptions_min_version_ios = "1.0.5"
        self.setting.subscriptions_blocked_versions_ios = "1.0.6, 1.0.7"
        self.setting.save()

        # Older than min_version
        self.assertFalse(self.setting.is_subscription_enabled_for_version('ios', '1.0.4'))
        # Equal to min_version
        self.assertTrue(self.setting.is_subscription_enabled_for_version('ios', '1.0.5'))
        self.assertTrue(self.setting.is_subscription_enabled_for_version('ios', '1.0.5+10'))
        # Blocked version
        self.assertFalse(self.setting.is_subscription_enabled_for_version('ios', '1.0.6'))
        self.assertFalse(self.setting.is_subscription_enabled_for_version('ios', '1.0.6+99'))
        self.assertFalse(self.setting.is_subscription_enabled_for_version('ios', '1.0.7'))
        # Newer allowed version
        self.assertTrue(self.setting.is_subscription_enabled_for_version('ios', '1.0.8'))

    def test_master_switch_disabled(self):
        self.setting.subscriptions_enabled_ios = False
        self.setting.save()
        self.assertFalse(self.setting.is_subscription_enabled_for_version('ios', '1.0.8'))

    def test_graphql_app_config_query(self):
        self.setting.subscriptions_enabled_ios = True
        self.setting.subscriptions_min_version_ios = "1.0.5"
        self.setting.subscriptions_blocked_versions_ios = "1.0.6"
        self.setting.save()

        q_blocked = '''
        query {
          appConfig(platform: "ios", appVersion: "1.0.6") {
            subscriptionsEnabledIos
            isSubscriptionsEnabled
            subscriptionsBlockedVersionsIos
            subscriptionsMinVersionIos
          }
        }
        '''
        res_blocked = schema.execute(q_blocked)
        self.assertFalse(res_blocked.data['appConfig']['subscriptionsEnabledIos'])
        self.assertFalse(res_blocked.data['appConfig']['isSubscriptionsEnabled'])
        self.assertEqual(res_blocked.data['appConfig']['subscriptionsBlockedVersionsIos'], "1.0.6")

        q_allowed = '''
        query {
          appConfig(platform: "ios", appVersion: "1.0.8") {
            subscriptionsEnabledIos
            isSubscriptionsEnabled
          }
        }
        '''
        res_allowed = schema.execute(q_allowed)
        self.assertTrue(res_allowed.data['appConfig']['subscriptionsEnabledIos'])
        self.assertTrue(res_allowed.data['appConfig']['isSubscriptionsEnabled'])


class NationwideCoverageTestCase(TestCase):
    def setUp(self):
        from users.models import User, ProfessionalProfile
        self.setting = SystemSetting.get_settings()
        self.setting.nationwide_coverage_mode = False
        self.setting.use_global_coverage_radius = False
        self.setting.global_coverage_radius_km = 100
        self.setting.save()

        # Maestro en Santiago (lat -33.4489, lon -70.6693) con radio de 10 km
        self.prof_user = User.objects.create_user(
            username='maestro_santiago',
            email='maestro_santiago@test.com',
            password='password123',
            user_type=User.UserType.PROFESSIONAL,
            is_available=True,
            first_name='Juan',
            last_name='Perez'
        )
        self.profile = ProfessionalProfile.objects.create(
            user=self.prof_user,
            service_radius=10,
            latitude=-33.4489,
            longitude=-70.6693,
            is_verified=True
        )

    def test_nationwide_coverage_flag_detection(self):
        self.setting.nationwide_coverage_mode = False
        self.setting.save()
        self.assertFalse(SystemSetting.is_nationwide_coverage_active())

        self.setting.nationwide_coverage_mode = True
        self.setting.save()
        self.assertTrue(SystemSetting.is_nationwide_coverage_active())

    def test_search_nearby_professionals_nationwide(self):
        # Consulta desde Valparaíso (~100 km de distancia de Santiago)
        # Lat: -33.0472, Lon: -71.6127
        query = '''
        query {
          nearbyProfessionals(latitude: -33.0472, longitude: -71.6127) {
            id
            username
            distance
          }
        }
        '''
        # 1. Con modo nacional desactivado: No debe retornar al maestro (100 km > 10 km)
        self.setting.nationwide_coverage_mode = False
        self.setting.save()
        res = schema.execute(query)
        self.assertIsNone(res.errors)
        self.assertEqual(len(res.data['nearbyProfessionals']), 0)

        # 2. Con modo nacional activado: Debe retornar al maestro de Santiago
        self.setting.nationwide_coverage_mode = True
        self.setting.save()
        res = schema.execute(query)
        self.assertIsNone(res.errors)
        self.assertEqual(len(res.data['nearbyProfessionals']), 1)
        self.assertEqual(res.data['nearbyProfessionals'][0]['username'], 'maestro_santiago')
        # La distancia debe ser calculada y superior a 90 km
        self.assertGreater(res.data['nearbyProfessionals'][0]['distance'], 90.0)

    def test_create_job_radius_validation_nationwide(self):
        from users.models import User
        from django.test import RequestFactory
        from jobs.schema import CreateJob
        import datetime

        # Cliente en Valparaíso (~100 km de distancia)
        customer = User.objects.create_user(
            username='cliente_valpo',
            email='cliente_valpo@test.com',
            password='password123',
            user_type=User.UserType.CUSTOMER,
            latitude=-33.0472,
            longitude=-71.6127
        )

        rf = RequestFactory()
        request = rf.post('/graphql/')
        request.user = customer

        mutation_gql = '''
        mutation {
          createJob(
            professionalId: %d,
            scheduledDate: "%s",
            scheduledTime: "10:00:00",
            description: "Reparación techo",
            agreedPrice: "50000",
            address: "Valparaíso centro"
          ) {
            job {
              id
              status
            }
          }
        }
        ''' % (self.prof_user.id, (datetime.date.today() + datetime.timedelta(days=1)).isoformat())

        # 1. Modo nacional apagado: debe fallar con error de radio
        self.setting.nationwide_coverage_mode = False
        self.setting.save()
        res_fail = schema.execute(mutation_gql, context_value=request)
        self.assertIsNotNone(res_fail.errors)
        self.assertIn("radio de cobertura", str(res_fail.errors[0]))

        # 2. Modo nacional encendido: debe crear el trabajo exitosamente
        self.setting.nationwide_coverage_mode = True
        self.setting.save()
        res_ok = schema.execute(mutation_gql, context_value=request)
        self.assertIsNone(res_ok.errors)
        self.assertIsNotNone(res_ok.data['createJob']['job']['id'])

    def test_global_coverage_radius_100km_editable_and_profile_fallback(self):
        # Valparaíso (~98.5 km de Santiago) y Talca (~240 km de Santiago)
        valpo_query = '''
        query {
          nearbyProfessionals(latitude: -33.0472, longitude: -71.6127) {
            id
            username
            distance
          }
        }
        '''
        talca_query = '''
        query {
          nearbyProfessionals(latitude: -35.4264, longitude: -71.6554) {
            id
            username
            distance
          }
        }
        '''

        # 1. Radio global activo en 100 km (aunque el maestro tiene service_radius=10)
        self.setting.nationwide_coverage_mode = False
        self.setting.use_global_coverage_radius = True
        self.setting.global_coverage_radius_km = 100
        self.setting.save()

        res_valpo = schema.execute(valpo_query)
        self.assertIsNone(res_valpo.errors)
        self.assertEqual(len(res_valpo.data['nearbyProfessionals']), 1)

        res_talca = schema.execute(talca_query)
        self.assertIsNone(res_talca.errors)
        self.assertEqual(len(res_talca.data['nearbyProfessionals']), 0)

        # 2. Editar radio global a 50 km: ahora Valparaíso (~98.5 km) queda fuera
        self.setting.global_coverage_radius_km = 50
        self.setting.save()
        res_valpo_50 = schema.execute(valpo_query)
        self.assertIsNone(res_valpo_50.errors)
        self.assertEqual(len(res_valpo_50.data['nearbyProfessionals']), 0)

        # 3. Editar radio global a 260 km: ahora Talca (~240 km) aparece
        self.setting.global_coverage_radius_km = 260
        self.setting.save()
        res_talca_260 = schema.execute(talca_query)
        self.assertIsNone(res_talca_260.errors)
        self.assertEqual(len(res_talca_260.data['nearbyProfessionals']), 1)

        # 4. Desactivar radio global: vuelve a respetar el service_radius=10 del maestro
        self.setting.use_global_coverage_radius = False
        self.setting.save()
        res_valpo_profile = schema.execute(valpo_query)
        self.assertIsNone(res_valpo_profile.errors)
        self.assertEqual(len(res_valpo_profile.data['nearbyProfessionals']), 0)

    def test_update_coverage_settings_admin_mutation(self):
        from users.models import User
        from django.test import RequestFactory

        admin_user = User.objects.create_user(
            username='admin_coverage',
            email='admin_coverage@test.com',
            password='password123',
            is_staff=True,
            is_superuser=True,
        )
        rf = RequestFactory()
        request = rf.post('/graphql/')
        request.user = admin_user

        mutation = '''
        mutation {
          updateCoverageSettings(
            useGlobalCoverageRadius: true,
            globalCoverageRadiusKm: 120,
            nationwideCoverageMode: false
          ) {
            success
            useGlobalCoverageRadius
            globalCoverageRadiusKm
            nationwideCoverageMode
            message
          }
        }
        '''
        res = schema.execute(mutation, context_value=request)
        self.assertIsNone(res.errors)
        self.assertTrue(res.data['updateCoverageSettings']['success'])
        self.assertTrue(res.data['updateCoverageSettings']['useGlobalCoverageRadius'])
        self.assertEqual(res.data['updateCoverageSettings']['globalCoverageRadiusKm'], 120)
        self.assertFalse(res.data['updateCoverageSettings']['nationwideCoverageMode'])

        # Verificar que appConfig refleja los valores guardados
        cfg_res = schema.execute('''
        query {
          appConfig {
            useGlobalCoverageRadius
            globalCoverageRadiusKm
            nationwideCoverageMode
          }
        }
        ''')
        self.assertIsNone(cfg_res.errors)
        self.assertTrue(cfg_res.data['appConfig']['useGlobalCoverageRadius'])
        self.assertEqual(cfg_res.data['appConfig']['globalCoverageRadiusKm'], 120)


class RegisterUserPhoneValidationTestCase(TestCase):
    def test_register_user_missing_phone_succeeds_with_null(self):
        from users.models import User
        mutation = '''
        mutation {
          registerUser(
            email: "test_nophone@example.com",
            password: "Password123!",
            firstName: "Juan",
            lastName: "Perez",
            phoneNumber: ""
          ) {
            success
            user {
              id
              phoneNumber
            }
          }
        }
        '''
        res = schema.execute(mutation)
        self.assertIsNone(res.errors)
        self.assertTrue(res.data['registerUser']['success'])
        self.assertIsNone(res.data['registerUser']['user']['phoneNumber'])

        mutation_null = '''
        mutation {
          registerUser(
            email: "test_nullphone@example.com",
            password: "Password123!",
            firstName: "Ana",
            lastName: "Diaz",
            phoneNumber: null
          ) {
            success
            user {
              id
              phoneNumber
            }
          }
        }
        '''
        res_null = schema.execute(mutation_null)
        self.assertIsNone(res_null.errors)
        self.assertTrue(res_null.data['registerUser']['success'])
        self.assertIsNone(res_null.data['registerUser']['user']['phoneNumber'])
        self.assertIsNone(User.objects.get(email="test_nullphone@example.com").phone_number)

    def test_register_user_duplicate_phone_fails(self):
        from users.models import User
        User.objects.create_user(
            username="existing@example.com",
            email="existing@example.com",
            password="Password123!",
            phone_number="+56912345678"
        )
        mutation = '''
        mutation {
          registerUser(
            email: "new_user@example.com",
            password: "Password123!",
            firstName: "Pedro",
            lastName: "Gomez",
            phoneNumber: "+56912345678"
          ) {
            success
          }
        }
        '''
        res = schema.execute(mutation)
        self.assertIsNotNone(res.errors)
        self.assertIn("El número de teléfono ya está registrado", str(res.errors))

    def test_register_user_with_valid_phone_succeeds(self):
        mutation = '''
        mutation {
          registerUser(
            email: "valid_user@example.com",
            password: "Password123!",
            firstName: "Maria",
            lastName: "Lopez",
            phoneNumber: "+56987654321"
          ) {
            success
            user {
              id
              phoneNumber
            }
          }
        }
        '''
        res = schema.execute(mutation)
        self.assertIsNone(res.errors)
        self.assertTrue(res.data['registerUser']['success'])
        self.assertEqual(res.data['registerUser']['user']['phoneNumber'], "+56987654321")

    def test_register_user_duplicate_phone_with_different_format_fails(self):
        from users.models import User
        User.objects.create_user(
            username="existing_variant@example.com",
            email="existing_variant@example.com",
            password="Password123!",
            phone_number="+56912345678"
        )
        # Register using variation without +56
        mutation = '''
        mutation {
          registerUser(
            email: "variant_user@example.com",
            password: "Password123!",
            firstName: "Carlos",
            lastName: "Soto",
            phoneNumber: "912345678"
          ) {
            success
          }
        }
        '''
        res = schema.execute(mutation)
        self.assertIsNotNone(res.errors)
        self.assertIn("El número de teléfono ya está registrado", str(res.errors))

    def test_check_user_existence_returns_user_message(self):
        from users.models import User
        User.objects.create_user(
            username="existing_check@example.com",
            email="existing_check@example.com",
            password="Password123!",
            phone_number="+56998877665"
        )
        query = '''
        query {
          checkUserExistence(phoneNumber: "+56998877665") {
            phoneExists
            emailExists
            userMessage
            message
          }
        }
        '''
        res = schema.execute(query)
        self.assertIsNone(res.errors)
        data = res.data['checkUserExistence']
        self.assertTrue(data['phoneExists'])
        self.assertIn("El número de teléfono ya está registrado", data['userMessage'])
        self.assertEqual(data['userMessage'], data['message'])

    def test_update_profile_empty_phone_does_not_erase_existing_phone(self):
        from users.models import User
        user = User.objects.create_user(
            username="preserve_phone@example.com",
            email="preserve_phone@example.com",
            password="Password123!",
            phone_number="+56911223344"
        )
        class MockContext:
            def __init__(self, user):
                self.user = user

        mutation = '''
        mutation {
          updateProfile(
            firstName: "Juan",
            lastName: "Perez",
            email: "preserve_phone@example.com",
            phoneNumber: "   "
          ) {
            success
            user {
              phoneNumber
            }
          }
        }
        '''
        res = schema.execute(mutation, context_value=MockContext(user))
        self.assertIsNone(res.errors)
        user.refresh_from_db()
        self.assertEqual(user.phone_number, "+56911223344")

    def test_update_profile_clear_phone_sets_null(self):
        from users.models import User
        user = User.objects.create_user(
            username="clear_phone@example.com",
            email="clear_phone@example.com",
            password="Password123!",
            phone_number="+56911223355"
        )
        class MockContext:
            def __init__(self, user):
                self.user = user

        mutation = '''
        mutation {
          updateProfile(
            firstName: "Juan",
            lastName: "Perez",
            email: "clear_phone@example.com",
            clearPhone: true
          ) {
            success
            user {
              phoneNumber
            }
          }
        }
        '''
        res = schema.execute(mutation, context_value=MockContext(user))
        self.assertIsNone(res.errors)
        user.refresh_from_db()
        self.assertIsNone(user.phone_number)

    def test_user_clean_allows_null_or_empty_phone_for_non_staff(self):
        from users.models import User
        u = User(username="nophone@test.com", email="nophone@test.com", phone_number="", is_staff=False, is_superuser=False)
        u.clean()
        self.assertIsNone(u.phone_number)


from unittest.mock import patch
from users.models import Specialty, SubTag, Tag, SubscriptionPlan

class SocialAuthAndOnboardingTestCase(TestCase):
    def setUp(self):
        self.initial_plan = SubscriptionPlan.objects.create(
            name="Plan Inicial",
            price=0,
            duration_days=30,
            max_completed_jobs=3
        )
        self.specialty = Specialty.objects.create(name="Gasfitería")
        self.tag = Tag.objects.create(name="Instalaciones", specialty=self.specialty)
        self.subtag = SubTag.objects.create(name="Calefones", tag=self.tag)

    @patch('core.firebase.verify_firebase_token')
    def test_social_auth_new_tradesman(self, mock_verify):
        from users.models import User, ProfessionalProfile
        mock_verify.return_value = {
            'uid': 'google_test_uid_123',
            'email': 'maestro_google@clanship.cl',
            'name': 'Pedro Maestro',
            'picture': 'https://example.com/avatar.jpg',
            'firebase': {'sign_in_provider': 'google.com'}
        }

        # 1. Sin deferRegistration (app desactualizada): debe bloquear y NO crear usuario ni perfil
        legacy_mutation = '''
        mutation {
          socialAuth(idToken: "mock_token_abc", provider: "GOOGLE", appType: "TRADESMAN") {
            token
            success
          }
        }
        '''
        res_legacy = schema.execute(legacy_mutation)
        self.assertIsNotNone(res_legacy.errors)
        self.assertIn('teléfono, especialidad y zona de trabajo', str(res_legacy.errors))
        self.assertFalse(User.objects.filter(email='maestro_google@clanship.cl').exists())
        self.assertFalse(ProfessionalProfile.objects.filter(user__email='maestro_google@clanship.cl').exists())

        # 2. Con deferRegistration=true: debe devolver requiresOnboarding=True sin crear usuario en BD
        deferred_mutation = '''
        mutation {
          socialAuth(idToken: "mock_token_abc", provider: "GOOGLE", appType: "TRADESMAN", deferRegistration: true) {
            success
            token
            refreshToken
            isNewUser
            isProfileComplete
            requiresOnboarding
            pendingEmail
            pendingFirstName
            pendingLastName
            pendingProvider
            user {
              id
            }
          }
        }
        '''
        res = schema.execute(deferred_mutation)
        self.assertIsNone(res.errors)
        data = res.data['socialAuth']
        self.assertTrue(data['success'])
        self.assertTrue(data['isNewUser'])
        self.assertFalse(data['isProfileComplete'])
        self.assertTrue(data['requiresOnboarding'])
        self.assertIsNone(data['token'])
        self.assertIsNone(data['refreshToken'])
        self.assertIsNone(data['user'])
        self.assertEqual(data['pendingEmail'], 'maestro_google@clanship.cl')
        self.assertEqual(data['pendingFirstName'], 'Pedro')
        self.assertEqual(data['pendingLastName'], 'Maestro')
        self.assertEqual(data['pendingProvider'], 'GOOGLE')
        self.assertFalse(User.objects.filter(email='maestro_google@clanship.cl').exists())

        # 3. Al enviar teléfono, especialidad y zona/radio: crea usuario y perfil atómicamente
        complete_mutation = f'''
        mutation {{
          socialRegisterAndCompleteTradesmanOnboarding(
            idToken: "mock_token_abc",
            provider: "GOOGLE",
            phoneNumber: "+56911223344",
            specialtyId: "{self.specialty.id}",
            subtagIds: ["{self.subtag.id}"],
            address: "Providencia 1234, Santiago",
            latitude: -33.42,
            longitude: -70.61,
            serviceRadius: 15
          ) {{
            success
            token
            refreshToken
            isNewUser
            isProfileComplete
            user {{
              email
              firstName
              lastName
              phoneNumber
              userType
              authProvider
              isProfileComplete
              professionalProfile {{
                serviceRadius
                specialty {{
                  id
                  name
                }}
              }}
            }}
          }}
        }}
        '''
        res_complete = schema.execute(complete_mutation)
        self.assertIsNone(res_complete.errors)
        c_data = res_complete.data['socialRegisterAndCompleteTradesmanOnboarding']
        self.assertTrue(c_data['success'])
        self.assertTrue(c_data['isNewUser'])
        self.assertTrue(c_data['isProfileComplete'])
        self.assertIsNotNone(c_data['token'])
        self.assertIsNotNone(c_data['refreshToken'])
        self.assertEqual(c_data['user']['email'], 'maestro_google@clanship.cl')
        self.assertEqual(c_data['user']['firstName'], 'Pedro')
        self.assertEqual(c_data['user']['lastName'], 'Maestro')
        self.assertEqual(c_data['user']['userType'], 'PROFESSIONAL')
        self.assertEqual(c_data['user']['authProvider'], 'GOOGLE')
        self.assertEqual(c_data['user']['professionalProfile']['serviceRadius'], 15)

        u = User.objects.get(email='maestro_google@clanship.cl')
        self.assertEqual(u.social_uid, 'google_test_uid_123')
        self.assertTrue(u.is_profile_complete)
        self.assertIsNotNone(u.professional_profile)
        self.assertEqual(u.professional_profile.plan.name, 'Plan Inicial')

        # 4. Login posterior del maestro ya existente: autentica directo
        res_login = schema.execute(deferred_mutation)
        self.assertIsNone(res_login.errors)
        l_data = res_login.data['socialAuth']
        self.assertFalse(l_data['isNewUser'])
        self.assertFalse(l_data['requiresOnboarding'])
        self.assertTrue(l_data['isProfileComplete'])
        self.assertIsNotNone(l_data['token'])

    @patch('core.firebase.verify_firebase_token')
    def test_social_register_and_complete_tradesman_onboarding_atomic_rollback(self, mock_verify):
        from users.models import User, ProfessionalProfile
        mock_verify.return_value = {
            'uid': 'google_rollback_uid',
            'email': 'rollback_social@clanship.cl',
            'name': 'Ana Social',
            'firebase': {'sign_in_provider': 'google.com'}
        }

        cases = [
            f'phoneNumber: "", specialtyId: "{self.specialty.id}", address: "Santiago", serviceRadius: 10',
            'phoneNumber: "+56912345678", address: "Santiago", serviceRadius: 10',
            f'phoneNumber: "+56912345678", specialtyId: "{self.specialty.id}", address: "", serviceRadius: 10',
            f'phoneNumber: "+56912345678", specialtyId: "{self.specialty.id}", address: "Santiago", serviceRadius: 0',
        ]
        for args in cases:
            mutation = f'''
            mutation {{
              socialRegisterAndCompleteTradesmanOnboarding(
                idToken: "mock_token_rb",
                provider: "GOOGLE",
                {args}
              ) {{
                success
              }}
            }}
            '''
            res = schema.execute(mutation)
            self.assertIsNotNone(res.errors, f"Expected error for args: {args}")
            self.assertFalse(User.objects.filter(email='rollback_social@clanship.cl').exists())
            self.assertFalse(ProfessionalProfile.objects.filter(user__email='rollback_social@clanship.cl').exists())

    @patch('core.firebase.verify_firebase_token')
    def test_existing_customer_tradesman_social_and_token_auth_do_not_create_profile_before_onboarding(self, mock_verify):
        from users.models import User, ProfessionalProfile
        customer = User.objects.create_user(
            username='cliente_previo@clanship.cl',
            email='cliente_previo@clanship.cl',
            password='SecretPassword123!',
            first_name='Lucia',
            last_name='Vega',
            phone_number='+56988776655',
            address='Av. Providencia 100',
            user_type=User.UserType.CUSTOMER,
            is_profile_complete=True,
        )
        mock_verify.return_value = {
            'uid': 'google_customer_uid',
            'email': 'cliente_previo@clanship.cl',
            'name': 'Lucia Vega',
            'firebase': {'sign_in_provider': 'google.com'}
        }

        # 1. tokenAuth en app TRADESMAN NO debe convertir al CUSTOMER ni crear ProfessionalProfile
        from django.contrib.auth.models import AnonymousUser
        from django.test import RequestFactory
        token_req = RequestFactory().post('/graphql/')
        token_req.user = AnonymousUser()

        token_mut = '''
        mutation {
          tokenAuth(username: "cliente_previo@clanship.cl", password: "SecretPassword123!", appType: "TRADESMAN") {
            token
          }
        }
        '''
        res_tok = schema.execute(token_mut, context_value=token_req)
        self.assertIsNone(res_tok.errors)
        self.assertIsNotNone(res_tok.data['tokenAuth']['token'])
        customer.refresh_from_db()
        self.assertEqual(customer.user_type, User.UserType.CUSTOMER)
        self.assertFalse(ProfessionalProfile.objects.filter(user=customer).exists())

        # `me.isProfileComplete` en contexto TRADESMAN debe retornar False para este CUSTOMER
        class TradesmanCtx:
            def __init__(self, user):
                self.user = user
                self._app_type = 'TRADESMAN'

        res_me = schema.execute('{ me { isProfileComplete } }', context_value=TradesmanCtx(customer))
        self.assertIsNone(res_me.errors)
        self.assertFalse(res_me.data['me']['isProfileComplete'])

        # 2. socialAuth diferido en app TRADESMAN tampoco debe promover ni crear ProfessionalProfile
        social_mut = '''
        mutation {
          socialAuth(idToken: "mock_tok", provider: "GOOGLE", appType: "TRADESMAN", deferRegistration: true) {
            success
            token
            isNewUser
            requiresOnboarding
            pendingPhoneNumber
            pendingAddress
          }
        }
        '''
        res_soc = schema.execute(social_mut)
        self.assertIsNone(res_soc.errors)
        s_data = res_soc.data['socialAuth']
        self.assertTrue(s_data['requiresOnboarding'])
        self.assertIsNone(s_data['token'])
        self.assertFalse(s_data['isNewUser'])
        self.assertEqual(s_data['pendingPhoneNumber'], '+56988776655')
        self.assertEqual(s_data['pendingAddress'], 'Av. Providencia 100')
        customer.refresh_from_db()
        self.assertEqual(customer.user_type, User.UserType.CUSTOMER)
        self.assertFalse(ProfessionalProfile.objects.filter(user=customer).exists())

        # 3. Al completar social onboarding: recién ahí se promueve a PROFESSIONAL y crea perfil
        complete_mut = f'''
        mutation {{
          socialRegisterAndCompleteTradesmanOnboarding(
            idToken: "mock_tok",
            provider: "GOOGLE",
            phoneNumber: "+56988776655",
            specialtyId: "{self.specialty.id}",
            address: "Av. Providencia 100",
            serviceRadius: 15
          ) {{
            success
            token
            isNewUser
            isProfileComplete
            user {{
              userType
            }}
          }}
        }}
        '''
        res_comp = schema.execute(complete_mut)
        self.assertIsNone(res_comp.errors)
        comp_data = res_comp.data['socialRegisterAndCompleteTradesmanOnboarding']
        self.assertTrue(comp_data['success'])
        self.assertFalse(comp_data['isNewUser'])
        self.assertTrue(comp_data['isProfileComplete'])
        self.assertEqual(comp_data['user']['userType'], 'PROFESSIONAL')
        customer.refresh_from_db()
        self.assertEqual(customer.user_type, User.UserType.PROFESSIONAL)
        self.assertTrue(ProfessionalProfile.objects.filter(user=customer).exists())

    def test_complete_tradesman_onboarding_success(self):
        from users.models import User
        u = User.objects.create_user(
            username="onboarding_user@example.com",
            email="onboarding_user@example.com",
            first_name="Carlos",
            last_name="Valenzuela",
            auth_provider="GOOGLE",
            social_uid="uid_carlos",
            is_profile_complete=False
        )

        class MockContext:
            def __init__(self, user):
                self.user = user

        mutation = f'''
        mutation {{
          completeTradesmanOnboarding(
            phoneNumber: "+56977889900",
            specialtyId: "{self.specialty.id}",
            subtagIds: ["{self.subtag.id}"],
            address: "Providencia 1234, Santiago",
            latitude: -33.42,
            longitude: -70.61,
            serviceRadius: 15
          ) {{
            success
            user {{
              phoneNumber
              isProfileComplete
              professionalProfile {{
                isVerified
                serviceRadius
                specialty {{
                  id
                  name
                }}
              }}
            }}
          }}
        }}
        '''
        res = schema.execute(mutation, context_value=MockContext(u))
        self.assertIsNone(res.errors)
        data = res.data['completeTradesmanOnboarding']
        self.assertTrue(data['success'])
        self.assertEqual(data['user']['phoneNumber'], "+56977889900")
        self.assertTrue(data['user']['isProfileComplete'])
        self.assertEqual(data['user']['professionalProfile']['specialty']['name'], "Gasfitería")
        self.assertEqual(data['user']['professionalProfile']['serviceRadius'], 15)

        u.refresh_from_db()
        self.assertTrue(u.is_profile_complete)
        self.assertEqual(u.phone_number, "+56977889900")
        self.assertEqual(u.professional_profile.specialty, self.specialty)
        self.assertIn(self.subtag, u.professional_profile.subtags.all())

    def test_complete_tradesman_onboarding_with_work_tags(self):
        from users.models import User
        u = User.objects.create_user(
            username="onboarding_tags@example.com",
            email="onboarding_tags@example.com",
            auth_provider="GOOGLE",
            social_uid="uid_tags_123",
            is_profile_complete=False
        )

        class MockContext:
            def __init__(self, user):
                self.user = user

        mutation = f'''
        mutation {{
          completeTradesmanOnboarding(
            phoneNumber: "+56911223344",
            specialtyIds: ["{self.specialty.id}"],
            tagIds: ["{self.tag.id}"],
            subtagIds: ["{self.subtag.id}"],
            address: "Santiago Centro",
            latitude: -33.45,
            longitude: -70.65,
            serviceRadius: 20
          ) {{
            success
            user {{
              phoneNumber
              isProfileComplete
              professionalProfile {{
                serviceRadius
                specialty {{
                  id
                  name
                }}
              }}
            }}
          }}
        }}
        '''
        res = schema.execute(mutation, context_value=MockContext(u))
        self.assertIsNone(res.errors)
        data = res.data['completeTradesmanOnboarding']
        self.assertTrue(data['success'])
        self.assertEqual(data['user']['phoneNumber'], "+56911223344")
        self.assertTrue(data['user']['isProfileComplete'])
        self.assertEqual(data['user']['professionalProfile']['specialty']['name'], "Gasfitería")

        u.refresh_from_db()
        self.assertTrue(u.is_profile_complete)
        self.assertIn(self.specialty, u.professional_profile.specialties.all())
        self.assertIn(self.tag, u.professional_profile.tags.all())
        self.assertIn(self.subtag, u.professional_profile.subtags.all())

    def test_complete_tradesman_onboarding_duplicate_phone_fails(self):
        from users.models import User
        User.objects.create_user(
            username="other@example.com",
            email="other@example.com",
            phone_number="+56977889900"
        )
        u = User.objects.create_user(
            username="onboarding_user2@example.com",
            email="onboarding_user2@example.com",
            auth_provider="GOOGLE",
            social_uid="uid_carlos_2",
            is_profile_complete=False
        )

        class MockContext:
            def __init__(self, user):
                self.user = user

        mutation = f'''
        mutation {{
          completeTradesmanOnboarding(
            phoneNumber: "56977889900",
            specialtyId: "{self.specialty.id}"
          ) {{
            success
          }}
        }}
        '''
        res = schema.execute(mutation, context_value=MockContext(u))
        self.assertIsNotNone(res.errors)
        self.assertIn("ya está registrado", str(res.errors))

    def test_complete_tradesman_onboarding_missing_address_fails(self):
        from users.models import User
        u = User.objects.create_user(
            username="no_address@example.com",
            email="no_address@example.com",
            auth_provider="GOOGLE",
            social_uid="uid_no_address",
            is_profile_complete=False
        )

        class MockContext:
            def __init__(self, user):
                self.user = user

        mutation = f'''
        mutation {{
          completeTradesmanOnboarding(
            phoneNumber: "56988776655",
            specialtyId: "{self.specialty.id}",
            address: ""
          ) {{
            success
          }}
        }}
        '''
        res = schema.execute(mutation, context_value=MockContext(u))
        self.assertIsNotNone(res.errors)
        self.assertIn("zona de cobertura", str(res.errors).lower())

    def test_register_and_complete_tradesman_onboarding_success(self):
        from users.models import User
        mutation = f'''
        mutation {{
          registerAndCompleteTradesmanOnboarding(
            email: "full_tradesman@clanship.cl",
            password: "SecretPassword123!",
            firstName: "Pedro",
            lastName: "Perez",
            phoneNumber: "+56911223344",
            specialtyId: "{self.specialty.id}",
            address: "Av. Providencia 1234, Santiago",
            latitude: -33.4372,
            longitude: -70.6506,
            serviceRadius: 15
          ) {{
            success
            user {{
              email
              firstName
              lastName
              phoneNumber
              userType
              isProfileComplete
            }}
          }}
        }}
        '''
        res = schema.execute(mutation)
        self.assertIsNone(res.errors)
        data = res.data['registerAndCompleteTradesmanOnboarding']
        self.assertTrue(data['success'])
        self.assertEqual(data['user']['email'], 'full_tradesman@clanship.cl')
        self.assertEqual(data['user']['userType'], 'PROFESSIONAL')
        self.assertTrue(data['user']['isProfileComplete'])
        u = User.objects.get(email='full_tradesman@clanship.cl')
        self.assertTrue(u.check_password('SecretPassword123!'))
        self.assertEqual(u.professional_profile.service_radius, 15)

    def test_register_and_complete_tradesman_onboarding_atomic_rollback(self):
        from users.models import User, ProfessionalProfile
        cases = [
            '''
            phoneNumber: "+56999887766",
            address: "Av. Apoquindo 1000, Las Condes",
            serviceRadius: 10
            ''',
            f'''
            phoneNumber: "",
            specialtyId: "{self.specialty.id}",
            address: "Av. Apoquindo 1000, Las Condes",
            serviceRadius: 10
            ''',
            f'''
            phoneNumber: "+56999887766",
            specialtyId: "{self.specialty.id}",
            address: "Av. Apoquindo 1000, Las Condes",
            serviceRadius: 0
            ''',
        ]
        for args in cases:
            mutation = f'''
            mutation {{
              registerAndCompleteTradesmanOnboarding(
                email: "rollback_tradesman@clanship.cl",
                password: "SecretPassword123!",
                firstName: "Ana",
                lastName: "Lopez",
                {args}
              ) {{
                success
              }}
            }}
            '''
            res = schema.execute(mutation)
            self.assertIsNotNone(res.errors, f"Expected error for args: {args}")
            self.assertFalse(User.objects.filter(email="rollback_tradesman@clanship.cl").exists())
            self.assertFalse(ProfessionalProfile.objects.filter(user__email="rollback_tradesman@clanship.cl").exists())

    def test_register_and_complete_client_onboarding_success(self):
        from users.models import User
        mutation = '''
        mutation {
          registerAndCompleteClientOnboarding(
            email: "full_client@clanship.cl",
            password: "SecretPassword123!",
            firstName: "Camila",
            lastName: "Rojas",
            address: "Av. Libertador 500, Santiago",
            latitude: -33.4489,
            longitude: -70.6693,
            phoneNumber: "+56955443322"
          ) {
            success
            user {
              email
              firstName
              lastName
              phoneNumber
              userType
              isProfileComplete
            }
          }
        }
        '''
        res = schema.execute(mutation)
        self.assertIsNone(res.errors)
        data = res.data['registerAndCompleteClientOnboarding']
        self.assertTrue(data['success'])
        self.assertEqual(data['user']['email'], 'full_client@clanship.cl')
        self.assertEqual(data['user']['userType'], 'CUSTOMER')
        self.assertTrue(data['user']['isProfileComplete'])
        u = User.objects.get(email='full_client@clanship.cl')
        self.assertTrue(u.check_password('SecretPassword123!'))

    def test_register_and_complete_client_onboarding_atomic_rollback(self):
        from users.models import User
        mutation = '''
        mutation {
          registerAndCompleteClientOnboarding(
            email: "rollback_client@clanship.cl",
            password: "SecretPassword123!",
            firstName: "Camila",
            lastName: "Rojas",
            address: "",
            phoneNumber: "+56955443322"
          ) {
            success
          }
        }
        '''
        res = schema.execute(mutation)
        self.assertIsNotNone(res.errors)
        self.assertIn("dirección", str(res.errors).lower())
        self.assertFalse(User.objects.filter(email="rollback_client@clanship.cl").exists())

    def test_minimal_registration_email_flow(self):
        from users.models import User, ProfessionalProfile
        mutation = '''
        mutation {
          registerUser(
            email: "minimal_tradesman@clanship.cl",
            password: "SecretPassword123!",
            firstName: "Luis",
            lastName: "Gomez",
            userType: "PROFESSIONAL",
            minimalRegistration: true
          ) {
            success
          }
        }
        '''
        res = schema.execute(mutation)
        self.assertIsNotNone(res.errors)
        self.assertIn("teléfono, especialidad y zona de trabajo", str(res.errors))
        self.assertFalse(User.objects.filter(email="minimal_tradesman@clanship.cl").exists())
        self.assertFalse(ProfessionalProfile.objects.filter(user__email="minimal_tradesman@clanship.cl").exists())

        mutation_with_phone = '''
        mutation {
          registerUser(
            email: "legacy_tradesman@clanship.cl",
            password: "SecretPassword123!",
            firstName: "Luis",
            lastName: "Gomez",
            phoneNumber: "+56912345678",
            userType: "PROFESSIONAL"
          ) {
            success
          }
        }
        '''
        res_phone = schema.execute(mutation_with_phone)
        self.assertIsNotNone(res_phone.errors)
        self.assertIn("teléfono, especialidad y zona de trabajo", str(res_phone.errors))
        self.assertFalse(User.objects.filter(email="legacy_tradesman@clanship.cl").exists())

    def test_resume_incomplete_registration_flow(self):
        from users.models import User
        # 1. Simular usuario legado con registro incompleto en BD
        User.objects.create_user(
            username="resume_test@clanship.cl",
            email="resume_test@clanship.cl",
            password="MySecurePassword123!",
            first_name="Pedro",
            last_name="Perez",
            user_type=User.UserType.PROFESSIONAL,
            is_profile_complete=False,
        )

        # 2. Si intenta reanudar con contraseña errónea:
        wrong_pass_mutation = f'''
        mutation {{
          registerAndCompleteTradesmanOnboarding(
            email: "resume_test@clanship.cl",
            password: "WrongPassword123!",
            firstName: "Pedro",
            lastName: "Perez",
            phoneNumber: "+56977889900",
            specialtyId: "{self.specialty.id}",
            address: "Santiago Centro",
            serviceRadius: 10
          ) {{
            success
          }}
        }}
        '''
        res_wrong = schema.execute(wrong_pass_mutation)
        self.assertIsNotNone(res_wrong.errors)
        self.assertIn("registro está incompleto", str(res_wrong.errors))

        # 3. Si ingresa contraseña correcta y completa datos:
        resume_mutation = f'''
        mutation {{
          registerAndCompleteTradesmanOnboarding(
            email: "resume_test@clanship.cl",
            password: "MySecurePassword123!",
            firstName: "Pedro",
            lastName: "Perez",
            phoneNumber: "+56977889900",
            specialtyId: "{self.specialty.id}",
            address: "Santiago Centro",
            serviceRadius: 15
          ) {{
            success
            user {{
              isProfileComplete
              phoneNumber
            }}
          }}
        }}
        '''
        res_ok = schema.execute(resume_mutation)
        self.assertIsNone(res_ok.errors)
        self.assertTrue(res_ok.data['registerAndCompleteTradesmanOnboarding']['success'])
        self.assertTrue(res_ok.data['registerAndCompleteTradesmanOnboarding']['user']['isProfileComplete'])
        self.assertEqual(res_ok.data['registerAndCompleteTradesmanOnboarding']['user']['phoneNumber'], '+56977889900')

    def test_resolver_is_profile_complete_for_tradesman(self):
        from users.models import User, ProfessionalProfile
        user = User.objects.create_user(
            username="tradesman_incomplete@clanship.cl",
            email="tradesman_incomplete@clanship.cl",
            user_type="PROFESSIONAL",
            is_profile_complete=True # Marcado True por error o migración previa
        )
        ProfessionalProfile.objects.create(user=user, plan=self.initial_plan)

        class MockContext:
            def __init__(self, user):
                self.user = user

        query = '''
        query {
          me {
            isProfileComplete
          }
        }
        '''
        # Sin teléfono ni especialidad: debe ser False
        res = schema.execute(query, context_value=MockContext(user))
        self.assertIsNone(res.errors)
        self.assertFalse(res.data['me']['isProfileComplete'])

        # Agregamos teléfono pero aún sin especialidad: debe seguir siendo False
        user.phone_number = "+56912345678"
        user.save()
        res = schema.execute(query, context_value=MockContext(user))
        self.assertFalse(res.data['me']['isProfileComplete'])

        # Agregamos especialidad pero aún sin dirección: debe seguir siendo False
        prof = user.professional_profile
        prof.specialty = self.specialty
        prof.save()
        res = schema.execute(query, context_value=MockContext(user))
        self.assertFalse(res.data['me']['isProfileComplete'])

        # Agregamos dirección / zona de cobertura: ahora sí es True
        user.address = "Santiago, Chile"
        user.save()
        res = schema.execute(query, context_value=MockContext(user))
        self.assertTrue(res.data['me']['isProfileComplete'])

    def test_minimal_registration_client_and_onboarding_flow(self):
        from users.models import User, UserAddress
        mutation = '''
        mutation {
          registerUser(
            email: "minimal_client@clanship.cl",
            password: "SecretPassword123!",
            firstName: "Maria",
            lastName: "Soto",
            userType: "CUSTOMER",
            minimalRegistration: true
          ) {
            success
            user {
              email
              isProfileComplete
              phoneNumber
            }
          }
        }
        '''
        res = schema.execute(mutation)
        self.assertIsNone(res.errors)
        data = res.data['registerUser']
        self.assertTrue(data['success'])
        self.assertFalse(data['user']['isProfileComplete'])
        self.assertIsNone(data['user']['phoneNumber'])

        u = User.objects.get(email='minimal_client@clanship.cl')

        class MockContext:
            def __init__(self, user):
                self.user = user

        onboarding_mutation = '''
        mutation {
          completeClientOnboarding(
            address: "Av. Apoquindo 4500, Las Condes",
            latitude: -33.41,
            longitude: -70.58,
            phoneNumber: "+56912345678"
          ) {
            success
            user {
              address
              phoneNumber
              isProfileComplete
            }
          }
        }
        '''
        res2 = schema.execute(onboarding_mutation, context_value=MockContext(u))
        self.assertIsNone(res2.errors)
        onb_data = res2.data['completeClientOnboarding']
        self.assertTrue(onb_data['success'])
        self.assertTrue(onb_data['user']['isProfileComplete'])
        self.assertEqual(onb_data['user']['address'], "Av. Apoquindo 4500, Las Condes")
        self.assertEqual(onb_data['user']['phoneNumber'], "+56912345678")
        self.assertTrue(UserAddress.objects.filter(user=u, alias='Hogar').exists())

    def test_professional_validated_after_onboarding_and_verified_after_support_approval(self):
        """
        Verifica que al terminar su registro, el maestro queda 'validado' (isValidated=True)
        y operativo (puede activar su disponibilidad), pero NO 'verificado' (isVerified=False)
        hasta que soporte apruebe su documentación.
        """
        from users.models import User, ProfessionalProfile, Specialty

        spec = Specialty.objects.create(name='Gasfitería Test')
        u = User.objects.create_user(
            username='maestro_nuevo@clanship.cl',
            email='maestro_nuevo@clanship.cl',
            first_name='Maestro',
            last_name='Nuevo',
            user_type=User.UserType.PROFESSIONAL,
            is_profile_complete=False,
        )

        class MockContext:
            def __init__(self, user):
                self.user = user
                self.META = {}

        fast_onb = f'''
        mutation {{
          completeTradesmanOnboarding(
            phoneNumber: "+56977889900",
            specialtyIds: ["{spec.id}"],
            address: "Providencia, Santiago",
            latitude: -33.43,
            longitude: -70.61,
            serviceRadius: 15
          ) {{
            success
            user {{
              isProfileComplete
              isValidated
              isVerified
              professionalProfile {{
                isVerified
                verificationStatus
              }}
            }}
          }}
        }}
        '''
        res = schema.execute(fast_onb, context_value=MockContext(u))
        self.assertIsNone(res.errors)
        user_data = res.data['completeTradesmanOnboarding']['user']
        self.assertTrue(user_data['isProfileComplete'])
        self.assertTrue(user_data['isValidated'])
        self.assertFalse(user_data['isVerified'])
        self.assertFalse(user_data['professionalProfile']['isVerified'])
        self.assertEqual(user_data['professionalProfile']['verificationStatus'], 'PENDING')

        # El maestro validado (aunque no verificado) puede activar su disponibilidad
        u.refresh_from_db()
        avail_mut = '''
        mutation {
          updateAvailability(isAvailable: true) {
            success
            user {
              isAvailable
            }
          }
        }
        '''
        res_avail = schema.execute(avail_mut, context_value=MockContext(u))
        self.assertIsNone(res_avail.errors)
        self.assertTrue(res_avail.data['updateAvailability']['user']['isAvailable'])

        # Cuando soporte valida su documentación -> queda verificado (ticket azul)
        prof = u.professional_profile
        prof.verification_status = ProfessionalProfile.VerificationStatus.APPROVED
        prof.save()

        me_query = '''
        query {
          me {
            isValidated
            isVerified
            professionalProfile {
              isVerified
              verificationStatus
            }
          }
        }
        '''
        res_me = schema.execute(me_query, context_value=MockContext(u))
        self.assertIsNone(res_me.errors)
        me_data = res_me.data['me']
        self.assertTrue(me_data['isValidated'])
        self.assertTrue(me_data['isVerified'])
        self.assertTrue(me_data['professionalProfile']['isVerified'])
        self.assertEqual(me_data['professionalProfile']['verificationStatus'], 'APPROVED')

    def test_customer_completing_tradesman_onboarding_becomes_professional_and_appears_in_search(self):
        """
        Verifica que si un usuario existía previamente como CUSTOMER (por ejemplo, creó cuenta en
        la app de clientes) y luego entra a la app de maestros y completa el onboarding,
        su user_type pasa a PROFESSIONAL y aparece en nearbyProfessionals.
        """
        from users.models import User, Specialty

        spec = Specialty.objects.create(name='Eventos Test')
        u = User.objects.create_user(
            username='andresbaileyv@gmail.com',
            email='andresbaileyv@gmail.com',
            first_name='Andres',
            last_name='Bailey',
            user_type=User.UserType.CUSTOMER,
            is_available=True,
            is_profile_complete=True,
        )

        class MockContext:
            def __init__(self, user):
                self.user = user
                self.META = {}

        onb_mutation = f'''
        mutation {{
          completeTradesmanOnboarding(
            phoneNumber: "+56998248744",
            specialtyIds: ["{spec.id}"],
            address: "Carén 7380, Clara Estrella, Lo Espejo",
            latitude: -33.518127654,
            longitude: -70.678879922,
            serviceRadius: 10
          ) {{
            success
            user {{
              id
              userType
              isProfileComplete
            }}
          }}
        }}
        '''
        res = schema.execute(onb_mutation, context_value=MockContext(u))
        self.assertIsNone(res.errors)
        self.assertTrue(res.data['completeTradesmanOnboarding']['success'])
        self.assertEqual(res.data['completeTradesmanOnboarding']['user']['userType'], 'PROFESSIONAL')

        u.refresh_from_db()
        self.assertEqual(u.user_type, User.UserType.PROFESSIONAL)

        search_query = '''
        query {
          nearbyProfessionals(
            latitude: -33.518127654,
            longitude: -70.678879922,
            radiusKm: 20,
            query: "Andres"
          ) {
            id
            email
            userType
          }
        }
        '''
        res_search = schema.execute(search_query, context_value=MockContext(u))
        self.assertIsNone(res_search.errors)
        results = res_search.data['nearbyProfessionals']
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['email'], 'andresbaileyv@gmail.com')
        self.assertEqual(results[0]['userType'], 'PROFESSIONAL')


class WelcomeEmailTestCase(TestCase):
    def setUp(self):
        from users.models import WelcomeEmailTemplate
        self.templates = WelcomeEmailTemplate.ensure_defaults()
        self.admin_headers = {'HTTP_X_CLANSHIP_ADMIN': 'clanship_superadmin_2026'}

    def test_defaults_exist_and_differentiate_customer_and_professional(self):
        customer_tpl = self.templates['CUSTOMER']
        prof_tpl = self.templates['PROFESSIONAL']
        self.assertTrue(customer_tpl.is_active)
        self.assertTrue(prof_tpl.is_active)
        self.assertNotEqual(customer_tpl.subject, prof_tpl.subject)
        self.assertNotEqual(customer_tpl.body_html, prof_tpl.body_html)
        self.assertIn('Cliente', customer_tpl.get_user_type_display())
        self.assertIn('Maestro', prof_tpl.get_user_type_display())

    def test_render_welcome_email_escapes_html_in_user_fields(self):
        from users.welcome_emails import build_welcome_context, render_welcome_email
        u = User.objects.create(
            username='xss@test.cl',
            email='xss@test.cl',
            first_name='<script>alert(1)</script>',
            last_name='Perez',
            user_type=User.UserType.CUSTOMER,
        )
        rendered = render_welcome_email(self.templates['CUSTOMER'], build_welcome_context(u))
        self.assertNotIn('<script>alert(1)</script>', rendered['html'].lower())
        self.assertIn('&lt;script&gt;', rendered['html'].lower())
        self.assertIn('xss@test.cl', rendered['html'])

    @override_settings(RESEND_API_KEY='re_test_key')
    @patch('resend.Emails.send')
    def test_register_user_sends_differentiated_welcome_email_and_respects_toggle(self, mock_resend_send):
        mock_resend_send.return_value = {'id': 'msg_123'}

        # 1. Registro Cliente (activo)
        mutation_client = '''
        mutation {
          registerUser(
            email: "nuevo.cliente@test.cl",
            password: "Password123!",
            firstName: "Andrea",
            lastName: "Soto",
            phoneNumber: "+56911223344",
            userType: "CUSTOMER"
          ) {
            success
          }
        }
        '''
        with patch('users.welcome_emails.threading.Thread') as mock_thread:
            mock_thread.side_effect = lambda target, daemon=True: type('T', (), {'start': staticmethod(target)})()
            res = schema.execute(mutation_client)
        self.assertIsNone(res.errors)
        self.assertTrue(res.data['registerUser']['success'])

        welcome_calls = [
            call.args[0] for call in mock_resend_send.call_args_list
            if call.args[0].get('to') == ['nuevo.cliente@test.cl']
        ]
        self.assertEqual(len(welcome_calls), 1)
        self.assertIn('Andrea', welcome_calls[0]['subject'])
        self.assertIn('BIENVENIDO A CLANSHIP', welcome_calls[0]['html'])

        # 2. Registro Maestro (activo, vía registro atómico)
        from users.models import Specialty
        spec = Specialty.objects.create(name='Gasfitería Email Test')
        mock_resend_send.reset_mock()
        mutation_prof = f'''
        mutation {{
          registerAndCompleteTradesmanOnboarding(
            email: "nuevo.maestro@test.cl",
            password: "Password123!",
            firstName: "Pedro",
            lastName: "Lagos",
            phoneNumber: "+56955667788",
            specialtyId: "{spec.id}",
            address: "Santiago Centro",
            serviceRadius: 10
          ) {{
            success
          }}
        }}
        '''
        with patch('users.welcome_emails.threading.Thread') as mock_thread:
            mock_thread.side_effect = lambda target, daemon=True: type('T', (), {'start': staticmethod(target)})()
            res2 = schema.execute(mutation_prof)
        self.assertIsNone(res2.errors)
        self.assertTrue(res2.data['registerAndCompleteTradesmanOnboarding']['success'])

        welcome_prof_calls = [
            call.args[0] for call in mock_resend_send.call_args_list
            if call.args[0].get('to') == ['nuevo.maestro@test.cl']
        ]
        self.assertEqual(len(welcome_prof_calls), 1)
        self.assertIn('Maestros Clanship', welcome_prof_calls[0]['subject'])
        self.assertIn('COMUNIDAD DE MAESTROS', welcome_prof_calls[0]['html'])

        # 3. Desactivar plantilla de Cliente -> no debe enviarse correo de bienvenida al cliente
        mock_resend_send.reset_mock()
        tpl_cust = self.templates['CUSTOMER']
        tpl_cust.is_active = False
        tpl_cust.save()

        mutation_client_2 = '''
        mutation {
          registerUser(
            email: "cliente.apagado@test.cl",
            password: "Password123!",
            firstName: "Luis",
            lastName: "Mora",
            phoneNumber: "+56999887766",
            userType: "CUSTOMER"
          ) {
            success
          }
        }
        '''
        with patch('users.welcome_emails.threading.Thread') as mock_thread:
            mock_thread.side_effect = lambda target, daemon=True: type('T', (), {'start': staticmethod(target)})()
            res3 = schema.execute(mutation_client_2)
        self.assertIsNone(res3.errors)
        disabled_calls = [
            call.args[0] for call in mock_resend_send.call_args_list
            if call.args[0].get('to') == ['cliente.apagado@test.cl']
        ]
        self.assertEqual(len(disabled_calls), 0)

    @override_settings(RESEND_API_KEY='re_test_key')
    @patch('resend.Emails.send')
    @patch('core.firebase.verify_firebase_token')
    def test_social_auth_sends_welcome_email_only_for_new_user(self, mock_verify, mock_resend_send):
        from users.models import Specialty
        spec = Specialty.objects.create(name='Electricidad Email Test')
        mock_resend_send.return_value = {'id': 'msg_social_1'}
        mock_verify.return_value = {
            'uid': 'google_welcome_uid_1',
            'email': 'social.maestro@test.cl',
            'name': 'Javiera Núñez',
            'firebase': {'sign_in_provider': 'google.com'},
        }
        deferred_mutation = '''
        mutation {
          socialAuth(idToken: "tok_123", provider: "GOOGLE", appType: "TRADESMAN", deferRegistration: true) {
            success
            isNewUser
            requiresOnboarding
          }
        }
        '''
        # Paso 1: socialAuth diferido NO crea usuario ni envía correo de bienvenida
        with patch('users.welcome_emails.threading.Thread') as mock_thread:
            mock_thread.side_effect = lambda target, daemon=True: type('T', (), {'start': staticmethod(target)})()
            res_deferred = schema.execute(deferred_mutation)
        self.assertIsNone(res_deferred.errors)
        self.assertTrue(res_deferred.data['socialAuth']['requiresOnboarding'])
        self.assertEqual(mock_resend_send.call_count, 0)

        # Paso 2: Al completar onboarding atómico, recién ahí envía bienvenida
        complete_mutation = f'''
        mutation {{
          socialRegisterAndCompleteTradesmanOnboarding(
            idToken: "tok_123",
            provider: "GOOGLE",
            phoneNumber: "+56977889900",
            specialtyId: "{spec.id}",
            address: "Providencia 123, Santiago",
            serviceRadius: 15
          ) {{
            success
            isNewUser
          }}
        }}
        '''
        with patch('users.welcome_emails.threading.Thread') as mock_thread:
            mock_thread.side_effect = lambda target, daemon=True: type('T', (), {'start': staticmethod(target)})()
            res = schema.execute(complete_mutation)
        self.assertIsNone(res.errors)
        self.assertTrue(res.data['socialRegisterAndCompleteTradesmanOnboarding']['isNewUser'])
        welcome_calls = [
            call.args[0] for call in mock_resend_send.call_args_list
            if call.args[0].get('to') == ['social.maestro@test.cl']
        ]
        self.assertEqual(len(welcome_calls), 1)
        self.assertIn('COMUNIDAD DE MAESTROS', welcome_calls[0]['html'])

        # Segundo login no debe reenviar bienvenida
        mock_resend_send.reset_mock()
        with patch('users.welcome_emails.threading.Thread') as mock_thread:
            mock_thread.side_effect = lambda target, daemon=True: type('T', (), {'start': staticmethod(target)})()
            res2 = schema.execute(deferred_mutation)
        self.assertIsNone(res2.errors)
        self.assertFalse(res2.data['socialAuth']['isNewUser'])
        self.assertFalse(res2.data['socialAuth']['requiresOnboarding'])
        self.assertEqual(mock_resend_send.call_count, 0)

    @override_settings(RESEND_API_KEY='re_test_key')
    @patch('resend.Emails.send')
    def test_admin_welcome_email_api_endpoints(self, mock_resend_send):
        import json
        mock_resend_send.return_value = {'id': 'msg_test_999'}

        # Sin permiso admin -> 403
        unauth = self.client.get('/api/v1/admin/welcome-emails/')
        self.assertEqual(unauth.status_code, 403)

        # GET listado
        res_get = self.client.get('/api/v1/admin/welcome-emails/', **self.admin_headers)
        self.assertEqual(res_get.status_code, 200)
        data = res_get.json()
        self.assertTrue(data['success'])
        self.assertEqual(len(data['templates']), 2)

        # POST actualizar plantilla CUSTOMER completamente
        payload = {
            'is_active': True,
            'sender_name': 'Clanship VIP',
            'reply_to': 'hola@clanship.cl',
            'subject': 'Hola {first_name}, asunto editado',
            'header_title': 'Título editado para {first_name}',
            'body_html': '<p>Contenido completamente editado para {email}.</p>',
            'cta_text': 'Entrar ahora',
            'cta_url': 'https://clanship.cl/app',
            'footer_text': 'Pie editado {year}',
        }
        res_post = self.client.post(
            '/api/v1/admin/welcome-emails/CUSTOMER/',
            data=json.dumps(payload),
            content_type='application/json',
            **self.admin_headers,
        )
        self.assertEqual(res_post.status_code, 200)
        updated = res_post.json()['template']
        self.assertEqual(updated['sender_name'], 'Clanship VIP')
        self.assertEqual(updated['subject'], 'Hola {first_name}, asunto editado')
        self.assertIn('Contenido completamente editado', updated['preview_html'])

        # POST toggle activar/desactivar
        res_toggle = self.client.post(
            '/api/v1/admin/welcome-emails/CUSTOMER/toggle/',
            data=json.dumps({}),
            content_type='application/json',
            **self.admin_headers,
        )
        self.assertEqual(res_toggle.status_code, 200)
        self.assertFalse(res_toggle.json()['is_active'])

        # POST preview sin guardar
        res_prev = self.client.post(
            '/api/v1/admin/welcome-emails/PROFESSIONAL/preview/',
            data=json.dumps({'subject': 'Borrador {first_name}', 'body_html': '<p>Texto borrador</p>'}),
            content_type='application/json',
            **self.admin_headers,
        )
        self.assertEqual(res_prev.status_code, 200)
        self.assertEqual(res_prev.json()['preview']['subject'], 'Borrador Matías')
        self.assertIn('Texto borrador', res_prev.json()['preview']['html'])

        # POST enviar correo de prueba
        res_test = self.client.post(
            '/api/v1/admin/welcome-emails/PROFESSIONAL/test/',
            data=json.dumps({'to_email': 'gestor@clanship.cl'}),
            content_type='application/json',
            **self.admin_headers,
        )
        self.assertEqual(res_test.status_code, 200)
        self.assertTrue(res_test.json()['success'])
        self.assertEqual(mock_resend_send.call_args[0][0]['to'], ['gestor@clanship.cl'])

        # POST reset
        res_reset = self.client.post(
            '/api/v1/admin/welcome-emails/CUSTOMER/reset/',
            data=json.dumps({}),
            content_type='application/json',
            **self.admin_headers,
        )
        self.assertEqual(res_reset.status_code, 200)
        self.assertIn('Encuentra maestros de confianza', res_reset.json()['template']['subject'])


class AdminUpdateUserContactTestCase(TestCase):
    def setUp(self):
        from users.models import User, ProfessionalProfile, Specialty
        self.specialty = Specialty.objects.create(name='Electricidad Admin Test')
        self.customer_no_phone = User.objects.create_user(
            username='cliente.sinfono@clanship.cl',
            email='cliente.sinfono@clanship.cl',
            password='Password123!',
            first_name='Ana',
            last_name='Torres',
            user_type=User.UserType.CUSTOMER,
            phone_number=None,
        )
        self.apple_customer_no_email = User.objects.create_user(
            username='apple_uid123456',
            email='',
            first_name='Diego',
            last_name='Mora',
            user_type=User.UserType.CUSTOMER,
            auth_provider=User.AuthProvider.APPLE,
            social_uid='uid123456',
            phone_number=None,
        )
        self.tradesman = User.objects.create_user(
            username='maestro.old@clanship.cl',
            email='maestro.old@clanship.cl',
            password='Password123!',
            first_name='Carlos',
            last_name='Ruiz',
            user_type=User.UserType.PROFESSIONAL,
            phone_number='+56911112222',
        )
        self.tradesman_profile = ProfessionalProfile.objects.create(
            user=self.tradesman,
            specialty=self.specialty,
            bio='Electricista certificado',
        )
        self.tradesman_no_phone = User.objects.create_user(
            username='maestro.sinfono@clanship.cl',
            email='maestro.sinfono@clanship.cl',
            password='Password123!',
            first_name='Pedro',
            last_name='Lagos',
            user_type=User.UserType.PROFESSIONAL,
            phone_number=None,
        )
        ProfessionalProfile.objects.create(
            user=self.tradesman_no_phone,
            specialty=self.specialty,
        )
        self.admin_user = User.objects.create_superuser(
            username='admin',
            email='admin@clanship.cl',
            password='AdminPassword123!',
            user_type=User.UserType.ADMIN,
        )
        self.admin_headers = {'HTTP_X_CLANSHIP_ADMIN': 'clanship_superadmin_2026'}

    def _mock_admin_ctx(self):
        class MockCtx:
            def __init__(self, user):
                self.user = user
                self.META = {'HTTP_X_CLANSHIP_ADMIN': 'clanship_superadmin_2026'}
        return MockCtx(self.admin_user)

    def test_graphql_add_phone_and_modify_email_for_customer_and_tradesman(self):
        # 1. Agregar teléfono a cliente que no tenía teléfono
        mut_customer = f'''
        mutation {{
          adminUpdateUser(
            userId: "{self.customer_no_phone.id}",
            phoneNumber: "+56 9 8765-4321"
          ) {{
            success
            message
            user {{
              id
              email
              username
              phoneNumber
            }}
          }}
        }}
        '''
        res = schema.execute(mut_customer, context_value=self._mock_admin_ctx())
        self.assertIsNone(res.errors)
        self.assertTrue(res.data['adminUpdateUser']['success'])
        self.assertEqual(res.data['adminUpdateUser']['user']['phoneNumber'], '+56987654321')
        self.customer_no_phone.refresh_from_db()
        self.assertEqual(self.customer_no_phone.phone_number, '+56987654321')

        # 2. Modificar correo y teléfono de un maestro y verificar sincronización de username
        mut_tradesman = f'''
        mutation {{
          adminUpdateUser(
            userId: "{self.tradesman.id}",
            email: "MAESTRO.NUEVO@clanship.cl",
            phoneNumber: "+56 9 5555 6666"
          ) {{
            success
            user {{
              email
              username
              phoneNumber
            }}
          }}
        }}
        '''
        res2 = schema.execute(mut_tradesman, context_value=self._mock_admin_ctx())
        self.assertIsNone(res2.errors)
        u_data = res2.data['adminUpdateUser']['user']
        self.assertEqual(u_data['email'], 'maestro.nuevo@clanship.cl')
        self.assertEqual(u_data['username'], 'maestro.nuevo@clanship.cl')
        self.assertEqual(u_data['phoneNumber'], '+56955556666')

        # 3. Agregar correo y teléfono a usuario social (Apple) que no tenía ninguno
        mut_apple = f'''
        mutation {{
          adminUpdateUser(
            userId: "{self.apple_customer_no_email.id}",
            email: "diego.mora@gmail.com",
            phoneNumber: "+56933445566"
          ) {{
            success
            user {{
              email
              username
              phoneNumber
            }}
          }}
        }}
        '''
        res3 = schema.execute(mut_apple, context_value=self._mock_admin_ctx())
        self.assertIsNone(res3.errors)
        self.apple_customer_no_email.refresh_from_db()
        self.assertEqual(self.apple_customer_no_email.email, 'diego.mora@gmail.com')
        self.assertEqual(self.apple_customer_no_email.username, 'diego.mora@gmail.com')
        self.assertEqual(self.apple_customer_no_email.phone_number, '+56933445566')

        # 4. Quitar teléfono con clearPhone=true
        mut_clear = f'''
        mutation {{
          adminUpdateUser(
            userId: "{self.tradesman.id}",
            clearPhone: true
          ) {{
            success
            user {{
              phoneNumber
              email
            }}
          }}
        }}
        '''
        res4 = schema.execute(mut_clear, context_value=self._mock_admin_ctx())
        self.assertIsNone(res4.errors)
        self.assertIsNone(res4.data['adminUpdateUser']['user']['phoneNumber'])
        self.assertEqual(res4.data['adminUpdateUser']['user']['email'], 'maestro.nuevo@clanship.cl')

    def test_duplicate_phone_and_email_and_invalid_formats_rejected(self):
        # Teléfono duplicado (variante sin +56)
        mut_dup_phone = f'''
        mutation {{
          adminUpdateUser(
            userId: "{self.customer_no_phone.id}",
            phoneNumber: "911112222"
          ) {{
            success
          }}
        }}
        '''
        res = schema.execute(mut_dup_phone, context_value=self._mock_admin_ctx())
        self.assertIsNotNone(res.errors)
        self.assertIn('ya está registrado', str(res.errors[0]))

        # Correo duplicado (case-insensitive)
        mut_dup_email = f'''
        mutation {{
          adminUpdateUser(
            userId: "{self.customer_no_phone.id}",
            email: "MAESTRO.OLD@CLANSHIP.CL"
          ) {{
            success
          }}
        }}
        '''
        res2 = schema.execute(mut_dup_email, context_value=self._mock_admin_ctx())
        self.assertIsNotNone(res2.errors)
        self.assertIn('correo electrónico ya está registrado', str(res2.errors[0]).lower())

        # Correo con formato inválido
        mut_bad_email = f'''
        mutation {{
          adminUpdateUser(
            userId: "{self.customer_no_phone.id}",
            email: "no-es-un-correo"
          ) {{
            success
          }}
        }}
        '''
        res3 = schema.execute(mut_bad_email, context_value=self._mock_admin_ctx())
        self.assertIsNotNone(res3.errors)
        self.assertIn('formato del correo', str(res3.errors[0]).lower())

        # Teléfono demasiado corto
        mut_short_phone = f'''
        mutation {{
          adminUpdateUser(
            userId: "{self.customer_no_phone.id}",
            phoneNumber: "12345"
          ) {{
            success
          }}
        }}
        '''
        res4 = schema.execute(mut_short_phone, context_value=self._mock_admin_ctx())
        self.assertIsNotNone(res4.errors)
        self.assertIn('demasiado corto', str(res4.errors[0]).lower())

    def test_rest_admin_user_endpoint_and_permissions(self):
        import json
        from django.test import override_settings

        # Sin permisos cuando DEBUG=False -> 403
        with override_settings(DEBUG=False):
            res_unauth = self.client.patch(
                f'/api/v1/admin/users/{self.customer_no_phone.id}/contact/',
                data=json.dumps({'phone_number': '+56922223333'}),
                content_type='application/json',
            )
            self.assertEqual(res_unauth.status_code, 403)

            # Con header admin -> 200
            res_ok = self.client.patch(
                f'/api/v1/admin/users/{self.customer_no_phone.id}/contact/',
                data=json.dumps({
                    'email': 'ana.actualizada@clanship.cl',
                    'phoneNumber': '+56 9 2222 3333',
                }),
                content_type='application/json',
                **self.admin_headers,
            )
            self.assertEqual(res_ok.status_code, 200)
            body = res_ok.json()
            self.assertTrue(body['success'])
            self.assertEqual(body['user']['email'], 'ana.actualizada@clanship.cl')
            self.assertEqual(body['user']['phoneNumber'], '+56922223333')

            # Actualizar correo de admin no debe sobreescribir username='admin'
            res_admin = self.client.patch(
                f'/api/v1/admin/users/{self.admin_user.id}/',
                data=json.dumps({'email': 'soporte@clanship.cl'}),
                content_type='application/json',
                **self.admin_headers,
            )
            self.assertEqual(res_admin.status_code, 200)
            self.admin_user.refresh_from_db()
            self.assertEqual(self.admin_user.email, 'soporte@clanship.cl')
            self.assertEqual(self.admin_user.username, 'admin')

            # Teléfono duplicado por REST -> 400 con código claro
            res_dup = self.client.patch(
                f'/api/v1/admin/users/{self.tradesman_no_phone.id}/contact/',
                data=json.dumps({'phoneNumber': '+56922223333'}),
                content_type='application/json',
                **self.admin_headers,
            )
            self.assertEqual(res_dup.status_code, 400)
            self.assertEqual(res_dup.json()['code'], 'PHONE_ALREADY_REGISTERED')

    def test_paginated_professionals_missing_contact_filter(self):
        query = '''
        query {
          paginatedProfessionals(missingContact: true) {
            totalCount
            results {
              user {
                id
                email
                phoneNumber
              }
            }
          }
        }
        '''
        res = schema.execute(query, context_value=self._mock_admin_ctx())
        self.assertIsNone(res.errors)
        data = res.data['paginatedProfessionals']
        ids = [int(r['user']['id']) for r in data['results']]
        self.assertIn(self.tradesman_no_phone.id, ids)
        self.assertNotIn(self.tradesman.id, ids)

    def test_catalog_cache_invalidated_on_subtag_changes(self):
        from django.core.cache import cache
        cache.delete_many(['catalog_specialties', 'catalog_tags', 'catalog_subtags'])

        spec = Specialty.objects.create(name='BIENESTAR_TEST')
        tag = Tag.objects.create(name='Terapias Complementarias Test', specialty=spec)
        query = '{ specialties { id name tags { id name subtags { id name } } } }'

        # Poblar caché inicial
        res1 = schema.execute(query)
        self.assertIsNone(res1.errors)
        spec_data1 = next(s for s in res1.data['specialties'] if s['name'] == 'BIENESTAR_TEST')
        self.assertEqual(spec_data1['tags'][0]['subtags'], [])

        # Crear SubTag debe invalidar caché inmediatamente
        subtag = SubTag.objects.create(name='Reiki', tag=tag)
        res2 = schema.execute(query)
        self.assertIsNone(res2.errors)
        spec_data2 = next(s for s in res2.data['specialties'] if s['name'] == 'BIENESTAR_TEST')
        self.assertEqual([st['name'] for st in spec_data2['tags'][0]['subtags']], ['Reiki'])

        # Eliminar SubTag también debe invalidar caché
        subtag.delete()
        res3 = schema.execute(query)
        self.assertIsNone(res3.errors)
        spec_data3 = next(s for s in res3.data['specialties'] if s['name'] == 'BIENESTAR_TEST')
        self.assertEqual(spec_data3['tags'][0]['subtags'], [])


class AdminBulkAvailabilityTestCase(TestCase):
    def setUp(self):
        from users.models import ProfessionalProfile

        self.primary_admin = User.objects.create_user(
            username='admin_primary',
            email='admin@clanship.cl',
            password='password123',
            user_type=User.UserType.ADMIN,
            is_staff=True,
        )
        self.other_admin = User.objects.create_user(
            username='other_admin',
            email='contacto@clanship.cl',
            password='password123',
            user_type=User.UserType.ADMIN,
            is_staff=True,
        )
        self.customer = User.objects.create_user(
            username='cliente_bulk',
            email='cliente.bulk@example.com',
            password='password123',
            user_type=User.UserType.CUSTOMER,
            is_available=True,
        )
        self.prof_active = User.objects.create_user(
            username='maestro_activo',
            email='activo@example.com',
            password='password123',
            user_type=User.UserType.PROFESSIONAL,
            is_available=True,
            is_emergency=True,
        )
        ProfessionalProfile.objects.create(user=self.prof_active, is_verified=True, verification_status='APPROVED')

        self.prof_hidden = User.objects.create_user(
            username='maestro_oculto',
            email='oculto@example.com',
            password='password123',
            user_type=User.UserType.PROFESSIONAL,
            is_available=False,
            is_emergency=False,
        )
        ProfessionalProfile.objects.create(user=self.prof_hidden, is_verified=True, verification_status='APPROVED')

    def _ctx(self, user=None, with_admin_header=False):
        from types import SimpleNamespace
        from django.contrib.auth.models import AnonymousUser
        ctx = SimpleNamespace()
        ctx.user = user if user is not None else AnonymousUser()
        ctx.META = {'HTTP_X_CLANSHIP_ADMIN': 'clanship_superadmin_2026'} if with_admin_header else {}
        return ctx

    def test_paginated_professionals_filters_unavailable_on_map(self):
        query = '''
        query ($isAvailable: Boolean) {
          paginatedProfessionals(isAvailable: $isAvailable) {
            totalCount
            results {
              user {
                id
                isAvailable
              }
            }
          }
        }
        '''
        res_hidden = schema.execute(query, variables={'isAvailable': False}, context_value=self._ctx(self.primary_admin))
        self.assertIsNone(res_hidden.errors)
        hidden_ids = [int(r['user']['id']) for r in res_hidden.data['paginatedProfessionals']['results']]
        self.assertEqual(hidden_ids, [self.prof_hidden.id])

        res_active = schema.execute(query, variables={'isAvailable': True}, context_value=self._ctx(self.primary_admin))
        self.assertIsNone(res_active.errors)
        active_ids = [int(r['user']['id']) for r in res_active.data['paginatedProfessionals']['results']]
        self.assertEqual(active_ids, [self.prof_active.id])

    def test_bulk_availability_allowed_only_for_primary_admin(self):
        mutation = '''
        mutation ($isAvailable: Boolean!) {
          adminBulkUpdateProfessionalsAvailability(isAvailable: $isAvailable) {
            success
            message
            updatedCount
            totalCount
            isAvailable
          }
        }
        '''
        # Otro admin no puede ejecutar la acción
        res_other = schema.execute(
            mutation,
            variables={'isAvailable': True},
            context_value=self._ctx(self.other_admin, with_admin_header=True),
        )
        self.assertIsNotNone(res_other.errors)
        self.assertIn('admin@clanship.cl', str(res_other.errors[0]))

        # Anónimo con header X-Clanship-Admin tampoco puede
        res_anon = schema.execute(
            mutation,
            variables={'isAvailable': True},
            context_value=self._ctx(None, with_admin_header=True),
        )
        self.assertIsNotNone(res_anon.errors)

        # admin@clanship.cl habilita a todos los maestros en el mapa
        res_enable = schema.execute(
            mutation,
            variables={'isAvailable': True},
            context_value=self._ctx(self.primary_admin),
        )
        self.assertIsNone(res_enable.errors)
        data_enable = res_enable.data['adminBulkUpdateProfessionalsAvailability']
        self.assertTrue(data_enable['success'])
        self.assertEqual(data_enable['updatedCount'], 1)
        self.assertEqual(data_enable['totalCount'], 2)
        self.assertTrue(data_enable['isAvailable'])

        self.prof_active.refresh_from_db()
        self.prof_hidden.refresh_from_db()
        self.assertTrue(self.prof_active.is_available)
        self.assertTrue(self.prof_hidden.is_available)

        # admin@clanship.cl deshabilita a todos los maestros del mapa (y limpia is_emergency, sin afectar clientes)
        res_disable = schema.execute(
            mutation,
            variables={'isAvailable': False},
            context_value=self._ctx(self.primary_admin),
        )
        self.assertIsNone(res_disable.errors)
        data_disable = res_disable.data['adminBulkUpdateProfessionalsAvailability']
        self.assertTrue(data_disable['success'])
        self.assertEqual(data_disable['updatedCount'], 2)
        self.assertEqual(data_disable['totalCount'], 2)
        self.assertFalse(data_disable['isAvailable'])

        self.prof_active.refresh_from_db()
        self.prof_hidden.refresh_from_db()
        self.customer.refresh_from_db()
        self.assertFalse(self.prof_active.is_available)
        self.assertFalse(self.prof_active.is_emergency)
        self.assertFalse(self.prof_hidden.is_available)
        self.assertTrue(self.customer.is_available)


class QuotesFeatureFlagTestCase(TestCase):
    def test_quotes_enabled_defaults_to_false_and_admin_can_toggle(self):
        from django.contrib.auth.models import AnonymousUser
        from django.test import RequestFactory

        setting = SystemSetting.get_settings()
        self.assertFalse(setting.quotes_enabled)

        app_config_query = """
        query {
          appConfig {
            quotesEnabled
          }
        }
        """
        res_default = schema.execute(app_config_query)
        self.assertIsNone(res_default.errors)
        self.assertFalse(res_default.data["appConfig"]["quotesEnabled"])

        regular_user = User.objects.create_user(
            username="regular_quotes_flag",
            email="regular_quotes_flag@test.com",
            password="password123",
            is_staff=False,
            is_superuser=False,
        )
        admin_user = User.objects.create_user(
            username="admin_quotes_flag",
            email="admin_quotes_flag@test.com",
            password="password123",
            is_staff=True,
            is_superuser=True,
        )

        mutation = """
        mutation UpdateQuotesFlag($enabled: Boolean!) {
          updateQuotesFeatureFlag(enabled: $enabled) {
            success
            enabled
            message
          }
        }
        """

        rf = RequestFactory()
        anon_req = rf.post("/graphql/")
        anon_req.user = AnonymousUser()
        res_anon = schema.execute(mutation, variables={"enabled": True}, context_value=anon_req)
        self.assertIsNotNone(res_anon.errors)

        non_admin_req = rf.post("/graphql/")
        non_admin_req.user = regular_user
        res_non_admin = schema.execute(mutation, variables={"enabled": True}, context_value=non_admin_req)
        self.assertIsNotNone(res_non_admin.errors)

        admin_req = rf.post("/graphql/")
        admin_req.user = admin_user

        res_enable = schema.execute(mutation, variables={"enabled": True}, context_value=admin_req)
        self.assertIsNone(res_enable.errors)
        self.assertTrue(res_enable.data["updateQuotesFeatureFlag"]["success"])
        self.assertTrue(res_enable.data["updateQuotesFeatureFlag"]["enabled"])
        self.assertTrue(SystemSetting.get_settings().quotes_enabled)

        res_cfg_on = schema.execute(app_config_query)
        self.assertIsNone(res_cfg_on.errors)
        self.assertTrue(res_cfg_on.data["appConfig"]["quotesEnabled"])

        res_disable = schema.execute(mutation, variables={"enabled": False}, context_value=admin_req)
        self.assertIsNone(res_disable.errors)
        self.assertTrue(res_disable.data["updateQuotesFeatureFlag"]["success"])
        self.assertFalse(res_disable.data["updateQuotesFeatureFlag"]["enabled"])
        self.assertFalse(SystemSetting.get_settings().quotes_enabled)

        res_cfg_off = schema.execute(app_config_query)
        self.assertIsNone(res_cfg_off.errors)
        self.assertFalse(res_cfg_off.data["appConfig"]["quotesEnabled"])


class StartupSoundSettingsTestCase(TestCase):
    def test_startup_sound_defaults_permissions_and_updates_independently(self):
        import base64
        import tempfile
        from django.contrib.auth.models import AnonymousUser
        from django.test import RequestFactory, override_settings

        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                app_config_query = """
                query {
                  appConfig {
                    startupSoundClientEnabled
                    startupSoundClientUrl
                    startupSoundTradesmanEnabled
                    startupSoundTradesmanUrl
                  }
                }
                """
                res_default = schema.execute(app_config_query)
                self.assertIsNone(res_default.errors)
                cfg = res_default.data["appConfig"]
                self.assertFalse(cfg["startupSoundClientEnabled"])
                self.assertEqual(cfg["startupSoundClientUrl"], "")
                self.assertFalse(cfg["startupSoundTradesmanEnabled"])
                self.assertEqual(cfg["startupSoundTradesmanUrl"], "")

                regular_user = User.objects.create_user(
                    username="regular_sound_user",
                    email="regular_sound_user@test.com",
                    password="password123",
                    is_staff=False,
                    is_superuser=False,
                )
                admin_user = User.objects.create_user(
                    username="admin_sound_user",
                    email="admin_sound_user@test.com",
                    password="password123",
                    is_staff=True,
                    is_superuser=True,
                )

                mutation = """
                mutation UpdateStartupSound(
                  $clientEnabled: Boolean,
                  $clientAudioUrl: String,
                  $clientAudioBase64: String,
                  $clientAudioFilename: String,
                  $clearClientAudioFile: Boolean,
                  $tradesmanEnabled: Boolean,
                  $tradesmanAudioUrl: String,
                  $tradesmanAudioBase64: String,
                  $tradesmanAudioFilename: String,
                  $clearTradesmanAudioFile: Boolean
                ) {
                  updateStartupSoundSettings(
                    clientEnabled: $clientEnabled,
                    clientAudioUrl: $clientAudioUrl,
                    clientAudioBase64: $clientAudioBase64,
                    clientAudioFilename: $clientAudioFilename,
                    clearClientAudioFile: $clearClientAudioFile,
                    tradesmanEnabled: $tradesmanEnabled,
                    tradesmanAudioUrl: $tradesmanAudioUrl,
                    tradesmanAudioBase64: $tradesmanAudioBase64,
                    tradesmanAudioFilename: $tradesmanAudioFilename,
                    clearTradesmanAudioFile: $clearTradesmanAudioFile
                  ) {
                    success
                    startupSoundClientEnabled
                    startupSoundClientUrl
                    startupSoundTradesmanEnabled
                    startupSoundTradesmanUrl
                    message
                  }
                }
                """

                rf = RequestFactory()
                anon_req = rf.post("/graphql/")
                anon_req.user = AnonymousUser()
                self.assertIsNotNone(
                    schema.execute(mutation, variables={"clientEnabled": True}, context_value=anon_req).errors
                )

                non_admin_req = rf.post("/graphql/")
                non_admin_req.user = regular_user
                self.assertIsNotNone(
                    schema.execute(mutation, variables={"clientEnabled": True}, context_value=non_admin_req).errors
                )

                admin_req = rf.post("/graphql/")
                admin_req.user = admin_user

                # Enable client with external URL while tradesman stays disabled
                res_client_only = schema.execute(
                    mutation,
                    variables={
                        "clientEnabled": True,
                        "clientAudioUrl": "https://cdn.clanship.cl/sounds/client_welcome.mp3",
                    },
                    context_value=admin_req,
                )
                self.assertIsNone(res_client_only.errors)
                data = res_client_only.data["updateStartupSoundSettings"]
                self.assertTrue(data["success"])
                self.assertTrue(data["startupSoundClientEnabled"])
                self.assertEqual(data["startupSoundClientUrl"], "https://cdn.clanship.cl/sounds/client_welcome.mp3")
                self.assertFalse(data["startupSoundTradesmanEnabled"])
                self.assertEqual(data["startupSoundTradesmanUrl"], "")

                # Upload base64 audio file for tradesman and enable tradesman
                fake_wav = b"RIFF\x24\x00\x00\x00WAVEfmt "
                b64_wav = "data:audio/wav;base64," + base64.b64encode(fake_wav).decode("ascii")
                res_tradesman_file = schema.execute(
                    mutation,
                    variables={
                        "tradesmanEnabled": True,
                        "tradesmanAudioBase64": b64_wav,
                        "tradesmanAudioFilename": "intro.wav",
                    },
                    context_value=admin_req,
                )
                self.assertIsNone(res_tradesman_file.errors)
                tdata = res_tradesman_file.data["updateStartupSoundSettings"]
                self.assertTrue(tdata["success"])
                self.assertTrue(tdata["startupSoundTradesmanEnabled"])
                self.assertIn("startup_sounds/startup_sound_tradesman_", tdata["startupSoundTradesmanUrl"])
                self.assertTrue(tdata["startupSoundTradesmanUrl"].endswith(".wav"))

                # Query appConfig confirms both apps reflect their independent settings
                res_cfg = schema.execute(app_config_query, context_value=admin_req)
                self.assertIsNone(res_cfg.errors)
                self.assertTrue(res_cfg.data["appConfig"]["startupSoundClientEnabled"])
                self.assertEqual(
                    res_cfg.data["appConfig"]["startupSoundClientUrl"],
                    "https://cdn.clanship.cl/sounds/client_welcome.mp3",
                )
                self.assertTrue(res_cfg.data["appConfig"]["startupSoundTradesmanEnabled"])
                self.assertIn("startup_sounds/startup_sound_tradesman_", res_cfg.data["appConfig"]["startupSoundTradesmanUrl"])

                # Clear uploaded file on tradesman -> falls back to empty URL
                res_clear = schema.execute(
                    mutation,
                    variables={"clearTradesmanAudioFile": True},
                    context_value=admin_req,
                )
                self.assertIsNone(res_clear.errors)
                self.assertEqual(res_clear.data["updateStartupSoundSettings"]["startupSoundTradesmanUrl"], "")








