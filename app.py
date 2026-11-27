from hashlib import sha256
from pathlib import Path
import re
import streamlit as st
from extraction import PDFReadError, extract_pages, export_text
from claims import detect_claims, claims_csv
from verification_ui import connection_settings, verification_controls, show_verification

ROOT = Path(__file__).parent
st.set_page_config(page_title="ProofCheck | PDF reader", page_icon="🔎", layout="wide")
st.markdown("""
<style>
.stApp { background: #f5f7fb; }
.block-container { max-width: 1160px; padding-top: 2.5rem; }
[data-testid="stSidebar"] { background: #122333; }
[data-testid="stSidebar"] * { color: #f0f5fa; }
[data-testid="stSidebar"] [data-testid="stTextInput"] input { color: #172d40 !important; -webkit-text-fill-color: #172d40 !important; }
[data-testid="stSidebar"] [data-testid="stButton"] *,
[data-testid="stSidebar"] [data-testid="stLinkButton"] * { color: #172d40 !important; }
.eyebrow { color: #007c79; font-size: .9rem; font-weight: 700; letter-spacing: .1em; }
h1 { letter-spacing: -.045em; font-size: 3.2rem !important; }
.intro { color: #526274; font-size: 1.12rem; max-width: 730px; margin-bottom: 1.7rem; }
[data-testid="stMetric"] { background: white; padding: 1rem 1.3rem; border: 1px solid #dae2ec; border-radius: 12px; }
[data-testid="stFileUploader"] { background: white; border: 1px solid #dae2ec; border-radius: 12px; padding: 1rem; }
.empty { background: white; border: 1px solid #dae2ec; border-radius: 14px; padding: 2rem; margin-top: 1rem; }
.empty p { color: #526274; font-size: 1rem; }
textarea { font-size: 1rem !important; line-height: 1.65 !important; }
</style>
""", unsafe_allow_html=True)

with st.sidebar:
    st.title("ProofCheck")
    st.caption("Evidence starts with a good read.")
    st.divider()
    st.subheader("Your workspace")
    st.markdown("**PDF reader** · Ready")
    st.markdown("**Claim suggestions** · Ready")
    st.markdown("**Web verification** · Connect an API key")
    st.divider()
    st.markdown("**Third milestone**")
    st.write("Read a PDF, find claims, and check them against live sources.")
    st.caption("Verified = supported. Inaccurate = a wrong detail. False = directly contradicted. Insufficient evidence = no reliable conclusion.")

api_key, verification_model, verification_provider, search_key = connection_settings()

st.markdown('<div class="eyebrow">DOCUMENT WORKSPACE</div>', unsafe_allow_html=True)
st.title("Know what your PDF says.")
st.markdown('<p class="intro">Upload a document, explore its pages, and get clean text ready for fact-checking.</p>', unsafe_allow_html=True)

left, right = st.columns([3, 1], gap="large")
with left:
    uploaded = st.file_uploader("Upload your PDF", type=["pdf"], help="Text-based PDFs, up to 20 MB and 100 pages.")
with right:
    st.markdown("**Just exploring?**")
    sample = st.button("Try a sample PDF", use_container_width=True, key="try_sample")
    st.caption("A two-page fictional report. No account or API key needed.")
    web_sample = st.button("Try fact-check test PDF", use_container_width=True, key="try_web_sample")
    st.caption("Public-topic test statements, including intentional errors.")

if sample or web_sample:
    st.session_state.sample_active = True
    st.session_state.sample_kind = "web" if web_sample else "reader"
    st.session_state.ignored_upload = sha256(uploaded.getvalue()).hexdigest() if uploaded else None

data, name = None, None
upload_hash = sha256(uploaded.getvalue()).hexdigest() if uploaded else None
if uploaded and (not st.session_state.get("sample_active") or upload_hash != st.session_state.get("ignored_upload")):
    st.session_state.sample_active = False
    data, name = uploaded.getvalue(), uploaded.name
elif st.session_state.get("sample_active"):
    if st.session_state.get("sample_kind") == "web":
        data, name = (ROOT / "web-test.pdf").read_bytes(), "ProofCheck fact-check test.pdf"
    else:
        data, name = (ROOT / "sample.pdf").read_bytes(), "ProofCheck sample.pdf"
    if uploaded and st.button("Return to uploaded PDF"):
        st.session_state.sample_active = False
        st.rerun()

st.caption("PDF reading and claim suggestions run in this app session. Only statements you choose to verify, with nearby context, are sent for live web checks. Uploads are not saved to disk by this app.")

if data is None:
    # Discard derived document state when an upload is removed.
    for key in ("document_hash", "pages", "document_error", "claims", "claims_hash", "verification_results"):
        st.session_state.pop(key, None)
    st.markdown('<div class="empty"><h3>Your document belongs here.</h3><p>Choose a PDF above or try the sample. You will see the page count, word count, and extracted text here.</p><p><strong>Tip:</strong> Use a PDF where you can select and copy the text. Scanned images need OCR, which is not included yet.</p></div>', unsafe_allow_html=True)
    st.stop()

fingerprint = sha256(data).hexdigest()
if st.session_state.get("document_hash") != fingerprint:
    st.session_state.document_hash = fingerprint
    st.session_state.pages = []
    st.session_state.document_error = None
    st.session_state.pop("claims", None)
    st.session_state.pop("claims_hash", None)
    st.session_state.pop("verification_results", None)
    with st.spinner("Reading your PDF…"):
        try:
            st.session_state.pages = extract_pages(data)
        except PDFReadError as exc:
            st.session_state.document_error = str(exc)

if st.session_state.document_error:
    st.error(st.session_state.document_error)
    st.stop()

pages = st.session_state.pages
words = sum(len(re.findall(r"\S+", page.text)) for page in pages)
empty_pages = [page.number for page in pages if not page.text]
st.divider()
st.subheader("Document overview")
st.text(name)
metrics = st.columns(3)
metrics[0].metric("Pages", len(pages))
metrics[1].metric("Words extracted", f"{words:,}")
metrics[2].metric("Pages with text", f"{len(pages) - len(empty_pages)} / {len(pages)}")
if len(empty_pages) == len(pages):
    st.warning("No readable text found. This may be a scanned PDF. Use a text-based PDF or run OCR on it first.")
elif empty_pages:
    st.warning("No text found on page(s): " + ", ".join(map(str, empty_pages)) + ". These may be blank pages or scanned images.")
else:
    st.success("Your PDF is ready to read. Review claim-level results below to see what has been checked.")

st.subheader("Read the extracted text")
selected = st.selectbox("Choose a page", options=list(range(1, len(pages) + 1)), format_func=lambda p: f"Page {p}", key=f"page_{fingerprint[:12]}")
page = pages[selected - 1]
st.text_area(f"Text from page {selected}", value=page.text or "No readable text on this page.", height=350, disabled=True, key=f"text_{fingerprint[:12]}_{selected}")
st.caption("PDF reading order can differ from the original layout, especially for tables and columns. Check the source document when context matters.")
stem = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).stem)[:80] or "document"
st.download_button("Download all extracted text", export_text(pages), file_name=f"{stem}_text.txt", mime="text/plain")

st.divider()
st.subheader("Find statements worth checking")
st.write("Pick out dates, statistics, money, technical figures, and some factual relationships.")
st.caption("This first pass uses English text patterns. It can miss claims or include sentences that need more context. Finding claims alone does not verify them.")
if st.button("Find claims", type="primary", disabled=not words, key="find_claims"):
    with st.spinner("Looking for checkable statements…"):
        st.session_state.claims = detect_claims(pages)
        st.session_state.claims_hash = fingerprint
        st.session_state.verification_results = {}

if st.session_state.get("claims_hash") == fingerprint:
    claims = st.session_state.claims
    if not claims:
        st.info("No claim suggestions found. This does not mean the document is accurate. Review the extracted text; this first pass may miss claims without clear numbers or factual phrases.")
    else:
        st.write(f"**{len(claims)} suggested statement(s)**")
        claim_results = verification_controls(claims, fingerprint, stem, api_key, verification_model, verification_provider, search_key)
        categories = sorted({category for claim in claims for category in claim.categories})
        category = st.selectbox("Filter by claim type", ["All types", *categories], key=f"category_{fingerprint[:12]}")
        filtered = [claim for claim in claims if category == "All types" or category in claim.categories]
        batches = (len(filtered) + 9) // 10
        batch = st.selectbox("Results page", list(range(1, batches + 1)), key=f"batch_{fingerprint[:12]}_{category}") if batches > 1 else 1
        start = (batch - 1) * 10
        st.caption(f"Showing {start + 1}–{min(start + 10, len(filtered))} of {len(filtered)} suggestions for this filter.")
        for claim in filtered[start:start + 10]:
            with st.container(border=True):
                st.markdown(f"**{claim.id} · PDF page {claim.page} · {' / '.join(claim.categories)}**")
                # Render untrusted PDF content as plain text, not HTML or Markdown.
                st.text(claim.text)
                st.caption("Selected because: " + "; ".join(claim.signals))
                if claim.id in claim_results:
                    show_verification(claim_results[claim.id])
                else:
                    st.caption("Not checked")
                with st.expander(f"Source context for {claim.id}"):
                    st.text(claim.context)
        st.download_button("Download all claim suggestions (CSV)", claims_csv(claims), file_name=f"{stem}_claims.csv", mime="text/csv", key="claims_download")
        st.caption("The download includes every suggestion, its page, and nearby text, regardless of the selected filter.")
