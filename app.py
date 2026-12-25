import json
import streamlit as st
from agent.graph import agent_app
from schemas.research_state import create_initial_state
from config import settings

st.set_page_config(
    page_title="Multi-Source AI Research Agent",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.title("🤖 Advanced AI Web Agent for Multi-Source Research")
st.caption("LangGraph research workflow • Structured evidence-based synthesis • Web and Reddit search • Optional page scraping")

# Sidebar Configuration
with st.sidebar:
    st.header("⚙️ Agent Settings")
    max_search = st.slider("Web Search Result Limit", 1, 10, settings.max_search_results)
    max_reddit = st.slider("Reddit Discussion Limit", 1, 10, settings.max_reddit_posts)
    
    st.markdown("---")
    st.markdown("### 🛠️ Architecture Pipeline")
    st.code("""
[User Query]
     │
     ▼
[Planner Node]
 ├──► Web Search ──► Scrape selected results ──┐
 └──► Reddit Search ───────────────────────────┤
                                               ▼
[Aggregator Node]
     │
     ▼
[Synthesis Node (configured LLM)]
     │
     ▼
[Pydantic Report]
    """, language="text")

# Main Query Input Form
with st.form("research_form"):
    query = st.text_input(
        "Enter Research Topic or Engineering Question:",
        value="Evaluate LangGraph for a production Python agent: maintenance, documentation, and trade-offs"
    )
    submit_button = st.form_submit_button("🚀 Run Multi-Source Research Agent", type="primary")

if submit_button and query.strip():
    st.info(f"Initiating LangGraph parallel execution workflow for: **'{query}'**")
    initial_state = create_initial_state(
        query,
        max_search_results=max_search,
        max_reddit_posts=max_reddit,
    )
    
    with st.spinner("Running the research workflow..."):
        final_state = agent_app.invoke(initial_state)
        
    report = final_state.get("final_report", {})
    
    if report:
        if report.get("citations"):
            st.success(f"Research completed using {len(report['citations'])} retrieved source(s).")
        else:
            st.warning("No external sources were retrieved; conclusions are unavailable.")
        
        # Tabs layout
        tab1, tab2, tab3, tab4, tab5 = st.tabs([
            "📋 Executive Summary", 
            "🔍 Key Findings", 
            "📊 Multi-Source Sentiment", 
            "📄 Detailed Report", 
            "📚 Retrieved Sources"
        ])
        
        with tab1:
            st.subheader("Executive Summary")
            st.write(report.get("executive_summary", ""))
            
            st.subheader("Methodology")
            st.write(report.get("methodology", ""))
            
        with tab2:
            st.subheader("Extracted Key Findings")
            for finding in report.get("key_findings", []):
                with st.expander(f"🔹 {finding.get('title')} ({finding.get('confidence')} Confidence)"):
                    st.write(finding.get("description"))
                    st.markdown(f"**Supporting Evidence:** _{finding.get('supporting_evidence')}_")
                    st.caption(f"Citations: {', '.join(finding.get('citation_ids', []))}")
                    
        with tab3:
            sentiment = report.get("sentiment_analysis", {})
            st.subheader("Sentiment & Consensus Overview")
            col1, col2 = st.columns(2)
            with col1:
                st.metric("Overall Sentiment", sentiment.get("overall_sentiment"))
                st.markdown("**Community Consensus (Reddit):**")
                st.write(sentiment.get("community_consensus"))
            with col2:
                st.markdown("**Expert Perspective (Google/Docs):**")
                st.write(sentiment.get("expert_perspective"))
                
            if sentiment.get("controversies_or_risks"):
                st.markdown("**Identified Risks / Controversies:**")
                for risk in sentiment.get("controversies_or_risks", []):
                    st.warning(f"⚠️ {risk}")
                    
        with tab4:
            st.markdown(report.get("detailed_analysis", ""))
            
        with tab5:
            st.subheader("Retrieved Sources")
            for cite in report.get("citations", []):
                st.markdown(
                    f"- **[{cite.get('source_id')}] [{cite.get('title')}]"
                    f"({cite.get('url')})** ({cite.get('platform')})"
                )
                
        # Export Options
        st.markdown("---")
        col_exp1, col_exp2 = st.columns(2)
        with col_exp1:
            st.download_button(
                "📥 Export Report as JSON",
                data=json.dumps(report, indent=2),
                file_name="research_report.json",
                mime="application/json"
            )
        with col_exp2:
            st.download_button(
                "📥 Export Report as Markdown",
                data=report.get("detailed_analysis", ""),
                file_name="research_report.md",
                mime="text/markdown"
            )
