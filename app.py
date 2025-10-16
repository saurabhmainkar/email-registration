from flask import Flask, render_template, request, redirect, url_for, flash, send_file, jsonify
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta
import os
import secrets
import string
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.colors import HexColor
from io import BytesIO
import qrcode
from PIL import Image as PILImage
import base64

app = Flask(__name__)

# Configuration
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'your-secret-key-change-this')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///registrations.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# Database Models
class Registration(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    registration_date = db.Column(db.DateTime, default=datetime.utcnow)
    certificate_id = db.Column(db.String(20), unique=True, nullable=False)
    event_name = db.Column(db.String(200), default='Participation Certificate')
    
    def __repr__(self):
        return f'<Registration {self.email}>'

# Helper functions
def generate_certificate_id():
    """Generate a unique certificate ID"""
    return ''.join(secrets.choices(string.ascii_uppercase + string.digits, k=10))

def create_qr_code(data):
    """Create QR code for certificate verification"""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    img_buffer = BytesIO()
    img.save(img_buffer, format='PNG')
    img_buffer.seek(0)
    return img_buffer

def generate_certificate_pdf(registration):
    """Generate a professional PDF certificate"""
    buffer = BytesIO()
    
    # Create PDF document
    doc = SimpleDocTemplate(buffer, pagesize=A4, 
                           rightMargin=72, leftMargin=72, 
                           topMargin=72, bottomMargin=18)
    
    # Styles
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        spaceAfter=30,
        alignment=TA_CENTER,
        textColor=HexColor('#2c3e50')
    )
    
    name_style = ParagraphStyle(
        'CustomName',
        parent=styles['Heading2'],
        fontSize=20,
        spaceAfter=20,
        alignment=TA_CENTER,
        textColor=HexColor('#3498db')
    )
    
    body_style = ParagraphStyle(
        'CustomBody',
        parent=styles['Normal'],
        fontSize=12,
        spaceAfter=12,
        alignment=TA_CENTER,
        textColor=HexColor('#34495e')
    )
    
    # Build PDF content
    story = []
    
    # Title
    story.append(Paragraph("CERTIFICATE OF PARTICIPATION", title_style))
    story.append(Spacer(1, 20))
    
    # Body text
    story.append(Paragraph("This is to certify that", body_style))
    story.append(Spacer(1, 10))
    
    # Name
    story.append(Paragraph(registration.full_name, name_style))
    story.append(Spacer(1, 15))
    
    # Event details
    story.append(Paragraph(f"has successfully participated in {registration.event_name}", body_style))
    story.append(Paragraph(f"on {registration.registration_date.strftime('%B %d, %Y')}", body_style))
    story.append(Spacer(1, 30))
    
    # Certificate ID
    story.append(Paragraph(f"Certificate ID: {registration.certificate_id}", body_style))
    story.append(Spacer(1, 40))
    
    # QR Code
    verification_url = f"{request.host_url}verify/{registration.certificate_id}"
    qr_img_buffer = create_qr_code(verification_url)
    qr_img = Image(qr_img_buffer)
    qr_img.drawHeight = 1.5*inch
    qr_img.drawWidth = 1.5*inch
    qr_img.hAlign = 'CENTER'
    story.append(qr_img)
    story.append(Spacer(1, 20))
    
    # Footer
    story.append(Paragraph("Scan QR code to verify authenticity", body_style))
    
    # Build PDF
    doc.build(story)
    buffer.seek(0)
    return buffer

# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email']
        full_name = request.form['full_name']
        event_name = request.form.get('event_name', 'Participation Certificate')
        
        # Check if email already exists
        existing_registration = Registration.query.filter_by(email=email).first()
        if existing_registration:
            flash('This email is already registered!', 'error')
            return render_template('register.html')
        
        # Create new registration
        certificate_id = generate_certificate_id()
        registration = Registration(
            email=email,
            full_name=full_name,
            event_name=event_name,
            certificate_id=certificate_id
        )
        
        try:
            db.session.add(registration)
            db.session.commit()
            flash('Registration successful! Your certificate has been generated.', 'success')
            return redirect(url_for('certificate', cert_id=certificate_id))
        except Exception as e:
            db.session.rollback()
            flash('An error occurred during registration. Please try again.', 'error')
    
    return render_template('register.html')

@app.route('/certificate/<cert_id>')
def certificate(cert_id):
    registration = Registration.query.filter_by(certificate_id=cert_id).first()
    if not registration:
        flash('Certificate not found!', 'error')
        return redirect(url_for('index'))
    
    return render_template('certificate.html', registration=registration)

@app.route('/download/<cert_id>')
def download_certificate(cert_id):
    registration = Registration.query.filter_by(certificate_id=cert_id).first()
    if not registration:
        flash('Certificate not found!', 'error')
        return redirect(url_for('index'))
    
    pdf_buffer = generate_certificate_pdf(registration)
    
    return send_file(
        pdf_buffer,
        as_attachment=True,
        download_name=f'Certificate_{registration.certificate_id}.pdf',
        mimetype='application/pdf'
    )

@app.route('/verify/<cert_id>')
def verify_certificate(cert_id):
    registration = Registration.query.filter_by(certificate_id=cert_id).first()
    if not registration:
        return render_template('verify.html', found=False)
    
    return render_template('verify.html', found=True, registration=registration)

@app.route('/admin')
def admin():
    registrations = Registration.query.order_by(Registration.registration_date.desc()).all()
    return render_template('admin.html', registrations=registrations)

@app.route('/api/registrations')
def api_registrations():
    registrations = Registration.query.order_by(Registration.registration_date.desc()).all()
    return jsonify([{
        'id': reg.id,
        'email': reg.email,
        'full_name': reg.full_name,
        'registration_date': reg.registration_date.isoformat(),
        'certificate_id': reg.certificate_id,
        'event_name': reg.event_name
    } for reg in registrations])

# Initialize database
@app.before_first_request
def create_tables():
    db.create_all()

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True, host='0.0.0.0', port=5000)

