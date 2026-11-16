import unittest
from worker.tests import test_domain as scenarios


class UnspecifiedSelectionTests(unittest.TestCase):
    send = scenarios.DomainTests.send
    data = scenarios.DomainTests.data
    add = scenarios.DomainTests.add
    start = scenarios.DomainTests.start
    trip = scenarios.DomainTests.trip
    open = scenarios.DomainTests.open
    live = scenarios.DomainTests.live
    tearDown = scenarios.DomainTests.tearDown
    setUp = scenarios.DomainTests.setUp

    def test_choose_and_return_exact_unquantified_origin_without_assuming_one(self):
        general = self.add(None)
        store = self.add('2', 'store', self.store)
        trip = self.start()
        r = self.send('trip.buy_partial', trip_id=trip, expected_revision=self.trip(trip)['revision'],
            product_id=self.product, source_revisions=self.open(trip), source_amounts={general: None})
        self.assertEqual(r['status'], 'applied')
        purchase = self.live(trip)[0]
        self.assertIsNone(purchase['quantity'])
        r = self.send('trip.return_partial', trip_id=trip, expected_revision=self.trip(trip)['revision'],
            purchase_revisions={purchase['id']: purchase['revision']}, source_amounts={purchase['id']: None})
        self.assertEqual(r['status'], 'applied')
        self.assertEqual(sorted((e['list_scope'],e['quantity']) for e in self.data('entries') if not e['removed']), [('general', None), ('store', '2')])

    def test_unknown_amount_cannot_be_replaced_with_a_guessed_number(self):
        entry = self.add(None); trip = self.start()
        result = self.send('trip.buy_partial', trip_id=trip, expected_revision=self.trip(trip)['revision'],
            product_id=self.product, source_revisions=self.open(trip), source_amounts={entry:'1'})
        self.assertEqual(result['code'], 'INVALID_QUANTITY')
        self.assertEqual(self.live(trip), [])
