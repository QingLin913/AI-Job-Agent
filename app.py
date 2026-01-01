import streamlit as st
from serpapi import GoogleSearch
from openai import OpenAI
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import pandas as pd

# --- PAGE CONFIG ---
st.set_page_config(page_title="AI Job Agent", page_icon="⚡")

# --- SIDEBAR: USER SETTINGS ---
st.sidebar.header("Agent Settings")
api_choice = st.sidebar.radio("API Key Source", ["Use My Own Keys", "Use Host Keys"])

if api_choice == "Use My Own Keys":
    serp_key = st.sidebar.text_input("SerpApi Key", type="password")
    openai_key = st.sidebar.text_input("OpenAI Key", type="password")
else:
    # This allows YOU to use your secrets when you run it, 
    # but forces friends to input theirs so they don't drain your wallet.
    if "SERP_API_KEY" in st.secrets:
        serp_key = st.secrets["SERP_API_KEY"]
        openai_key = st.secrets["OPENAI_API_KEY"]
    else:
        st.sidebar.error("Host keys not configured!")
        st.stop()

# --- MAIN INTERFACE ---
st.title("⚡ AI Job Hunt Agent")
st.markdown("This agent finds **Power/Hardware Engineering** roles, filters them with AI, and emails you the best matches.")

col1, col2 = st.columns(2)
with col1:
    role = st.text_input("Target Role", "Power Electronics Engineer")
    location = st.text_input("Location", "San Francisco Bay Area")
with col2:
    email_recipient = st.text_input("Email Results To", placeholder="name@example.com")

if st.button("🚀 Run Agent"):
    if not serp_key or not openai_key:
        st.error("Please provide API Keys in the sidebar.")
        st.stop()

    status_area = st.empty()
    status_area.info("🔍 Searching Google Jobs...")

    # --- STEP 1: FETCH JOBS ---
    try:
        params = {
            "engine": "google_jobs",
            "q": f"{role} location:{location}",
            "hl": "en",
            "gl": "us",
            "api_key": serp_key
        }
        search = GoogleSearch(params)
        results = search.get_dict()
        jobs = results.get("jobs_results", [])
        
        status_area.info(f"✅ Found {len(jobs)} raw jobs. Analyzing with AI (this takes time)...")
        
    except Exception as e:
        st.error(f"Search Error: {e}")
        st.stop()

    # --- STEP 2: AI ANALYSIS ---
    client = OpenAI(api_key=openai_key)
    valid_jobs = []

    progress_bar = st.progress(0)
    
    for i, job in enumerate(jobs):
        description = job.get('description', 'No description provided.')
        
        # The Prompt: This is where the "Intelligence" lives
        prompt = f"""
        You are a recruiter hiring for a Mid-Senior Hardware/Power Engineer.
        Evaluate this job description:
        {description[:2500]} 

        Criteria:
        1. Is it a hardware/electrical engineering role? (Not pure software)
        2. Is it mid-senior level? (Not entry level, not VP level)
        3. Is it relevant to Power Electronics, Hardware, or Electrical Systems?

        Output strictly in this format:
        DECISION: [YES/NO]
        REASON: [Short 1 sentence reason]
        """
        
        try:
            response = client.chat.completions.create(
                model="gpt-4o-mini", # Cheaper and fast
                messages=[{"role": "user", "content": prompt}]
            )
            analysis = response.choices[0].message.content
            
            if "DECISION: YES" in analysis:
                reason = analysis.split("REASON:")[1].strip() if "REASON:" in analysis else "Good match"
                valid_jobs.append({
                    "Title": job.get('title'),
                    "Company": job.get('company_name'),
                    "Location": job.get('location'),
                    "Why": reason,
                    "Link": job.get('apply_options', [{}])[0].get('link', '#')
                })
        except Exception as e:
            pass # Skip job if AI fails
        
        progress_bar.progress((i + 1) / len(jobs))

    # --- STEP 3: DISPLAY & EMAIL ---
    status_area.success(f"🎉 Analysis Complete! Found {len(valid_jobs)} perfect matches.")
    
    if valid_jobs:
        # Show on screen
        df = pd.DataFrame(valid_jobs)
        st.dataframe(df, column_config={"Link": st.column_config.LinkColumn()})

        # Send Email if requested
        if email_recipient and "GMAIL_PASSWORD" in st.secrets:
            try:
                msg = MIMEMultipart()
                msg['From'] = st.secrets["GMAIL_EMAIL"]
                msg['To'] = email_recipient
                msg['Subject'] = f"🔥 {len(valid_jobs)} New Job Matches for {role}"

                body = "<h2>Your AI Job Agent Results</h2><ul>"
                for job in valid_jobs:
                    body += f"<li><strong>{job['Title']}</strong> @ {job['Company']}<br><em>{job['Why']}</em><br><a href='{job['Link']}'>Apply Now</a></li><br>"
                body += "</ul>"
                
                msg.attach(MIMEText(body, 'html'))
                
                server = smtplib.SMTP_SSL('smtp.gmail.com', 465)
                server.login(st.secrets["GMAIL_EMAIL"], st.secrets["GMAIL_PASSWORD"])
                server.sendmail(st.secrets["GMAIL_EMAIL"], email_recipient, msg.as_string())
                server.quit()
                st.toast(f"Email sent to {email_recipient}!", icon="📧")
            except Exception as e:
                st.error(f"Email Failed: {e}")
        elif email_recipient:
            st.warning("⚠️ Email not sent: Host secrets not configured for emailing.")
