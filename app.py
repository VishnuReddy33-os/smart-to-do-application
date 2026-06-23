from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_mail import Mail, Message as MailMessage
from datetime import datetime
import csv, os, secrets, threading
from io import StringIO
from flask import Response

from models import db, User, Task, Subtask

app = Flask(__name__)

# ── Config ──────────────────────────────────────────────────────────────────
app.config['SECRET_KEY']                  = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
app.config['SQLALCHEMY_DATABASE_URI']     = 'sqlite:///todo.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Flask-Mail (configure via env vars or .env)
app.config['MAIL_SERVER']   = os.environ.get('MAIL_SERVER',   'smtp.gmail.com')
app.config['MAIL_PORT']     = int(os.environ.get('MAIL_PORT', 587))
app.config['MAIL_USE_TLS']  = True
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME', '')
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD', '')
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_USERNAME', 'noreply@smarttodo.app')

TASKS_PER_PAGE = 10

# ── Extensions ───────────────────────────────────────────────────────────────
db.init_app(app)
migrate  = Migrate(app, db)
mail     = Mail(app)

login_manager = LoginManager(app)
login_manager.login_view     = 'login'
login_manager.login_message  = 'Please log in to access your tasks.'
login_manager.login_message_category = 'warning'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

with app.app_context():
    db.create_all()


# ── Context processor ────────────────────────────────────────────────────────
@app.context_processor
def utility_processor():
    def get_status_badge(status):
        return {'Pending': 'warning', 'In Progress': 'primary', 'Completed': 'success'}.get(status, 'secondary')
    def get_priority_badge(priority):
        return {'High': 'danger', 'Medium': 'warning', 'Low': 'success'}.get(priority, 'secondary')
    return dict(get_status_badge=get_status_badge, get_priority_badge=get_priority_badge)


# ════════════════════════════════════════════════════════════════════════════
# AUTH ROUTES
# ════════════════════════════════════════════════════════════════════════════

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email    = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm  = request.form.get('confirm_password', '')

        if not username or not email or not password:
            flash('All fields are required.', 'danger')
            return render_template('register.html')
        if password != confirm:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')
        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            return render_template('register.html')
        if User.query.filter_by(username=username).first():
            flash('Username already taken.', 'danger')
            return render_template('register.html')
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
            return render_template('register.html')

        user = User(username=username, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash('Account created! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        remember = bool(request.form.get('remember'))

        user = User.query.filter_by(username=username).first()
        if not user or not user.check_password(password):
            flash('Invalid username or password.', 'danger')
            return render_template('login.html')

        login_user(user, remember=remember)
        next_page = request.args.get('next')
        return redirect(next_page or url_for('index'))

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))


# ════════════════════════════════════════════════════════════════════════════
# DASHBOARD
# ════════════════════════════════════════════════════════════════════════════

@app.route('/')
@login_required
def index():
    status_filter   = request.args.get('status',   'all')
    priority_filter = request.args.get('priority', 'all')
    category_filter = request.args.get('category', 'all')
    search_query    = request.args.get('search',   '')
    sort_by         = request.args.get('sort',     'created_at')
    page            = request.args.get('page', 1, type=int)

    query = Task.query.filter_by(user_id=current_user.id)

    if status_filter   != 'all': query = query.filter_by(status=status_filter)
    if priority_filter != 'all': query = query.filter_by(priority=priority_filter)
    if category_filter != 'all': query = query.filter_by(category=category_filter)
    if search_query:
        query = query.filter(db.or_(
            Task.title.contains(search_query),
            Task.description.contains(search_query),
            Task.category.contains(search_query)
        ))

    sort_mapping = {
        'due_date': Task.due_date, 'priority': Task.priority,
        'status': Task.status,     'created_at': Task.created_at
    }
    query = query.order_by(sort_mapping.get(sort_by, Task.created_at).desc())

    pagination = query.paginate(page=page, per_page=TASKS_PER_PAGE, error_out=False)
    tasks      = pagination.items

    base = Task.query.filter_by(user_id=current_user.id)
    total_tasks       = base.count()
    completed_tasks   = base.filter_by(status='Completed').count()
    pending_tasks     = base.filter_by(status='Pending').count()
    in_progress_tasks = base.filter_by(status='In Progress').count()
    now = datetime.utcnow()
    overdue_tasks = Task.query.filter(
        Task.user_id == current_user.id,
        Task.due_date < now,
        Task.status != 'Completed'
    ).count()
    completion_percentage = (completed_tasks / total_tasks * 100) if total_tasks > 0 else 0

    categories = [c[0] for c in db.session.query(Task.category)
                  .filter_by(user_id=current_user.id).distinct().all()]

    return render_template('index.html',
        tasks=tasks, pagination=pagination,
        total_tasks=total_tasks, completed_tasks=completed_tasks,
        pending_tasks=pending_tasks, in_progress_tasks=in_progress_tasks,
        overdue_tasks=overdue_tasks, completion_percentage=completion_percentage,
        categories=categories,
        priorities=['High', 'Medium', 'Low'],
        statuses=['Pending', 'In Progress', 'Completed'],
        current_status=status_filter, current_priority=priority_filter,
        current_category=category_filter, current_sort=sort_by,
        search_query=search_query)


# ════════════════════════════════════════════════════════════════════════════
# TASK CRUD
# ════════════════════════════════════════════════════════════════════════════

def _parse_task_form(form):
    """Parse and validate shared task form fields. Returns dict or raises."""
    title        = form.get('title', '').strip()
    description  = form.get('description', '').strip()
    notes        = form.get('notes', '').strip()
    priority     = form.get('priority', 'Medium')
    category     = form.get('category', 'Other')
    due_date_str = form.get('due_date', '')
    remind_str   = form.get('remind_at', '')
    status       = form.get('status', 'Pending')

    if priority not in ['High', 'Medium', 'Low']:   priority = 'Medium'
    if status   not in ['Pending', 'In Progress', 'Completed']: status = 'Pending'

    due_date = remind_at = None
    if due_date_str:
        try:
            due_date = datetime.strptime(due_date_str, '%Y-%m-%d')
        except ValueError:
            raise ValueError('Invalid due date format.')
    if remind_str:
        try:
            remind_at = datetime.strptime(remind_str, '%Y-%m-%dT%H:%M')
        except ValueError:
            raise ValueError('Invalid reminder date/time format.')

    return dict(title=title, description=description, notes=notes,
                priority=priority, category=category, due_date=due_date,
                remind_at=remind_at, status=status)


@app.route('/add', methods=['GET', 'POST'])
@login_required
def add_task():
    if request.method == 'POST':
        try:
            data = _parse_task_form(request.form)
        except ValueError as e:
            flash(str(e), 'danger')
            return render_template('add_task.html')

        if not data['title']:
            flash('Title is required!', 'danger')
            return render_template('add_task.html')

        task = Task(user_id=current_user.id, **data)
        db.session.add(task)
        db.session.flush()   # get task.id before commit

        # Subtasks
        for st_title in request.form.getlist('subtask_title[]'):
            st_title = st_title.strip()
            if st_title:
                db.session.add(Subtask(task_id=task.id, title=st_title))

        db.session.commit()
        flash('Task created successfully!', 'success')
        return redirect(url_for('index'))

    return render_template('add_task.html')


@app.route('/edit/<int:task_id>', methods=['GET', 'POST'])
@login_required
def edit_task(task_id):
    task = db.get_or_404(Task, task_id)
    if task.user_id != current_user.id:
        flash('Access denied.', 'danger')
        return redirect(url_for('index'))

    if request.method == 'POST':
        try:
            data = _parse_task_form(request.form)
        except ValueError as e:
            flash(str(e), 'danger')
            return render_template('edit_task.html', task=task)

        if not data['title']:
            flash('Title is required!', 'danger')
            return render_template('edit_task.html', task=task)

        for key, val in data.items():
            setattr(task, key, val)

        # Re-allow reminder if date changed
        if task.remind_at:
            task.reminded = False

        # Replace subtasks
        Subtask.query.filter_by(task_id=task.id).delete()
        for st_title in request.form.getlist('subtask_title[]'):
            st_title = st_title.strip()
            if st_title:
                db.session.add(Subtask(task_id=task.id, title=st_title))

        db.session.commit()
        flash('Task updated successfully!', 'success')
        return redirect(url_for('index'))

    return render_template('edit_task.html', task=task)


@app.route('/delete/<int:task_id>', methods=['POST'])
@login_required
def delete_task(task_id):
    task = db.get_or_404(Task, task_id)
    if task.user_id != current_user.id:
        flash('Access denied.', 'danger')
        return redirect(url_for('index'))
    db.session.delete(task)
    db.session.commit()
    flash('Task deleted successfully!', 'success')
    return redirect(url_for('index'))


# ── Subtask toggle ────────────────────────────────────────────────────────────
@app.route('/subtask/toggle/<int:subtask_id>', methods=['POST'])
@login_required
def toggle_subtask(subtask_id):
    subtask = db.get_or_404(Subtask, subtask_id)
    if subtask.task.user_id != current_user.id:
        return jsonify({'error': 'Access denied'}), 403
    subtask.completed = not subtask.completed
    db.session.commit()
    done, total = subtask.task.subtask_progress()
    return jsonify({'success': True, 'completed': subtask.completed,
                    'done': done, 'total': total})


# ── Status update ─────────────────────────────────────────────────────────────
@app.route('/update_status/<int:task_id>', methods=['POST'])
@login_required
def update_status(task_id):
    task = db.get_or_404(Task, task_id)
    if task.user_id != current_user.id:
        return jsonify({'error': 'Access denied'}), 403
    if not request.is_json:
        return jsonify({'error': 'Expected JSON'}), 400

    new_status = request.json.get('status')
    if new_status not in ['Pending', 'In Progress', 'Completed']:
        return jsonify({'error': 'Invalid status'}), 400

    task.status = new_status
    db.session.commit()

    stats = _get_stats()
    return jsonify({'success': True, 'task': task.to_dict(), 'stats': stats})


def _get_stats():
    base = Task.query.filter_by(user_id=current_user.id)
    total     = base.count()
    completed = base.filter_by(status='Completed').count()
    pending   = base.filter_by(status='Pending').count()
    in_prog   = base.filter_by(status='In Progress').count()
    now       = datetime.utcnow()
    overdue   = Task.query.filter(
        Task.user_id == current_user.id,
        Task.due_date < now, Task.status != 'Completed').count()
    pct = round(completed / total * 100, 1) if total > 0 else 0
    return dict(total=total, completed=completed, pending=pending,
                in_progress=in_prog, overdue=overdue, completion_percentage=pct)


# ── Export ────────────────────────────────────────────────────────────────────
@app.route('/export/csv')
@login_required
def export_csv():
    tasks = Task.query.filter_by(user_id=current_user.id).order_by(Task.created_at.desc()).all()
    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(['ID','Title','Description','Notes','Priority','Category',
                 'Due Date','Remind At','Status','Subtasks Done','Subtasks Total','Created At'])
    for t in tasks:
        done, total = t.subtask_progress()
        cw.writerow([
            t.id, t.title, t.description or '', t.notes or '',
            t.priority, t.category,
            t.due_date.strftime('%Y-%m-%d') if t.due_date else '',
            t.remind_at.strftime('%Y-%m-%d %H:%M') if t.remind_at else '',
            t.status, done, total,
            t.created_at.strftime('%Y-%m-%d %H:%M:%S') if t.created_at else ''
        ])
    output = si.getvalue(); si.close()
    return Response(output, mimetype='text/csv',
                    headers={'Content-Disposition': 'attachment; filename=tasks_export.csv'})


# ── API ───────────────────────────────────────────────────────────────────────
@app.route('/api/tasks')
@login_required
def api_tasks():
    tasks = Task.query.filter_by(user_id=current_user.id).all()
    return jsonify([t.to_dict() for t in tasks])

@app.route('/api/stats')
@login_required
def api_stats():
    return jsonify(_get_stats())


# ════════════════════════════════════════════════════════════════════════════
# EMAIL REMINDERS  (background thread, checks every 60 s)
# ════════════════════════════════════════════════════════════════════════════

def send_reminders():
    """Runs in background; sends email when remind_at is due."""
    import time
    with app.app_context():
        while True:
            try:
                now = datetime.utcnow()
                due = Task.query.filter(
                    Task.remind_at <= now,
                    Task.reminded == False,
                    Task.status != 'Completed'
                ).all()
                for task in due:
                    user = db.session.get(User, task.user_id)
                    if user and user.email and app.config['MAIL_USERNAME']:
                        try:
                            msg = MailMessage(
                                subject=f'⏰ Reminder: {task.title}',
                                recipients=[user.email],
                                body=(
                                    f'Hi {user.username},\n\n'
                                    f'This is your reminder for the task:\n\n'
                                    f'  Title:    {task.title}\n'
                                    f'  Priority: {task.priority}\n'
                                    f'  Due:      {task.due_date.strftime("%Y-%m-%d") if task.due_date else "No due date"}\n'
                                    f'  Status:   {task.status}\n\n'
                                    f'Log in to Smart Todo to update your task.\n'
                                )
                            )
                            mail.send(msg)
                        except Exception as mail_err:
                            print(f'[Reminder] Mail error for task {task.id}: {mail_err}')
                    task.reminded = True
                if due:
                    db.session.commit()
            except Exception as e:
                print(f'[Reminder] Error: {e}')
            time.sleep(60)

# Start reminder thread
reminder_thread = threading.Thread(target=send_reminders, daemon=True)
reminder_thread.start()


# ── Error handlers ────────────────────────────────────────────────────────────
@app.errorhandler(404)
def not_found_error(error):
    return render_template('index.html', error='Page not found'), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('index.html', error='Internal server error'), 500


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
