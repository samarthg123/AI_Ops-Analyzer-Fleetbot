"""
AV Ops Analyzer / Fleet Bot FAQ
Simple tool for analyzing autonomous vehicle fleet maintenance logs
"""

import os
import json
import io
import base64
from pathlib import Path
import pandas as pd
import streamlit as st
from anthropic import Anthropic

# ============================================================================
# Config
# ============================================================================

API_KEY = os.environ.get("ANTHROPIC_API_KEY")
MODEL = "claude-opus-4-5-20251101"

# Sample maintenance log data
SAMPLE_LOG_DATA = """vehicle_id,date,issue_type,severity,description,resolution_time_hours,status
AV-001,2024-01-15,sensor_calibration,medium,Camera drift detected,2.5,resolved
AV-001,2024-02-10,battery,high,Battery degradation below threshold,4.0,resolved
AV-002,2024-01-20,software,low,Minor firmware update needed,0.5,resolved
AV-002,2024-03-05,sensor_calibration,medium,LiDAR misalignment,3.0,resolved
AV-003,2024-01-10,mechanical,high,Brake system fault,8.0,resolved
AV-003,2024-02-28,software,medium,Navigation update required,1.5,resolved
AV-004,2024-01-25,sensor_calibration,high,Multiple sensor failures,6.5,resolved
AV-001,2024-04-12,battery,medium,Battery maintenance performed,2.0,resolved
AV-002,2024-04-18,mechanical,low,Tire rotation and inspection,1.0,resolved
AV-003,2024-05-01,software,low,Patch update installed,0.5,resolved"""

# ============================================================================
# PDF Manual Parser
# ============================================================================

def extract_manual_text(pdf_base64: str) -> str:
    """Extract maintenance procedures from PDF manual"""
    client = Anthropic()
    
    message = client.messages.create(
        model=MODEL,
        max_tokens=1500,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": pdf_base64,
                        },
                    },
                    {
                        "type": "text",
                        "text": "Extract maintenance procedures, troubleshooting steps, and repair guidelines from this manual."
                    }
                ],
            }
        ],
    )
    
    return message.content[0].text


# ============================================================================
# Log Analysis
# ============================================================================

def analyze_maintenance_logs(csv_content: str) -> dict:
    """Analyze maintenance logs and extract key metrics"""
    df = pd.read_csv(io.StringIO(csv_content))
    
    analysis = {
        "total_issues": len(df),
        "fleet_size": int(df["vehicle_id"].nunique()),
        "high_severity_count": int((df["severity"] == "high").sum()),
        "avg_resolution_time": float(df["resolution_time_hours"].mean()),
        "issues_by_vehicle": df.groupby("vehicle_id").size().to_dict(),
        "issues_by_type": df["issue_type"].value_counts().to_dict(),
        "issues_by_severity": df["severity"].value_counts().to_dict(),
        "avg_time_by_type": df.groupby("issue_type")["resolution_time_hours"].mean().to_dict(),
    }
    
    # Convert numpy types for JSON serialization
    analysis["issues_by_vehicle"] = {k: int(v) for k, v in analysis["issues_by_vehicle"].items()}
    analysis["issues_by_type"] = {k: int(v) for k, v in analysis["issues_by_type"].items()}
    analysis["issues_by_severity"] = {k: int(v) for k, v in analysis["issues_by_severity"].items()}
    analysis["avg_time_by_type"] = {k: float(v) for k, v in analysis["avg_time_by_type"].items()}
    
    return analysis


def identify_risk_trends(logs_data: dict) -> dict:
    """Use Claude to identify recurring issues and risk patterns"""
    client = Anthropic()
    
    prompt = f"""Analyze these maintenance logs and identify:
1. Recurring issues (patterns that appear multiple times)
2. High-risk vehicles (those with most issues)
3. Critical issue types (safety-related problems)
4. Maintenance trends over time
5. Recommended preventive actions

Log Analysis:
{json.dumps(logs_data, indent=2)}

Return as JSON with fields:
- recurring_issues (list of issues that appear multiple times)
- high_risk_vehicles (list of vehicle IDs with frequent issues)
- critical_issues (safety-critical problems identified)
- trend_summary (summary of patterns)
- preventive_recommendations (list of actions to take)
- risk_score (0-100, where 100 is highest risk)"""

    message = client.messages.create(
        model=MODEL,
        max_tokens=1500,
        messages=[{"role": "user", "content": prompt}]
    )
    
    response_text = message.content[0].text.strip()
    
    try:
        return json.loads(response_text)
    except json.JSONDecodeError:
        return {"analysis": response_text}


# ============================================================================
# FAQ Chatbot
# ============================================================================

def answer_fleet_question(question: str, logs_data: dict, risk_analysis: dict) -> str:
    # Answer questions about fleet maintenance using Claude
    client = Anthropic()
    
    context = f"""You are an AV Fleet Operations Expert. Answer questions about fleet maintenance.

Current Fleet Data:
- Total Vehicles: {logs_data.get('fleet_size', 'N/A')}
- Total Issues: {logs_data.get('total_issues', 'N/A')}
- High Severity Issues: {logs_data.get('high_severity_count', 'N/A')}
- Avg Resolution Time: {logs_data.get('avg_resolution_time', 'N/A'):.1f} hours

Risk Analysis:
{json.dumps(risk_analysis, indent=2)}

Answer this question concisely based on the fleet data:
{question}"""

    message = client.messages.create(
        model=MODEL,
        max_tokens=500,
        messages=[{"role": "user", "content": context}]
    )
    
    return message.content[0].text


# ============================================================================
# Streamlit Dash
# ============================================================================

def init_session_state():
    """Initialize session state"""
    if "logs_data" not in st.session_state:
        st.session_state.logs_data = None
    if "risk_analysis" not in st.session_state:
        st.session_state.risk_analysis = None
    if "manual_data" not in st.session_state:
        st.session_state.manual_data = None
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []


def render_dashboard():
    """Main dashboard"""
    st.set_page_config(page_title="AV Ops Analyzer", layout="wide")
    
    st.title("🚗 AV Ops Analyzer / Fleet Bot")
    st.markdown("Autonomous vehicle fleet maintenance analysis and FAQ chatbot")
    
    init_session_state()
    
    # Check API key
    if not API_KEY:
        st.error("❌ ANTHROPIC_API_KEY environment variable not set")
        st.info("Set your API key: `export ANTHROPIC_API_KEY='your-key-here'`")
        return
    
    # Sidebar - Data Input
    with st.sidebar:
        st.header("📊 Fleet Data Input")
        
        # Manual upload
        st.subheader("1. Upload Maintenance Manual (PDF)")
        manual_file = st.file_uploader("Upload PDF manual", type=["pdf"])
        
        if manual_file is not None:
            with st.spinner("📖 Reading manual..."):
                pdf_bytes = manual_file.read()
                pdf_base64 = base64.b64encode(pdf_bytes).decode("utf-8")
                st.session_state.manual_data = extract_manual_text(pdf_base64)
                st.success("Manual uploaded!")
        
        # Log data
        st.subheader("2. Maintenance Logs")
        
        use_sample = st.checkbox("Use sample data", value=True)
        
        if use_sample:
            csv_content = SAMPLE_LOG_DATA
            st.info("Using sample maintenance logs")
        else:
            uploaded_csv = st.file_uploader("Upload CSV logs", type=["csv"])
            if uploaded_csv is not None:
                csv_content = uploaded_csv.getvalue().decode("utf-8")
            else:
                csv_content = None
        
        if csv_content and st.button("🔍 Analyze Logs"):
            with st.spinner("Analyzing logs..."):
                st.session_state.logs_data = analyze_maintenance_logs(csv_content)
                st.success("Logs analyzed!")
        
        # Risk analysis
        st.subheader("3. Identify Risk Trends")
        
        if st.session_state.logs_data and st.button("⚠️ Analyze Risks"):
            with st.spinner("Analyzing risks..."):
                st.session_state.risk_analysis = identify_risk_trends(
                    st.session_state.logs_data
                )
                st.success("Risk analysis complete!")
    
    # Main content - Metrics
    col1, col2, col3, col4 = st.columns(4)
    
    if st.session_state.logs_data:
        logs = st.session_state.logs_data
        
        with col1:
            st.metric("Fleet Size", logs["fleet_size"])
        with col2:
            st.metric("Total Issues", logs["total_issues"])
        with col3:
            st.metric("High Severity", logs["high_severity_count"])
        with col4:
            st.metric("Avg Resolution", f"{logs['avg_resolution_time']:.1f}h")
    
    # Charts
    col1, col2 = st.columns(2)
    
    if st.session_state.logs_data:
        logs = st.session_state.logs_data
        
        with col1:
            st.subheader("Issues by Type")
            issue_df = pd.DataFrame(
                list(logs["issues_by_type"].items()),
                columns=["Issue Type", "Count"]
            )
            st.bar_chart(issue_df.set_index("Issue Type"))
        
        with col2:
            st.subheader("Issues by Severity")
            severity_df = pd.DataFrame(
                list(logs["issues_by_severity"].items()),
                columns=["Severity", "Count"]
            )
            st.bar_chart(severity_df.set_index("Severity"))
    
    # Risk Analysis
    st.divider()
    st.subheader("⚠️ Risk Analysis")
    
    if st.session_state.risk_analysis:
        risk = st.session_state.risk_analysis
        
        if "risk_score" in risk:
            score = risk.get("risk_score", 0)
            color = "🟢" if score < 40 else "🟡" if score < 70 else "🔴"
            st.metric("Fleet Risk Score", f"{score}/100 {color}")
        
        if "recurring_issues" in risk:
            st.markdown("**🔄 Recurring Issues:**")
            for issue in risk["recurring_issues"]:
                st.write(f"• {issue}")
        
        if "high_risk_vehicles" in risk:
            st.markdown("**🚨 High-Risk Vehicles:**")
            for vehicle in risk["high_risk_vehicles"]:
                st.write(f"• {vehicle}")
        
        if "preventive_recommendations" in risk:
            st.markdown("**✅ Recommended Actions:**")
            for rec in risk["preventive_recommendations"]:
                st.write(f"• {rec}")
    else:
        st.info("Run risk analysis to see recommendations")
    
    # FAQ Chatbot
    st.divider()
    st.subheader("💬 Fleet Operations FAQ")
    
    user_question = st.text_input("Ask about fleet maintenance and operations:")
    
    if user_question:
        if st.session_state.logs_data and st.session_state.risk_analysis:
            with st.spinner("Thinking..."):
                response = answer_fleet_question(
                    user_question,
                    st.session_state.logs_data,
                    st.session_state.risk_analysis
                )
            
            st.session_state.chat_history.append({"role": "user", "content": user_question})
            st.session_state.chat_history.append({"role": "assistant", "content": response})
            
            st.markdown(f"**Assistant:** {response}")
        else:
            st.warning("Please analyze logs and risk trends first!")
    
    # Chat history
    if st.session_state.chat_history:
        with st.expander("Chat History"):
            for msg in st.session_state.chat_history:
                if msg["role"] == "user":
                    st.write(f"👤 You: {msg['content']}")
                else:
                    st.write(f"🤖 Bot: {msg['content']}")


# ============================================================================
# Main
# ============================================================================

if __name__ == "__main__":
    render_dashboard()
