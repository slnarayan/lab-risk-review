"""Lab risk web app: upload lab report PDFs, get ranked risks and observations."""
import os
from datetime import date

import base64

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, url_for

from .parser import NoResultsError, extract_text, parse_text
from .rules import evaluate, spoken_summary
from .store import Store
from .tamil_speech import SarvamError, english_to_tamil_speech

MAX_UPLOAD_MB = 15


def _age_on(dob_iso, on_iso):
    dob, on = date.fromisoformat(dob_iso), date.fromisoformat(on_iso)
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def _parse_profile(form):
    def number(name):
        raw = form.get(name, "").strip()
        return float(raw) if raw else None

    sex = form.get("sex")
    smoker = form.get("smoker")
    return {
        "sex": sex if sex in ("male", "female") else None,
        "smoker": {"yes": True, "no": False}.get(smoker),
        "hba1c": number("hba1c"),
        "waist_cm": number("waist_cm"),
        "sbp": number("sbp"),
        "dbp": number("dbp"),
    }


def _merge(reports):
    """Keep one result per analyte, preferring the most recent collection date."""
    merged = {}
    for report in reports:
        for entry in report["analytes"]:
            ident = entry["key"] or f"other:{entry['name']}"
            current = merged.get(ident)
            if current is None or (entry["collected"] or "") > (current["collected"] or ""):
                merged[ident] = entry
    return merged


def create_app(data_dir=None):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024
    app.config["SECRET_KEY"] = os.environ.get("LAB_APP_SECRET", "dev-only-change-me")
    store = Store(data_dir or os.path.join(app.instance_path, "analyses"))

    @app.template_filter("g")
    def general_format(value):
        """Show 205.0 as 205 and 0.87 as 0.87 (Python's :g format)."""
        return f"{value:g}" if isinstance(value, (int, float)) else value

    @app.get("/")
    def index():
        return render_template("index.html", analyses=store.list(), max_mb=MAX_UPLOAD_MB)

    @app.post("/analyze")
    def analyze():
        files = [f for f in request.files.getlist("reports") if f.filename]
        if not files:
            flash("Choose at least one PDF lab report.")
            return redirect(url_for("index"))
        try:
            profile = _parse_profile(request.form)
        except ValueError:
            flash("Check the numbers in the optional measurements (use digits and a decimal point).")
            return redirect(url_for("index"))

        reports, file_info = [], []
        for f in files:
            data = f.read()
            if not f.filename.lower().endswith(".pdf") or not data.startswith(b"%PDF"):
                flash(f"{f.filename} is not a PDF and was skipped.")
                continue
            try:
                parsed = parse_text(extract_text(data))
            except NoResultsError:
                flash(f"No lab results were recognized in {f.filename}.")
                continue
            except Exception:
                flash(f"{f.filename} could not be read as a PDF.")
                continue
            reports.append(parsed)
            file_info.append({"name": f.filename, "collected": parsed["collected"],
                              "results": len(parsed["analytes"])})

        if not reports:
            return redirect(url_for("index"))

        merged = _merge(reports)
        dobs = [r["dob"] for r in reports if r["dob"]]
        collected = [r["collected"] for r in reports if r["collected"]]
        if dobs and collected:
            profile["age"] = _age_on(dobs[0], max(collected))

        keyed = {k: v for k, v in merged.items() if not k.startswith("other:")}
        result = evaluate(keyed, profile)
        analysis_id = store.save({
            "files": file_info,
            "profile": profile,
            "analytes": list(merged.values()),
            "result": result,
        })
        return redirect(url_for("analysis", analysis_id=analysis_id))

    @app.get("/analysis/<analysis_id>")
    def analysis(analysis_id):
        record = store.load(analysis_id)
        if record is None:
            abort(404)
        return render_template("analysis.html", r=record, speech=spoken_summary(record["result"]))

    @app.post("/analysis/<analysis_id>/tamil")
    def tamil_speech(analysis_id):
        """Translate the English summary to Tamil and return Tamil text plus MP3 audio (base64)."""
        record = store.load(analysis_id)
        if record is None:
            abort(404)
        try:
            tamil_text, audio = english_to_tamil_speech(spoken_summary(record["result"]))
        except SarvamError as e:
            return jsonify(error=str(e)), 503
        return jsonify(text=tamil_text, audio=base64.b64encode(audio).decode("ascii"))

    @app.post("/analysis/<analysis_id>/delete")
    def delete(analysis_id):
        if not store.delete(analysis_id):
            abort(404)
        flash("Analysis deleted.")
        return redirect(url_for("index"))

    @app.errorhandler(413)
    def too_large(_):
        flash(f"Files must total under {MAX_UPLOAD_MB} MB.")
        return redirect(url_for("index"))

    return app
