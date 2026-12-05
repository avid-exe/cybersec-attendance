import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

from test_security import load_app
from roster import find_student, RosterConflict


class AttendanceTests(unittest.TestCase):
    def setUp(self):
        self.module = load_app()
        self.client = self.module.app.test_client()
        self.client.get('/')
        with self.client.session_transaction() as session:
            self.headers = {'X-CSRF-Token': session['csrf_token']}

    def lookup(self, matric='2024/0142'):
        return self.client.post('/roster/lookup', json={'matric_no': matric}, headers=self.headers)

    def submit(self, proof, **extra):
        data = {'matric_no': '2024/0142', 'confirmed': 'true', 'confirmation_token': proof}
        data.update(extra)
        return self.client.post('/submit', data=data, headers=self.headers)

    def test_lookup_only_returns_one_student_without_writing(self):
        response = self.lookup()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['student']['full_name'], 'Example Student')
        proof = self.module.confirmation_signer.loads(response.json['confirmation_token'])
        self.assertNotIn(self.module.GOOGLE_SHEET_URL, str(proof))
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.module.sheet.append_row.assert_not_called()

    def test_submission_uses_roster_values_not_client_names(self):
        proof = self.lookup().json['confirmation_token']
        response = self.submit(proof, full_name='Imposter', department='Changed')
        self.assertEqual(response.status_code, 200)
        self.module.sheet.append_row.assert_called_once_with(
            [1, 'Example Student', '2024/0142', 'CyberSecurity'], value_input_option='RAW')

    def test_missing_unknown_invalid_and_no_confirmation(self):
        self.assertEqual(self.lookup('2024/9999').status_code, 404)
        self.assertEqual(self.lookup('junk').status_code, 400)
        self.assertEqual(self.submit('').status_code, 403)
        self.assertEqual(self.submit(self.lookup().json['confirmation_token'], confirmed='false').status_code, 400)
        self.module.sheet.append_row.assert_not_called()

    def test_tampered_cross_session_changed_matric_and_expired_proofs(self):
        token = self.lookup().json['confirmation_token']
        self.assertEqual(self.submit(token+'x').status_code, 403)
        self.assertEqual(self.submit(token, matric_no='2024/0143').status_code, 403)
        with patch.object(self.module, 'GOOGLE_WORKSHEET_NAME', 'Next session'):
            self.assertEqual(self.submit(token).status_code, 403)
        with patch('itsdangerous.timed.time.time', return_value=9999999999):
            self.assertEqual(self.submit(token).status_code, 403)
        self.module.sheet.append_row.assert_not_called()

    def test_browser_binding(self):
        token = self.lookup().json['confirmation_token']
        other = self.module.app.test_client()
        other.get('/')
        with other.session_transaction() as session:
            headers = {'X-CSRF-Token': session['csrf_token']}
        response = other.post('/submit', data={'matric_no': '2024/0142', 'confirmed': 'true',
                              'confirmation_token': token}, headers=headers)
        self.assertEqual(response.status_code, 403)

    def test_roster_changed_after_confirmation(self):
        proof = self.lookup().json['confirmation_token']
        with patch.object(self.module, 'roster_student', return_value={
            'full_name': 'Corrected Name', 'matric_no': '2024/0142', 'department': 'CyberSecurity'}):
            self.assertEqual(self.submit(proof).status_code, 409)
        self.module.sheet.append_row.assert_not_called()

    def test_current_attendance_duplicate_and_check(self):
        rows = [['Title'], ['S/N', 'Full Name', 'Matric No', 'Department'],
                ['1', 'Existing Student', '2024/0142', 'CyberSecurity']]
        self.module.sheet.get_all_values.return_value = rows
        self.assertEqual(self.submit(self.lookup().json['confirmation_token']).status_code, 409)
        response = self.client.post('/attendance/check', json={'matric_no': '2024/0142'}, headers=self.headers)
        self.assertTrue(response.json['registered'])
        self.assertEqual(response.json['student']['full_name'], 'Existing Student')
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.module.sheet.append_row.assert_not_called()

    def test_roster_membership_is_not_current_attendance(self):
        self.assertEqual(self.lookup().status_code, 200)
        response = self.client.post('/attendance/check', json={'matric_no': '2024/0142'}, headers=self.headers)
        self.assertFalse(response.json['registered'])
        self.assertNotIn('student', response.json)

    def test_concurrent_confirmation_writes_once_in_single_worker(self):
        rows = [['Title'], ['S/N', 'Full Name', 'Matric No', 'Department']]
        self.module.sheet.get_all_values.side_effect = lambda: [r[:] for r in rows]
        self.module.sheet.append_row.side_effect = lambda row, **kw: rows.append([str(v) for v in row])
        def submit_from_browser(_):
            client = self.module.app.test_client()
            client.get('/')
            with client.session_transaction() as session:
                headers = {'X-CSRF-Token': session['csrf_token']}
            proof = client.post('/roster/lookup', json={'matric_no': '2024/0142'}, headers=headers).json['confirmation_token']
            return client.post('/submit', data={'matric_no': '2024/0142', 'confirmed': 'true',
                               'confirmation_token': proof}, headers=headers).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(submit_from_browser, range(2))), [200, 409])
        self.assertEqual(len(rows), 3)

    def test_lookup_requires_csrf_and_rate_limits(self):
        self.assertEqual(self.client.post('/roster/lookup', json={'matric_no': '2024/0142'}).status_code, 403)
        for _ in range(9):
            self.assertEqual(self.lookup().status_code, 200)
        self.assertEqual(self.lookup().status_code, 429)
        self.assertEqual(self.client.post('/attendance/check', json=[]).status_code, 403)
        self.assertEqual(self.client.post('/attendance/check', json=[], headers=self.headers).status_code, 400)

    def test_sheet_outage_does_not_claim_attendance(self):
        self.module.sheet.get_all_values.side_effect = OSError('offline')
        response = self.client.post('/attendance/check', json={'matric_no': '2024/0142'}, headers=self.headers)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('registered', response.json)

    def test_roster_layout_duplicate_and_conflict(self):
        rows = [['Title'], ['Full Name', 'Matric No', 'Department'],
                ['Example Student', '2024/0142', 'CyberSecurity']]
        self.assertEqual(find_student(rows+rows[2:], '2024/0142')['full_name'], 'Example Student')
        with self.assertRaises(RosterConflict):
            find_student(rows+[['Different Student', '2024/0142', 'CyberSecurity']], '2024/0142')
        with self.assertRaises(ValueError):
            find_student([['Title'], ['Bad header']], '2024/0142')
