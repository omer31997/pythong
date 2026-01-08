import streamlit as st
import pandas as pd
from datetime import datetime

from database import get_session
from models import Patient, Document, AuditLog, Status

st.set_page_config(page_title="Rahtuk Medical Dashboard", layout="wide")

# --- Branding / Styles ------------------------------------------------------
PALETTE = {
    "bg": "#f4f7fb",
    "primary": "#2b6ea3",
    "accent": "#4a5568",
}

st.markdown(
    f"""
    <style>
    .stApp {{ background-color: {PALETTE['bg']}; }}
    .logo {{ display:flex; align-items:center; gap:12px; }}
    .logo img {{ height:48px; width:48px; border-radius:6px; }}
    .brand {{ font-weight:700; color:{PALETTE['primary']}; font-size:20px; }}
    .muted {{ color:{PALETTE['accent']}; font-size:12px; }}
    </style>
    """,
    unsafe_allow_html=True,
)

# --- Simple auth (placeholder for future /login API) -----------------------
USERS = {
    "admin": {"password": "adminpass", "role": "Admin"},
    "staff": {"password": "staffpass", "role": "Staff"},
}

if "user" not in st.session_state:
    st.session_state.user = None
    st.session_state.role = None

# --- Login Screen ----------------------------------------------------------
def login_screen():
    st.sidebar.markdown(
        "<div class='logo'><img src='https://via.placeholder.com/48' alt='Logo' /><div><div class='brand'>Rahtuk Medical</div><div class='muted'>Medical Case Management</div></div></div>",
        unsafe_allow_html=True,
    )

    st.title("Welcome")
    st.write("Please sign in")

    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in")

    if submitted:
        user = USERS.get(username)
        if user and user["password"] == password:
            st.session_state.user = username
            st.session_state.role = user["role"]
            st.success(f"Signed in as {username} ({st.session_state.role})")
            st.experimental_rerun()
        else:
            st.error("Invalid credentials")


# --- Data helpers ----------------------------------------------------------
def patient_to_row(p: Patient) -> dict:
    return {
        "id": p.id,
        "opened_by": p.opened_by,
        "name": p.name,
        "passport_no": p.passport_no,
        "status": p.status.value,
        "estimated_cost": p.estimated_cost,
        "deposit_paid": p.deposit_paid,
        "is_locked": p.is_locked,
    }


def fetch_patients(search: str | None = None) -> pd.DataFrame:
    with get_session() as db:
        q = db.query(Patient)
        if search:
            like = f"%{search}%"
            q = q.filter((Patient.name.ilike(like)) | (Patient.passport_no.ilike(like)))
        rows = q.order_by(Patient.id.desc()).all()
        return pd.DataFrame([patient_to_row(p) for p in rows])


def get_patient(patient_id: int) -> Patient | None:
    with get_session() as db:
        return db.get(Patient, patient_id)


def update_patient_status(patient_id: int, new_status: str, employee_name: str) -> None:
    with get_session() as db:
        patient = db.get(Patient, patient_id)
        if patient is None:
            raise ValueError("Patient not found")
        patient.status = Status(new_status)
        if new_status == Status.PAYMENT_FINALIZED.value:
            patient.is_locked = True
        db.add(patient)
        # create audit log
        action = f"{employee_name} changed status to {new_status}"
        audit = AuditLog(patient_id=patient.id, action=action, employee_name=employee_name, timestamp=datetime.utcnow())
        db.add(audit)
        db.flush()


def add_patient(opened_by: str, name: str, passport_no: str | None, estimated_cost: float | None, deposit_paid: float | None) -> int:
    with get_session() as db:
        patient = Patient(opened_by=opened_by, name=name, passport_no=passport_no, estimated_cost=estimated_cost or 0.0, deposit_paid=deposit_paid or 0.0, status=Status.NEW)
        db.add(patient)
        db.flush()
        return patient.id


def fetch_documents(patient_id: int):
    with get_session() as db:
        return db.query(Document).filter_by(patient_id=patient_id).all()


def fetch_audit_logs(patient_id: int):
    with get_session() as db:
        return db.query(AuditLog).filter(AuditLog.patient_id == patient_id).order_by(AuditLog.timestamp.desc()).all()


# --- UI Pages --------------------------------------------------------------
MENU = ["Home", "Patient Management", "Financials", "Embassy Reports", "Logout"]

if st.session_state.user is None:
    login_screen()
    st.stop()

# Sidebar navigation
st.sidebar.title("Navigation")
choice = st.sidebar.radio("Go to", MENU, index=1)
st.sidebar.write(f"Signed in as: **{st.session_state.user}** ({st.session_state.role})")

if choice == "Logout":
    if st.button("Log out"):
        st.session_state.user = None
        st.session_state.role = None
        st.experimental_rerun()

# --- Home ------------------------------------------------------------------
if choice == "Home":
    st.header("Dashboard")
    st.markdown("Welcome to the Rahtuk Medical Dashboard. Use the sidebar to navigate.")

# --- Patient Management ---------------------------------------------------
if choice == "Patient Management":
    st.header("Patient Management")

    col1, col2 = st.columns([2, 1])
    with col1:
        search = st.text_input("Search by name or passport")
        df = fetch_patients(search)
        st.dataframe(df)

    with col2:
        st.subheader("Add patient")
        with st.form("add_patient"):
            opened_by = st.text_input("Opened by", value=st.session_state.user)
            name = st.text_input("Full name")
            passport_no = st.text_input("Passport no (optional)")
            estimated_cost = st.number_input("Estimated cost", min_value=0.0, value=0.0)
            deposit_paid = st.number_input("Deposit paid", min_value=0.0, value=0.0)
            submitted = st.form_submit_button("Create")
        if submitted:
            # validation
            if passport_no and len(passport_no) < 8:
                st.error("Passport number must be at least 8 characters")
            elif not name:
                st.error("Name is required")
            else:
                new_id = add_patient(opened_by, name, passport_no or None, estimated_cost, deposit_paid)
                st.success(f"Created patient {name} (id={new_id})")
                st.experimental_rerun()

    # Details / edit
    st.markdown("---")
    st.subheader("Patient Details")
    selected = st.number_input("Patient ID", min_value=0, value=0, step=1)
    if selected:
        p = get_patient(int(selected))
        if p is None:
            st.warning("Patient not found")
        else:
            st.write("###", p.name)
            st.write("Passport:", p.passport_no)
            st.write("Opened by:", p.opened_by)
            st.write("Status:", p.status.value)
            st.write("Locked:", p.is_locked)

            # Status change form
            st.write("---")
            statuses = [s.value for s in Status]
            disabled = False
            if st.session_state.role == "Staff" and p.status == Status.PAYMENT_FINALIZED:
                disabled = True
            new_status = st.selectbox("Change status", statuses, index=statuses.index(p.status.value), disabled=disabled)
            if st.button("Apply status"):
                try:
                    update_patient_status(p.id, new_status, st.session_state.user)
                    st.success("Status updated")
                except Exception as e:
                    st.error(str(e))

            # Audit history
            st.write("---")
            st.subheader("Audit History")
            logs = fetch_audit_logs(p.id)
            for l in logs:
                ts = l.timestamp.strftime("%Y-%m-%d %H:%M") if l.timestamp else "-"
                st.write(f"{ts} — {l.employee_name}: {l.action}")

            # Documents
            st.write("---")
            st.subheader("Documents")
            docs = fetch_documents(p.id)
            if not docs:
                st.write("No documents uploaded")
            else:
                for d in docs:
                    st.write(f"{d.id}: {d.file_path} ({d.category})")

# --- Financials (placeholder) ---------------------------------------------
if choice == "Financials":
    st.header("Financials")
    st.write("Summary and charts can be added here. For now, use the API endpoints to generate reports.")

# --- Embassy Reports ------------------------------------------------------
if choice == "Embassy Reports":
    st.header("Consular Monitoring")
    st.write("Use Embassy reports to monitor arrivals, returns, and flagged overstays.")
    if st.button("Run Embassy Manifest"):
        from main import embassy_manifest

        manifest = embassy_manifest()
        st.dataframe(pd.DataFrame(manifest))

# EOF
