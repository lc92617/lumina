import unittest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.auth import LuminaUser
from app.models import Base, Stock
from app.services.advisor_user_context import build_user_context


class UserContextTests(unittest.TestCase):
    def test_anonymous_has_no_private_context(self):
        self.assertIsNone(build_user_context(None, None, '600436.SH'))

    def test_only_own_positive_holdings_and_current_stock(self):
        engine = create_engine('sqlite:///:memory:')
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            user = LuminaUser(5, 23, 'one', profile_json='invalid')
            other = LuminaUser(6, 23, 'two')
            db.add_all([
                Stock(owner_key=user.owner_key, symbol='600436.SH', quantity=100, cost_price=120),
                Stock(owner_key=user.owner_key, symbol='300308.SZ', quantity=0),
                Stock(owner_key=other.owner_key, symbol='600436.SH', quantity=999, cost_price=1),
            ]); db.flush()
            context = build_user_context(db, user, '600436.sh')
            self.assertEqual(context['holding_count'], 1)
            self.assertEqual(context['total_cost_amount'], 12000)
            self.assertEqual(context['current_stock_holdings'][0]['quantity'], 100)
            self.assertEqual(context['profile'], {})
            self.assertNotIn('email', context)
            self.assertNotIn('password_hash', context)


if __name__ == '__main__':
    unittest.main()
