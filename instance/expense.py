from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from flask_wtf import FlaskForm
from wtforms import StringField, FloatField, SelectField, TextAreaField, DateField, SubmitField
from wtforms.validators import DataRequired, NumberRange
from extensions import db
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


@expenses_bp.route('/analysis/monthly')
@login_required
def monthly():
    today = date.today()
    uid = current_user.id

    # Allow browsing past months via ?year=&month=
    year  = request.args.get('year',  today.year,  type=int)
    month = request.args.get('month', today.month, type=int)
    # clamp
    if month < 1:  month = 12; year -= 1
    if month > 12: month = 1;  year += 1

    month_start = date(year, month, 1)
    month_end   = date(year, month, calendar.monthrange(year, month)[1])
    prev_month  = month - 1 if month > 1 else 12
    prev_year   = year if month > 1 else year - 1
    next_month  = month + 1 if month < 12 else 1
    next_year   = year if month < 12 else year + 1

    # Total for selected month
    month_total = db.session.query(func.sum(Expense.amount))\
        .filter(Expense.user_id == uid,
                Expense.date >= month_start,
                Expense.date <= month_end).scalar() or 0

    # Total previous month (for % change)
    prev_start = date(prev_year, prev_month, 1)
    prev_end   = date(prev_year, prev_month, calendar.monthrange(prev_year, prev_month)[1])
    prev_total = db.session.query(func.sum(Expense.amount))\
        .filter(Expense.user_id == uid,
                Expense.date >= prev_start,
                Expense.date <= prev_end).scalar() or 0

    pct_change = 0
    if prev_total > 0:
        pct_change = round(((month_total - prev_total) / prev_total) * 100, 1)

    # Transaction count
    month_count = Expense.query.filter(
        Expense.user_id == uid,
        Expense.date >= month_start, Expense.date <= month_end).count()

    # Avg per day
    days_in_month = calendar.monthrange(year, month)[1]
    avg_per_day = round(month_total / days_in_month, 2)

    # Top category
    top_cat_row = db.session.query(Expense.category, func.sum(Expense.amount).label('s'))\
        .filter(Expense.user_id == uid,
                Expense.date >= month_start, Expense.date <= month_end)\
        .group_by(Expense.category).order_by(func.sum(Expense.amount).desc()).first()
    top_category = top_cat_row[0] if top_cat_row else '—'
    top_category_amt = round(top_cat_row[1], 2) if top_cat_row else 0

    # Daily spending for this month
    daily_labels, daily_amounts = [], []
    for d in range(1, days_in_month + 1):
        day = date(year, month, d)
        amt = db.session.query(func.sum(Expense.amount))\
            .filter(Expense.user_id == uid, Expense.date == day).scalar() or 0
        daily_labels.append(str(d))
        daily_amounts.append(round(amt, 2))

    # Category breakdown
    cat_data = db.session.query(Expense.category, func.sum(Expense.amount))\
        .filter(Expense.user_id == uid,
                Expense.date >= month_start, Expense.date <= month_end)\
        .group_by(Expense.category).order_by(func.sum(Expense.amount).desc()).all()
    cat_labels  = [r[0] for r in cat_data]
    cat_amounts = [round(r[1], 2) for r in cat_data]

    # Week-by-week breakdown within month
    week_labels, week_amounts = [], []
    week_num = 1
    cur = month_start
    while cur <= month_end:
        wend = min(cur + timedelta(days=6), month_end)
        amt = db.session.query(func.sum(Expense.amount))\
            .filter(Expense.user_id == uid,
                    Expense.date >= cur, Expense.date <= wend).scalar() or 0
        week_labels.append(f'Wk {week_num} ({cur.strftime("%d %b")})')
        week_amounts.append(round(amt, 2))
        cur = wend + timedelta(days=1)
        week_num += 1

    # 12-month trend for this year
    trend_labels, trend_amounts = [], []
    for m in range(1, 13):
        ms = date(year, m, 1)
        me = date(year, m, calendar.monthrange(year, m)[1])
        amt = db.session.query(func.sum(Expense.amount))\
            .filter(Expense.user_id == uid,
                    Expense.date >= ms, Expense.date <= me).scalar() or 0
        trend_labels.append(calendar.month_abbr[m])
        trend_amounts.append(round(amt, 2))

    # All expenses this month (table)
    expenses_list = Expense.query.filter(
        Expense.user_id == uid,
        Expense.date >= month_start, Expense.date <= month_end
    ).order_by(Expense.date.desc()).all()

    return render_template('expenses/monthly.html',
        year=year, month=month,
        month_name=calendar.month_name[month],
        prev_month=prev_month, prev_year=prev_year,
        next_month=next_month, next_year=next_year,
        month_total=month_total, prev_total=prev_total,
        pct_change=pct_change, month_count=month_count,
        avg_per_day=avg_per_day, top_category=top_category,
        top_category_amt=top_category_amt,
        daily_labels=json.dumps(daily_labels),
        daily_amounts=json.dumps(daily_amounts),
        cat_labels=json.dumps(cat_labels),
        cat_amounts=json.dumps(cat_amounts),
        week_labels=json.dumps(week_labels),
        week_amounts=json.dumps(week_amounts),
        trend_labels=json.dumps(trend_labels),
        trend_amounts=json.dumps(trend_amounts),
        expenses_list=expenses_list,
        today=today
    )


@expenses_bp.route('/analysis/weekly')
@login_required
def weekly():
    today = date.today()
    uid = current_user.id

    # Allow browsing past weeks via ?offset= (0 = current, 1 = last week, etc.)
    offset = request.args.get('offset', 0, type=int)
    week_start = today - timedelta(days=today.weekday()) - timedelta(weeks=offset)
    week_end   = week_start + timedelta(days=6)
    prev_offset = offset + 1
    next_offset = max(offset - 1, 0)

    # Week totals
    week_total = db.session.query(func.sum(Expense.amount))\
        .filter(Expense.user_id == uid,
                Expense.date >= week_start,
                Expense.date <= week_end).scalar() or 0

    # Previous week
    pw_start = week_start - timedelta(weeks=1)
    pw_end   = week_end - timedelta(weeks=1)
    prev_total = db.session.query(func.sum(Expense.amount))\
        .filter(Expense.user_id == uid,
                Expense.date >= pw_start,
                Expense.date <= pw_end).scalar() or 0

    pct_change = 0
    if prev_total > 0:
        pct_change = round(((week_total - prev_total) / prev_total) * 100, 1)

    week_count = Expense.query.filter(
        Expense.user_id == uid,
        Expense.date >= week_start, Expense.date <= week_end).count()

    avg_per_day = round(week_total / 7, 2)

    top_cat_row = db.session.query(Expense.category, func.sum(Expense.amount).label('s'))\
        .filter(Expense.user_id == uid,
                Expense.date >= week_start, Expense.date <= week_end)\
        .group_by(Expense.category).order_by(func.sum(Expense.amount).desc()).first()
    top_category     = top_cat_row[0] if top_cat_row else '—'
    top_category_amt = round(top_cat_row[1], 2) if top_cat_row else 0

    # Day-by-day this week
    day_labels, day_amounts = [], []
    for i in range(7):
        d = week_start + timedelta(days=i)
        amt = db.session.query(func.sum(Expense.amount))\
            .filter(Expense.user_id == uid, Expense.date == d).scalar() or 0
        day_labels.append(d.strftime('%a\n%d'))
        day_amounts.append(round(amt, 2))

    # Category breakdown
    cat_data = db.session.query(Expense.category, func.sum(Expense.amount))\
        .filter(Expense.user_id == uid,
                Expense.date >= week_start, Expense.date <= week_end)\
        .group_by(Expense.category).order_by(func.sum(Expense.amount).desc()).all()
    cat_labels  = [r[0] for r in cat_data]
    cat_amounts = [round(r[1], 2) for r in cat_data]

    # Last 8 weeks trend
    w8_labels, w8_amounts = [], []
    for i in range(7, -1, -1):
        ws = today - timedelta(days=today.weekday()) - timedelta(weeks=i)
        we = ws + timedelta(days=6)
        amt = db.session.query(func.sum(Expense.amount))\
            .filter(Expense.user_id == uid,
                    Expense.date >= ws, Expense.date <= we).scalar() or 0
        w8_labels.append(ws.strftime('%d %b'))
        w8_amounts.append(round(amt, 2))

    # Hourly pattern (which days of week are most expensive across all time)
    dow_labels  = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun']
    dow_amounts = []
    for dow in range(7):  # 0=Mon
        total = db.session.query(func.sum(Expense.amount))\
            .filter(Expense.user_id == uid)\
            .filter(func.strftime('%w', Expense.date) == str((dow + 1) % 7)).scalar() or 0
        dow_amounts.append(round(total, 2))

    # Expenses table
    expenses_list = Expense.query.filter(
        Expense.user_id == uid,
        Expense.date >= week_start, Expense.date <= week_end
    ).order_by(Expense.date.desc()).all()

    return render_template('expenses/weekly.html',
        week_start=week_start, week_end=week_end,
        offset=offset, prev_offset=prev_offset, next_offset=next_offset,
        week_total=week_total, prev_total=prev_total,
        pct_change=pct_change, week_count=week_count,
        avg_per_day=avg_per_day, top_category=top_category,
        top_category_amt=top_category_amt,
        day_labels=json.dumps(day_labels),
        day_amounts=json.dumps(day_amounts),
        cat_labels=json.dumps(cat_labels),
        cat_amounts=json.dumps(cat_amounts),
        w8_labels=json.dumps(w8_labels),
        w8_amounts=json.dumps(w8_amounts),
        dow_labels=json.dumps(dow_labels),
        dow_amounts=json.dumps(dow_amounts),
        expenses_list=expenses_list,
        today=today
    )
