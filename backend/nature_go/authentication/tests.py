from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase
from rest_framework.throttling import ScopedRateThrottle


User = get_user_model()


class AuthenticationAPITests(APITestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_register_duplicate_username_returns_400(self):
        User.objects.create_user(username='naturalist', password='StrongPassword123!')
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'naturalist',
                'password': 'StrongPassword123!',
                'first_name': 'Charles',
                'last_name': 'Darwin',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('username', response.data)

    def test_register_weak_password_returns_400(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'new_naturalist',
                'password': '123',
                'first_name': 'Ada',
                'last_name': 'Lovelace',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password', response.data)

    def test_register_password_similar_to_username_returns_400(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'charlesdarwin',
                'password': 'charlesdarwin1831',
                'first_name': 'Charles',
                'last_name': 'Darwin',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password', response.data)

    def test_register_and_post_logout(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'darwin_1831',
                'password': 'BeagleVoyage1831!',
                'first_name': 'Charles',
                'last_name': 'Darwin',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        token = response.data['token']
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token}')

        # GET logout must no longer be accepted
        get_logout_resp = self.client.get('/api/auth/logout/')
        self.assertEqual(get_logout_resp.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertTrue(Token.objects.filter(key=token).exists())

        logout_resp = self.client.post('/api/auth/logout/')
        self.assertEqual(logout_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(Token.objects.filter(key=token).exists())

    def test_session_logout_clears_session(self):
        user = User.objects.create_user(username='sess_user', password='BeagleVoyage1831!')
        self.assertTrue(self.client.login(username='sess_user', password='BeagleVoyage1831!'))
        self.assertIn('_auth_user_id', self.client.session)

        resp = self.client.post('/api/auth/logout/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertNotIn('_auth_user_id', self.client.session)

    @patch.dict(
        ScopedRateThrottle.THROTTLE_RATES,
        {'auth_login': '2/minute', 'auth_register': '2/minute'},
    )
    def test_login_and_register_rate_throttling(self):
        User.objects.create_user(username='throttled', password='BeagleVoyage1831!')

        for _ in range(2):
            resp = self.client.post(
                '/api/auth/login/',
                {'username': 'throttled', 'password': 'wrongpassword'},
                format='json',
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

        third_login = self.client.post(
            '/api/auth/login/',
            {'username': 'throttled', 'password': 'wrongpassword'},
            format='json',
        )
        self.assertEqual(third_login.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

        for i in range(2):
            resp = self.client.post(
                '/api/auth/register/',
                {
                    'username': f'reg_user_{i}',
                    'password': 'BeagleVoyage1831!',
                    'first_name': 'A',
                    'last_name': 'B',
                },
                format='json',
            )
            self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        third_reg = self.client.post(
            '/api/auth/register/',
            {
                'username': 'reg_user_2',
                'password': 'BeagleVoyage1831!',
                'first_name': 'A',
                'last_name': 'B',
            },
            format='json',
        )
        self.assertEqual(third_reg.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
