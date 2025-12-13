from flask import Flask, render_template, request, make_response, redirect, url_for
import dotenv, sqlite3, datetime, secrets, re
dotenv.load_dotenv(".env")

app = Flask(__name__)

conn = sqlite3.connect('./database.db')
cursor = conn.cursor()

def dint(s: str) -> int:
    try:
        return int(s)
    except ValueError:
        return -1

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
            identifier TEXT UNIQUE NOT NULL,
            title TEXT UNIQUE NOT NULL,
            content BLOB NOT NULL
        );
                         
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user INTEGER DEFAULT -1,
            post INTEGER REFERENCES posts (id) ON DELETE CASCADE DEFAULT -1,
            is_reply INTEGER DEFAULT -1,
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
            if datetime.datetime.now().timestamp() < float(sess[4]) + 3600 * 24 * 3:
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

@app.route('/logout')
def logout():
    conn = sqlite3.connect('./database.db')
    cursor = conn.cursor()
    sess = check_session(request, cursor)
    if sess:
        resp = make_response(render_template("home.html.jinja", sess=None, logged_in=False))
        resp.delete_cookie("session_id")
    else:
        resp = make_response(render_template("home.html.jinja", sess=None, logged_in=False))
    return resp

@app.route('/delete-profile')
def delete_profile():
    conn = sqlite3.connect('./database.db')
    cursor = conn.cursor()
    sess = check_session(request, cursor)
    if sess:
        cursor.execute("""
            DELETE FROM users WHERE id = ?;
            """,
            (sess[2], )
        )
        conn.commit()
        resp = make_response(render_template("home.html.jinja", sess=None, logged_in=False))
        resp.delete_cookie("session_id")
    else:
        resp = make_response(render_template("home.html.jinja", sess=None, logged_in=False))
    return resp

@app.route('/login', methods=["GET", "POST"])
def login():
    # try:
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
                        VALUES (?, ?, ?, ?)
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
    conn = sqlite3.connect('./database.db')
    cursor = conn.cursor()
    sess = check_session(request, cursor)
    if request.method == "POST":
        if sess:
            if sess[3] == 1:
                cursor.execute("""
                    DELETE FROM posts WHERE id = ?;
                    """,
                    (dint(request.form.get("post_id")), )
                )
    cursor.execute("""
        SELECT * FROM posts
        """
    )
    posts = cursor.fetchall()
    conn.commit()
    return render_template("posts.html.jinja", sess=sess, posts=posts)

@app.route('/posts/<title>', methods=["GET", "POST"])
def posts_sub(title):
    conn = sqlite3.connect('./database.db')
    cursor = conn.cursor()
    sess = check_session(request, cursor)
    cursor.execute("""
        SELECT * FROM posts WHERE identifier = ?
        """,
        (title, )
    )
    post = cursor.fetchone()
    if not post:
        return make_response(redirect(url_for('home')))
    if request.method == "POST" and sess:
        if request.form.get("action") == "comment":
            cursor.execute("""
                INSERT INTO comments (user, post, content)
                VALUES (?, ?, ?)
                """,
                (sess[2], post[0], str(request.form.get("new_comment")), )
            )
        elif request.form.get("action") == "edit_comment":
            print("hi")
            if dint(request.form.get("user_id")) == sess[2]:
                cursor.execute("""
                    UPDATE comments SET content = ? WHERE id = ?;
                    """,
                    (str(request.form.get("edited_comment")).replace("<br>", ""), dint(request.form.get("comment_id")), )
                )
        elif request.form.get("action") == "edit":
            if sess[3] == 1:
                cursor.execute("""
                    UPDATE posts SET content = ? WHERE id = ?;
                    """,
                    (str(request.form.get("edited_post")), dint(request.form.get("post_id")), )
                )
        elif request.form.get("action") == "delete_comment":
            if request.form.get("user_id") == sess[2] or sess[3] == 1:
                cursor.execute("""
                    DELETE FROM comments WHERE id = ?
                    """,
                    (dint(request.form.get("comment_id")), )
                )
    conn.commit()
    cursor.execute("""
        SELECT * FROM comments WHERE post = ?
        """,
        (post[0], )
    )
    comments = cursor.fetchall()
    cursor.execute("""
        SELECT id, username FROM users
        """
    )
    users = cursor.fetchall()
    comments = list(comments)
    comments = [list(comment) for comment in comments]
    print(comments)
    conn.commit()
    for i in range(comments.__len__()):
        comments[i].append(comments[i][1])
        if not comments[i][1] == -1:
            comments[i][1] = list(filter(lambda x: x[0] == comments[i][1], users))[0][1]
        else:
            comments[i][1] = "User Deleted"
    post = list(post)
    post.append(list(filter(lambda x: x[0] == post[1], users))[0][1])
    return render_template("post.html.jinja", sess=sess, post=post, comments=comments)

@app.route('/new-post', methods=["GET", "POST"])
def new_post():
    conn = sqlite3.connect('./database.db')
    cursor = conn.cursor()
    sess = check_session(request, cursor)
    if sess:
        if sess[3] == 1:
            cursor.execute("""
                SELECT * FROM users WHERE id = ?
                """,
                (int(sess[2]), )
            )
            user = cursor.fetchone()
            print(user)
            if user[3] == 1:
                if request.method == "POST":
                    title = request.form.get("title_text")
                    try:
                        print((user[0], re.sub("[ ]", "-", re.sub("[^a-zA-Z0-9 ]", "", title)).lower(), title, request.form.get("blog_text")))
                        cursor.execute("""
                            INSERT INTO posts (user, identifier, title, content)
                            VALUES (?, ?, ?, ?)
                            -- ON CONFLICT (identifier) ABORT
                            RETURNING identifier;
                            """,
                            (user[0], re.sub("[ ]", "-", re.sub("[^a-zA-Z0-9 ]", "", title)).lower(), title, request.form.get("blog_text"))
                        )
                        post = cursor.fetchone()[0]
                        conn.commit()
                        return make_response(redirect(f'/posts/{post}'))
                    except sqlite3.IntegrityError as e:
                        print(f"error {e}")
                        return make_response(redirect(url_for('home')))
                else:
                    return make_response(render_template("new_post.html.jinja", sess=sess))
        return make_response(redirect(url_for('home')))
    else:
        return make_response(redirect(url_for('home')))