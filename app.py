import base64
import cv2
import numpy as np
import face_recognition
from flask import Flask, render_template, request, redirect, jsonify
from database import get_connection
import os
from werkzeug.utils import secure_filename

app = Flask(__name__)

UPLOAD_FOLDER = "static/uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


# ---------------- DASHBOARD ----------------
@app.route("/")
def dashboard():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM students")
    total_students = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM attendance")
    total_attendance = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM attendance
        WHERE DATE(attendance_time) = CURDATE()
    """)
    today_attendance = cursor.fetchone()[0]

    cursor.close()
    conn.close()

    return render_template("dashboard.html",
                           total_students=total_students,
                           total_attendance=total_attendance,
                           today_attendance=today_attendance)


# ---------------- REGISTER ----------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":

        name = request.form["full_name"]
        roll = request.form["roll_no"]
        dept = request.form["department"]

        photo = request.files["photo"]
        filename = secure_filename(photo.filename)

        path = os.path.join(UPLOAD_FOLDER, filename)
        photo.save(path)

        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO students(full_name, roll_no, department, image_path)
            VALUES(%s,%s,%s,%s)
        """, (name, roll, dept, filename))

        conn.commit()
        cursor.close()
        conn.close()

        return redirect("/students")

    return render_template("register.html")


# ---------------- STUDENTS ----------------
@app.route("/students")
def students():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT * FROM students")
    data = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("students.html", students=data)


# ---------------- FACE PAGE ----------------
@app.route("/face_detection")
def face_detection():
    return render_template("face_detection.html")


# ---------------- ATTENDANCE PAGE ----------------
@app.route("/attendance")
def attendance():
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT a.id, s.full_name, s.roll_no, a.attendance_time
        FROM attendance a
        JOIN students s ON s.id = a.student_id
        ORDER BY a.id DESC
    """)

    data = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("attendance.html", records=data)


# ---------------- FACE RECOGNITION ----------------
@app.route("/recognize", methods=["POST"])
def recognize():

    try:
        data = request.get_json()
        image_data = data["image"].split(",")[1]

        img_bytes = base64.b64decode(image_data)
        np_arr = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        faces = face_recognition.face_locations(rgb)
        encodings = face_recognition.face_encodings(rgb, faces)

        if len(encodings) == 0:
            return jsonify({"status": "no_face"})

        webcam_encoding = encodings[0]

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM students")
        students = cursor.fetchall()

        matched_student = None

        for s in students:

            img_path = os.path.join(UPLOAD_FOLDER, s["image_path"])

            if not os.path.exists(img_path):
                continue

            img = face_recognition.load_image_file(img_path)
            enc = face_recognition.face_encodings(img)

            if len(enc) == 0:
                continue

            result = face_recognition.compare_faces([enc[0]], webcam_encoding)

            if result[0]:

                matched_student = s

                # 🔥 prevent duplicate attendance
                cursor.execute("""
                    SELECT * FROM attendance
                    WHERE student_id=%s AND DATE(attendance_time)=CURDATE()
                """, (s["id"],))

                exists = cursor.fetchone()

                if not exists:
                    cursor.execute(
                        "INSERT INTO attendance(student_id) VALUES(%s)",
                        (s["id"],)
                    )
                    conn.commit()

                break

        cursor.close()
        conn.close()

        if matched_student:
            return jsonify({
                "status": "success",
                "name": matched_student["full_name"]
            })

        return jsonify({"status": "not_found"})

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)})


# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(debug=True)