from unittest import TestCase
from test_overview import server
from creatorops.providers.base import parse_count
from creatorops.plan import plan_brief

class DiscoveryParsingTests(TestCase):
    def test_subscriber_units_survive_label(self):
        self.assertEqual(parse_count('12.5K subscribers'),12500)
        self.assertEqual(parse_count('1.2M followers'),1200000)
    def test_arbitrary_niche_and_spelled_range_are_preserved(self):
        plan=plan_brief('YouTube pottery creators with 10000 to 100000 followers')
        self.assertIn('pottery',plan['youtube_query'])
        self.assertEqual((plan['min_followers'],plan['max_followers']),(10000,100000))
    def test_short_location_alias_does_not_match_inside_word(self):
        self.assertEqual(plan_brief('YouTube pilates creators')['location'],'')
