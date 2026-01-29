from flask import Flask, render_template, request, redirect, url_for, session, flash
import os
from werkzeug.utils import secure_filename
from extensions import db
from config import Config
from models import User, Post, Alert, RescuedPerson, Donation
from sqlalchemy import func, case, or_
from flask_migrate import Migrate
from models import Chat, Message
from sqlalchemy import and_
from groq import Groq
from config import GROQ_API_KEY
from config import ALLOWED_IMAGE
from datetime import timezone, timedelta
IST = timezone(timedelta(hours=5, minutes=30))
groq_client = Groq(api_key=GROQ_API_KEY)
app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)
migrate = Migrate(app, db)
# -------------------------------------------------
# message / chat initiation
# -------------------------------------------------
@app.route('/message/<int:user_id>')
def start_chat(user_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    me = session['user_id']

    if me == user_id:
        flash("You cannot chat with yourself.", "warning")
        return redirect(url_for('profile'))

    chat = Chat.query.filter(
        or_(
            and_(Chat.user1_id == me, Chat.user2_id == user_id),
            and_(Chat.user1_id == user_id, Chat.user2_id == me)
        )
    ).first()

    if not chat:
        chat = Chat(user1_id=me, user2_id=user_id)
        db.session.add(chat)
        db.session.commit()

    return redirect(url_for('chat_detail', chat_id=chat.id))
# -------------------------------------------------
# user profile by id
# -------------------------------------------------
@app.route("/user/<int:user_id>")
def user_profile(user_id):
    user = User.query.get_or_404(user_id)

    posts = (
        Post.query
        .filter_by(user_id=user.id)
        .order_by(Post.timestamp.desc())
        .all()
    )

    return render_template("profile.html", user=user, posts=posts)

# -------------------------------------------------
# notifications
# -------------------------------------------------
@app.route("/notifications")
def notifications():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    me = session['user_id']

    unread = (
        Message.query
        .join(Chat, Chat.id == Message.chat_id)
        .filter(Message.sender_id != me)
        .order_by(Message.timestamp.desc())
        .all()
    )

    return render_template("notifications.html", unread=unread)

# -------------------------------------------------
# HELPER — IMAGE SECURITY
# -------------------------------------------------
ALLOWED_IMAGE = {"png", "jpg", "jpeg", "gif", "webp"}

def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE
    )
# -------------------------------------------------
# HOME / FEED
# -------------------------------------------------
@app.route('/')
def feed():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = db.session.get(User, session['user_id'])
    if not user:
        session.clear()
        return redirect(url_for('login'))

    posts = Post.query.order_by(
        Post.is_sos.desc(),
        Post.timestamp.desc()
    ).all()

    alerts = Alert.query.order_by(
        case(
            (Alert.intensity == 'RED', 1),
            (Alert.intensity == 'ORANGE', 2),
            (Alert.intensity == 'YELLOW', 3),
            else_=4
        ),
        Alert.timestamp.desc()
    ).all()

    user_zone = alerts[0].intensity if alerts else None

    return render_template(
        'feed.html',
        posts=posts,
        alerts=alerts,
        user_zone=user_zone
    )


# -------------------------------------------------
# CREATE STANDARD POST
# -------------------------------------------------
@app.route('/post', methods=['POST'])
def post_update():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = db.session.get(User, session['user_id'])
    if not user:
        session.clear()
        return redirect(url_for('login'))

    content = request.form.get('content')
    if content:
        post = Post(
            content=content,
            title="",
            user_id=user.id,
            lat=user.home_lat,
            long=user.home_long
        )
        db.session.add(post)
        db.session.commit()

    return redirect(url_for('feed'))


@app.route('/post/<int:post_id>')
def view_post(post_id):
    post = Post.query.get_or_404(post_id)
    return render_template('post_detail.html', post=post)


# -------------------------------------------------
# CREATE POST PAGE
# -------------------------------------------------
@app.route('/create-post', methods=['GET', 'POST'])
def create_post():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = db.session.get(User, session['user_id'])

    if request.method == 'POST':
        title = request.form.get('title')
        content = request.form.get('content')
        post_type = request.form.get('post_type')

        image_file = request.files.get('image')
        image_filename = None

        if image_file and image_file.filename != "" and allowed_file(image_file.filename):
            filename = secure_filename(image_file.filename)
            image_file.save(os.path.join('static/uploads', filename))
            image_filename = filename

        post = Post(
            title=title,
            content=content,
            image=image_filename,
            user_id=user.id,
            lat=user.home_lat,
            long=user.home_long,
            is_sos=True if post_type == "sos" else False
        )

        db.session.add(post)
        db.session.commit()
        return redirect(url_for('feed'))

    return render_template('create_post.html')
# -------------------------------------------------
# SOS
# -------------------------------------------------
@app.route('/sos', methods=['POST'])
def sos():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = db.session.get(User, session['user_id'])
    if not user:
        session.clear()
        return redirect(url_for('login'))

    sos_post = Post(
        title="SOS",
        content="🆘 SOS EMERGENCY: NEED IMMEDIATE HELP",
        user_id=user.id,
        lat=user.home_lat,
        long=user.home_long,
        is_sos=True
    )
    db.session.add(sos_post)
    db.session.commit()

    flash("SOS sent successfully!", "danger")
    return redirect(url_for('feed'))
# -------------------------------------------------
# GLOBAL SEARCH (Posts + Users + Alerts + Rescued Persons)
# -------------------------------------------------
@app.route('/search')
def search():
    q = request.args.get('q', '').strip()

    people = []
    posts = []
    alerts = []
    users = []

    if q:
        # Rescued persons
        people = RescuedPerson.query.filter(
            or_(
                RescuedPerson.name.ilike(f"%{q}%"),
                RescuedPerson.current_location.ilike(f"%{q}%")
            )
        ).all()

        # Posts + author
        posts = (
            Post.query.join(User)
            .filter(
                or_(
                    Post.title.ilike(f"%{q}%"),
                    Post.content.ilike(f"%{q}%"),
                    User.username.ilike(f"%{q}%")
                )
            )
            .order_by(Post.timestamp.desc())
            .all()
        )

        # Alerts
        alerts = Alert.query.filter(
            or_(
                Alert.disaster_type.ilike(f"%{q}%"),
                Alert.message.ilike(f"%{q}%"),
                Alert.intensity.ilike(f"%{q}%")
            )
        ).order_by(Alert.timestamp.desc()).all()

        # Users
        users = User.query.filter(
            User.username.ilike(f"%{q}%")
        ).all()

    return render_template(
        'search.html',
        query=q,
        people=people,
        posts=posts,
        alerts=alerts,
        users=users
    )
# -------------------------------------------------
# PROFILE
# -------------------------------------------------
@app.route('/profile')
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])

    posts = (
        Post.query
        .filter_by(user_id=user.id)
        .order_by(Post.timestamp.desc())
        .all()
    )

    return render_template('profile.html', user=user, posts=posts)
@app.route('/profile/menu')
def profile_menu():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    return render_template('profile_menu.html')
# -------------------------------------------------
# EDIT PROFILE
# -------------------------------------------------
@app.route('/profile/edit', methods=['GET', 'POST'])
def edit_profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])

    if request.method == 'POST':
        user.bio = request.form.get('bio')
        user.gender = request.form.get('gender')
        user.blood_group = request.form.get('blood_group')
        user.dob = request.form.get('dob')

        height = request.form.get('height_cm')
        user.height_cm = float(height) if height else None

        image_file = request.files.get('profile_image')

        if image_file and image_file.filename != "" and allowed_file(image_file.filename):
            filename = secure_filename(f"user_{user.id}.jpg")
            save_path = os.path.join("static/profile_photos", filename)
            image_file.save(save_path)

        db.session.commit()
        return redirect(url_for('profile'))

    filename = f"user_{user.id}.jpg"
    photo_path = os.path.join("static/profile_photos", filename)
    has_photo = os.path.exists(photo_path)

    return render_template("edit_profile.html", user=user, has_photo=has_photo)
# -------------------------------------------------
# GOVERNMENT WARNING
# -------------------------------------------------
@app.route('/issue_warning', methods=['GET', 'POST'])
def issue_warning():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = db.session.get(User, session['user_id'])
    if not user or user.role != 'Government':
        return redirect(url_for('feed'))

    if request.method == 'POST':
        alert = Alert(
            issuer_id=user.id,
            disaster_type=request.form['type'],
            intensity=request.form['intensity'],
            message=request.form['message'],
            escape_route=request.form['escape'],
            pre_disaster_population=1500,
            active_signals=900
        )
        db.session.add(alert)
        db.session.commit()
        flash("Official alert issued!", "warning")
        return redirect(url_for('feed'))

    return render_template('issue_warning.html')
# -------------------------------------------------
# RESCUE MAP
# -------------------------------------------------
@app.route('/rescue_map/<int:alert_id>')
def rescue_map(alert_id):
    alert = db.session.get(Alert, alert_id)
    total_funds = db.session.query(
        func.sum(Donation.amount)
    ).filter_by(rescue_team_id=alert_id).scalar() or 0

    return render_template(
        'rescue_map.html',
        alert=alert,
        total_funds=total_funds
    )
# -------------------------------------------------
# RESCUE PERSON SEARCH PAGE
# -------------------------------------------------
@app.route('/rescue_search')
def rescue_search():
    name = request.args.get('name')
    results = []

    if name:
        results = RescuedPerson.query.filter(
            RescuedPerson.name.contains(name)
        ).all()

    return render_template('rescue_search.html', results=results)
# -------------------------------------------------
# ACTIVE ALERT MAP
# -------------------------------------------------
@app.route('/red_zones')
def red_zones():
    alerts = Alert.query.all()
    return render_template('red_zones.html', alerts=alerts)
# -------------------------------------------------
# DONATE
# -------------------------------------------------
@app.route('/donate', methods=['POST'])
def donate():
    donation = Donation(
        amount=float(request.form['amount']),
        rescue_team_id=int(request.form['alert_id'])
    )
    db.session.add(donation)
    db.session.commit()
    flash("Donation successful!", "success")
    return redirect(request.referrer)
# -------------------------------------------------
# STATIC PAGES
# -------------------------------------------------
@app.route('/skill_learning')
def skill_learning():
    return render_template('skill_learning.html')

@app.route('/volunteer_profile')
def volunteer_profile():
    return render_template('volunteer_profile.html')

@app.route('/search_opportunities')
def search_opportunities():
    return render_template('search_opportunities.html')
# -------------------------------------------------
# CHATS
# -------------------------------------------------
@app.route('/chats')
def chats():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    me = session['user_id']

    chats = Chat.query.filter(
        or_(Chat.user1_id == me, Chat.user2_id == me)
    ).order_by(Chat.created_at.desc()).all()

    chat_data = []

    for c in chats:

        # identify other person
        other_id = c.user1_id if c.user2_id == me else c.user2_id
        other = User.query.get(other_id)

        # ---- LAST MESSAGE ----
        last = (
            Message.query
            .filter_by(chat_id=c.id)
            .order_by(Message.timestamp.desc())
            .first()
        )

        # ---- UNREAD COUNT ----
        unread_count = (
            Message.query
            .filter_by(chat_id=c.id)
            .filter(Message.sender_id != me)
            .filter(Message.is_read == False)
            .count()
        )

        # ---- MESSAGE PREVIEW ----
        if last:
            preview = last.text.strip()
            if len(preview) > 40:
                preview = preview[:40] + "..."
        else:
            preview = "No messages yet"

        # ---- TIME (IST) ----
        if last:
            t = (
                last.timestamp.replace(tzinfo=timezone.utc)
                .astimezone(IST)
                .strftime("%I:%M %p")
            )
        else:
            t = ""

        chat_data.append({
            "id": c.id,
            "name": other.username,
            "last_message": preview,
            "time": t,
            "unread": unread_count
        })

    return render_template("chats.html", chats=chat_data)
# -------------------------------------------------
# AUTH
# -------------------------------------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(email=request.form['email']).first()
        if user and user.password_hash == request.form['password']:
            session['user_id'] = user.id
            return redirect(url_for('feed'))

    return render_template('login.html')
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        user = User(
            username=request.form['username'],
            email=request.form['email'],
            password_hash=request.form['password'],
            home_lat=float(request.form.get('lat', 10)),
            home_long=float(request.form.get('long', 76))
        )
        db.session.add(user)
        db.session.commit()
        return redirect(url_for('login'))

    return render_template('register.html')
# -------------------------------------------------
# CHAT CONVERSATION
# -------------------------------------------------
@app.route('/chat/<int:chat_id>', methods=['GET','POST'])
def chat_detail(chat_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    me = session['user_id']
    chat = Chat.query.get_or_404(chat_id)

    if me not in [chat.user1_id, chat.user2_id]:
        flash("You are not part of this chat.", "danger")
        return redirect(url_for('chats'))

    other_id = chat.user1_id if chat.user2_id == me else chat.user2_id
    other = User.query.get(other_id)

    if request.method == 'POST':
        text = request.form.get('text')

        if text and text.strip():

            user_msg = Message(
                chat_id=chat.id,
                sender_id=me,
                text=text.strip()
            )
            db.session.add(user_msg)
            db.session.commit()

            bot = User.query.filter_by(email='chatbot@system').first()

            if other.id == bot.id:
                try:
                    history = []
                    msgs = Message.query.filter_by(chat_id=chat.id)\
                        .order_by(Message.timestamp.asc()).all()

                    for m in msgs[-10:]:
                        role = "assistant" if m.sender_id == bot.id else "user"
                        history.append({"role": role, "content": m.text})

                    history.append({"role": "user", "content": text.strip()})

                    completion = groq_client.chat.completions.create(
                        model="llama-3.2-11b-vision-preview",
                        messages=[{
                            "role": "system",
                            "content": (
                                "You are a Disaster Assistance AI..."
                            )
                        }] + history,
                        temperature=0.4,
                        max_tokens=250
                    )

                    smart_reply = completion.choices[0].message.content

                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    print("🤖 Groq chatbot error:", e)

                    smart_reply = (
                        "I’m here to help — but I’m having trouble right now."
                    )


                bot_msg = Message(
                    chat_id=chat.id,
                    sender_id=bot.id,
                    text=smart_reply
                )
                db.session.add(bot_msg)
                db.session.commit()

        return redirect(url_for('chat_detail', chat_id=chat.id))
    # ---------- ALWAYS mark unread messages as read ----------
    Message.query.filter_by(
        chat_id=chat.id,
        sender_id=other.id,
        is_read=False
    ).update({Message.is_read: True})

    db.session.commit()
    # ---------- LOAD MESSAGES ----------
    messages = Message.query.filter_by(chat_id=chat.id)\
        .order_by(Message.timestamp.asc())\
        .all()
    # ---------- CONVERT UTC → IST ----------
    for m in messages:
        m.local_time = (
            m.timestamp.replace(tzinfo=timezone.utc)
            .astimezone(IST)
        )

    return render_template(
        "conversation.html",
        chat=chat,
        other=other,
        messages=messages,
        me=me
    )
@app.route("/upload_image/<int:chat_id>", methods=["POST"])
def upload_image(chat_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    me = session['user_id']
    chat = Chat.query.get_or_404(chat_id)
    file = request.files.get("image")
    if not file or file.filename == "":
        flash("No file selected", "warning")
        return redirect(url_for('chat_detail', chat_id=chat.id))
    # FIXED — only 1 argument
    if not allowed_file(file.filename):
        flash("Invalid image format", "danger")
        return redirect(url_for('chat_detail', chat_id=chat.id))
    filename = secure_filename(file.filename)
    save_path = os.path.join("static/uploads/images", filename)
    file.save(save_path)
    msg = Message(
        chat_id=chat.id,
        sender_id=me,
        msg_type="image",
        media_path=save_path
    )
    db.session.add(msg)
    db.session.commit()
    return redirect(url_for('chat_detail', chat_id=chat.id))
@app.route("/upload_audio/<int:chat_id>", methods=["POST"])
def upload_audio(chat_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    from werkzeug.utils import secure_filename
    import time

    me = session['user_id']
    file = request.files.get("audio")

    filename = secure_filename("audio_"+str(time.time())+".webm")
    path = os.path.join("static/uploads/audio", filename)
    file.save(path)

    msg = Message(
        chat_id=chat_id,
        sender_id=me,
        msg_type="audio",
        media_path=path
    )

    db.session.add(msg)
    db.session.commit()

    return redirect(url_for('chat_detail', chat_id=chat_id))

# -------------------------------------------------
# Privacy 
# -------------------------------------------------
@app.route('/privacy')
def privacy():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])
    return render_template('privacy.html', user=user)
# -------------------------------------------------
# Family Members
# -------------------------------------------------
@app.route('/family')
def family():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])
    return render_template('family.html', user=user)
# -------------------------------------------------
# Medical info
# -------------------------------------------------
@app.route('/medical')
def medical():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])
    return render_template('medical.html', user=user)
# -------------------------------------------------
# Logout
# -------------------------------------------------
@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for('login'))
# -------------------------------------------------
#chatbot
# -------------------------------------------------
@app.route("/chatbot")
def chatbot():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    me = session['user_id']

    bot = User.query.filter_by(email='chatbot@system').first()

    chat = Chat.query.filter(
        or_(
            and_(Chat.user1_id == me, Chat.user2_id == bot.id),
            and_(Chat.user1_id == bot.id, Chat.user2_id == me)
        )
    ).first()

    if not chat:
        chat = Chat(user1_id=me, user2_id=bot.id)
        db.session.add(chat)
        db.session.commit()

    return redirect(url_for('chat_detail', chat_id=chat.id))

# -------------------------------------------------
# INIT
# -------------------------------------------------
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        created = False
        if not User.query.filter_by(email='admin@gov.in').first():
            gov = User(
                username='GovAdmin',
                email='admin@gov.in',
                password_hash='govpass',
                role='Government',
                is_verified=True
            )
            db.session.add(gov)
            created = True
        if not User.query.filter_by(email='chatbot@system').first():
            bot = User(
                username='Chatbot',
                email='chatbot@system',
                password_hash='bot',
                role='System'
            )
            db.session.add(bot)
            created = True
        if created:
            db.session.commit()
    app.run(host='0.0.0.0', port=5000, debug=True)