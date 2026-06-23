from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id         = db.Column(db.Integer, primary_key=True)
    username   = db.Column(db.String(80),  unique=True, nullable=False)
    email      = db.Column(db.String(120), unique=True, nullable=False)
    password   = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    tasks = db.relationship('Task', backref='owner', lazy=True, cascade='all, delete-orphan')

    def set_password(self, raw_password):
        self.password = generate_password_hash(raw_password)

    def check_password(self, raw_password):
        return check_password_hash(self.password, raw_password)

    def __repr__(self):
        return f'<User {self.username}>'


class Task(db.Model):
    __tablename__ = 'tasks'

    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    title       = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    notes       = db.Column(db.Text, nullable=True)
    priority    = db.Column(db.String(20),  nullable=False, default='Medium')
    category    = db.Column(db.String(50),  nullable=False, default='Other')
    due_date    = db.Column(db.DateTime, nullable=True)
    status      = db.Column(db.String(20),  nullable=False, default='Pending')
    remind_at   = db.Column(db.DateTime, nullable=True)
    reminded    = db.Column(db.Boolean, default=False)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at  = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    subtasks = db.relationship('Subtask', backref='task', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id':          self.id,
            'title':       self.title,
            'description': self.description,
            'notes':       self.notes,
            'priority':    self.priority,
            'category':    self.category,
            'due_date':    self.due_date.isoformat() if self.due_date else None,
            'remind_at':   self.remind_at.isoformat() if self.remind_at else None,
            'status':      self.status,
            'created_at':  self.created_at.isoformat() if self.created_at else None,
            'updated_at':  self.updated_at.isoformat() if self.updated_at else None,
            'subtasks':    [s.to_dict() for s in self.subtasks],
        }

    def is_overdue(self):
        if self.due_date and self.status != 'Completed':
            return datetime.utcnow() > self.due_date
        return False

    def subtask_progress(self):
        total = len(self.subtasks)
        done  = sum(1 for s in self.subtasks if s.completed)
        return done, total

    def __repr__(self):
        return f'<Task {self.title}>'


class Subtask(db.Model):
    __tablename__ = 'subtasks'

    id         = db.Column(db.Integer, primary_key=True)
    task_id    = db.Column(db.Integer, db.ForeignKey('tasks.id'), nullable=False)
    title      = db.Column(db.String(200), nullable=False)
    completed  = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id':        self.id,
            'task_id':   self.task_id,
            'title':     self.title,
            'completed': self.completed,
        }

    def __repr__(self):
        return f'<Subtask {self.title}>'
