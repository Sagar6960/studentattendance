from flask import session, jsonify
from flask import Flask, request, render_template, redirect, url_for, flash
import psycopg2
from psycopg2 import OperationalError, extras
from datetime import datetime, date
from functools import wraps

app = Flask(__name__)
app.secret_key = "your_secret_key_here_change_in_production"  # Needed for flashing messages

# Database configuration
DB_CONFIG = {
    'database': "mydb",
    'user': "myuser",
    'password': "mypassword",
    'host': "localhost",
    'port': "5432"
}

# Function to connect to PostgreSQL
def get_db_connection():
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        return conn
    except OperationalError as e:
        print("Database connection failed:", e)
        return None

# Login required decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            flash("Please login first!", "error")
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    return decorated_function

# Initialize database tables
def init_db():
    conn = get_db_connection()
    if conn is None:
        print("Could not initialize database - connection failed")
        return
    
    cur = conn.cursor()
    try:
        # Create users table (if not exists)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(100) UNIQUE NOT NULL,
                password VARCHAR(100) NOT NULL,
                role VARCHAR(50) DEFAULT 'teacher',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create students table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS students (
                id SERIAL PRIMARY KEY,
                student_id VARCHAR(20) UNIQUE NOT NULL,
                name VARCHAR(100) NOT NULL,
                course VARCHAR(100) NOT NULL,
                email VARCHAR(100),
                enrollment_date DATE DEFAULT CURRENT_DATE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Create attendance table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id SERIAL PRIMARY KEY,
                student_id INTEGER REFERENCES students(id) ON DELETE CASCADE,
                date DATE NOT NULL,
                status VARCHAR(20) CHECK (status IN ('Present', 'Absent', 'Late')),
                marked_by INTEGER REFERENCES users(id),
                marked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(student_id, date)
            )
        """)
        
        # Insert demo admin user if not exists
        cur.execute("SELECT * FROM users WHERE email = 'admin@school.com'")
        if not cur.fetchone():
            cur.execute("""
                INSERT INTO users (name, email, password, role) 
                VALUES (%s, %s, %s, %s)
            """, ('Administrator', 'admin@school.com', 'admin123', 'admin'))
        
        # Insert demo students if table is empty
        cur.execute("SELECT COUNT(*) FROM students")
        if cur.fetchone()[0] == 0:
            demo_students = [
                ('S1001', 'Olivia Chen', 'Mathematics', 'olivia.c@university.edu'),
                ('S1002', 'James Rodriguez', 'Physics', 'james.r@university.edu'),
                ('S1003', 'Emma Watson', 'Computer Science', 'emma.w@university.edu'),
                ('S1004', 'Liam Zhang', 'Web Development', 'liam.zh@university.edu'),
                ('S1005', 'Sofia Martinez', 'Data Science', 'sofia.m@university.edu'),
                ('S1006', 'Aarav Patel', 'Engineering', 'aarav.p@university.edu'),
                ('S1007', 'Isabella Wong', 'Biology', 'isabella.w@university.edu'),
            ]
            
            for student in demo_students:
                cur.execute("""
                    INSERT INTO students (student_id, name, course, email) 
                    VALUES (%s, %s, %s, %s)
                """, student)
        
        conn.commit()
        print("Database initialized successfully")
    except Exception as e:
        print("Database initialization error:", e)
        conn.rollback()
    finally:
        cur.close()
        conn.close()

# Home route (load registration page)
@app.route('/')
def home():
    return render_template('register.html')

# Register route
@app.route('/register', methods=['POST'])
def register():
    name = request.form['name']
    email = request.form['email']
    password = request.form['password']
    
    conn = get_db_connection()
    if conn is None:
        flash("Database connection error!", "error")
        return redirect(url_for('home'))
    
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
            (name, email, password)
        )
        conn.commit()
        flash("Registration successful! Please login.", "success")
    except psycopg2.IntegrityError:
        conn.rollback()
        flash("Email already registered!", "error")
    except Exception as e:
        conn.rollback()
        flash(f"Error: {e}", "error")
    finally:
        cur.close()
        conn.close()
    
    return redirect(url_for('login_page'))

@app.route('/login')
def login_page():
    return render_template('login.html')

# Login route
@app.route('/login', methods=['POST'])
def login():
    email = request.form['email']
    password = request.form['password']
    
    conn = get_db_connection()
    if conn is None:
        flash("Database connection error!", "error")
        return redirect(url_for('login_page'))
    
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    try:
        cur.execute("SELECT * FROM users WHERE email=%s AND password=%s", (email, password))
        user = cur.fetchone()
        if user:
            session['user'] = user['name']
            session['user_id'] = user['id']
            session['user_email'] = user['email']
            session['user_role'] = user['role']
            flash(f"Welcome, {user['name']}!", "success")
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid email or password!", "error")
            return redirect(url_for('login_page'))
    except Exception as e:
        flash(f"Error: {e}", "error")
        return redirect(url_for('login_page'))
    finally:
        cur.close()
        conn.close()

# Dashboard (protected page)
@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db_connection()
    if conn is None:
        flash("Database connection error!", "error")
        return render_template('intro.html', username=session['user'])
    
    cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    try:
        # Get total students count
        cur.execute("SELECT COUNT(*) as count FROM students")
        total_students = cur.fetchone()['count']
        
        # Get today's attendance
        today = date.today()
        cur.execute("""
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END) as present_count,
                SUM(CASE WHEN status = 'Late' THEN 1 ELSE 0 END) as late_count
            FROM attendance 
            WHERE date = %s
        """, (today,))
        today_stats = cur.fetchone()
        
        present_count = today_stats['present_count'] or 0
        late_count = today_stats['late_count'] or 0
        today_percent = round((present_count / total_students * 100), 1) if total_students > 0 else 0
        
        # Get recent attendance records (last 5)
        cur.execute("""
            SELECT s.name, a.date, a.status, s.course
            FROM attendance a
            JOIN students s ON a.student_id = s.id
            ORDER BY a.date DESC, a.marked_at DESC
            LIMIT 5
        """)
        recent_attendance = cur.fetchall()
        
        # Get weekly average
        cur.execute("""
            SELECT 
                COALESCE(ROUND(AVG(
                    CASE WHEN status = 'Present' THEN 100 
                         WHEN status = 'Late' THEN 50 
                         ELSE 0 END
                ), 1), 0) as avg_percent
            FROM attendance
            WHERE date >= CURRENT_DATE - INTERVAL '7 days'
        """)
        weekly_avg = cur.fetchone()['avg_percent']
        
        # Get all students with attendance percentage
        cur.execute("""
            SELECT s.*, 
                   COALESCE(ROUND(AVG(
                       CASE WHEN a.status = 'Present' THEN 100 
                            WHEN a.status = 'Late' THEN 50 
                            ELSE 0 END
                   ), 1), 0) as attendance_percent
            FROM students s
            LEFT JOIN attendance a ON s.id = a.student_id
            GROUP BY s.id
            ORDER BY s.name
        """)
        students = cur.fetchall()
        
        # Get pending leaves count (you can modify this based on your leave management system)
        pending_leaves = 8  # Placeholder value
        
        conn.close()
        
        return render_template('intro.html', 
                             username=session['user'],
                             total_students=total_students,
                             today_percent=today_percent,
                             present_count=present_count,
                             late_count=late_count,
                             weekly_avg=weekly_avg,
                             pending_leaves=pending_leaves,
                             recent_attendance=recent_attendance,
                             students=students)
                             
    except Exception as e:
        flash(f"Error loading dashboard: {e}", "error")
        conn.close()
        return render_template('intro.html', username=session['user'])

# API endpoint to mark attendance
@app.route('/api/mark_attendance', methods=['POST'])
@login_required
def mark_attendance():
    try:
        data = request.json
        today = date.today()
        conn = get_db_connection()
        
        if conn is None:
            return jsonify({'success': False, 'message': 'Database connection error'}), 500
        
        cur = conn.cursor()
        
        for record in data:
            # Get student ID from student_id
            cur.execute("SELECT id FROM students WHERE student_id = %s", (record['student_id'],))
            student = cur.fetchone()
            
            if student:
                # Check if attendance already marked for today
                cur.execute("""
                    SELECT id FROM attendance 
                    WHERE student_id = %s AND date = %s
                """, (student[0], today))
                existing = cur.fetchone()
                
                if existing:
                    # Update existing record
                    cur.execute("""
                        UPDATE attendance 
                        SET status = %s, marked_by = %s, marked_at = CURRENT_TIMESTAMP
                        WHERE id = %s
                    """, (record['status'], session['user_id'], existing[0]))
                else:
                    # Insert new record
                    cur.execute("""
                        INSERT INTO attendance (student_id, date, status, marked_by) 
                        VALUES (%s, %s, %s, %s)
                    """, (student[0], today, record['status'], session['user_id']))
        
        conn.commit()
        cur.close()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Attendance saved successfully'}), 200
        
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

# API endpoint to add new student
@app.route('/api/add_student', methods=['POST'])
@login_required
def add_student():
    try:
        data = request.json
        conn = get_db_connection()
        
        if conn is None:
            return jsonify({'success': False, 'message': 'Database connection error'}), 500
        
        cur = conn.cursor()
        
        cur.execute("""
            INSERT INTO students (student_id, name, course, email, enrollment_date) 
            VALUES (%s, %s, %s, %s, CURRENT_DATE)
        """, (data['student_id'], data['name'], data['course'], data['email']))
        
        conn.commit()
        cur.close()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Student added successfully'}), 200
        
    except psycopg2.IntegrityError:
        return jsonify({'success': False, 'message': 'Student ID already exists'}), 400
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

# API endpoint to get attendance report
@app.route('/api/attendance_report')
@login_required
def attendance_report():
    try:
        conn = get_db_connection()
        
        if conn is None:
            return jsonify({'success': False, 'message': 'Database connection error'}), 500
        
        cur = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        
        # Monthly statistics
        cur.execute("""
            SELECT 
                TO_CHAR(date, 'YYYY-MM') as month,
                COUNT(*) as total_records,
                ROUND(AVG(CASE WHEN status = 'Present' THEN 100 
                         WHEN status = 'Late' THEN 50 
                         ELSE 0 END), 1) as avg_percent
            FROM attendance
            GROUP BY TO_CHAR(date, 'YYYY-MM')
            ORDER BY month DESC
            LIMIT 6
        """)
        monthly_stats = [dict(row) for row in cur.fetchall()]
        
        # Course-wise statistics
        cur.execute("""
            SELECT 
                s.course,
                COUNT(DISTINCT s.id) as student_count,
                ROUND(AVG(CASE WHEN a.status = 'Present' THEN 100 
                         WHEN a.status = 'Late' THEN 50 
                         ELSE 0 END), 1) as avg_attendance
            FROM students s
            LEFT JOIN attendance a ON s.id = a.student_id
            GROUP BY s.course
            ORDER BY avg_attendance DESC
        """)
        course_stats = [dict(row) for row in cur.fetchall()]
        
        cur.close()
        conn.close()
        
        return jsonify({
            'success': True,
            'monthly_stats': monthly_stats,
            'course_stats': course_stats
        }), 200
        
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

# Logout
@app.route('/logout')
def logout():
    session.pop('user', None)
    session.pop('user_id', None)
    session.pop('user_email', None)
    session.pop('user_role', None)
    flash("You have been logged out.", "success")
    return redirect(url_for('login_page'))

# Run server
if __name__ == '__main__':
    init_db()  # Initialize database tables on startup
    app.run(debug=True)
