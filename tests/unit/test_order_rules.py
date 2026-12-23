import unittest
from unittest.mock import Mock

from piolet.application.interpretation import interpret
from piolet.domain.quotations import Draft, Quote, calculate_quote, revise_draft


class QuotationRulesTests(unittest.TestCase):
    def test_reference_prices_and_rounding(self):
        standard = calculate_quote(Draft("STD", "7", True), None)
        hydro = calculate_quote(Draft("HYD", "5", False), standard.quote)

        self.assertEqual((standard.quote.count, standard.total_cents), (3, 2760))
        self.assertEqual((hydro.quote.version, hydro.quote.count, hydro.total_cents), (2, 5, 7400))

    def test_draft_retains_area_when_customer_supplies_missing_format(self):
        draft = Draft("wet", "7", True)
        request = revise_draft(None, draft, Draft("HYD", None, False))
        self.assertEqual(request, Draft("HYD", "7", True))
        self.assertEqual(draft.expires_at(100.9), 1900)

    def test_confirmation_requires_current_open_version(self):
        self.assertTrue(Quote(2, "HYD", 5).can_confirm(2))
        self.assertFalse(Quote(2, "HYD", 5).can_confirm(1))
        for state in ("replaced", "sold", "void", "expired"):
            with self.subTest(state=state):
                self.assertFalse(Quote(2, "HYD", 5, state).can_confirm(2))


class IntentBoundaryTests(unittest.TestCase):
    def test_confirmation_and_cancellation_bypass_provider(self):
        provider = Mock()
        self.assertEqual(interpret("Je valide le devis 2", provider=provider).number, 2)
        self.assertEqual(interpret("Annuler", provider=provider).tool, "cancel")
        provider.assert_not_called()

    def test_provider_cannot_authorize_or_supply_business_values(self):
        for raw in (
            '{"tool":"confirm","product":"none"}',
            '{"tool":"cancel","product":"none"}',
            '{"tool":"quote","product":"HYD","quantity":"5"}',
            '{"tool":"quote","product":"HYD","cents":1}',
            '{"tool":"quote","product":"HYD","stock":500}',
            '{"tool":"quote","product":"hydrofuge"}',
            "{",
        ):
            with self.subTest(raw=raw):
                provider = Mock(return_value=raw)
                self.assertEqual(interpret("les secondes", True, provider=provider).tool, "unknown")
                provider.assert_called_once_with("les secondes", True)

    def test_valid_proposal_can_supply_format_only(self):
        provider = Mock(return_value='{"tool":"quote","product":"MINI"}')
        intent = interpret("les secondes", True, provider=provider)

        self.assertEqual((intent.tool, intent.product, intent.quantity), ("quote", "MINI", None))
