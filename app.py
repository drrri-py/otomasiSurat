

import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_mail import Mail, Message
from weasyprint import HTML, CSS # Akan kita gunakan nanti
from werkzeug.security import generate_password_hash, check_password_hash

# --- Konfigurasi Aplikasi ---
app = Flask(__name__)
app.config['SECRET_KEY'] = 'ganti-dengan-kunci-rahasia-yang-kuat'
app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{os.path.join(app.instance_path, 'surat.db')}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

import logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')

# --- Filter Jinja2 Kustom ---
@app.template_filter('strftime')
def _jinja2_filter_datetime(date, fmt=None):
    if date is None:
        return ""
    if fmt is None:
        fmt = '%d %B %Y' # Format default jika tidak disediakan
    return date.strftime(fmt)

# --- Konfigurasi Flask-Mail ---
# Ganti dengan kredensial email Anda. Untuk Gmail, Anda mungkin perlu "App Password".
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = 'shiro.nekokawa@gmail.com' # GANTI INI
app.config['MAIL_PASSWORD'] = 'zany bgnl styn ljlm' # GANTI INI
app.config['MAIL_DEFAULT_SENDER'] = ('Admin Desa', 'shiro.nekokawa@gmail.com') # GANTI INI

# --- Inisialisasi Ekstensi ---
db = SQLAlchemy(app)
mail = Mail(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = "Anda harus login untuk mengakses halaman ini."

# --- Model Database ---
class PengajuanSurat(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nama = db.Column(db.String(100), nullable=False)
    nik = db.Column(db.String(20), nullable=False, unique=True)
    tempat_lahir = db.Column(db.String(50), nullable=False)
    tanggal_lahir = db.Column(db.Date, nullable=False)
    alamat = db.Column(db.Text, nullable=False)
    tujuan = db.Column(db.Text, nullable=False)
    email = db.Column(db.String(100), nullable=False)
    status = db.Column(db.String(30), default='Menunggu Verifikasi') # Menunggu Verifikasi, Disetujui, Ditolak
    tanggal_pengajuan = db.Column(db.DateTime, default=datetime.now)

    def __repr__(self):
        return f'<Pengajuan {self.id} - {self.nama}>'

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<User {self.username}>'

# --- Fungsi User Loader untuk Flask-Login ---
@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# --- Perintah CLI untuk Inisialisasi ---
@app.cli.command("init-db")
def init_db_command():
    """Membuat tabel database dan admin default."""
    # Pastikan folder instance ada
    os.makedirs(app.instance_path, exist_ok=True)
    db.drop_all()
    db.create_all()
    
    # Buat admin default
    admin_username = 'admin'
    admin_password = 'adminpassword'
    existing_user = User.query.filter_by(username=admin_username).first()
    if not existing_user:
        admin = User(username=admin_username)
        admin.set_password(admin_password)
        db.session.add(admin)
        db.session.commit()
        print(f'Database diinisialisasi dan user admin dibuat.')
        print(f'Username: {admin_username}')
        print(f'Password: {admin_password}')
    else:
        print('User admin sudah ada.')

# --- Rute Aplikasi ---
@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        try:
            # Ambil data dari form
            nama = request.form.get('nama')
            nik = request.form.get('nik')
            tempat_lahir = request.form.get('tempat_lahir')
            tanggal_lahir_str = request.form.get('tanggal_lahir')
            alamat = request.form.get('alamat')
            tujuan = request.form.get('tujuan')
            email = request.form.get('email')

            # Validasi dasar
            if not all([nama, nik, tempat_lahir, tanggal_lahir_str, alamat, tujuan, email]):
                flash('Semua field wajib diisi.', 'danger')
                return redirect(url_for('index'))

            # Konversi tanggal
            tanggal_lahir = datetime.strptime(tanggal_lahir_str, '%Y-%m-%d').date()

            # Cek duplikasi NIK
            existing_pengajuan = PengajuanSurat.query.filter_by(nik=nik).first()
            if existing_pengajuan:
                flash('NIK sudah terdaftar dalam sistem. Mohon tunggu verifikasi sebelumnya.', 'warning')
                return redirect(url_for('index'))

            # Buat objek pengajuan baru
            pengajuan_baru = PengajuanSurat(
                nama=nama,
                nik=nik,
                tempat_lahir=tempat_lahir,
                tanggal_lahir=tanggal_lahir,
                alamat=alamat,
                tujuan=tujuan,
                email=email
            )

            # Simpan ke database
            db.session.add(pengajuan_baru)
            db.session.commit()

            flash('Pengajuan Anda telah berhasil dikirim dan sedang menunggu verifikasi.', 'success')
            return redirect(url_for('index'))
        except Exception as e:
            db.session.rollback()
            app.logger.error(f"Error on submission: {e}")
            flash(f'Terjadi kesalahan saat memproses pengajuan. Silakan coba lagi.', 'danger')
            return redirect(url_for('index'))

    return render_template('form_surat.html')

# --- Rute Login & Logout ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('admin_dashboard'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            flash('Login berhasil!', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Username atau password salah.', 'danger')
            return redirect(url_for('login'))
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Anda telah berhasil logout.', 'success')
    return redirect(url_for('login'))
    
@app.route('/admin')
@login_required
def admin_dashboard():
    daftar_pengajuan = PengajuanSurat.query.filter_by(status='Menunggu Verifikasi').order_by(PengajuanSurat.tanggal_pengajuan.asc()).all()
    return render_template('admin_dashboard.html', daftar_pengajuan=daftar_pengajuan)


# --- Fungsi Pendukung ---
def buat_pdf_dari_html(html_content):
    """Mengubah konten HTML menjadi file PDF (bytes)."""
    try:
        pdf_bytes = HTML(string=html_content).write_pdf()
        return pdf_bytes
    except Exception as e:
        app.logger.error(f"Gagal membuat PDF: {e}")
        raise

def kirim_email_surat(pengajuan, pdf_data):
    """Mengirim surat pengantar PDF ke email warga.
    
    Args:
        pengajuan (objek): Objek yang berisi data pengajuan, termasuk email dan nama.
        pdf_data (bytes): Data file PDF dalam format byte.
    """
    try:
        # Membuat objek pesan email dengan subjek, penerima, dan isi pesan
        # String 'body' sekarang ditutup dengan benar
        msg = Message(
            subject="Surat Pengantar KTP Anda Telah Disetujui",
            recipients=[pengajuan.email],
            body=f"Yth. Bapak/Ibu {pengajuan.nama},\n\nSurat pengantar KTP Anda telah disetujui. Terlampir adalah surat pengantar Anda.\n\nTerima kasih."
        )
        
        # Melampirkan file PDF ke dalam email
        msg.attach(
            filename="surat_pengantar.pdf",
            content_type="application/pdf",
            data=pdf_data
        )
        
        # Mengirim email menggunakan objek mail
        mail.send(msg)
        
        # Mencatat (logging) informasi bahwa email berhasil dikirim
        app.logger.info(f"Email surat berhasil dikirim ke {pengajuan.email}")
        
    except Exception as e:
        # Menangani kesalahan (error) jika pengiriman email gagal
        app.logger.error(f"Gagal mengirim email ke {pengajuan.email}: {e}")
        
        # Melemparkan kembali (raise) exception agar dapat ditangani di level yang lebih tinggi
        raise


# --- Rute Verifikasi Admin ---
@app.route('/admin/verifikasi/<int:id_pengajuan>')
@login_required
def verifikasi(id_pengajuan):
    aksi = request.args.get('aksi')
    pengajuan = db.session.get(PengajuanSurat, id_pengajuan)

    if not pengajuan:
        abort(404)

    if aksi == 'setujui':
        try:
            now = datetime.now()
            pengajuan.status = 'Disetujui'

            # Render template surat dengan data pengajuan
            html_surat = render_template('surat_pengantar.html', pengajuan=pengajuan, now=now)
            
            # Buat PDF
            pdf_file = buat_pdf_dari_html(html_surat)
            
            # Kirim email
            kirim_email_surat(pengajuan, pdf_file)

            # Update status
            pengajuan.status = 'Disetujui'
            db.session.commit()
            flash(f'Pengajuan untuk {pengajuan.nama} berhasil disetujui dan surat telah dikirim.', 'success')
        except Exception as e:
            db.session.rollback()
            app.logger.error(f"Error during approval: {e}")
            flash(f'Gagal memproses persetujuan: {e}', 'danger')

    elif aksi == 'tolak':
        pengajuan.status = 'Ditolak'
        db.session.commit()
        flash(f'Pengajuan untuk {pengajuan.nama} telah ditolak.', 'warning')
    else:
        flash('Aksi tidak valid.', 'danger')

    return redirect(url_for('admin_dashboard'))


if __name__ == '__main__':
    app.run(debug=True)
