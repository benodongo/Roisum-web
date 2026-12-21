from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from datetime import timedelta
from rest_framework.test import APIClient
from rest_framework.authtoken.models import Token


class AccountWorkflowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email='driver@example.test', password='Journey-Example-97', first_name='Alex',
        )

    def test_registration_validates_password_and_keeps_entered_details(self):
        response = self.client.post(reverse('register'), {
            'first_name': 'Taylor', 'last_name': 'Driver', 'email': 'new@example.test',
            'password1': '123', 'password2': '123',
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors.get('password2'))
        self.assertContains(response, 'new@example.test')
        self.assertFalse(get_user_model().objects.filter(email='new@example.test').exists())

    def test_registration_and_email_login(self):
        response = self.client.post(reverse('register'), {
            'first_name': 'Taylor', 'last_name': 'Driver', 'email': 'new@example.test',
            'password1': 'Journey-Example-97', 'password2': 'Journey-Example-97',
        })
        self.assertRedirects(response, reverse('login'))
        response = self.client.post(reverse('login'), {
            'username': 'new@example.test', 'password': 'Journey-Example-97',
            'next': reverse('trips'),
        })
        self.assertRedirects(response, reverse('trips'))

    def test_registration_rejects_case_variant_duplicate_email(self):
        response = self.client.post(reverse('register'), {
            'first_name': 'Taylor', 'last_name': 'Driver', 'email': 'DRIVER@example.test',
            'password1': 'Journey-Example-97', 'password2': 'Journey-Example-97',
        })
        self.assertIn('email', response.context['form'].errors)
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_login_does_not_redirect_to_an_external_site(self):
        response = self.client.post(reverse('login'), {
            'username': self.user.email, 'password': 'Journey-Example-97',
            'next': 'https://example.test/untrusted',
        })
        self.assertRedirects(response, reverse('index'))

    def test_profile_update_without_picture_and_session_api(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('profile'), {
            'first_name': 'Alexandra', 'last_name': 'Driver', 'bio': 'Road observer',
            'phone_number': '',
        })
        self.assertRedirects(response, reverse('profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Alexandra')
        response = self.client.get(reverse('user-profile'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['bio'], 'Road observer')

    def test_logout_requires_a_csrf_protected_post(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.get(reverse('logout')).status_code, 405)
        self.assertEqual(client.post(reverse('logout')).status_code, 403)
        client.get(reverse('index'))
        response = client.post(reverse('logout'), {
            'csrfmiddlewaretoken': client.cookies['csrftoken'].value,
        })
        self.assertRedirects(response, reverse('index'))
        self.assertNotIn('_auth_user_id', client.session)


class MobileAuthenticationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = get_user_model().objects.create_user(
            email='driver@example.test', password='Journey-Example-97', first_name='Alex',
        )

    def test_mobile_registration_login_profile_and_logout_contract(self):
        response = self.client.post(reverse('mobile-register'), {
            'first_name': 'Taylor', 'last_name': 'Driver', 'email': 'new@example.test',
            'password1': 'Journey-Example-97', 'password2': 'Journey-Example-97',
        }, format='json')
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['token_type'], 'Token')
        self.assertIn('expires_at', data)
        self.assertEqual(data['user']['first_name'], 'Taylor')
        self.assertNotIn('password', data['user'])
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {data['access']}")
        response = self.client.patch(reverse('mobile-profile'), {'bio': 'Community observer'}, format='multipart')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['bio'], 'Community observer')
        self.assertEqual(self.client.post(reverse('mobile-logout')).status_code, 204)
        self.assertEqual(self.client.get(reverse('mobile-profile')).status_code, 401)
        self.client.credentials()
        response = self.client.post(reverse('mobile-login'), {
            'email': 'NEW@example.test', 'password': 'Journey-Example-97',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(data['access'], response.json()['access'])

    def test_invalid_credentials_and_password_validation(self):
        response = self.client.post(reverse('mobile-login'), {
            'email': self.user.email, 'password': 'wrong',
        }, format='json')
        self.assertEqual(response.status_code, 401)
        response = self.client.post(reverse('mobile-register'), {
            'email': 'new@example.test', 'first_name': 'Taylor', 'last_name': 'Driver',
            'password1': '123', 'password2': '123',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('password2', response.json())
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_expired_mobile_token_requires_reauthentication(self):
        token = Token.objects.create(user=self.user)
        Token.objects.filter(pk=token.pk).update(created=timezone.now() - settings.MOBILE_TOKEN_LIFETIME - timedelta(seconds=1))
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        self.assertEqual(self.client.get(reverse('mobile-profile')).status_code, 401)
        self.client.credentials()
        response = self.client.post(reverse('mobile-login'), {
            'email': self.user.email, 'password': 'Journey-Example-97',
        }, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response.json()['access'], token.key)

    def test_profile_patch_preserves_other_fields_and_rejects_email_change(self):
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        response = self.client.patch(reverse('mobile-profile'), {'phone_number': '+254700000000'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['first_name'], 'Alex')
        response = self.client.patch(reverse('mobile-profile'), {'email': 'different@example.test'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('email', response.json())

    def test_public_auth_is_throttled(self):
        for _ in range(10):
            self.client.post(reverse('mobile-login'), {}, format='json')
        self.assertEqual(self.client.post(reverse('mobile-login'), {}, format='json').status_code, 429)
