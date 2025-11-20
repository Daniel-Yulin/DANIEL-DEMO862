from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    jsonify,
    abort,
)
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Text,
    DateTime,
)
from sqlalchemy.orm import sessionmaker, scoped_session, declarative_base
from datetime import datetime
import random

# -----------------------------
# Flask & SQLAlchemy 設定
# -----------------------------
app = Flask(__name__)

DATABASE_URL = "sqlite:///lottery.db"

engine = create_engine(
    DATABASE_URL,
    echo=False,      # 想看 SQL log 可以改 True
    future=True,
)

SessionLocal = scoped_session(
    sessionmaker(bind=engine, autoflush=False, autocommit=False)
)

Base = declarative_base()


class Lottery(Base):
    __tablename__ = "lotteries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    title = Column(String(255), nullable=False)
    people = Column(Text, nullable=False)   # 儲存原始參加人文字（換行或逗號分隔）
    result = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "people": self.people,
            "result": self.result,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


# Flask 3.x：直接在匯入時建表就好
Base.metadata.create_all(bind=engine)


def parse_people(text: str):
    """
    將使用者輸入的字串拆成人名 list
    支援：換行 或 逗號 分隔
    """
    if not text:
        return []

    lines = text.replace(",", "\n").splitlines()
    people = [p.strip() for p in lines if p.strip()]
    return people


# =========================================================
#                     HTML 頁面區
# =========================================================

@app.route("/")
def index():
    """抽籤活動列表頁"""
    db = SessionLocal()
    lotteries = (
        db.query(Lottery)
        .order_by(Lottery.created_at.desc())
        .all()
    )
    db.close()
    return render_template("index.html", lotteries=lotteries)


@app.route("/create", methods=["GET", "POST"])
def create():
    """新增抽籤活動頁面"""
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        people_text = request.form.get("people", "").strip()

        people_list = parse_people(people_text)
        if not title:
            error = "標題不可空白"
            return render_template(
                "create.html", title=title, people_text=people_text, error=error
            )
        if not people_list:
            error = "請至少輸入一位參加人"
            return render_template(
                "create.html", title=title, people_text=people_text, error=error
            )

        result = random.choice(people_list)

        db = SessionLocal()
        lottery = Lottery(
            title=title,
            people=people_text,
            result=result,
        )
        db.add(lottery)
        db.commit()
        db.refresh(lottery)
        db.close()

        return redirect(url_for("detail", lottery_id=lottery.id))

    # GET
    return render_template("create.html")


@app.route("/lottery/<int:lottery_id>")
def detail(lottery_id):
    """顯示單筆抽籤活動"""
    db = SessionLocal()
    lottery = db.query(Lottery).filter(Lottery.id == lottery_id).first()
    db.close()
    if not lottery:
        abort(404, description="找不到該抽籤活動")
    return render_template("detail.html", lottery=lottery)


@app.route("/lottery/<int:lottery_id>/edit", methods=["GET", "POST"])
def edit(lottery_id):
    """編輯抽籤活動頁面"""
    db = SessionLocal()
    lottery = db.query(Lottery).filter(Lottery.id == lottery_id).first()

    if not lottery:
        db.close()
        abort(404, description="找不到該抽籤活動")

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        people_text = request.form.get("people", "").strip()

        people_list = parse_people(people_text)
        if not title:
            error = "標題不可空白"
            db.close()
            return render_template(
                "edit.html", lottery=lottery, error=error
            )
        if not people_list:
            error = "請至少輸入一位參加人"
            db.close()
            return render_template(
                "edit.html", lottery=lottery, error=error
            )

        # 更新欄位
        lottery.title = title
        lottery.people = people_text

        # 每次修改就重新抽籤
        lottery.result = random.choice(people_list)

        db.commit()
        db.refresh(lottery)
        db.close()

        return redirect(url_for("detail", lottery_id=lottery.id))

    # GET
    db.close()
    return render_template("edit.html", lottery=lottery)


@app.route("/lottery/<int:lottery_id>/delete", methods=["POST"])
def delete(lottery_id):
    """刪除抽籤活動（HTML 按鈕用）"""
    db = SessionLocal()
    lottery = db.query(Lottery).filter(Lottery.id == lottery_id).first()
    if not lottery:
        db.close()
        abort(404, description="找不到該抽籤活動")

    db.delete(lottery)
    db.commit()
    db.close()
    return redirect(url_for("index"))


# =========================================================
#                     RESTful API 區
# =========================================================

@app.route("/api/lucky/create", methods=["POST"])
def api_create():
    """
    新增抽籤活動
    Request JSON:
    {
        "title": "今晚要請客的人",
        "people": "Alice,Bob,Charlie"
    }
    """
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    people_text = (data.get("people") or "").strip()

    people_list = parse_people(people_text)
    if not title:
        return jsonify({"error": "title 不可空白"}), 400
    if not people_list:
        return jsonify({"error": "請至少輸入一位參加人"}), 400

    result = random.choice(people_list)

    db = SessionLocal()
    lottery = Lottery(
        title=title,
        people=people_text,
        result=result,
    )
    db.add(lottery)
    db.commit()
    db.refresh(lottery)
    db.close()

    return jsonify(lottery.to_dict()), 201


@app.route("/api/lucky/<int:lottery_id>", methods=["GET"])
def api_read_one(lottery_id):
    """讀取單筆抽籤活動"""
    db = SessionLocal()
    lottery = db.query(Lottery).filter(Lottery.id == lottery_id).first()
    db.close()
    if not lottery:
        return jsonify({"error": "not found"}), 404
    return jsonify(lottery.to_dict())


@app.route("/api/lucky/all", methods=["GET"])
def api_read_all():
    """讀取所有抽籤活動"""
    db = SessionLocal()
    lotteries = db.query(Lottery).order_by(Lottery.created_at.desc()).all()
    db.close()
    return jsonify([l.to_dict() for l in lotteries])


@app.route("/api/lucky/<int:lottery_id>", methods=["PUT"])
def api_update(lottery_id):
    """
    更新抽籤活動
    Request JSON:
    {
        "title": "...",   # 可選
        "people": "..."   # 可選
    }
    若有更新 people，就會重新抽籤
    """
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    lottery = db.query(Lottery).filter(Lottery.id == lottery_id).first()

    if not lottery:
        db.close()
        return jsonify({"error": "not found"}), 404

    title = data.get("title")
    people_text = data.get("people")

    people_changed = False

    if title is not None:
        lottery.title = title.strip()
    if people_text is not None:
        lottery.people = people_text.strip()
        people_changed = True

    if people_changed:
        people_list = parse_people(lottery.people)
        if people_list:
            lottery.result = random.choice(people_list)
        else:
            lottery.result = None

    db.commit()
    db.refresh(lottery)
    db.close()

    return jsonify(lottery.to_dict())


@app.route("/api/lucky/<int:lottery_id>", methods=["DELETE"])
def api_delete(lottery_id):
    """刪除抽籤活動"""
    db = SessionLocal()
    lottery = db.query(Lottery).filter(Lottery.id == lottery_id).first()

    if not lottery:
        db.close()
        return jsonify({"error": "not found"}), 404

    db.delete(lottery)
    db.commit()
    db.close()
    return jsonify({"message": "deleted"}), 200


# =========================================================
#                     入口
# =========================================================

if __name__ == "__main__":
    app.run(debug=True)
