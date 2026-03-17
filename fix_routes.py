"""
Run this ONCE from your project folder:
    python fix_routes.py

It will patch routes/expenses.py with the missing monthly/weekly routes.
"""
import os

TARGET = os.path.join('routes', 'expenses.py')

# Check current state
content = open(TARGET).read()

if 'def monthly' in content:
    print("✓ monthly() already exists in expenses.py — no fix needed.")
    print("  The issue must be something else. Check that you restarted Flask.")
    exit()

# Fix 1: ensure imports have timedelta and calendar
OLD_IMPORT = 'from datetime import datetime, date\n'
NEW_IMPORT = 'from datetime import datetime, date, timedelta\nimport calendar\n'

if 'timedelta' not in content:
    content = content.replace(OLD_IMPORT, NEW_IMPORT)
    print("✓ Fixed imports")
else:
    print("✓ Imports already OK")

# Fix 2: remove jsonify if present (not needed)
content = content.replace(', jsonify', '')

# Fix 3: append the two new routes
NEW_ROUTES = '''

@expenses_bp.route('/analysis/monthly')
@login_required
def monthly():
    today = date.today()
    uid = current_user.id
    year  = request.args.get('year',  today.year,  type=int)
    month = request.args.get('month', today.month, type=int)
    if month < 1:  month = 12; year -= 1
    if month > 12: month = 1;  year += 1
    month_start = date(year, month, 1)
    month_end   = date(year, month, calendar.monthrange(year, month)[1])
    prev_month  = month - 1 if month > 1 else 12
    prev_year   = year if month > 1 else year - 1
    next_month  = month + 1 if month < 12 else 1
    next_year   = year if month < 12 else year + 1
    month_total = db.session.query(func.sum(Expense.amount)).filter(
        Expense.user_id==uid, Expense.date>=month_start, Expense.date<=month_end).scalar() or 0
    prev_start = date(prev_year, prev_month, 1)
    prev_end   = date(prev_year, prev_month, calendar.monthrange(prev_year, prev_month)[1])
    prev_total = db.session.query(func.sum(Expense.amount)).filter(
        Expense.user_id==uid, Expense.date>=prev_start, Expense.date<=prev_end).scalar() or 0
    pct_change = round(((month_total - prev_total) / prev_total) * 100, 1) if prev_total > 0 else 0
    month_count = Expense.query.filter(
        Expense.user_id==uid, Expense.date>=month_start, Expense.date<=month_end).count()
    days_in_month = calendar.monthrange(year, month)[1]
    avg_per_day = round(month_total / days_in_month, 2)
    top_cat_row = db.session.query(Expense.category, func.sum(Expense.amount).label('s')).filter(
        Expense.user_id==uid, Expense.date>=month_start, Expense.date<=month_end
        ).group_by(Expense.category).order_by(func.sum(Expense.amount).desc()).first()
    top_category     = top_cat_row[0] if top_cat_row else '\\u2014'
    top_category_amt = round(top_cat_row[1], 2) if top_cat_row else 0
    daily_labels, daily_amounts = [], []
    for d in range(1, days_in_month + 1):
        day = date(year, month, d)
        amt = db.session.query(func.sum(Expense.amount)).filter(
            Expense.user_id==uid, Expense.date==day).scalar() or 0
        daily_labels.append(str(d))
        daily_amounts.append(round(amt, 2))
    cat_data = db.session.query(Expense.category, func.sum(Expense.amount)).filter(
        Expense.user_id==uid, Expense.date>=month_start, Expense.date<=month_end
        ).group_by(Expense.category).order_by(func.sum(Expense.amount).desc()).all()
    cat_labels  = [r[0] for r in cat_data]
    cat_amounts = [round(r[1], 2) for r in cat_data]
    week_labels, week_amounts, week_num, cur = [], [], 1, month_start
    while cur <= month_end:
        wend = min(cur + timedelta(days=6), month_end)
        amt = db.session.query(func.sum(Expense.amount)).filter(
            Expense.user_id==uid, Expense.date>=cur, Expense.date<=wend).scalar() or 0
        week_labels.append(f'Wk {week_num} ({cur.strftime("%d %b")})')
        week_amounts.append(round(amt, 2))
        cur = wend + timedelta(days=1)
        week_num += 1
    trend_labels, trend_amounts = [], []
    for m in range(1, 13):
        ms = date(year, m, 1)
        me = date(year, m, calendar.monthrange(year, m)[1])
        amt = db.session.query(func.sum(Expense.amount)).filter(
            Expense.user_id==uid, Expense.date>=ms, Expense.date<=me).scalar() or 0
        trend_labels.append(calendar.month_abbr[m])
        trend_amounts.append(round(amt, 2))
    expenses_list = Expense.query.filter(
        Expense.user_id==uid, Expense.date>=month_start, Expense.date<=month_end
        ).order_by(Expense.date.desc()).all()
    return render_template('expenses/monthly.html',
        year=year, month=month, month_name=calendar.month_name[month],
        prev_month=prev_month, prev_year=prev_year,
        next_month=next_month, next_year=next_year,
        month_total=month_total, prev_total=prev_total, pct_change=pct_change,
        month_count=month_count, avg_per_day=avg_per_day,
        top_category=top_category, top_category_amt=top_category_amt,
        daily_labels=json.dumps(daily_labels), daily_amounts=json.dumps(daily_amounts),
        cat_labels=json.dumps(cat_labels), cat_amounts=json.dumps(cat_amounts),
        week_labels=json.dumps(week_labels), week_amounts=json.dumps(week_amounts),
        trend_labels=json.dumps(trend_labels), trend_amounts=json.dumps(trend_amounts),
        expenses_list=expenses_list, today=today)


@expenses_bp.route('/analysis/weekly')
@login_required
def weekly():
    today = date.today()
    uid = current_user.id
    offset = request.args.get('offset', 0, type=int)
    week_start = today - timedelta(days=today.weekday()) - timedelta(weeks=offset)
    week_end   = week_start + timedelta(days=6)
    prev_offset = offset + 1
    next_offset = max(offset - 1, 0)
    week_total = db.session.query(func.sum(Expense.amount)).filter(
        Expense.user_id==uid, Expense.date>=week_start, Expense.date<=week_end).scalar() or 0
    pw_start = week_start - timedelta(weeks=1)
    pw_end   = week_end   - timedelta(weeks=1)
    prev_total = db.session.query(func.sum(Expense.amount)).filter(
        Expense.user_id==uid, Expense.date>=pw_start, Expense.date<=pw_end).scalar() or 0
    pct_change = round(((week_total - prev_total) / prev_total) * 100, 1) if prev_total > 0 else 0
    week_count = Expense.query.filter(
        Expense.user_id==uid, Expense.date>=week_start, Expense.date<=week_end).count()
    avg_per_day = round(week_total / 7, 2)
    top_cat_row = db.session.query(Expense.category, func.sum(Expense.amount).label('s')).filter(
        Expense.user_id==uid, Expense.date>=week_start, Expense.date<=week_end
        ).group_by(Expense.category).order_by(func.sum(Expense.amount).desc()).first()
    top_category     = top_cat_row[0] if top_cat_row else '\\u2014'
    top_category_amt = round(top_cat_row[1], 2) if top_cat_row else 0
    day_labels, day_amounts = [], []
    for i in range(7):
        d = week_start + timedelta(days=i)
        amt = db.session.query(func.sum(Expense.amount)).filter(
            Expense.user_id==uid, Expense.date==d).scalar() or 0
        day_labels.append(d.strftime('%a %d'))
        day_amounts.append(round(amt, 2))
    cat_data = db.session.query(Expense.category, func.sum(Expense.amount)).filter(
        Expense.user_id==uid, Expense.date>=week_start, Expense.date<=week_end
        ).group_by(Expense.category).order_by(func.sum(Expense.amount).desc()).all()
    cat_labels  = [r[0] for r in cat_data]
    cat_amounts = [round(r[1], 2) for r in cat_data]
    w8_labels, w8_amounts = [], []
    for i in range(7, -1, -1):
        ws = today - timedelta(days=today.weekday()) - timedelta(weeks=i)
        we = ws + timedelta(days=6)
        amt = db.session.query(func.sum(Expense.amount)).filter(
            Expense.user_id==uid, Expense.date>=ws, Expense.date<=we).scalar() or 0
        w8_labels.append(ws.strftime('%d %b'))
        w8_amounts.append(round(amt, 2))
    dow_labels  = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun']
    dow_amounts = []
    for d in range(7):
        amt = db.session.query(func.sum(Expense.amount)).filter(
            Expense.user_id==uid,
            func.strftime('%w', Expense.date) == str((d + 1) % 7)).scalar() or 0
        dow_amounts.append(round(amt, 2))
    expenses_list = Expense.query.filter(
        Expense.user_id==uid, Expense.date>=week_start, Expense.date<=week_end
        ).order_by(Expense.date.desc()).all()
    return render_template('expenses/weekly.html',
        week_start=week_start, week_end=week_end,
        offset=offset, prev_offset=prev_offset, next_offset=next_offset,
        week_total=week_total, prev_total=prev_total, pct_change=pct_change,
        week_count=week_count, avg_per_day=avg_per_day,
        top_category=top_category, top_category_amt=top_category_amt,
        day_labels=json.dumps(day_labels), day_amounts=json.dumps(day_amounts),
        cat_labels=json.dumps(cat_labels), cat_amounts=json.dumps(cat_amounts),
        w8_labels=json.dumps(w8_labels), w8_amounts=json.dumps(w8_amounts),
        dow_labels=json.dumps(dow_labels), dow_amounts=json.dumps(dow_amounts),
        expenses_list=expenses_list, today=today)
'''

content = content.rstrip() + '\n' + NEW_ROUTES

open(TARGET, 'w').write(content)
print("✓ Successfully patched routes/expenses.py")
print("  Now restart Flask:  python app.py")
