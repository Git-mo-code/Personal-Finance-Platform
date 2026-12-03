from datetime import date, timedelta
import json
from itsdangerous import URLSafeTimedSerializer, BadSignature
import os
from pathlib import Path
import secrets
import sqlite3
from cryptography.fernet import Fernet, InvalidToken
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from .models import CATEGORIES, ValidationError
from .storage import Database, UserRepository, TransactionRepository, ImportRepository, PlanningRepository
from .planning import PlanningService, budget_progress, goal_progress, valid_month
from .importing import preview_csv, MAX_BYTES
from .services import AccountService, TransactionService, AVATARS, START_PAGES
from .avatar_images import MAX_AVATAR_BYTES, prepare_avatar
from .mailing import SMTPMailer
from .analytics import dashboard_data
from .ai_insights import configured_adapter, InsightService, build_summary, summary_digest, AIUnavailable, MESSAGES


def secret_file(path, generate, allow_create=True):
    if not path.exists() and not allow_create:
        raise RuntimeError('Existing database has no encryption key. Restore the original key; do not generate a replacement.')
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path.read_bytes()
    with os.fdopen(fd, 'wb') as stream:
        value = generate()
        stream.write(value)
    return value


def create_app(data_dir=None, ai_adapter=None, mailer=None):
    app = Flask(__name__)
    directory = Path(data_dir or os.environ.get('FINANCE_DATA_DIR') or
                     Path(__file__).resolve().parents[1] / 'instance')
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(directory, 0o700)
    key = secret_file(directory / 'encryption.key', Fernet.generate_key,
                      allow_create=not (directory / 'finance.sqlite3').exists())
    app.config.update(
        SECRET_KEY=secret_file(directory / 'session.key', lambda: secrets.token_bytes(32)),
        SESSION_COOKIE_NAME='finance_session', SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.environ.get('FINANCE_HTTPS') == '1',
        PERMANENT_SESSION_LIFETIME=timedelta(hours=1), MAX_CONTENT_LENGTH=2*1024*1024, MAX_FORM_PARTS=1200, MAX_FORM_MEMORY_SIZE=1024*1024,
    )
    database = Database(directory / 'finance.sqlite3', key)
    users = UserRepository(database)
    accounts = AccountService(users)
    mailer = mailer if mailer is not None else SMTPMailer()
    records = TransactionRepository(database)
    transactions = TransactionService(records)
    imports = ImportRepository(database, records)
    plans = PlanningRepository(database)
    planning = PlanningService(plans)
    insights = InsightService(ai_adapter if ai_adapter is not None else configured_adapter(directory))
    tickets = URLSafeTimedSerializer(app.secret_key, salt='ai-summary-review')
    app.extensions['finance'] = dict(database=database, users=users, records=records,
                                     accounts=accounts, transactions=transactions, imports=imports, plans=plans, planning=planning, insights=insights)

    @app.template_filter('money')
    def money(cents):
        sign = '-' if cents < 0 else ''
        cents = abs(cents)
        return f'{sign}{cents // 100:,}.{cents % 100:02d}'

    @app.before_request
    def guard():
        g.user = None
        if request.endpoint is None or request.endpoint == 'static':
            return
        if 'csrf' not in session:
            session['csrf'] = secrets.token_hex(32)
        g.user = users.get(session['user_id']) if 'user_id' in session else None
        if g.user is not None and session.get('version', 0) != g.user['session_version']:
            g.user = None
            session.clear()
            session['csrf'] = secrets.token_hex(32)
        if request.endpoint not in ('login', 'register', 'forgot_password', 'reset_password') and g.user is None:
            return redirect(url_for('login'))
        if request.endpoint == 'upload_avatar':
            request.max_content_length = MAX_AVATAR_BYTES + 64 * 1024
        if request.method == 'POST' and not secrets.compare_digest(
                session['csrf'], request.form.get('csrf', '')):
            abort(400, 'Form expired. Open the page again and retry.')

    @app.after_request
    def headers(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Content-Security-Policy'] = "default-src 'self'; form-action 'self'; frame-ancestors 'none'"
        return response

    @app.context_processor
    def context():
        return dict(csrf=session.get('csrf', ''), categories=CATEGORIES, today=date.today().isoformat())

    @app.errorhandler(LookupError)
    def missing(error):
        return render_template('error.html', message='Requested item was not found.'), 404

    @app.errorhandler(ValidationError)
    def invalid(error):
        return render_template('error.html', message=str(error)), 400

    @app.errorhandler(413)
    def request_too_large(error):
        message = ('Choose a photo that is 8 MB or smaller.' if request.endpoint == 'upload_avatar'
                   else 'This upload is too large.')
        return render_template('error.html', message=message), 413

    @app.errorhandler(sqlite3.Error)
    @app.errorhandler(InvalidToken)
    def storage_error(error):
        app.logger.error('Storage operation failed (%s)', type(error).__name__)
        return render_template('error.html', message='Data could not be read or saved. Please retry later.'), 503

    @app.errorhandler(500)
    def unexpected(error):
        return render_template('error.html', message='An unexpected error occurred.'), 500

    def sign_in(user_id, version=0):
        session.clear()
        session.update(user_id=user_id, version=version, csrf=secrets.token_hex(32))
        session.permanent = True

    @app.route('/register', methods=['GET', 'POST'])
    def register():
        if request.method == 'POST':
            sign_in(accounts.register(request.form.get('username', ''), request.form.get('password', '')))
            return redirect(url_for('home'))
        return render_template('account.html', registering=True)

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            identity = accounts.authenticate(request.form.get('username', ''), request.form.get('password', ''))
            if identity:
                sign_in(*identity)
                preferences = users.get(identity[0])
                start_page = preferences['start_page'] if preferences else 'home'
                return redirect(url_for(start_page if start_page in START_PAGES else 'home'))
            flash('Username or password is incorrect.', 'error')
        return render_template('account.html', registering=False)

    @app.route('/forgot-password', methods=['GET', 'POST'])
    def forgot_password():
        if request.method == 'POST':
            accounts.send_reset(request.form.get('email', ''), mailer)
            flash('If that address is linked to an account, a reset code will be emailed.')
            return redirect(url_for('reset_password'))
        return render_template('recovery.html', resetting=False, mail_ready=mailer.ready)

    @app.route('/reset-password', methods=['GET', 'POST'])
    def reset_password():
        if request.method == 'POST':
            accounts.reset_password(request.form.get('email', ''), request.form.get('code', ''),
                                    request.form.get('password', ''), request.form.get('confirmation', ''))
            session.clear()
            flash('Password reset. Sign in with your new password.')
            return redirect(url_for('login'))
        return render_template('recovery.html', resetting=True, mail_ready=mailer.ready)

    @app.route('/settings', methods=['GET', 'POST'])
    def settings():
        if request.method == 'POST':
            action = request.form.get('action')
            current = request.form.get('current_password', '')
            if action == 'preferences':
                accounts.update_preferences(g.user['user_id'], request.form.get('display_name', ''),
                                            request.form.get('start_page', ''))
                flash('Profile preferences saved.')
            elif action == 'avatar':
                avatar = request.form.get('avatar')
                if avatar not in AVATARS:
                    raise ValidationError('Choose one of the provided avatars.')
                users.set_avatar(g.user['user_id'], avatar)
                flash('Avatar updated.')
            elif action == 'send_email':
                accounts.send_email_verification(g.user, current, request.form.get('email', ''), mailer)
                flash('Check your inbox and enter the verification code below.')
            elif action == 'verify_email':
                accounts.verify_email(g.user, request.form.get('code', ''))
                flash('Recovery email verified.')
            elif action == 'password':
                version = accounts.change_password(g.user, current, request.form.get('password', ''),
                                                   request.form.get('confirmation', ''))
                sign_in(g.user['user_id'], version)
                flash('Password updated. Other sessions have been signed out.')
            else:
                raise ValidationError('Choose a settings action.')
            return redirect(url_for('settings'))
        return render_template('settings.html', avatars=AVATARS, start_pages=START_PAGES,
                               mail_ready=mailer.ready)

    @app.post('/settings/avatar')
    def upload_avatar():
        image = prepare_avatar(request.files.get('photo'))
        users.set_avatar_photo(g.user['user_id'], image)
        flash('Profile photo uploaded.')
        return redirect(url_for('settings'))

    @app.get('/settings/avatar')
    def avatar_photo():
        image = users.get_avatar_photo(g.user['user_id'])
        if image is None:
            abort(404)
        return app.response_class(image, mimetype='image/png')

    @app.post('/logout')
    def logout():
        session.clear()
        return redirect(url_for('login'))

    @app.get('/')
    def home():
        rows = records.list(g.user['user_id'])
        return render_template('home.html', rows=rows, totals=transactions.summary(rows))

    @app.route('/transactions/new', methods=['GET', 'POST'])
    def new_transaction():
        if request.method == 'POST':
            transactions.save(g.user['user_id'], request.form)
            flash('Transaction added.')
            return redirect(url_for('home'))
        return render_template('transaction.html', record=None)

    @app.route('/transactions/<int:transaction_id>/edit', methods=['GET', 'POST'])
    def edit_transaction(transaction_id):
        record = records.get(g.user['user_id'], transaction_id)
        if record is None:
            abort(404)
        if request.method == 'POST':
            try:
                transactions.save(g.user['user_id'], request.form, transaction_id)
            except LookupError:
                abort(404)
            flash('Transaction updated.')
            return redirect(url_for('home'))
        return render_template('transaction.html', record=record)

    @app.route('/transactions/<int:transaction_id>/delete', methods=['GET', 'POST'])
    def delete_transaction(transaction_id):
        record = records.get(g.user['user_id'], transaction_id)
        if record is None:
            abort(404)
        if request.method == 'POST':
            if not records.delete(g.user['user_id'], transaction_id):
                abort(404)
            flash('Transaction deleted.')
            return redirect(url_for('home'))
        return render_template('delete.html', record=record)

    @app.route('/import', methods=['GET', 'POST'])
    def upload_csv():
        if request.method == 'POST':
            upload = request.files.get('file')
            if upload is None:
                raise ValidationError('Choose a CSV file.')
            rows = preview_csv(upload.read(MAX_BYTES+1), records.list(g.user['user_id']))
            token = imports.stage(g.user['user_id'], rows)
            return redirect(url_for('review_import', token=token))
        return render_template('import.html')

    @app.route('/import/<token>', methods=['GET', 'POST'])
    def review_import(token):
        rows = imports.get(g.user['user_id'], token)
        if rows is None:
            abort(404)
        if request.method == 'POST':
            if request.form.get('action') == 'cancel':
                imports.discard(g.user['user_id'], token)
                flash('Import cancelled. No transactions were added.')
            else:
                selected = request.form.getlist('selected')
                categories = {i: request.form.get('category_' + i, '') for i in selected}
                try:
                    count, skipped = imports.confirm(g.user['user_id'], token, selected, categories,
                                                     request.form.get('allow_duplicates') == 'yes')
                except LookupError as error:
                    raise ValidationError(str(error))
                flash(f'Imported {count} transactions. Skipped {skipped} possible duplicates.')
            return redirect(url_for('home'))
        return render_template('import_review.html', rows=rows)

    @app.route('/budgets', methods=['GET', 'POST'])
    def budgets():
        month = valid_month(request.form.get('month', '') if request.method == 'POST' else
                            request.args.get('month', date.today().strftime('%Y-%m')))
        if request.method == 'POST':
            planning.save_budget(g.user['user_id'], request.form)
            flash('Budget saved. Saving the same month and category updates its limit.')
            return redirect(url_for('budgets', month=month))
        plan = plans.read(g.user['user_id'])
        rows = budget_progress(plan['budgets'].values(), records.list(g.user['user_id']), month)
        return render_template('budgets.html', rows=rows, month=month)

    @app.route('/budgets/<month>/<category>/delete', methods=['GET', 'POST'])
    def delete_budget(month, category):
        key = planning.budget_key(month, category)
        if key not in plans.read(g.user['user_id'])['budgets']:
            abort(404)
        if request.method == 'POST':
            planning.delete_budget(g.user['user_id'], month, category)
            flash('Budget removed. Transactions are unchanged.')
            return redirect(url_for('budgets', month=month))
        return render_template('confirm.html', title='Remove budget?',
                               explanation=f'Remove the {category} limit for {month}? Transactions will stay saved.',
                               back=url_for('budgets', month=month))

    @app.get('/goals')
    def goals():
        rows = [goal_progress(goal) for goal in plans.read(g.user['user_id'])['goals'].values()]
        return render_template('goals.html', rows=sorted(rows, key=lambda row: row['due_date']))

    @app.route('/goals/new', methods=['GET', 'POST'])
    def new_goal():
        if request.method == 'POST':
            goal_id = planning.save_goal(g.user['user_id'], request.form)
            flash('Savings goal created.')
            return redirect(url_for('goal_detail', goal_id=goal_id))
        return render_template('goal_form.html', goal=None)

    @app.route('/goals/<goal_id>/edit', methods=['GET', 'POST'])
    def edit_goal(goal_id):
        goal = planning.get_goal(g.user['user_id'], goal_id)
        if request.method == 'POST':
            planning.save_goal(g.user['user_id'], request.form, goal_id)
            flash('Goal updated. Existing contributions were preserved.')
            return redirect(url_for('goal_detail', goal_id=goal_id))
        return render_template('goal_form.html', goal=goal)

    @app.route('/goals/<goal_id>', methods=['GET', 'POST'])
    def goal_detail(goal_id):
        goal = planning.get_goal(g.user['user_id'], goal_id)
        if request.method == 'POST':
            planning.contribute(g.user['user_id'], goal_id, request.form)
            flash('Contribution recorded. No income or expense transaction was created.')
            return redirect(url_for('goal_detail', goal_id=goal_id))
        return render_template('goal_detail.html', goal=goal)

    @app.route('/goals/<goal_id>/delete', methods=['GET', 'POST'])
    def delete_goal(goal_id):
        goal = planning.get_goal(g.user['user_id'], goal_id)
        if request.method == 'POST':
            planning.delete_goal(g.user['user_id'], goal_id)
            flash('Goal and its contribution records removed. Transactions are unchanged.')
            return redirect(url_for('goals'))
        return render_template('confirm.html', title='Delete savings goal?',
                               explanation='Delete ' + goal['name'] + ' and all of its contribution records? This cannot be undone.',
                               back=url_for('goal_detail', goal_id=goal_id))

    @app.route('/goals/<goal_id>/contributions/<entry_id>/delete', methods=['GET', 'POST'])
    def delete_contribution(goal_id, entry_id):
        goal = planning.get_goal(g.user['user_id'], goal_id)
        if not any(entry['id'] == entry_id for entry in goal['contributions']):
            abort(404)
        if request.method == 'POST':
            planning.remove_contribution(g.user['user_id'], goal_id, entry_id)
            flash('Contribution removed and progress recalculated.')
            return redirect(url_for('goal_detail', goal_id=goal_id))
        return render_template('confirm.html', title='Remove contribution?',
                               explanation='Remove this contribution record? This cannot be undone. No money will be transferred.',
                               back=url_for('goal_detail', goal_id=goal_id))

    @app.get('/dashboard')
    def dashboard():
        month = request.args.get('month', date.today().strftime('%Y-%m'))
        rows = records.list(g.user['user_id'])
        data = dashboard_data(rows, month)
        budgets = budget_progress(plans.read(g.user['user_id'])['budgets'].values(), rows, month)
        return render_template('dashboard.html', data=data, budgets=budgets)

    @app.route('/insights', methods=['GET', 'POST'])
    def monthly_insights():
        month = (request.form.get('month', '') if request.method == 'POST' else
                 request.args.get('month', date.today().strftime('%Y-%m')))
        user_id = g.user['user_id']
        rows = records.list(user_id)
        data = dashboard_data(rows, month)
        budgets = budget_progress(plans.read(user_id)['budgets'].values(), rows, month)
        summary = build_summary(data, budgets)
        observations = []
        message = ''
        if request.method == 'POST':
            if request.form.get('consent') != 'yes':
                raise ValidationError('Confirm that you want to send the displayed summary to Google Gemini.')
            try:
                ticket = tickets.loads(request.form.get('ticket', ''), max_age=900)
                expected = dict(user=user_id, digest=summary_digest(summary), nonce=session.get('ai_nonce'))
                if not expected['nonce'] or ticket != expected:
                    raise BadSignature('Summary changed')
            except BadSignature:
                raise ValidationError('The summary changed or this form expired. Open AI insights again to review it.')
            session.pop('ai_nonce', None)
            if not data['count']:
                message = 'No transactions in this month. Add records before requesting an explanation.'
            else:
                try:
                    observations = insights.explain(user_id, summary)
                except AIUnavailable as error:
                    app.logger.warning('AI insight unavailable: %s', error.code if error.code in MESSAGES else 'provider_error')
                    message = MESSAGES.get(error.code, MESSAGES['provider_error'])
        session['ai_nonce'] = secrets.token_hex(24)
        ticket = tickets.dumps(dict(user=user_id, digest=summary_digest(summary), nonce=session['ai_nonce']))
        return render_template('insights.html', month=month, summary=summary,
                               summary_json=json.dumps(summary, indent=2), ticket=ticket,
                               observations=observations, message=message,
                               ready=insights.adapter.ready, has_data=bool(data['count']))

    return app
