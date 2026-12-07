import csv
import io
import json
import os
import uuid
from functools import wraps
from html import escape
from urllib.parse import urlparse

import numpy as np
from flask import (
    Flask,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import select
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from wtforms import FileField, PasswordField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Email, Length, URL

from research_pipeline import (
    DatasetError,
    clean_csv,
    filter_rows,
    session_recovery_metrics,
    summarize,
)


db = SQLAlchemy()
csrf = CSRFProtect()
login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.login_message_category = "info"


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)


class ResearchDataset(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    title = db.Column(db.String(120), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(36), unique=True, nullable=False)
    source_url = db.Column(db.String(500), nullable=False)
    license_info = db.Column(db.String(500), nullable=False)
    activity_method = db.Column(db.String(1000), nullable=False)
    cleaning_report = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, server_default=db.func.now())


class RegistrationForm(FlaskForm):
    name = StringField("Name", validators=[DataRequired(), Length(max=80)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    submit = SubmitField("Create account")


class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    password = PasswordField("Password", validators=[DataRequired(), Length(max=128)])
    submit = SubmitField("Log in")


class UploadForm(FlaskForm):
    title = StringField("Dataset label", validators=[DataRequired(), Length(max=120)])
    source_url = StringField(
        "Dataset URL or provider page",
        validators=[DataRequired(), URL(require_tld=True), Length(max=500)],
    )
    license_info = StringField(
        "License / access terms",
        validators=[DataRequired(), Length(max=500)],
    )
    activity_method = TextAreaField(
        "Activity/recovery marker method and source",
        validators=[DataRequired(), Length(max=1000)],
    )
    file = FileField("CSV data", validators=[DataRequired()])
    submit = SubmitField("Clean and analyze")


def create_app(test_config=None, instance_path=None):
    app = Flask(
        __name__,
        instance_relative_config=True,
        instance_path=instance_path,
    )
    os.makedirs(app.instance_path, exist_ok=True)
    database_path = os.path.join(app.instance_path, "app.db").replace("\\", "/")
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "unsafe-local-development-key"),
        SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", f"sqlite:///{database_path}"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=10 * 1024 * 1024,
        RESEARCH_DATA_DIR=os.path.join(app.instance_path, "research_data"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.config["RESEARCH_DATA_DIR"], exist_ok=True)
    app.jinja_env.filters["from_json"] = json.loads

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    with app.app_context():
        db.create_all()

    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'")
        return response

    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    def owned_dataset(view):
        @wraps(view)
        def wrapped(dataset_id, *args, **kwargs):
            dataset = db.session.scalar(
                select(ResearchDataset).where(
                    ResearchDataset.id == dataset_id,
                    ResearchDataset.user_id == current_user.id,
                )
            )
            if dataset is None:
                abort(404)
            return view(dataset, *args, **kwargs)

        return wrapped

    def dataset_rows(dataset):
        path = os.path.join(app.config["RESEARCH_DATA_DIR"], dataset.stored_filename)
        if not os.path.isfile(path):
            abort(404)
        try:
            return clean_csv(path)[0]
        except DatasetError:
            app.logger.exception("A previously accepted dataset could not be reprocessed.")
            abort(500)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        form = RegistrationForm()
        if form.validate_on_submit():
            email = form.email.data.strip().lower()
            existing_user = db.session.scalar(select(User).where(User.email == email))
            if existing_user:
                form.email.errors.append("An account with this email already exists.")
            else:
                user = User(
                    name=form.name.data.strip(),
                    email=email,
                    password_hash=generate_password_hash(form.password.data),
                )
                db.session.add(user)
                db.session.commit()
                login_user(user)
                flash("Your account is ready.", "success")
                return redirect(url_for("dashboard"))
        return render_template("register.html", form=form)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        form = LoginForm()
        if form.validate_on_submit():
            email = form.email.data.strip().lower()
            user = db.session.scalar(select(User).where(User.email == email))
            if user and check_password_hash(user.password_hash, form.password.data):
                login_user(user)
                flash("Welcome back.", "success")
                return redirect(url_for("dashboard"))
            flash("Email or password is incorrect.", "error")
        return render_template("login.html", form=form)

    @app.post("/logout")
    @login_required
    def logout():
        logout_user()
        flash("You have been logged out.", "info")
        return redirect(url_for("index"))

    @app.get("/dashboard")
    @login_required
    def dashboard():
        datasets = db.session.scalars(
            select(ResearchDataset)
            .where(ResearchDataset.user_id == current_user.id)
            .order_by(ResearchDataset.created_at.desc())
        ).all()
        return render_template("dashboard.html", datasets=datasets, form=UploadForm())

    @app.post("/datasets")
    @login_required
    def upload_dataset():
        form = UploadForm()
        if not form.validate_on_submit():
            for errors in form.errors.values():
                for error in errors:
                    flash(error, "error")
            return redirect(url_for("dashboard"))
        uploaded = form.file.data
        filename = secure_filename(uploaded.filename or "")
        if not filename or not filename.casefold().endswith(".csv"):
            flash("Choose a CSV file.", "error")
            return redirect(url_for("dashboard"))
        parsed_source = urlparse(form.source_url.data.strip())
        if parsed_source.scheme not in {"http", "https"} or not parsed_source.netloc:
            flash("Use an http or https source page.", "error")
            return redirect(url_for("dashboard"))

        stored_filename = f"{uuid.uuid4()}.csv"
        path = os.path.join(app.config["RESEARCH_DATA_DIR"], stored_filename)
        uploaded.save(path)
        try:
            _, cleaning_report = clean_csv(path)
            dataset = ResearchDataset(
                user_id=current_user.id,
                title=form.title.data.strip(),
                original_filename=filename[:255],
                stored_filename=stored_filename,
                source_url=form.source_url.data.strip(),
                license_info=form.license_info.data.strip(),
                activity_method=form.activity_method.data.strip(),
                cleaning_report=json.dumps(cleaning_report),
            )
            db.session.add(dataset)
            db.session.commit()
        except DatasetError as error:
            db.session.rollback()
            os.remove(path)
            flash(str(error), "error")
            return redirect(url_for("dashboard"))
        except Exception:
            db.session.rollback()
            os.remove(path)
            raise

        flash(
            f"Loaded {cleaning_report['retained_rows']:,} cleaned observations. "
            "Source and license details are user-reported and still need instructor verification.",
            "success",
        )
        return redirect(url_for("dataset_detail", dataset_id=dataset.id))

    def selected_rows(dataset):
        rows = dataset_rows(dataset)
        participant_id = request.args.get("participant", "")
        valid_participants = {row["participant_id"] for row in rows}
        if participant_id and participant_id not in valid_participants:
            abort(400, description="Unknown participant filter.")
        return filter_rows(rows, participant_id), participant_id

    @app.get("/datasets/<int:dataset_id>")
    @login_required
    @owned_dataset
    def dataset_detail(dataset, **kwargs):
        rows, participant_id = selected_rows(dataset)
        report = json.loads(dataset.cleaning_report)
        summary = summarize(rows) if rows else None
        recovery_data = {
            "traces": [
                {
                    "participant_id": row["participant_id"],
                    "session_id": row["session_id"],
                    "seconds": row["recovery_elapsed_seconds"],
                    "heart_rate_bpm": row["heart_rate_bpm"],
                }
                for row in rows
                if row["activity_phase"] == "recovery"
                and row.get("recovery_elapsed_seconds", 61) <= 60
            ],
            "sessions": (
                session_recovery_metrics(rows)
                if rows
                else []
            ),
        }
        return render_template(
            "dataset.html",
            dataset=dataset,
            report=report,
            rows=rows,
            summary=summary,
            recovery_data=recovery_data,
            participants=sorted(
                {row["participant_id"] for row in dataset_rows(dataset)}
            ),
            selected_participant=participant_id,
        )

    @app.get("/datasets/<int:dataset_id>/plots/<chart_name>.svg")
    @login_required
    @owned_dataset
    def dataset_plot(dataset, chart_name, **kwargs):
        if chart_name not in {"recovery", "hrr60", "phase"}:
            abort(404)
        rows, _ = selected_rows(dataset)
        if not rows:
            abort(404)
        svg = render_plot(rows, chart_name)
        return Response(svg, mimetype="image/svg+xml", headers={"Cache-Control": "private, no-store"})

    @app.get("/datasets/<int:dataset_id>/cleaned.csv")
    @login_required
    @owned_dataset
    def download_cleaned(dataset, **kwargs):
        rows, _ = selected_rows(dataset)
        if not rows:
            abort(404)
        columns = [
            "participant_id",
            "session_id",
            "time_seconds",
            "heart_rate_bpm",
            "activity_phase",
            "recovery_elapsed_seconds",
        ]
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    **row,
                }
            )
        return send_file(
            io.BytesIO(output.getvalue().encode("utf-8")),
            mimetype="text/csv",
            as_attachment=True,
            download_name="bio-01-cleaned-data.csv",
        )

    @app.errorhandler(413)
    def request_entity_too_large(_error):
        return (
            render_template(
                "error.html",
                heading="Upload too large",
                message="The upload exceeds the 10 MB limit. Choose a smaller CSV and try again.",
            ),
            413,
        )

    return app


def render_plot(rows, chart_name):
    """Render a compact SVG from the selected real heart-rate observations."""
    width, height = 760, 340
    left, right, top, bottom = 64, 24, 42, 48
    plot_width, plot_height = width - left - right, height - top - bottom
    title = ""
    x_label = ""
    y_label = "Heart rate (bpm)"
    series = []
    bars = []
    if chart_name == "recovery":
        sessions = {}
        for row in rows:
            if row["activity_phase"] != "recovery":
                continue
            seconds = row.get("recovery_elapsed_seconds", 61)
            if seconds <= 60:
                key = (row["participant_id"], row["session_id"])
                sessions.setdefault(key, []).append(
                    (seconds, row["heart_rate_bpm"])
                )
        series = [
            sorted(points)
            for points in sessions.values()
        ]
        x_min, x_max = 0.0, 60.0
        y_min, y_max = 30.0, 220.0
        title, x_label = "Measured heart rate during first 60 seconds of recovery", "Seconds since recorded recovery began"
        x_first, x_last = "0 s", "60 s"
        if len(series) > 20:
            series = series[:20]
    elif chart_name == "hrr60":
        metrics = session_recovery_metrics(rows)
        values = np.asarray(
            [item["hrr60_bpm"] for item in metrics if item["hrr60_bpm"] is not None],
            dtype=float,
        )
        title, x_label, y_label = "Observed heart-rate decrease by 60 seconds", "Recovery-start HR minus HR near 60 s (bpm)", "Sessions"
        if values.size:
            bins = min(20, max(1, int(np.ceil(np.sqrt(values.size)))))
            counts, edges = np.histogram(values, bins=bins)
            bars = [
                (float(edges[index]), float(edges[index + 1]), float(count))
                for index, count in enumerate(counts)
            ]
            x_min, x_max = float(edges[0]), float(edges[-1])
            if x_min == x_max:
                x_min, x_max = x_min - 0.5, x_max + 0.5
            y_min, y_max = 0.0, float(max(counts))
        else:
            x_min, x_max, y_min, y_max = -1.0, 1.0, 0.0, 1.0
        x_first, x_last = f"{x_min:.3g}", f"{x_max:.3g}"
    else:
        phase_names = ("exercise", "recovery")
        for phase in phase_names:
            phase_rows = [
                row
                for row in rows
                if row["activity_phase"] == phase
                and (
                    phase != "recovery"
                    or row.get("recovery_elapsed_seconds", 61) <= 60
                )
            ]
            if phase_rows:
                bars.append((phase, float(np.mean(
                    [row["heart_rate_bpm"] for row in phase_rows]
                ))))
        title, x_label, y_label = "Mean measured heart rate by activity phase", "Recorded phase", "Mean heart rate (bpm)"
        x_min, x_max = 0.0, float(max(1, len(bars)))
        y_min, y_max = 0.0, max([value for _, value in bars] + [1.0])
        x_first, x_last = "", ""
    if y_max <= y_min:
        y_max = y_min + 1.0
    y_max += (y_max - y_min) * 0.08

    def x_coord(value):
        return left + ((float(value) - x_min) / max(x_max - x_min, 1e-12)) * plot_width

    def y_coord(value):
        return top + (1 - (float(value) - y_min) / (y_max - y_min)) * plot_height

    elements = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{left}" y="25" font-family="sans-serif" font-size="16" font-weight="700" fill="#17233c">{escape(title)}</text>',
    ]
    for index in range(5):
        value = y_min + (y_max - y_min) * index / 4
        y = y_coord(value)
        elements.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#e6eaf2" stroke-width="1"/>'
        )
        elements.append(
            f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end" font-family="sans-serif" font-size="11" fill="#536078">{value:.3g}</text>'
        )
    elements.extend(
        [
            f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#8994a8" stroke-width="1"/>',
            f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#8994a8" stroke-width="1"/>',
            f'<text x="{width/2}" y="{height-7}" text-anchor="middle" font-family="sans-serif" font-size="11" fill="#536078">{escape(x_label)}</text>',
            f'<text transform="translate(16 {height/2}) rotate(-90)" text-anchor="middle" font-family="sans-serif" font-size="11" fill="#536078">{escape(y_label)}</text>',
            f'<text x="{left}" y="{height-bottom+20}" font-family="sans-serif" font-size="11" fill="#536078">{escape(x_first)}</text>',
            f'<text x="{width-right}" y="{height-bottom+20}" text-anchor="end" font-family="sans-serif" font-size="11" fill="#536078">{escape(x_last)}</text>',
        ]
    )
    if chart_name == "recovery":
        colors = ("#5879d5", "#c7834d", "#418878", "#9d5da5")
        for index, points in enumerate(series):
            coordinates = " ".join(
                f"{x_coord(seconds):.1f},{y_coord(value):.1f}"
                for seconds, value in points
            )
            elements.append(
                f'<polyline points="{coordinates}" fill="none" stroke="{colors[index % len(colors)]}" stroke-width="2"/>'
            )
    elif chart_name == "hrr60":
        for low, high, count in bars:
            x = x_coord((low + high) / 2)
            bar_width = max(2, abs(x_coord(high) - x_coord(low)) - 2)
            y = y_coord(count)
            elements.append(
                f'<rect x="{x - bar_width / 2:.1f}" y="{y:.1f}" width="{bar_width:.1f}" height="{height-bottom-y:.1f}" fill="#5879d5"/>'
            )
    else:
        bar_width = min(170, plot_width / max(1, len(bars)) * 0.55)
        for index, (phase, value) in enumerate(bars):
            center = x_coord(index + 0.5)
            y = y_coord(value)
            elements.append(
                f'<rect x="{center - bar_width / 2:.1f}" y="{y:.1f}" width="{bar_width:.1f}" height="{height-bottom-y:.1f}" fill="#5879d5"/>'
            )
            elements.append(
                f'<text x="{center:.1f}" y="{height-bottom+20}" text-anchor="middle" font-family="sans-serif" font-size="11" fill="#536078">{escape(phase)}</text>'
            )
    elements.append("</svg>")
    return "".join(elements)


app = create_app()


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
