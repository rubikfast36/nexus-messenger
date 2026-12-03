import os
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_socketio import SocketIO, join_room, emit
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import UniqueConstraint
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()
socketio = SocketIO(cors_allowed_origins=[])

# Building definitions are server-side: clients cannot choose their own costs/rewards.
BUILDINGS = {
    "city": {
        "name": "Город",
        "description": "Увеличивает население и рабочую силу.",
        "cost": {"money": 500, "food": 100, "steel": 0, "oil": 0},
        "days": 3,
        "production": {"money": 35, "food": 0, "steel": 0, "oil": 0},
    },
    "farm": {
        "name": "Ферма",
        "description": "Производит продовольствие.",
        "cost": {"money": 180, "food": 0, "steel": 10, "oil": 0},
        "days": 2,
        "production": {"money": 0, "food": 45, "steel": 0, "oil": 0},
    },
    "civilian_factory": {
        "name": "Гражданский завод",
        "description": "Даёт доход и ускоряет мирное строительство.",
        "cost": {"money": 350, "food": 0, "steel": 35, "oil": 0},
        "days": 4,
        "production": {"money": 55, "food": 0, "steel": 0, "oil": 0},
    },
    "steel_plant": {
        "name": "Металлургический завод",
        "description": "Производит сталь для новых построек.",
        "cost": {"money": 300, "food": 0, "steel": 20, "oil": 0},
        "days": 4,
        "production": {"money": 0, "food": 0, "steel": 30, "oil": 0},
    },
    "oil_refinery": {
        "name": "Нефтеперерабатывающий завод",
        "description": "Производит нефть для будущей армии и промышленности.",
        "cost": {"money": 400, "food": 0, "steel": 30, "oil": 0},
        "days": 5,
        "production": {"money": 0, "food": 0, "steel": 0, "oil": 24},
    },
    "military_factory": {
        "name": "Военный завод",
        "description": "Открывает производство военной техники на следующих этапах.",
        "cost": {"money": 450, "food": 0, "steel": 45, "oil": 10},
        "days": 5,
        "production": {"money": 0, "food": 0, "steel": 0, "oil": 0},
    },
}

def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this-secret-before-deploy")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
        "DATABASE_URL", "sqlite:///world_strategy_dev.db"
    ).replace("postgres://", "postgresql://", 1)
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    db.init_app(app)
    socketio.init_app(app)

    class User(db.Model):
        id = db.Column(db.Integer, primary_key=True)
        username = db.Column(db.String(32), unique=True, nullable=False)
        password_hash = db.Column(db.String(255), nullable=False)
        created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
        worlds = db.relationship("WorldPlayer", back_populates="user")

    class World(db.Model):
        id = db.Column(db.Integer, primary_key=True)
        name = db.Column(db.String(80), nullable=False)
        era = db.Column(db.String(40), nullable=False, default="modern")
        scenario = db.Column(db.String(80), nullable=False, default="world_default")
        seconds_per_game_day = db.Column(db.Integer, nullable=False, default=3600)
        max_players = db.Column(db.Integer, nullable=False, default=10)
        status = db.Column(db.String(20), nullable=False, default="waiting")
        created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
        owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
        players = db.relationship("WorldPlayer", back_populates="world", cascade="all, delete-orphan")
        provinces = db.relationship("Province", back_populates="world", cascade="all, delete-orphan")
        resources = db.relationship("CountryResources", back_populates="world", cascade="all, delete-orphan")

    class WorldPlayer(db.Model):
        id = db.Column(db.Integer, primary_key=True)
        world_id = db.Column(db.Integer, db.ForeignKey("world.id"), nullable=False)
        user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
        country_tag = db.Column(db.String(10))
        role = db.Column(db.String(20), nullable=False, default="player")
        joined_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
        world = db.relationship("World", back_populates="players")
        user = db.relationship("User", back_populates="worlds")
        __table_args__ = (UniqueConstraint("world_id", "user_id"),)

    class Province(db.Model):
        id = db.Column(db.Integer, primary_key=True)
        world_id = db.Column(db.Integer, db.ForeignKey("world.id"), nullable=False, index=True)
        name = db.Column(db.String(60), nullable=False)
        terrain = db.Column(db.String(30), nullable=False, default="plains")
        owner_user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
        population = db.Column(db.Integer, nullable=False, default=100000)
        world = db.relationship("World", back_populates="provinces")
        buildings = db.relationship("Building", back_populates="province", cascade="all, delete-orphan")
        constructions = db.relationship("Construction", back_populates="province", cascade="all, delete-orphan")

    class CountryResources(db.Model):
        id = db.Column(db.Integer, primary_key=True)
        world_id = db.Column(db.Integer, db.ForeignKey("world.id"), nullable=False, unique=True)
        user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
        money = db.Column(db.Integer, nullable=False, default=1800)
        food = db.Column(db.Integer, nullable=False, default=650)
        steel = db.Column(db.Integer, nullable=False, default=220)
        oil = db.Column(db.Integer, nullable=False, default=80)
        manpower = db.Column(db.Integer, nullable=False, default=50000)
        world = db.relationship("World", back_populates="resources")

    class Building(db.Model):
        id = db.Column(db.Integer, primary_key=True)
        province_id = db.Column(db.Integer, db.ForeignKey("province.id"), nullable=False, index=True)
        kind = db.Column(db.String(40), nullable=False)
        level = db.Column(db.Integer, nullable=False, default=1)
        province = db.relationship("Province", back_populates="buildings")

    class Construction(db.Model):
        id = db.Column(db.Integer, primary_key=True)
        province_id = db.Column(db.Integer, db.ForeignKey("province.id"), nullable=False, index=True)
        kind = db.Column(db.String(40), nullable=False)
        days_left = db.Column(db.Integer, nullable=False)
        province = db.relationship("Province", back_populates="constructions")

    @app.context_processor
    def inject_user():
        user = db.session.get(User, session.get("user_id")) if session.get("user_id") else None
        return {"current_user": user}

    def login_required(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not session.get("user_id"):
                flash("Сначала войдите в аккаунт.", "error")
                return redirect(url_for("login"))
            return fn(*args, **kwargs)
        return wrapper

    def get_membership(world_id):
        return WorldPlayer.query.filter_by(world_id=world_id, user_id=session["user_id"]).first()

    def initialize_world(world, user_id):
        # A small playable starter region. Real geographic province data will replace this seed.
        starters = [
            ("Столичная область", "plains", 180000),
            ("Северная область", "forest", 95000),
            ("Южная область", "plains", 125000),
            ("Восточная область", "hills", 80000),
        ]
        for name, terrain, population in starters:
            province = Province(world_id=world.id, name=name, terrain=terrain,
                                owner_user_id=user_id, population=population)
            db.session.add(province)
            db.session.flush()
            if name == "Столичная область":
                db.session.add(Building(province_id=province.id, kind="city", level=1))
                db.session.add(Building(province_id=province.id, kind="civilian_factory", level=1))
            elif name == "Северная область":
                db.session.add(Building(province_id=province.id, kind="farm", level=1))
            elif name == "Восточная область":
                db.session.add(Building(province_id=province.id, kind="steel_plant", level=1))
        db.session.add(CountryResources(world_id=world.id, user_id=user_id))

    def advance_economy(world_id, user_id):
        resources = CountryResources.query.filter_by(world_id=world_id, user_id=user_id).first()
        if not resources:
            return
        owned = Province.query.filter_by(world_id=world_id, owner_user_id=user_id).all()
        delta = {"money": 0, "food": 0, "steel": 0, "oil": 0}
        for province in owned:
            for building in province.buildings:
                spec = BUILDINGS.get(building.kind, {})
                for key, amount in spec.get("production", {}).items():
                    delta[key] += amount * building.level
        for key in delta:
            setattr(resources, key, max(0, getattr(resources, key) + delta[key]))
        for province in owned:
            for item in list(province.constructions):
                item.days_left -= 1
                if item.days_left <= 0:
                    db.session.add(Building(province_id=province.id, kind=item.kind, level=1))
                    db.session.delete(item)
        db.session.commit()

    @app.get("/")
    def index():
        worlds = World.query.order_by(World.created_at.desc()).limit(20).all()
        return render_template("index.html", worlds=worlds)

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if len(username) < 3 or len(username) > 32:
                flash("Имя пользователя должно содержать от 3 до 32 символов.", "error")
            elif len(password) < 8:
                flash("Пароль должен содержать минимум 8 символов.", "error")
            elif User.query.filter_by(username=username).first():
                flash("Это имя пользователя уже занято.", "error")
            else:
                user = User(username=username, password_hash=generate_password_hash(password))
                db.session.add(user)
                db.session.commit()
                session["user_id"] = user.id
                flash("Аккаунт создан.", "success")
                return redirect(url_for("index"))
        return render_template("auth.html", mode="register")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = User.query.filter_by(username=username).first()
            if user and check_password_hash(user.password_hash, password):
                session.clear()
                session["user_id"] = user.id
                return redirect(url_for("index"))
            flash("Неверное имя пользователя или пароль.", "error")
        return render_template("auth.html", mode="login")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.route("/worlds/create", methods=["GET", "POST"])
    @login_required
    def create_world():
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            era = request.form.get("era", "modern")
            scenario = request.form.get("scenario", "world_default")
            speed = request.form.get("speed", "3600")
            if not name or len(name) > 80:
                flash("Название мира должно содержать от 1 до 80 символов.", "error")
            elif era not in {"modern", "ww2", "cold_war", "alternate"}:
                flash("Выбрана неизвестная эпоха.", "error")
            elif speed not in {"900", "1800", "3600", "custom"}:
                flash("Некорректная скорость игрового времени.", "error")
            else:
                seconds = 3600 if speed == "custom" else int(speed)
                world = World(name=name, era=era, scenario=scenario,
                              seconds_per_game_day=seconds, owner_id=session["user_id"])
                db.session.add(world)
                db.session.flush()
                db.session.add(WorldPlayer(world_id=world.id, user_id=session["user_id"], role="owner"))
                initialize_world(world, session["user_id"])
                db.session.commit()
                flash("Мир создан. Твоя страна готова к развитию.", "success")
                return redirect(url_for("world_detail", world_id=world.id))
        return render_template("create_world.html")

    @app.get("/world/<int:world_id>")
    @login_required
    def world_detail(world_id):
        world = db.session.get(World, world_id)
        if not world:
            flash("Мир не найден.", "error")
            return redirect(url_for("index"))
        membership = get_membership(world_id)
        if not membership:
            if len(world.players) >= world.max_players:
                flash("В этом мире уже достигнут лимит игроков.", "error")
                return redirect(url_for("index"))
            membership = WorldPlayer(world_id=world_id, user_id=session["user_id"])
            db.session.add(membership)
            db.session.flush()
            # New players receive their own starter country and region.
            initialize_world(world, session["user_id"])
            db.session.commit()
        resources = CountryResources.query.filter_by(world_id=world_id, user_id=session["user_id"]).first()
        provinces = Province.query.filter_by(world_id=world_id, owner_user_id=session["user_id"]).all()
        return render_template("world.html", world=world, players=world.players,
                               provinces=provinces, resources=resources, buildings=BUILDINGS)

    @app.post("/world/<int:world_id>/build")
    @login_required
    def build(world_id):
        world = db.session.get(World, world_id)
        member = get_membership(world_id)
        if not world or not member:
            return ("Нет доступа к этому миру.", 403)
        province_id = request.form.get("province_id", type=int)
        kind = request.form.get("kind", "")
        province = Province.query.filter_by(id=province_id, world_id=world_id,
                                            owner_user_id=session["user_id"]).first()
        spec = BUILDINGS.get(kind)
        resources = CountryResources.query.filter_by(world_id=world_id, user_id=session["user_id"]).first()
        if not province or not spec or not resources:
            flash("Не удалось начать строительство.", "error")
            return redirect(url_for("world_detail", world_id=world_id))
        for key, amount in spec["cost"].items():
            if getattr(resources, key) < amount:
                flash(f"Недостаточно ресурсов для постройки «{spec['name']}».", "error")
                return redirect(url_for("world_detail", world_id=world_id))
        for key, amount in spec["cost"].items():
            setattr(resources, key, getattr(resources, key) - amount)
        db.session.add(Construction(province_id=province.id, kind=kind, days_left=spec["days"]))
        db.session.commit()
        flash(f"Строительство «{spec['name']}» началось в провинции «{province.name}».", "success")
        return redirect(url_for("world_detail", world_id=world_id))

    @app.post("/world/<int:world_id>/advance")
    @login_required
    def advance_day(world_id):
        world = db.session.get(World, world_id)
        if not world or not get_membership(world_id):
            return ("Нет доступа к этому миру.", 403)
        advance_economy(world_id, session["user_id"])
        flash("Игровой день обработан: производство начислено, стройки продвинулись на день.", "success")
        return redirect(url_for("world_detail", world_id=world_id))

    @app.get("/api/health")
    def health():
        return jsonify(status="ok", project="WORLD STRATEGY", version="0.2.0")

    @app.get("/api/world/<int:world_id>/state")
    @login_required
    def world_state(world_id):
        world = db.session.get(World, world_id)
        if not world:
            return jsonify(error="world_not_found"), 404
        member = get_membership(world_id)
        if not member:
            return jsonify(error="forbidden"), 403
        resources = CountryResources.query.filter_by(world_id=world_id, user_id=session["user_id"]).first()
        return jsonify({
            "id": world.id, "name": world.name, "era": world.era,
            "status": world.status, "players": len(world.players),
            "max_players": world.max_players,
            "seconds_per_game_day": world.seconds_per_game_day,
            "resources": {k: getattr(resources, k) for k in ("money", "food", "steel", "oil", "manpower")} if resources else {}
        })

    @socketio.on("world:join")
    def socket_world_join(data):
        if not session.get("user_id"):
            emit("error", {"message": "authentication_required"})
            return
        try:
            world_id = int(data.get("world_id"))
        except (TypeError, ValueError, AttributeError):
            emit("error", {"message": "invalid_world"})
            return
        member = WorldPlayer.query.filter_by(world_id=world_id, user_id=session["user_id"]).first()
        if not member:
            emit("error", {"message": "not_a_member"})
            return
        join_room(f"world_{world_id}")
        emit("world:presence", {"message": "Подключение к миру установлено."}, to=request.sid)

    with app.app_context():
        db.create_all()

    return app

app = create_app()

if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")), debug=False)
