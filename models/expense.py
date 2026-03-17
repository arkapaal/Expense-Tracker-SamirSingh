from app import db
from datetime import datetime

CATEGORIES = [
    'Food & Dining',
    'Transportation',
    'Housing & Rent',
    'Entertainment',
    'Healthcare',
    'Shopping',
    'Education',
    'Travel',
    'Utilities',
    'Other'
]

class Expense(db.Model):
    __tablename__ = 'expenses'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    category = db.Column(db.String(64), nullable=False)
    description = db.Column(db.Text, nullable=True)
    date = db.Column(db.Date, nullable=False, default=datetime.utcnow().date)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'amount': self.amount,
            'category': self.category,
            'description': self.description,
            'date': self.date.strftime('%Y-%m-%d'),
        }

    def __repr__(self):
        return f'<Expense {self.title}: ₹{self.amount}>'
