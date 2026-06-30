import os
import streamlit as st
from dotenv import load_dotenv

# Load the .env file containing your Groq API Key
load_dotenv()

# Verify that the Groq key is present before loading heavy library classes
if not os.getenv("GROQ_API_KEY"):
    st.error("Missing GROQ_API_KEY! Please check your .env file.")

# ------------------------------------------------------------------
# Required RAG and Core Library Imports
# ------------------------------------------------------------------
from groq import Groq
from pypdf import PdfReader
import chromadb

# ------------------------------------------------------------------
# Application Configuration & Initializations
# ------------------------------------------------------------------
st.set_page_config(page_title="Multi-User RAG App with Groq", layout="wide")

# Initialize the Groq Client
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY"))

# Local Vector Database Setup (ChromaDB)
# This uses Chroma's built-in local embedding function (no OpenAI key needed!)
chroma_client = chromadb.PersistentClient(path="./chroma_db")
collection = chroma_client.get_or_create_collection(name="user_documents")

# Initialize Session State Variables for UI tracking
if "chat_channels" not in st.session_state:
    st.session_state.chat_channels = {"Default Channel": []}
if "active_channel" not in st.session_state:
    st.session_state.active_channel = "Default Channel"

# ------------------------------------------------------------------
# Helper Functions (Text Processing and Querying)
# ------------------------------------------------------------------
def process_pdf(file_wrapper):
    """Extracts raw text strings out of uploaded PDF layout blocks safely."""
    pdf_reader = PdfReader(file_wrapper)
    extracted_text = ""
    try:
        for page in pdf_reader.pages:
            text_content = page.extract_text()
            if text_content:
                extracted_text += text_content + "\n"
    except Exception as parse_err:
        st.error(f"File layout reading exception: {str(parse_err)}")
    return extracted_text

def chunk_text(text, max_chars=1000, overlap=100):
    """Breaks raw text blocks down into overlapping chunks for embedding."""
    chunks = []
    start = 0
    while start < len(text):
        end = start + max_chars
        chunks.append(text[start:end])
        start += (max_chars - overlap)
    return chunks

# ------------------------------------------------------------------
# Frontend Dashboard Layout UI
# ------------------------------------------------------------------
st.title("⚡ Multi-User AI Knowledge Assistant (100% Groq)")

# Sidebar Workspace panel
with st.sidebar:
    st.header("📂 Document Management")
    uploaded_files = st.file_uploader(
        "Upload reference documents:", 
        type=["pdf"], 
        accept_multiple_files=True
    )
    
    if st.button("Process & Embed File", use_container_width=True):
        if uploaded_files:
            with st.spinner("Parsing documents and indexing structures locally..."):
                try:
                    for doc_file in uploaded_files:
                        raw_doc_text = process_pdf(doc_file)
                        if not raw_doc_text.strip():
                            st.error(f"Could not extract clean text from {doc_file.name}.")
                            continue
                        text_chunks = chunk_text(raw_doc_text)
                        
                        ids = [f"{doc_file.name}_chunk_{i}" for i in range(len(text_chunks))]
                        metadatas = [{"source": doc_file.name} for _ in text_chunks]
                        
                        collection.upsert(
                            documents=text_chunks,
                            metadatas=metadatas,
                            ids=ids
                        )
                    st.success("Documents cataloged and embedded smoothly!")
                except Exception as e:
                    st.error(f"Error parsing file: {str(e)}")
        else:
            st.warning("Please drag or select a valid target document first.")

    st.write("---")
    st.header("💬 Chat History Channels")
    
    new_channel_name = st.text_input("Create a new conversation channel:")
    if st.button("New Channel", use_container_width=True):
        if new_channel_name and new_channel_name not in st.session_state.chat_channels:
            st.session_state.chat_channels[new_channel_name] = []
            st.session_state.active_channel = new_channel_name
            st.rerun()

    channel_list = list(st.session_state.chat_channels.keys())
    selected_profile = st.selectbox(
        "Select Active Chat:", 
        options=channel_list, 
        index=channel_list.index(st.session_state.active_channel)
    )
    if selected_profile != st.session_state.active_channel:
        st.session_state.active_channel = selected_profile
        st.rerun()

# ------------------------------------------------------------------
# Main Communication / Response Panel Execution
# ------------------------------------------------------------------
current_history = st.session_state.chat_channels[st.session_state.active_channel]

for message in current_history:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if user_prompt := st.chat_input("Ask a question about your uploaded context documents..."):
    with st.chat_message("user"):
        st.markdown(user_prompt)
    current_history.append({"role": "user", "content": user_prompt})

    # Pull context details from our local database cluster
    with st.spinner("Searching document vectors locally..."):
        try:
            search_results = collection.query(
                query_texts=[user_prompt],
                n_results=3
            )
            retrieved_chunks = search_results.get("documents", [[]])[0]
            context_payload = "\n\n".join(retrieved_chunks) if retrieved_chunks else "No relevant source text found."
        except Exception:
            context_payload = "Database query empty or unavailable."

    system_instructions = (
        "You are an advanced AI assistant designed to answer inquiries based on context documents.\n"
        f"Analyze the following data blocks to construct your answer:\n{context_payload}"
    )

    # Dispatch request parameters over Groq
    with st.chat_message("assistant"):
        try:
            api_response = groq_client.chat.completions.create(
                model="llama-3.1-8b-instant",  # FIXED: Upgraded to active Groq model engine
                messages=[
                    {"role": "system", "content": system_instructions},
                    {"role": "user", "content": user_prompt}
                ]
            )
            ai_reply = api_response.choices[0].message.content
            st.markdown(ai_reply)
        except Exception as api_err:
            ai_reply = f"Groq API Error: {str(api_err)}"
            st.error(ai_reply)

    current_history.append({"role": "assistant", "content": ai_reply})
