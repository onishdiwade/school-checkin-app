import streamlit as st
import pandas as pd
from datetime import datetime
import gspread
from google.oauth2.service_account import Credentials
import time

# --- APP CONFIGURATION ---
st.set_page_config(page_title="School Kiosk & Check-In", page_icon="🏫", layout="centered")

# --- GOOGLE SHEETS CONNECTION ---
def get_gspread_client():
    """Authenticates using Streamlit Secrets."""
    try:
        scope = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive"
        ]
        # In production, credentials will be stored securely in st.secrets
        creds_dict = st.secrets["gcp_service_account"]
        creds = Credentials.from_service_account_info(creds_dict, scopes=scope)
        return gspread.authorize(creds)
    except Exception as e:
        st.error(f"Backend Configuration Error: {e}")
        return None

def fetch_student_roster(client, sheet_id):
    """Fetches the student database for lookup."""
    try:
        sheet = client.open_by_key(sheet_id).worksheet("Students")
        data = sheet.get_all_records()
        return pd.DataFrame(data)
    except Exception as e:
        # Fallback dummy data if sheet or connection isn't configured yet
        return pd.DataFrame(columns=["Student ID", "First Name", "Last Name", "Class Name", "Room Number", "Teacher Name"])

def save_check_in(client, sheet_id, data_row):
    """Appends a row of check-in data to the Check-Ins sheet."""
    try:
        sheet = client.open_by_key(sheet_id).worksheet("Check-Ins")
        sheet.append_row(data_row)
        return True
    except Exception as e:
        st.error(f"Failed to log check-in: {e}")
        return False

# Initialize connection if secrets are available
client = None
student_df = pd.DataFrame()
spreadsheet_id = ""

if "gcp_service_account" in st.secrets and "spreadsheet" in st.secrets:
    client = get_gspread_client()
    spreadsheet_id = st.secrets["spreadsheet"]["id"]
    if client:
        student_df = fetch_student_roster(client, spreadsheet_id)

# --- NAVIGATION & ROLES ---
st.sidebar.title("Navigation")
app_mode = st.sidebar.radio("Go to", ["Kiosk (Check-In)", "Admin Panel"])

# --- MODE 1: KIOSK (PUBLIC CHECK-IN) ---
if app_mode == "Kiosk (Check-In)":
    st.title("🏫 School Check-In Kiosk")
    st.write("Please fill out this form to record your arrival or visit.")
    st.markdown("---")

    # Student Lookup Feature
    st.subheader("1. Student Information")
    
    # If the database is connected, allow a search
    if not student_df.empty:
        student_df['Full Name'] = student_df['First Name'] + " " + student_df['Last Name']
        search_query = st.text_input("Start typing student's full name to lookup:")
        
        selected_student = None
        if search_query:
            filtered_students = student_df[student_df['Full Name'].str.contains(search_query, case=False, na=False)]
            if not filtered_students.empty:
                student_options = filtered_students['Full Name'].tolist()
                choice = st.selectbox("Select matching student:", student_options)
                selected_student = filtered_students[filtered_students['Full Name'] == choice].iloc[0]
            else:
                st.warning("No matching student found. Please enter details manually below.")

        # Auto-populate fields if student found
        col1, col2 = st.columns(2)
        with col1:
            stu_first = st.text_input("Student First Name", value=selected_student['First Name'] if selected_student is not None else "")
            stu_class = st.text_input("Class/Grade Name", value=selected_student['Class Name'] if selected_student is not None else "")
        with col2:
            stu_last = st.text_input("Student Last Name", value=selected_student['Last Name'] if selected_student is not None else "")
            stu_room = st.text_input("Classroom Number", value=str(selected_student['Room Number']) if selected_student is not None else "")
            
        if selected_student is not None:
            st.caption(f"✨ Verified student assigned to: **{selected_student['Teacher Name']}**")
    else:
        # Fallback manual entry layout if Google Sheet isn't linked yet
        col1, col2 = st.columns(2)
        with col1:
            stu_first = st.text_input("Student First Name")
            stu_class = st.text_input("Class/Grade Name")
        with col2:
            stu_last = st.text_input("Student Last Name")
            stu_room = st.text_input("Classroom Number")

    st.markdown("---")
    st.subheader("2. Guardian & Visit Details")
    
    col3, col4 = st.columns(2)
    with col3:
        guardian_name = st.text_input("Your Full Name (Guardian/Visitor)")
        relationship = st.selectbox("Relationship to Student", ["Father", "Mother", "Legal Guardian", "Other"])
    with col4:
        purpose = st.selectbox("Purpose of Visit / Reason", [
            "Late Arrival", 
            "Dropping off Lunch", 
            "Visiting Student", 
            "Volunteering", 
            "Meeting / Appointment", 
            "Other"
        ])
        notes = st.text_input("Additional Notes (Optional)")

    # Submission Logic
    if st.button("Submit Check-In", type="primary", use_container_width=True):
        if not stu_first or not stu_last or not guardian_name or not stu_class:
            st.error("Please fill in all required fields (Student Name, Class, and Guardian Name).")
        elif client is None:
            st.error("The backend Google Sheet is not connected yet. Please configure it in the Admin Panel.")
        else:
            current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            row_to_append = [
                current_time, 
                stu_first, 
                stu_last, 
                stu_class, 
                stu_room, 
                guardian_name, 
                relationship, 
                purpose, 
                notes
            ]
            
            with st.spinner("Recording check-in..."):
                success = save_check_in(client, spreadsheet_id, row_to_append)
                if success:
                    st.success("✅ Check-in recorded successfully! Thank you.")
                    time.sleep(3)
                    st.rerun()

# --- MODE 2: ADMIN PANEL (SECURED) ---
elif app_mode == "Admin Panel":
    st.title("⚙️ Administrative Control")
    
    # Simple Access Control
    # Change 'schooladmin123' to whatever passcode you prefer
    admin_password = st.text_input("Enter Admin Password to view configurations:", type="password")
    
    if admin_password == "schooladmin123":
        st.success("Access Granted")
        st.markdown("---")
        
        st.subheader("Google Spreadsheet Connection Status")
        if client:
            st.info(f"Connected to Spreadsheet ID: `{spreadsheet_id}`")
            
            # Show live data previews from both tabs
            try:
                st.write("### Recent Check-Ins Logged")
                log_sheet = client.open_by_key(spreadsheet_id).worksheet("Check-Ins")
                log_df = pd.DataFrame(log_sheet.get_all_records())
                st.dataframe(log_df.tail(10), use_container_width=True)
                
                st.write("### Active Student Database Roster")
                st.dataframe(student_df, use_container_width=True)
            except Exception as e:
                st.warning("Could not pull table view. Ensure both 'Check-Ins' and 'Students' tabs exist with correct header configurations.")
        else:
            st.warning("Application is currently running without an active database cloud link.")
            st.markdown("""
            ### Setup Instructions for Streamlit Cloud:
            1. Go to your **Google Cloud Console**, create a service account, and download the **JSON credentials key file**.
            2. Share your Google Spreadsheet with the unique service account email address as an **Editor**.
            3. On your **Streamlit Cloud Dashboard**, navigate to your App Settings -> **Secrets**.
            4. Format your credentials into the secrets input box exactly like this:
            ```toml
            spreadsheet_id = "YOUR_SPREADSHEET_LONG_ID_HERE"
            
            [gcp_service_account]
            type = "service_account"
            project_id = "..."
            private_key_id = "..."
            private_key = "..."
            client_email = "..."
            ... (paste remaining items from your JSON file)
            ```
            """)
    elif admin_password:
        st.error("Incorrect password. Please try again.")