from extensions import db
from flask_login import UserMixin
from datetime import datetime

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True)
    email = db.Column(db.String(120), unique=True)
    password_hash = db.Column(db.String(128))
    role = db.Column(db.String(20), default='Individual')  # Individual / Government
    is_verified = db.Column(db.Boolean, default=False)
    home_lat = db.Column(db.Float, default=10.0)
    home_long = db.Column(db.Float, default=76.0)
    bio = db.Column(db.Text, nullable=True)
    gender = db.Column(db.String(20), nullable=True)
    blood_group = db.Column(db.String(10), nullable=True)
    dob = db.Column(db.String(20), nullable=True)
    height_cm = db.Column(db.Float, nullable=True)



class Post(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    image = db.Column(db.String(255), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    lat = db.Column(db.Float)
    long = db.Column(db.Float)
    is_sos = db.Column(db.Boolean, default=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='posts')

class Alert(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    issuer_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    disaster_type = db.Column(db.String(50))
    intensity = db.Column(db.String(20))  # RED / ORANGE / YELLOW
    message = db.Column(db.Text)
    escape_route = db.Column(db.Text)

    # Rescue intelligence (SIMULATED but valid)
    pre_disaster_population = db.Column(db.Integer)
    active_signals = db.Column(db.Integer)

    timestamp = db.Column(db.DateTime, default=datetime.utcnow)


class RescuedPerson(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    health_condition = db.Column(db.String(50))
    current_location = db.Column(db.String(100))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class Chat(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    user1_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    user2_id = db.Column(db.Integer, db.ForeignKey('user.id'))

    # optional timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    chat_id = db.Column(db.Integer, db.ForeignKey('chat.id'))
    sender_id = db.Column(db.Integer, db.ForeignKey('user.id'))

    # for text messages (can be empty when media)
    text = db.Column(db.Text, nullable=True)

    # NEW — type of message
    msg_type = db.Column(db.String(20), default="text")
    # NEW — where the media is stored
    media_path = db.Column(db.String(255), nullable=True)

    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    is_read = db.Column(db.Boolean, default=False)


class Donation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    amount = db.Column(db.Float)
    rescue_team_id = db.Column(db.Integer)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
