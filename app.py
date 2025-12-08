from flask import Flask, render_template, request, make_response, redirect, url_for
import dotenv, os, enum, sqlite3, json, datetime, random, math, secrets
dotenv.load_dotenv(".env")

app = Flask(__name__)

conn = sqlite3.connect('./database.db')
cursor = conn.cursor()

try:
    cursor.executescript('''
                         
        -- Tables
        
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            admin INTEGER DEFAULT 0,
            userdata BLOB NOT NULL DEFAULT '{}',
            deleted INTEGER DEFAULT 0
        );
                         
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user INTEGER REFERENCES users (id) ON DELETE CASCADE,
            title TEXT UNIQUE NOT NULL,
            content BLOB NOT NULL
        );
                         
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user INTEGER DEFAULT -1,
            post INTEGER REFERENCES posts (id) ON DELETE CASCADE DEFAULT -1,
            is_reply INTEGER DEFAULT 0,
            reply INTEGER REFERENCES comments (id) ON DELETE CASCADE DEFAULT -1,
            content TEXT NOT NULL,
            deleted INTEGER DEFAULT 0
        );
                         
        CREATE TABLE IF NOT EXISTS login_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT UNIQUE NOT NULL,
            user INTEGER REFERENCES users (id) ON DELETE CASCADE DEFAULT -1,
            admin INTEGER DEFAULT 0,
            gen_time INTEGER DEFAULT 0
        );
        
        -- Triggers
        
        CREATE TRIGGER IF NOT EXISTS delete_comments_on_user_delete
        BEFORE DELETE ON users
        FOR EACH ROW
        BEGIN
            UPDATE comments 
            SET content = 'User Deleted', user = -1
            WHERE user = OLD.id;
        END;
        '''
    )
    conn.commit()
    print("Tables created successfully.")
except sqlite3.Error as e:
    print(f"Error creating table: {e}")
conn.close()

def check_session(request, cursor: sqlite3.Cursor):
    sess_id = request.cookies.get("session_id")
    print(sess_id)
    if sess_id:
        cursor.execute('''
            SELECT * FROM login_sessions WHERE session_id = ?
            ''', 
            (sess_id, )
        )
        sess = cursor.fetchone()
        if sess:
            if datetime.datetime.now().timestamp() < float(sess[3]) + 3600 * 24 * 3:
                return sess
    return None

@app.route('/')
def home():
    conn = sqlite3.connect('./database.db')
    cursor = conn.cursor()
    sess = check_session(request, cursor)
    if sess:
        resp = make_response(render_template("home.html.jinja", sess=sess, logged_in=True))
    else:
        resp = make_response(render_template("home.html.jinja", sess=None, logged_in=False))
    return resp

@app.route('/login', methods=["GET", "POST"])
def login():
    # try:
        print(request.method)
        conn = sqlite3.connect('./database.db')
        cursor = conn.cursor()
        sess = check_session(request, cursor)
        if sess:
            return make_response(redirect("/"))
        elif request.method == 'POST':
            cursor.execute("""
                SELECT * FROM users WHERE username = ?
                """,
                (request.form.get('username'), )
            )
            user = cursor.fetchone()
            print(user)
            if user:
                if str(request.form.get('password')) == str(user[2]):
                    sess_token = secrets.token_urlsafe(32)
                    cursor.execute("""
                        INSERT INTO login_sessions (session_id, user, admin, gen_time)
                        VALUES (?, ?, ?)
                        RETURNING *
                        -- ON CONFLICT (session_id) ABORT;
                        """,
                        (sess_token, int(user[0]), int(user[3]), datetime.datetime.now().timestamp())
                    )
                else:
                    return render_template("login.html.jinja", login_failed=True)
                sign_up = False
            else:
                sess_token = secrets.token_urlsafe(32)
                cursor.execute("""
                    INSERT INTO users (username, password)
                    VALUES (?, ?)
                    -- ON CONFLICT (username) ABORT
                    RETURNING id;
                    """,
                    (request.form.get('username'), request.form.get('password'))
                )
                user_id = cursor.fetchone()[0]
                cursor.execute("""
                    INSERT INTO login_sessions (session_id, user, gen_time)
                    VALUES (?, ?, ?)
                    -- ON CONFLICT (session_id) ABORT
                    RETURNING *;
                    """,
                    (sess_token, user_id, datetime.datetime.now().timestamp())
                )
                sign_up = True
            sess = cursor.fetchone()
            print(sess)
            conn.commit()
            resp = make_response(render_template("login_success.html.jinja", sess=sess, logged_in=True, sign_up=sign_up))
            resp.set_cookie("session_id", sess_token, 3600 * 24 * 3)
            return resp
        return render_template("login.html.jinja")
    # except sqlite3.IntegrityError as e:
    #     print(f"error {e}")
    #     return render_template("login.html.jinja")
    # except:
    #     print("error")
    #     return render_template("login.html.jinja")

@app.route('/posts', methods=["GET", "POST"])
def posts():
    conn = sqlite3.connect('./collection.db')
    cursor = conn.cursor()
    cursor.execute("""SELECT * FROM cards""")
    card_data = cursor.fetchall()
    if request.method == 'POST':
        conn = sqlite3.connect('./collection.db')
        cursor = conn.cursor()
        index = 0
        for i in request.json["card_data"]:
            cursor.execute(f"""
                UPDATE cards SET quantity = quantity + ? WHERE card_id = ? AND notes = ? AND condition = ? AND printing = ?;
                """,
                (request.json["card_quantity"][index], str(i['id']), '1', 2, 'Normal')
            )
            index += 1
        cursor.execute(f"""
                DELETE FROM cards WHERE quantity <= 0;
                """
            )
        cursor.execute("""SELECT * FROM cards""")
        card_data = cursor.fetchall()
        conn.commit()
        return app.response_class(
            response=json.dumps(card_data),
            status=200,
            mimetype='application/json'
        )
    conn.close()
    return render_template("posts.html.jinja", card_data=card_data)