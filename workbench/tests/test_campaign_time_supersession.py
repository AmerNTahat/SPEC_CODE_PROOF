import tempfile
import unittest
from unittest.mock import patch

from inspecta_scp.campaign import Campaign
from inspecta_scp.config import PolicyError
from inspecta_scp.storage import Store


class TimeExtensionSupersessionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.store = Store(self.directory.name)
        self.campaign = Campaign(self.store)
        with patch('inspecta_scp.campaign.time.time', return_value=1000):
            self.grant = self.campaign.authorize(2000000, 3600, 'TEST ONLY original authorization')
            call = self.campaign.reserve(self.grant['id'], 700000)
            self.original = self.campaign.settle(call, {'input_tokens':596172,'cached_input_tokens':0,'output_tokens':0}, True)
        with patch('inspecta_scp.campaign.time.time', return_value=4601):
            self.provisional = self.campaign.extend_time(self.grant['id'], 1800, self.original['deadline'],
                'TEST ONLY provisional record later rejected', resume_after_expiry=True)
        self.old_extension = self.provisional['time_extensions'][0]
        self.supersession = {
            'campaign_id':self.grant['id'],
            'superseded_extension_id':self.old_extension['id'],
            'reason':'Provisional authorization was rejected; retain it as an audit record only',
            'consent':'TEST ONLY explicit user approval of the same 30 minutes, with no new tokens',
            'replacement':{'action':'reissue_time_extension','seconds':1800,'resume_after_expiry':True},
        }

    def tearDown(self):
        self.store.close()
        self.directory.cleanup()

    def test_reissue_grants_one_30_minute_window_without_double_counting(self):
        self.store.record('campaign_time_extension_supersession', self.supersession)
        with patch('inspecta_scp.campaign.time.time', return_value=5400):
            restored = self.campaign.status(self.grant['id'])
            self.assertEqual(restored['deadline'], 4600)
            self.assertEqual(restored['authorized_wall_seconds'], 3600)
            self.assertEqual(restored['remaining_seconds'], 0)
            self.assertEqual(restored['time_extensions'], [])
            final = self.campaign.extend_time(self.grant['id'], 1800, restored['deadline'],
                'TEST ONLY explicit confirmation now received', resume_after_expiry=True)
        self.assertEqual(final['deadline'], 7200)
        self.assertEqual(final['remaining_seconds'], 1800)
        self.assertEqual(final['authorized_wall_seconds'], 5400)
        self.assertEqual(final['token_ceiling'], 2000000)
        self.assertEqual(final['used_tokens'], 596172)
        self.assertEqual(final['estimated_debit_tokens'], self.original['estimated_debit_tokens'])
        self.assertEqual(final['reserved_tokens'], self.original['reserved_tokens'])
        self.assertEqual(final['started'], self.original['started'])
        self.assertEqual(final['authorization'], self.original['authorization'])
        self.assertEqual(final['superseded_time_extensions'], [self.old_extension])
        self.assertEqual(len(final['time_extensions']), 1)
        self.assertEqual(len(self.store.records('campaign_time_extension')), 2)
        self.assertEqual(self.store.read_record('campaign_time_extension', self.old_extension['id']), self.old_extension)
        with self.assertRaises(PolicyError):
            self.campaign.extend_time(self.grant['id'], 1800, restored['deadline'], 'TEST replay', True)

    def test_supersession_does_not_itself_grant_replacement_time(self):
        self.store.record('campaign_time_extension_supersession', self.supersession)
        with patch('inspecta_scp.campaign.time.time', return_value=5400):
            state = self.campaign.status(self.grant['id'])
        self.assertEqual(state['deadline'], self.original['deadline'])
        self.assertEqual(state['remaining_seconds'], 0)
        self.assertEqual(len(state['time_extension_supersessions']), 1)

    def test_unknown_extension_fails_closed(self):
        self.supersession['superseded_extension_id'] = 'unknown'
        self.store.record('campaign_time_extension_supersession', self.supersession)
        with self.assertRaises(PolicyError):
            self.campaign.status(self.grant['id'])

    def test_missing_consent_fails_closed(self):
        self.supersession['consent'] = ''
        self.store.record('campaign_time_extension_supersession', self.supersession)
        with self.assertRaises(PolicyError):
            self.campaign.status(self.grant['id'])

    def test_duplicate_supersession_fails_closed(self):
        self.store.record('campaign_time_extension_supersession', self.supersession)
        self.store.record('campaign_time_extension_supersession', {**self.supersession, 'reason':'TEST distinct duplicate'})
        with self.assertRaises(PolicyError):
            self.campaign.status(self.grant['id'])

    def test_other_campaign_supersession_does_not_change_this_campaign(self):
        self.supersession['campaign_id'] = 'other-campaign'
        self.store.record('campaign_time_extension_supersession', self.supersession)
        state = self.campaign.status(self.grant['id'])
        self.assertEqual(state['deadline'], self.provisional['deadline'])
        self.assertEqual(state['authorized_wall_seconds'], 5400)
        self.assertEqual(state['superseded_time_extensions'], [])


if __name__ == '__main__':
    unittest.main()
