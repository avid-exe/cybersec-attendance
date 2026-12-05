import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import fakeredis
import gspread  # Initialize Windows config paths before isolating the test environment.

ROOT = Path(__file__).resolve().parents[1]


def load_app(**settings):
    env = {
        'FLASK_SECRET_KEY': 'test-secret-' * 4,
        'ADMIN_PIN': 'test-pin-123',
        'GOOGLE_SHEET_URL': 'https://docs.google.com/spreadsheets/d/test/edit',
        'GOOGLE_CREDENTIALS_JSON': '{}',
        'RATELIMIT_STORAGE_URI': 'memory://',
    }
    env.update(settings)
    sheets = Mock()
    attendance = Mock()
    attendance.get_all_values.return_value = []
    roster = Mock()
    roster.get_all_values.return_value = [
        ['Last year'], ['Full Name', 'Matric No', 'Department'],
        ['Example Student', '2024/0142', 'CyberSecurity'],
    ]
    sheets.open_by_url.return_value.worksheet.side_effect = lambda name: roster if name == '200L' else attendance
    with patch.dict(os.environ, env, clear=True), \
         patch('dotenv.load_dotenv'), \
         patch('google.oauth2.service_account.Credentials.from_service_account_info'), \
         patch('gspread.authorize', return_value=sheets):
        spec = importlib.util.spec_from_file_location('attendance_test', ROOT / 'app.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.app.config['TESTING'] = True
        return module


class SecurityTests(unittest.TestCase):
    def test_headers_and_local_cookie(self):
        app = load_app().app
        client = app.test_client()
        response = client.get('/')
        self.assertIn("object-src 'none'", response.headers['Content-Security-Policy'])
        self.assertNotIn('Strict-Transport-Security', response.headers)
        self.assertNotIn('; Secure', response.headers['Set-Cookie'])
        self.assertEqual(client.get('/admin/records').status_code, 401)
        for path in ['/admin/records', '/admin/missing']:
            self.assertEqual(client.get(path).headers['Cache-Control'], 'no-store')
        self.assertNotIn('Cache-Control', client.get('/health').headers)

    def test_render_secure_defaults_and_hsts(self):
        response = load_app(RENDER='true').app.test_client().get('/')
        self.assertIn('; Secure', response.headers['Set-Cookie'])
        self.assertEqual(response.headers['Strict-Transport-Security'], 'max-age=31536000')
        with self.assertRaises(RuntimeError):
            load_app(RENDER='true', COOKIE_SECURE='false')

    def test_login_and_authenticated_records_no_store(self):
        client = load_app().app.test_client()
        client.get('/')
        with client.session_transaction() as session:
            token = session['csrf_token']
        response = client.post('/admin/login', json={'pin': 'test-pin-123'},
                               headers={'X-CSRF-Token': token})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        response = client.get('/admin/records')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')

    def test_untrusted_forwarded_ip_cannot_bypass_limits(self):
        client = load_app().app.test_client()
        for i in range(5):
            response = client.post('/admin/login', headers={'X-Forwarded-For': f'192.0.2.{i}'})
            self.assertEqual(response.status_code, 403)
        response = client.post('/admin/login', headers={'X-Forwarded-For': '192.0.2.99'})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json['status'], 'error')
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertIn('Retry-After', response.headers)
        # Submission has a distinct limit, and still requires CSRF.
        for _ in range(10):
            self.assertEqual(client.post('/submit').status_code, 403)
        self.assertEqual(client.post('/submit').status_code, 429)

    def test_trusted_proxy_uses_rightmost_ip(self):
        client = load_app(TRUSTED_PROXY_FOR='1').app.test_client()
        for i in range(5):
            self.assertEqual(client.post('/admin/login', headers={
                'X-Forwarded-For': f'198.51.100.{i}, 192.0.2.1'
            }).status_code, 403)
        self.assertEqual(client.post('/admin/login', headers={
            'X-Forwarded-For': '198.51.100.99, 192.0.2.1'
        }).status_code, 429)
        self.assertEqual(client.post('/admin/login', headers={
            'X-Forwarded-For': '192.0.2.2'
        }).status_code, 403)

    def test_forwarded_protocol_requires_explicit_trust(self):
        headers = {'X-Forwarded-Proto': 'https'}
        untrusted = load_app().app.test_client().get('/health', headers=headers)
        self.assertNotIn('Strict-Transport-Security', untrusted.headers)
        trusted = load_app(TRUSTED_PROXY_PROTO='1').app.test_client().get('/health', headers=headers)
        self.assertIn('Strict-Transport-Security', trusted.headers)

    def test_valid_submission_still_writes_once(self):
        module = load_app()
        client = module.app.test_client()
        client.get('/')
        with client.session_transaction() as session:
            token = session['csrf_token']
        lookup = client.post('/roster/lookup', json={'matric_no': '2024/0142'}, headers={'X-CSRF-Token': token})
        response = client.post('/submit', data={
            'confirmed': 'true', 'confirmation_token': lookup.json['confirmation_token'],
            'full_name': 'Example Student', 'matric_no': '2024/0142',
            'department': 'CyberSecurity',
        }, headers={'X-CSRF-Token': token})
        self.assertEqual(response.status_code, 200)
        module.sheet.append_row.assert_called_once_with(
            [1, 'Example Student', '2024/0142', 'CyberSecurity'], value_input_option='RAW'
        )

    def test_redis_shares_limits_between_app_instances_and_fails_closed(self):
        server = fakeredis.FakeServer()
        with patch('redis.from_url', side_effect=lambda *a, **kw: fakeredis.FakeRedis(server=server)):
            first = load_app(RATELIMIT_STORAGE_URI='redis://test:6379').app.test_client()
            second = load_app(RATELIMIT_STORAGE_URI='redis://test:6379').app.test_client()
        for client in [first, second, first, second, first]:
            self.assertEqual(client.post('/admin/login').status_code, 403)
        self.assertEqual(second.post('/admin/login').status_code, 429)
        server.connected = False
        response = first.post('/admin/login')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertNotIn('redis://', response.get_data(as_text=True))


if __name__ == '__main__':
    unittest.main()
