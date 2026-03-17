from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from flask_login import login_required, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, FloatField, SelectField, TextAreaField, DateField, SubmitField
from wtforms.validators import DataRequired, NumberRange
from app import db
from models.expense import Expense, CATEGORIES
from datetime import datetime, date
from sqlalchemy import func, extract
import json

expenses_bp = Blueprint('expenses', __name__)

# --- Form ---
class ExpenseForm(FlaskForm):
    title = StringField('Title', validators=[DataRequired()])
    amount = FloatField('Amount (₹)', validators=[DataRequired(), NumberRange(min=0.01)])
    category = SelectField('Category', validators=[DataRequired()])
    description = TextAreaField('Description (optional)')
    date = DateField('Date', validators=[DataRequired()], default=date.today)
    submit = SubmitField('Save Expense')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.category.choices = [(c, c) for c in CATEGORIES]

# --- Routes ---
@expenses_bp.route('/')
def index():
    return redirect(url_for('expenses.dashboard'))

@expenses_bp.route('/dashboard')
@login_required
def dashboard():
    # Summary stats
    today = date.today()
    month_start = today.replace(day=1)

    total_all = db.session.query(func.sum(Expense.amount))\
        .filter_by(user_id=current_user.id).scalar() or 0

    total_month = db.session.query(func.sum(Expense.amount))\
        .filter(Expense.user_id == current_user.id,
                Expense.date >= month_start).scalar() or 0

    total_today = db.session.query(func.sum(Expense.amount))\
        .filter(Expense.user_id == current_user.id,
                Expense.date == today).scalar() or 0

    expense_count = Expense.query.filter_by(user_id=current_user.id).count()

    # Category breakdown (this month)
    cat_data = db.session.query(Expense.category, func.sum(Expense.amount))\
        .filter(Expense.user_id == current_user.id, Expense.date >= month_start)\
        .group_by(Expense.category).all()
    cat_labels = [r[0] for r in cat_data]
    cat_amounts = [round(r[1], 2) for r in cat_data]

    # Last 6 months trend
    months_data = db.session.query(
        extract('year', Expense.date).label('yr'),
        extract('month', Expense.date).label('mo'),
        func.sum(Expense.amount)
    ).filter(Expense.user_id == current_user.id)\
     .group_by('yr', 'mo').order_by('yr', 'mo').limit(6).all()

    month_labels = []
    month_amounts = []
    for row in months_data:
        month_labels.append(datetime(int(row[0]), int(row[1]), 1).strftime('%b %Y'))
        month_amounts.append(round(row[2], 2))

    # Recent expenses
    recent = Expense.query.filter_by(user_id=current_user.id)\
        .order_by(Expense.date.desc(), Expense.created_at.desc()).limit(5).all()

    return render_template('expenses/dashboard.html',
        total_all=total_all, total_month=total_month,
        total_today=total_today, expense_count=expense_count,
        cat_labels=json.dumps(cat_labels), cat_amounts=json.dumps(cat_amounts),
        month_labels=json.dumps(month_labels), month_amounts=json.dumps(month_amounts),
        recent=recent)

@expenses_bp.route('/add', methods=['GET', 'POST'])
@login_required
def add():
    form = ExpenseForm()
    if form.validate_on_submit():
        expense = Expense(
            title=form.title.data,
            amount=form.amount.data,
            category=form.category.data,
            description=form.description.data,
            date=form.date.data,
            user_id=current_user.id
        )
        db.session.add(expense)
        db.session.commit()
        flash('Expense added successfully!', 'success')
        return redirect(url_for('expenses.dashboard'))
    return render_template('expenses/add.html', form=form, title='Add Expense')

@expenses_bp.route('/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def edit(id):
    expense = Expense.query.filter_by(id=id, user_id=current_user.id).first_or_404()
    form = ExpenseForm(obj=expense)
    if form.validate_on_submit():
        expense.title = form.title.data
        expense.amount = form.amount.data
        expense.category = form.category.data
        expense.description = form.description.data
        expense.date = form.date.data
        db.session.commit()
        flash('Expense updated!', 'success')
        return redirect(url_for('expenses.history'))
    return render_template('expenses/add.html', form=form, title='Edit Expense')

@expenses_bp.route('/delete/<int:id>', methods=['POST'])
@login_required
def delete(id):
    expense = Expense.query.filter_by(id=id, user_id=current_user.id).first_or_404()
    db.session.delete(expense)
    db.session.commit()
    flash('Expense deleted.', 'info')
    return redirect(url_for('expenses.history'))

@expenses_bp.route('/history')
@login_required
def history():
    page = request.args.get('page', 1, type=int)
    category = request.args.get('category', '')
    q = Expense.query.filter_by(user_id=current_user.id)
    if category:
        q = q.filter_by(category=category)
    expenses = q.order_by(Expense.date.desc(), Expense.created_at.desc())\
        .paginate(page=page, per_page=10, error_out=False)
    return render_template('expenses/history.html',
        expenses=expenses, categories=CATEGORIES, selected=category)
