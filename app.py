"""
Real-Time Crowd Detection Flask Application
Author: AI Assistant
Description: Web-based crowd detection system with user authentication
"""

from flask import Flask, render_template, Response, request, redirect, url_for, session, jsonify
import cv2
import os
import time
from database.db_utils import register_user, verify_user, get_settings, update_setting
import smtplib
from email.message import EmailMessage
from flask import render_template
import os
import threading

# Initialize Flask app
app = Flask(__name__)
app.secret_key = 'your-secret-key-change-this-in-production'  # Change this in production!

# Global variables for detection
camera = None
detection_active = False
people_count = 0
alarm_triggered = False

# Load settings from DB
settings = get_settings()

# Alert cooldown: avoid sending many emails while condition persists
last_alert_time = 0
# Send at most one alert every 30 seconds when max threshold is exceeded
ALERT_COOLDOWN_SECONDS = 30  # 30 seconds cooldown


def send_alert_email(subject: str, body: str, to_email: str, html: str = None):
    """Send an alert email using SMTP. Accepts plain text body and optional HTML.

    Required env vars: SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, FROM_EMAIL
    Returns True on success, False on failure.
    """
    smtp_host = os.environ.get('SMTP_HOST')
    smtp_port = int(os.environ.get('SMTP_PORT', '587'))
    smtp_user = os.environ.get('SMTP_USER')
    smtp_pass = os.environ.get('SMTP_PASS')
    from_email = os.environ.get('FROM_EMAIL', smtp_user)

    # Ensure replies go to the configured admin email (if set in DB)
    try:
        cfg = get_settings()
        reply_to_addr = cfg.get('admin_email')
        # basic validation
        if reply_to_addr and '@' in reply_to_addr:
            msg['Reply-To'] = reply_to_addr
    except Exception:
        app.logger.debug('Could not read admin_email for Reply-To')

    # Log a warning if FROM_EMAIL appears to be an unverified/free provider which Brevo may reject
    if from_email and (from_email.endswith('@gmail.com') or from_email.endswith('@yahoo.com') or from_email.endswith('@hotmail.com')):
        app.logger.warning('FROM_EMAIL appears to be a free mailbox (%s). Brevo may require sender verification or domain authentication.', from_email)

    if not smtp_host or not smtp_user or not smtp_pass or not to_email:
        app.logger.warning('SMTP not configured or no recipient; skipping email')
        return False

    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = from_email
    msg['To'] = to_email
    # plain text fallback
    msg.set_content(body)

    # add HTML alternative if provided
    if html:
        try:
            msg.add_alternative(html, subtype='html')
        except Exception:
            # fallback: include html as plain text if add_alternative fails
            app.logger.exception('Failed to attach HTML alternative; sending plain text only')

    try:
        # support implicit STARTTLS on 587 and SSL on 465
        if smtp_port == 465:
            with smtplib.SMTP_SSL(smtp_host, smtp_port) as server:
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
        else:
            with smtplib.SMTP(smtp_host, smtp_port) as server:
                server.starttls()
                server.login(smtp_user, smtp_pass)
                server.send_message(msg)
        app.logger.info('Alert email sent to %s', to_email)
        return True
    except Exception as e:
        app.logger.exception('Failed to send alert email: %s', e)
        return False

# Haar Cascade for people detection (upper body detection)
# We'll use full body detection for better accuracy
cascade_path = cv2.data.haarcascades + 'haarcascade_fullbody.xml'
body_cascade = cv2.CascadeClassifier(cascade_path)

# Alternative: Face detection (more reliable for counting people)
face_cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
face_cascade = cv2.CascadeClassifier(face_cascade_path)


def generate_frames():
    """
    Generate video frames with people detection
    This function runs continuously and yields frames for video streaming
    """
    global camera, people_count, alarm_triggered

    # Initialize camera
    camera = cv2.VideoCapture(0)  # 0 for default webcam

    try:
        while detection_active:
            success, frame = camera.read()

            if not success:
                break

            # Convert frame to grayscale for detection
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            # Detect people/faces in the frame
            # tuned params: slightly smaller minSize and lower minNeighbors for higher sensitivity
            faces = face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.05,
                minNeighbors=4,
                minSize=(20, 20)
            )

            # Update people count
            people_count = len(faces)

            # Read thresholds from settings
            try:
                threshold = int(settings.get('threshold', '5'))
                max_threshold = int(settings.get('max_threshold', '20'))
            except Exception:
                threshold = 5
                max_threshold = 20

            # Check alarm state
            alarm_triggered = people_count > threshold

            # If above max_threshold, send alert email (if configured)
            if people_count > max_threshold:
                admin_email = settings.get('admin_email', '')
                if admin_email:
                    subject = 'Crowd Alert: High occupancy'
                    body = f'High occupancy detected: {people_count} users at {time.ctime()}'
                    # Render HTML email from template
                    try:
                        html = render_template('email_alert.html', count=people_count, threshold=threshold, max_threshold=max_threshold, ts=time.ctime())
                    except Exception:
                        html = None

                    # Rate limit using cooldown to avoid spamming
                    now = time.time()
                    global last_alert_time
                    if now - last_alert_time > ALERT_COOLDOWN_SECONDS:
                        last_alert_time = now
                        threading.Thread(target=send_alert_email, args=(subject, body, admin_email, html), daemon=True).start()
                    else:
                        app.logger.info('Skipping alert email (cooldown). Next allowed in %s seconds', int(ALERT_COOLDOWN_SECONDS - (now - last_alert_time)))

            # Draw rectangles around detected faces/people
            for (x, y, w, h) in faces:
                cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)

            # Add text overlay with count and status
            count_text = f'People Count: {people_count}'
            status_text = f'Alarm: {"TRIGGERED!" if alarm_triggered else "OFF"}'

            cv2.putText(frame, count_text, (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
            cv2.putText(frame, status_text, (10, 70),
                        cv2.FONT_HERSHEY_SIMPLEX, 1,
                        (0, 0, 255) if alarm_triggered else (0, 255, 0), 2)

            # Encode frame to JPEG format
            ret, buffer = cv2.imencode('.jpg', frame)
            frame_bytes = buffer.tobytes()

            # Yield frame in byte format for streaming
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
    finally:
        # Release camera when done
        if camera:
            camera.release()


@app.route('/')
def home():
    """Home page route"""
    return render_template('home.html')


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    """Sign-up page route - handles user registration"""
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        # Validate input
        if not username or not password:
            return render_template('signup.html', error="All fields are required!")
        
        if password != confirm_password:
            return render_template('signup.html', error="Passwords do not match!")
        
        if len(password) < 6:
            return render_template('signup.html', error="Password must be at least 6 characters!")
        
        # Register user
        success, message = register_user(username, password)
        
        if success:
            return render_template('signup.html', success=message)
        else:
            return render_template('signup.html', error=message)
    
    return render_template('signup.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    """Login page route - handles user authentication"""
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        # Validate credentials
        if verify_user(username, password):
            session['user'] = username  # Store username in session
            return redirect(url_for('dashboard'))
        else:
            return render_template('login.html', error="Invalid username or password!")
    
    return render_template('login.html')


@app.route('/dashboard')
def dashboard():
    """Dashboard page - only accessible after login"""
    if 'user' not in session:
        return redirect(url_for('login'))
    
    # Pass current settings so the UI shows the configured threshold on first load
    return render_template('dashboard.html', username=session['user'], settings=settings)


@app.route('/admin', methods=['GET', 'POST'])
def admin():
    """Admin page for managing thresholds and alert email"""
    if 'user' not in session:
        return redirect(url_for('login'))

    # Simple check: only allow username 'admin' to access (minimal access control)
    if session.get('user') != 'admin':
        return "Forbidden", 403

    msg = None
    if request.method == 'POST':
        threshold = request.form.get('threshold')
        max_threshold = request.form.get('max_threshold')
        admin_email = request.form.get('admin_email')

        # Basic validation
        try:
            t = int(threshold)
            mt = int(max_threshold)
            if t < 0 or mt < 0:
                raise ValueError('Negative not allowed')
        except Exception:
            msg = 'Thresholds must be positive integers.'
        else:
            update_setting('threshold', str(t))
            update_setting('max_threshold', str(mt))
            update_setting('admin_email', admin_email or '')
            # Refresh local settings
            global settings
            settings = get_settings()
            msg = 'Settings updated.'

    return render_template('admin.html', settings=settings, message=msg)


@app.route('/admin/send_test_email', methods=['POST'])
def admin_send_test_email():
    """Send a test email to the configured admin_email (admin-only)."""
    if 'user' not in session:
        return jsonify({'error': 'Unauthorized'}), 401

    if session.get('user') != 'admin':
        return jsonify({'error': 'Forbidden'}), 403

    # Determine recipient: prefer explicit form value, otherwise use saved admin_email
    to_email = request.form.get('to_email') or settings.get('admin_email')
    if not to_email:
        return jsonify({'error': 'No recipient configured'}), 400

    subject = 'Test alert from Crowd Detection (test)'
    body = 'This is a test message to verify SMTP settings (Brevo/Sendinblue).'

    # Render HTML template for test email
    try:
        html = render_template('email_alert.html', count='(test)', threshold=settings.get('threshold'), max_threshold=settings.get('max_threshold'), ts=time.ctime())
    except Exception:
        html = None

    # Send in background to avoid blocking
    threading.Thread(target=send_alert_email, args=(subject, body, to_email, html), daemon=True).start()
    return jsonify({'status': 'ok', 'to': to_email})


@app.route('/video_feed')
def video_feed():
    """Video streaming route - returns video frames"""
    global detection_active
    
    if 'user' not in session:
        return "Unauthorized", 401
    
    detection_active = True
    return Response(generate_frames(), 
                    mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/debug_capture')
def debug_capture():
    """Capture a single frame from the camera, run detection with debug params,
    save an annotated image to static/debug/debug.jpg and return JSON with counts
    and a URL to the debug image. Useful to inspect why the detector misses faces.
    """
    if 'user' not in session:
        return jsonify({'error': 'Unauthorized'}), 401

    # Try to open a temporary camera capture (won't affect streaming camera usually)
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        return jsonify({'error': 'Cannot open camera'}), 500

    success, frame = cap.read()
    cap.release()
    if not success:
        return jsonify({'error': 'Failed to read frame'}), 500

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.05, minNeighbors=4, minSize=(20,20))

    # Draw rectangles for debugging
    for (x, y, w, h) in faces:
        cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)

    # Ensure debug folder exists
    debug_dir = os.path.join(app.root_path, 'static', 'debug')
    os.makedirs(debug_dir, exist_ok=True)
    debug_path = os.path.join(debug_dir, 'debug.jpg')
    cv2.imwrite(debug_path, frame)

    # Return a URL relative to app static
    url = url_for('static', filename='debug/debug.jpg')
    return jsonify({'count': len(faces), 'faces': [list(map(int, f)) for f in faces], 'debug_url': url})


@app.route('/get_count')
def get_count():
    """API endpoint to get current people count and alarm status"""
    if 'user' not in session:
        return jsonify({'error': 'Unauthorized'}), 401
    
    # Calculate risk level based on count
    risk_level = 'safe'
    if people_count > 20:
        risk_level = 'high'
    elif people_count >= 10:
        risk_level = 'medium'
    
    # Include thresholds so clients can reflect admin changes immediately
    try:
        threshold = int(settings.get('threshold', '5'))
    except Exception:
        threshold = 5
    try:
        max_threshold = int(settings.get('max_threshold', '20'))
    except Exception:
        max_threshold = 20

    return jsonify({
        'count': people_count,
        'alarm': alarm_triggered,
        'risk_level': risk_level,
        'threshold': threshold,
        'max_threshold': max_threshold,
        'timestamp': int(time.time() * 1000)  # Current time in milliseconds
    })


@app.route('/stop_detection')
def stop_detection():
    """Stop the detection and release camera"""
    global detection_active, camera
    
    detection_active = False
    
    if camera:
        camera.release()
    
    return jsonify({'status': 'stopped'})


@app.route('/logout')
def logout():
    """Logout route - clears session"""
    global detection_active, camera
    
    # Stop detection and release camera
    detection_active = False
    if camera:
        camera.release()
    
    session.pop('user', None)
    return redirect(url_for('home'))


if __name__ == '__main__':
    # Run Flask app in debug mode
    app.run(debug=True, host='0.0.0.0', port=5000)
